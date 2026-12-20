"""CKAN catalog tools: dataset search, details, categories, tags, analysis."""

from __future__ import annotations

import asyncio
from typing import Annotated

from mcp.types import CallToolResult, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..app import mcp
from ..config import CKAN_BASE_URL, ZURICH_GROUPS, ZurichGroup
from ..formatters import (
    format_dataset_summary,
    format_resource_info,
    handle_api_error,
    render_dataset_summary,
    to_dataset_summary,
    to_resource_info,
)
from ..http_client import ckan_request
from ..models import (
    AnalysisResult,
    DatasetAnalysis,
    FieldInfo,
    GetDatasetResult,
    SearchResult,
    tool_result,
)

# Was der Aufrufer nach einem 404 von `package_show` prüfen kann. CKAN
# begründet nur mit «Nicht gefunden», auch für eine Ressourcen-ID an Stelle des
# Datensatznamens (gemessen 2026-12-14, tests/fixtures/ckan_nicht_gefunden.json).
_DATASET_NOT_FOUND = (
    "Den Namen oder die ID des Datensatzes prüfen; zurich_search_datasets liefert sie. "
    "Eine Ressourcen-ID bezeichnet eine Datei in einem Datensatz, nicht den Datensatz, "
    "und wird hier ebenfalls nicht gefunden."
)

# Die Anfrage, aus der `zurich_catalog_stats` seinen Überblick baut.
# `scripts/record_fixtures.py` stellt dieselbe, damit die Fixture die Antwort
# auf genau diese Parameter zeigt.
#
# Die Lizenzen kommen aus der Facette `license_id` und nicht aus einer festen
# Zeile: Bis 0.8.4 stand hier pauschal «CC0», während am 18.12.2026 29 von 950
# Datensätzen unter CC BY oder CC BY-SA standen.
#
# `facet.limit` geht ausdrücklich und unbegrenzt hinaus: CKAN liest einen
# negativen Wert als «ohne Grenze». Bis 0.8.4 stand hier `15`, und die Quelle
# führt mehr Kategorien. Gemessen am 20.12.2026: Mit `15` kamen 15 von 21
# Einträgen der Facette `groups` zurück, es fehlten Bildung, Finanzen,
# Kriminalität und Preise. Ohne den Parameter gilt CKANs Vorgabe von 50
# Einträgen je Facette — heute genug, aber eine Grenze, die hier niemand sieht.
CATALOG_STATS_PARAMS: dict[str, str | int] = {
    "q": "*:*",
    "rows": 0,
    "facet.field": '["license_id", "groups", "res_format"]',
    "facet.limit": "-1",
}

# Die Kategorienliste, gegen die `zurich_catalog_stats` die Facette `groups`
# prüft: nur die Kennungen. `limit` geht ausdrücklich hinaus; CKAN begrenzt
# die Liste auf ein konfiguriertes Maximum, Vorgabe 1000. Am 20.12.2026
# führte sie 21 Kategorien.
PUBLIC_GROUPS_PARAMS: dict[str, str | int] = {"limit": 1000}

# CKANs Kennung für CC0 in der Facette `license_id`.
_CC0 = "cc-zero"


def _facet_items(facets: dict, field: str) -> list[dict] | None:
    """Einträge einer Facette, die häufigsten zuerst.

    ``None``, wenn die Quelle die Facette nicht geliefert hat. CKAN gibt
    `search_facets` als ``{"items": [...]}`` aus, das ältere `facets` als Liste.
    """
    if field not in facets:
        return None
    raw = facets[field]
    if isinstance(raw, dict):
        items = raw.get("items", [])
    else:
        items = raw if isinstance(raw, list) else []
    return sorted(items, key=lambda x: x.get("count", 0), reverse=True)


def _facet_line(item: dict) -> str:
    """Ein Facetteneintrag mit Anzeigename, Kennung und Anzahl.

    Die Kennung steht dabei, weil der Anzeigename nicht eindeutig ist: Die
    Facette `groups` führte am 20.12.2026 «Bevölkerung» zweimal, als
    `bevolkerung` (223 Datensätze) und als `bevoelkerung` (3).
    """
    name = item.get("name", "?")
    label = item.get("display_name") or name
    return f"- **{label}** (`{name}`): {item.get('count', 0)}"


async def _public_group_names() -> set[str] | None:
    """Kennungen der Kategorien, die die Quelle in ihrer Kategorienliste führt.

    ``None``, wenn die Liste nicht zu bekommen war: Die Prüfung ergänzt die
    Übersicht und darf sie nicht verhindern.
    """
    try:
        names = await ckan_request("group_list", dict(PUBLIC_GROUPS_PARAMS))
    except Exception:
        return None
    if not isinstance(names, list):
        return None
    return {name for name in names if isinstance(name, str)}


async def _category_lines(groups: list[dict]) -> list[str]:
    """Abschnitt «Kategorien»: alle aus der Facette, nicht öffentlich geführte markiert.

    Die Facette zählt jede Kategorie, an der ein öffentlicher Datensatz hängt,
    auch eine, die die Quelle nicht in ihrer Kategorienliste führt. Gemessen am
    20.12.2026: `bevoelkerung` (3 Datensätze) und `mobilitaet` (1) fehlen in
    `group_list`, und `group_show` verweigert sie mit HTTP 403. Ohne Markierung
    stehen sie als zweites «Bevölkerung» und zweites «Mobilität» in der Liste.
    """
    public = await _public_group_names()
    lines = ["\n### Kategorien"]
    hidden: list[str] = []
    for item in groups:
        line = _facet_line(item)
        name = item.get("name", "?")
        if public is not None and name not in public:
            hidden.append(name)
            line += " – nicht öffentlich geführt"
        lines.append(line)
    if public is None:
        lines.append(
            "\nOb die Quelle jede dieser Kategorien öffentlich führt, liess sich nicht "
            "prüfen: Ihre Kategorienliste war nicht abrufbar."
        )
    elif hidden:
        listed = ", ".join(f"`{name}`" for name in hidden)
        lines.append(
            f"\nNicht öffentlich geführt: {listed}. Die Quelle zählt Datensätze in "
            "diesen Kategorien, nennt sie aber nicht in ihrer Kategorienliste. Die "
            "Datensätze darin sind auffindbar: `zurich_search_datasets` mit "
            f'`query="groups:{hidden[0]}"`.'
        )
    return lines


def _licence_lines(facets: dict, total: int) -> list[str]:
    """Abschnitt «Lizenzen» aus der Facette `license_id`.

    Fehlt die Facette, wird nichts behauptet: Eine fehlende Angabe ist keine
    Auskunft, dass alles CC0 sei.
    """
    lines = ["### Lizenzen"]
    items = _facet_items(facets, "license_id")
    if not items:
        lines.append(
            "Nicht ermittelt: Die Quelle hat keine Verteilung der Lizenzen geliefert. "
            "Daraus nicht auf CC0 schliessen; die Lizenz je Datensatz nennt "
            "`zurich_get_dataset`."
        )
        return lines
    lines.extend(_facet_line(item) for item in items)
    cc0 = sum(i.get("count", 0) for i in items if i.get("name") == _CC0)
    other = total - cc0
    if other > 0:
        lines.append(
            f"\n{other} von {total} Datensätzen stehen nicht unter CC0. Ihre Lizenz "
            "kann Bedingungen stellen, etwa die Nennung der Quelle. Vor dem "
            "Weiterverwenden die Lizenz des einzelnen Datensatzes prüfen; "
            "`zurich_get_dataset` nennt sie."
        )
    else:
        lines.append(f"\nAlle {total} Datensätze stehen unter CC0.")
    return lines


class SearchDatasetsInput(BaseModel):
    """Input für die Datensatz-Suche."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(
        ...,
        description="Suchbegriff(e), z.B. 'Schule', 'Verkehr', 'Bevölkerung'. "
        "Unterstützt Solr-Syntax: AND, OR, NOT, Wildcards (*), Fuzzy (~).",
        min_length=1,
        max_length=500,
    )
    rows: int = Field(default=10, description="Anzahl Ergebnisse (max. 50)", ge=1, le=50)
    offset: int = Field(default=0, description="Offset für Paginierung", ge=0)
    sort: str | None = Field(
        default=None,
        description="Sortierung, z.B. 'metadata_modified desc', 'title asc', 'score desc'",
    )
    filter_group: ZurichGroup | None = Field(
        default=None,
        description=f"Nach Kategorie filtern. Verfügbar: {', '.join(ZURICH_GROUPS)}",
    )


@mcp.tool(
    name="zurich_search_datasets",
    annotations=ToolAnnotations(
        title="Datensätze suchen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_search_datasets(
    params: SearchDatasetsInput,
) -> Annotated[CallToolResult, SearchResult]:
    """Durchsucht den Open-Data-Katalog der Stadt Zürich nach Datensätzen.

    Nutzt die CKAN-Suchmaschine (Solr) für Volltextsuche über Titel,
    Beschreibung, Tags und Metadaten aller Datensätze des Katalogs.

    Returns:
        Strukturiertes ``SearchResult`` (JSON, IDs maschinenlesbar zum
        Verketten mit ``zurich_get_dataset``) plus lesbares Markdown.
    """
    try:
        # Solr behandelt q=* anders als q=*:* – nur letzteres liefert alle Datensätze
        query = "*:*" if params.query.strip() == "*" else params.query

        api_params: dict = {
            "q": query,
            "rows": params.rows,
            "start": params.offset,
        }
        if params.sort:
            api_params["sort"] = params.sort
        if params.filter_group:
            api_params["fq"] = f"groups:{params.filter_group}"

        result = await ckan_request("package_search", api_params)
        total = result["count"]
        summaries = [to_dataset_summary(ds) for ds in result["results"]]

        next_offset = (
            params.offset + len(summaries) if total > params.offset + len(summaries) else None
        )
        model = SearchResult(
            query=params.query,
            total=total,
            count=len(summaries),
            offset=params.offset,
            next_offset=next_offset,
            datasets=summaries,
        )

        if not summaries:
            return tool_result(f"Keine Datensätze gefunden für '{params.query}'.", model)

        lines = [
            f"## Suchergebnis: {total} Datensätze für '{params.query}'",
            f"Zeige {len(summaries)} von {total} (Offset: {params.offset})\n",
        ]
        for ds in summaries:
            lines.append(render_dataset_summary(ds))
            lines.append("")

        if next_offset is not None:
            lines.append(f"*→ Weitere Ergebnisse mit offset={next_offset}*")

        return tool_result("\n".join(lines), model)

    except Exception as e:
        msg = handle_api_error(e, "Datensatzsuche")
        return tool_result(
            msg, SearchResult(query=params.query, offset=params.offset, error=msg), is_error=True
        )


class GetDatasetInput(BaseModel):
    """Input für Datensatz-Details."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    dataset_id: str = Field(
        ...,
        description="ID oder Name des Datensatzes, z.B. 'geo_schulanlagen' oder 'ssd_schulferien'",
        min_length=1,
    )

    @field_validator("dataset_id")
    @classmethod
    def _lower(cls, value: str) -> str:
        """CKAN unterscheidet Gross- und Kleinschreibung: Name und Paket-ID in
        Grossbuchstaben ergeben 404. Im Katalog trägt keiner der 1127 Namen
        und keine der 952 Paket-IDs Grossbuchstaben (gemessen 2026-12-14,
        tests/fixtures/ckan_nicht_gefunden.json, ckan_schreibweise.json):
        Klein geschrieben geht also nichts verloren."""
        return value.lower()


@mcp.tool(
    name="zurich_get_dataset",
    annotations=ToolAnnotations(
        title="Datensatz-Details abrufen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_get_dataset(
    params: GetDatasetInput,
) -> Annotated[CallToolResult, GetDatasetResult]:
    """Ruft vollständige Metadaten und Ressourcen eines Datensatzes ab.

    Gibt Titel, Beschreibung, Autor, Lizenz, Aktualisierungsintervall,
    alle verfügbaren Dateiformate und Download-URLs zurück.

    Returns:
        Strukturiertes ``GetDatasetResult`` (JSON mit Ressourcen-IDs zum
        Verketten mit ``zurich_datastore_query``) plus lesbares Markdown.
    """
    try:
        result = await ckan_request("package_show", {"id": params.dataset_id})
        summary = to_dataset_summary(result)

        # Extra metadata (skip CKAN harvester bookkeeping)
        extras = {
            e["key"]: e["value"]
            for e in result.get("extras", [])
            if not e["key"].startswith("harvest")
        }
        model = GetDatasetResult(dataset=summary, extras=extras)

        lines = [render_dataset_summary(summary), "\n#### Ressourcen / Downloads\n"]
        for res in result.get("resources", []):
            lines.append(format_resource_info(res))

        if extras:
            lines.append("\n#### Zusätzliche Metadaten")
            for k, v in extras.items():
                lines.append(f"- **{k}**: {v}")

        return tool_result("\n".join(lines), model)

    except Exception as e:
        msg = handle_api_error(e, "Datensatz-Details", not_found=_DATASET_NOT_FOUND)
        return tool_result(msg, GetDatasetResult(error=msg), is_error=True)


class ListGroupInput(BaseModel):
    """Input für Gruppen-/Kategorie-Details."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    group_id: ZurichGroup | None = Field(
        default=None,
        description=f"Gruppen-ID für Details. Verfügbar: {', '.join(ZURICH_GROUPS)}. "
        "Wenn leer, werden alle Kategorien aufgelistet.",
    )


@mcp.tool(
    name="zurich_list_categories",
    annotations=ToolAnnotations(
        title="Datenkategorien auflisten",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_list_categories(params: ListGroupInput) -> str:
    """Listet alle Datenkategorien (Gruppen) im Katalog auf oder zeigt Details einer Kategorie.

    Die Stadt Zürich organisiert ihre Datensätze in 19 thematische Kategorien
    wie Bildung, Bevölkerung, Mobilität, Umwelt etc.

    Returns:
        Markdown-Liste der Kategorien mit Datensatz-Anzahl
    """
    try:
        if params.group_id:
            result = await ckan_request(
                "group_show",
                {
                    "id": params.group_id,
                    "include_datasets": True,
                    "include_dataset_count": True,
                },
            )
            lines = [
                f"## Kategorie: {result['title']}",
                f"**Datensätze**: {result.get('package_count', 0)}\n",
            ]
            for ds in result.get("packages", []):
                lines.append(f"- **{ds['title']}** (`{ds['name']}`)")
            return "\n".join(lines)
        else:
            result = await ckan_request(
                "group_list", {"all_fields": True, "include_dataset_count": True}
            )
            lines = ["## Datenkategorien der Stadt Zürich\n"]
            for group in result:
                count = group.get("package_count", 0)
                lines.append(f"- **{group['title']}** (`{group['name']}`) – {count} Datensätze")
            return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Kategorien")


class TagSearchInput(BaseModel):
    """Input für Tag-Suche."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str | None = Field(
        default=None,
        description="Suchbegriff für Tags, z.B. 'schul', 'verkehr', 'wohn'",
    )
    limit: int = Field(default=30, description="Maximale Anzahl Tags", ge=1, le=100)


@mcp.tool(
    name="zurich_list_tags",
    annotations=ToolAnnotations(
        title="Tags durchsuchen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_list_tags(params: TagSearchInput) -> str:
    """Durchsucht verfügbare Tags im Open-Data-Katalog.

    Tags helfen, thematisch verwandte Datensätze zu finden.
    Z.B. 'volksschule', 'kindergarten', 'schulweg' für Bildungsdaten.

    Returns:
        Liste passender Tags
    """
    try:
        api_params: dict = {}
        if params.query:
            api_params["query"] = params.query

        result = await ckan_request("tag_list", api_params)

        if not result:
            return f"Keine Tags gefunden für '{params.query}'."

        tags = result[: params.limit]
        lines = [f"## Tags ({len(tags)} Ergebnisse)\n"]
        for tag in tags:
            lines.append(f"- `{tag}`")

        lines.append(
            "\n*Tipp: Nutze `zurich_search_datasets` mit `filter_group` oder Solr-Query `tags:tagname`*"
        )
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Tag-Suche")


class AnalyzeDatasetInput(BaseModel):
    """Input für Datensatz-Analyse."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(
        ...,
        description="Suchbegriff für die Analyse, z.B. 'Schule', 'Verkehr', 'Wohnen'",
        min_length=1,
    )
    max_datasets: int = Field(
        default=5, description="Maximale Anzahl zu analysierender Datensätze", ge=1, le=20
    )
    include_structure: bool = Field(
        default=True, description="Datenstruktur (Felder) einschliessen"
    )
    include_freshness: bool = Field(default=True, description="Aktualitäts-Analyse einschliessen")


@mcp.tool(
    name="zurich_analyze_datasets",
    annotations=ToolAnnotations(
        title="Datensätze analysieren",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_analyze_datasets(
    params: AnalyzeDatasetInput,
) -> Annotated[CallToolResult, AnalysisResult]:
    """Analysiert Datensätze umfassend: Relevanz, Aktualität und Datenstruktur.

    Kombiniert Suche mit Analyse der Update-Frequenz und Feld-Schemas.
    Besonders nützlich um herauszufinden, welche Daten verfügbar sind
    und wie aktuell/vollständig sie sind.

    Returns:
        Strukturiertes ``AnalysisResult`` (JSON mit Feldern, Ressourcen-IDs
        und DataStore-Zählungen) plus lesbarer Markdown-Report.
    """
    try:
        result = await ckan_request(
            "package_search",
            {
                "q": params.query,
                "rows": params.max_datasets,
                "sort": "score desc",
            },
        )
        datasets = result["results"]
        total = result["count"]

        if not datasets:
            return tool_result(
                f"Keine Datensätze gefunden für '{params.query}'.",
                AnalysisResult(query=params.query, total=0, analyzed=0),
            )

        # Pre-fetch per-dataset DataStore field info concurrently to avoid the
        # original N+1 fan-out (one sequential datastore_search per dataset).
        # The package_search response already contains `resources`, so the
        # extra package_show call has been removed.
        fields_per_ds: list[tuple[list[dict], int] | None]
        if params.include_structure:
            sem = asyncio.Semaphore(5)

            async def _fetch_first_datastore_fields(
                resources: list[dict],
            ) -> tuple[list[dict], int] | None:
                for res in resources:
                    if not res.get("datastore_active"):
                        continue
                    async with sem:
                        try:
                            info = await ckan_request(
                                "datastore_search",
                                {"resource_id": res["id"], "limit": 0},
                            )
                        except Exception:
                            return None
                    return info.get("fields", []), info.get("total", 0)
                return None

            fields_per_ds = await asyncio.gather(
                *(_fetch_first_datastore_fields(ds.get("resources") or []) for ds in datasets)
            )
        else:
            fields_per_ds = [None] * len(datasets)

        lines = [
            f"## Analyse: '{params.query}'",
            f"**{total} Datensätze gefunden**, Top {len(datasets)} analysiert:\n",
        ]

        analyses: list[DatasetAnalysis] = []
        for i, (ds, fields_info) in enumerate(zip(datasets, fields_per_ds), 1):
            name = ds.get("name", "")
            title = ds.get("title", "?")
            modified = ds.get("metadata_modified", "?")[:10]
            interval = ds.get("updateInterval", ["unbekannt"])
            resources = [to_resource_info(r) for r in (ds.get("resources") or [])]
            formats = sorted({r.format for r in resources})

            analysis = DatasetAnalysis(
                id=name,
                title=title,
                formats=formats,
                resources=resources,
                modified=modified if params.include_freshness else None,
                update_interval=interval if params.include_freshness else [],
                url=f"{CKAN_BASE_URL}/dataset/{name}",
            )

            lines.append(f"### {i}. {title}")
            lines.append(f"- **ID**: `{name}`")
            lines.append(f"- **Formate**: {', '.join(formats)}")
            lines.append(f"- **Ressourcen**: {len(resources)}")

            for res in resources:
                ds_active = "✔ DataStore" if res.datastore_active else ""
                lines.append(f"  - `{res.id}` — {res.name} ({res.format}) {ds_active}")

            if params.include_freshness:
                lines.append(f"- **Letzte Änderung**: {modified}")
                lines.append(f"- **Aktualisierung**: {', '.join(interval)}")

            if params.include_structure and fields_info is not None:
                fields, total_records = fields_info
                analysis.datastore_records = total_records
                analysis.fields = [
                    FieldInfo(id=f["id"], type=f.get("type", "?"))
                    for f in fields
                    if f["id"] != "_id"
                ]
                field_list = [f"`{fi.id}` ({fi.type})" for fi in analysis.fields]
                lines.append(f"- **DataStore-Einträge**: {total_records:,}")
                lines.append(f"- **Felder**: {', '.join(field_list[:15])}")
                if len(field_list) > 15:
                    lines.append(f"  *(und {len(field_list) - 15} weitere)*")

            lines.append(f"- **URL**: {CKAN_BASE_URL}/dataset/{name}\n")
            analyses.append(analysis)

        model = AnalysisResult(
            query=params.query,
            total=total,
            analyzed=len(analyses),
            datasets=analyses,
        )
        return tool_result("\n".join(lines), model)

    except Exception as e:
        msg = handle_api_error(e, "Datensatz-Analyse")
        return tool_result(msg, AnalysisResult(query=params.query, error=msg), is_error=True)


@mcp.tool(
    name="zurich_catalog_stats",
    annotations=ToolAnnotations(
        title="Katalog-Statistiken",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_catalog_stats() -> str:
    """Gibt einen Überblick über den gesamten Open-Data-Katalog der Stadt Zürich.

    Zeigt die Gesamtzahl der Datensätze, wie viele unter welcher Lizenz
    stehen, alle Kategorien mit ihrer Kennung und Anzahl Datensätze sowie die
    häufigsten Formate. Kategorien, die die Quelle zählt, aber nicht in ihrer
    Kategorienliste führt, sind als «nicht öffentlich geführt» markiert. Die
    Lizenz gilt je Datensatz: Nicht alle stehen unter CC0.

    Returns:
        Statistik-Übersicht des Katalogs
    """
    try:
        result = await ckan_request("package_search", dict(CATALOG_STATS_PARAMS))
        total = result["count"]
        facets = result.get("search_facets", result.get("facets", {}))

        lines = [
            "## Open Data Katalog – Stadt Zürich",
            f"**Gesamtzahl Datensätze**: {total}\n",
            f"**Portal**: {CKAN_BASE_URL}\n",
        ]
        lines.extend(_licence_lines(facets, total))

        groups = _facet_items(facets, "groups")
        if groups is not None:
            lines.extend(await _category_lines(groups))

        fmts = _facet_items(facets, "res_format")
        if fmts is not None:
            lines.append("\n### Häufigste Formate")
            for item in fmts[:10]:
                lines.append(
                    f"- **{item.get('display_name', item.get('name', '?'))}**: {item.get('count', 0)}"
                )

        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Katalog-Statistiken")


class FindSchoolDataInput(BaseModel):
    """Input für schulspezifische Datensuche."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    topic: str | None = Field(
        default=None,
        description=(
            "Spezifisches Schulthema, z.B. 'Schulanlagen', 'Ferien', "
            "'Kreisschulbehörde', 'Musikschule', 'Schüler', 'Kindergarten'. "
            "Wenn leer, werden alle schulrelevanten Datensätze gesucht."
        ),
    )


@mcp.tool(
    name="zurich_find_school_data",
    annotations=ToolAnnotations(
        title="Schulrelevante Daten finden",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def zurich_find_school_data(params: FindSchoolDataInput) -> str:
    """Findet Datensätze, die für das Schulamt und die Volksschule relevant sind.

    Durchsucht gezielt nach Schulanlagen, Bildungsdaten, Kreisschulbehörden,
    Schülerstatistiken, Schulwegen und verwandten Themen.
    Nutzt eine kuratierte Kombination von Suchbegriffen.

    Returns:
        Markdown-Liste schulrelevanter Datensätze
    """
    try:
        search_terms = [
            "Schule",
            "Volksschule",
            "Kindergarten",
            "Schulanlage",
            "Kreisschulbehörde",
            "Bildung",
            "Schulweg",
            "Musikschule",
            "Schulferien",
            "Sonderschule",
            "Kinderhort",
        ]

        if params.topic:
            search_terms = [params.topic] + search_terms[:4]

        # Multiple queries, merge unique results (Zurich Solr doesn't handle long OR chains well)
        seen_ids: set[str] = set()
        datasets: list[dict] = []
        for term in search_terms:
            result = await ckan_request(
                "package_search", {"q": term, "rows": 15, "sort": "score desc"}
            )
            for ds in result["results"]:
                if ds["name"] not in seen_ids:
                    seen_ids.add(ds["name"])
                    datasets.append(ds)

        total = len(datasets)

        lines = [
            "## Schulrelevante Datensätze",
            f"**{total} Treffer** (zeige {len(datasets)})\n",
        ]

        # Group by author relevance
        schulamt_ds = []
        other_ds = []
        for ds in datasets:
            author = ds.get("author", "")
            if "Schulamt" in author or "Schul-" in author or "Schulraumplanung" in author:
                schulamt_ds.append(ds)
            else:
                other_ds.append(ds)

        if schulamt_ds:
            lines.append("### Vom Schulamt / SSD")
            for ds in schulamt_ds:
                lines.append(format_dataset_summary(ds))
                lines.append("")

        if other_ds:
            lines.append("### Weitere relevante Datensätze")
            for ds in other_ds[:15]:
                lines.append(f"- **{ds['title']}** (`{ds['name']}`) – {ds.get('author', '?')}")

        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Schuldaten-Suche")
