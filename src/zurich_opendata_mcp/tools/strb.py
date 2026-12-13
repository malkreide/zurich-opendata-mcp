"""Stadtratsbeschlüsse (STRB) tools — search, by department, single decision."""

from __future__ import annotations

import asyncio
import json

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from ..app import mcp
from ..config import STRB_DEPARTEMENTE, STRB_RESOURCE_ID, OutputFormat
from ..formatters import handle_api_error
from ..http_client import ckan_request


def _sql_escape(value: str) -> str:
    # Escapes for use inside an ILIKE '%…%' pattern literal: the backslash
    # first (it is PostgreSQL's default LIKE escape character, so a literal
    # backslash is written \\), then the single quote for the string literal,
    # then the LIKE wildcards % and _ so user input always matches literally
    # (audit rerun §2.3). standard_conforming_strings is on (measured:
    # LENGTH('a\b') = 3), so backslashes reach LIKE unchanged.
    #
    # No ESCAPE clause: any ESCAPE '…' compiles to pg_catalog.like_escape,
    # and CKAN's function allowlist refuses that with HTTP 403 «Not
    # authorized to call function pg_catalog.like_escape» (measured
    # 2026-12-13 — up to then every STRB search and department query failed
    # with «Zugriff verweigert»). The default escape needs no clause.
    #
    # Dates do not flow through here because they are regex-validated at
    # the Pydantic layer (^\d{4}-\d{2}-\d{2}$) and cannot contain any of these.
    return value.replace("\\", "\\\\").replace("'", "''").replace("%", "\\%").replace("_", "\\_")


# Archivbeginn, gemessen am 2026-12-13: erstes `Beschlussdatum` der Quelle
# (deckt sich mit `timeRange` der Datensatz-Metadaten). Bis Dezember 2026 stand
# hier «ab Februar 2025» — ein Modell, dem das gesagt wird, fragt 15 Jahre
# Beschlüsse gar nicht erst ab.
_ARCHIV = "Archiv: öffentliche Beschlüsse seit dem 4. Januar 2010, wöchentlich nachgeführt."

# Seit Mai 2026 führt die Quelle manche Beschlüsse doppelt: einmal unter dem
# Titel, einmal mit vorangestelltem «STRB signiert - » — sonst gleich, dieselbe
# Nummer, dasselbe Datum, derselbe Link. Das Präfix ist nicht einheitlich
# («signiert- », «signiert: », «Signiert: », einmal mit « - Kopie» am Ende),
# deshalb wird nach Beschlussnummer dedupliziert und nicht nach Titelmuster
# ausgeschlossen. Das Muster entscheidet nur, welche Zeile einer Nummer
# angezeigt wird; ILIKE deckt Gross-/Kleinschreibung und Trennzeichen ab.
_SIGNIERT = "STRB signiert%"

_STRB_SPALTEN = '"Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link"'


def _resolve_departement(value: str) -> str:
    """Bildet ein bekanntes Kürzel oder eine Bezeichnung auf den Namen ab.

    'SSD', 'ssd', 'Schul- und Sportdepartement (SSD)' und
    'Schul- und Sportdepartement' ergeben alle 'Schul- und Sportdepartement'.
    Jede andere Eingabe bleibt unverändert und wird als Teilstring gesucht.
    """
    key = value.strip().casefold()
    for kuerzel, name in STRB_DEPARTEMENTE.items():
        if key in (kuerzel.casefold(), name.casefold(), f"{name} ({kuerzel})".casefold()):
            return name
    return value


def _strb_where_clause(
    query: str | None = None,
    departement: str | None = None,
    datum_von: str | None = None,
    datum_bis: str | None = None,
) -> str:
    """Erstellt die WHERE-Klausel für STRB-SQL-Queries."""
    conditions: list[str] = []
    if query:
        conditions.append(f"\"Titel\" ILIKE '%{_sql_escape(query)}%'")
    if departement:
        # Auf den Namen, nicht aufs Kürzel: das trifft beide Schreibweisen der
        # Quelle und gemeinsam geführte Beschlüsse («Allgemeine Verwaltung,
        # Schul- und Sportdepartement»). Siehe config.STRB_DEPARTEMENTE.
        name = _sql_escape(_resolve_departement(departement))
        conditions.append(f"\"Federfuhrendes Departement\" ILIKE '%{name}%'")
    if datum_von:
        conditions.append(f"\"Beschlussdatum\" >= '{datum_von}'")
    if datum_bis:
        conditions.append(f"\"Beschlussdatum\" <= '{datum_bis}'")
    return " AND ".join(conditions) if conditions else "TRUE"


def _strb_data_sql(where: str, limit: int) -> str:
    """Eine Zeile je Beschlussnummer, neueste zuerst.

    DISTINCT ON behält je Nummer die Zeile ohne Signatur-Präfix (siehe
    `_SIGNIERT`), bei Gleichstand die zuerst erfasste. Aussen wird nach Datum
    sortiert und erst dann begrenzt, `limit` zählt also Beschlüsse, nicht Zeilen.
    """
    return (
        f"SELECT {_STRB_SPALTEN} FROM ("
        f'SELECT DISTINCT ON ("Beschlussnummer") {_STRB_SPALTEN}, "_id" '
        f'FROM "{STRB_RESOURCE_ID}" WHERE {where} '
        f'ORDER BY "Beschlussnummer", ("Titel" ILIKE \'{_SIGNIERT}\'), "_id"'
        f") AS b "
        f'ORDER BY "Beschlussdatum" DESC, "_id" DESC '
        f"LIMIT {limit}"
    )


def _strb_count_sql(where: str) -> str:
    """Zählt Beschlüsse, nicht Zeilen — passend zu `_strb_data_sql`."""
    return (
        f'SELECT COUNT(DISTINCT "Beschlussnummer") AS cnt FROM "{STRB_RESOURCE_ID}" WHERE {where}'
    )


async def _strb_query(where: str, limit: int) -> tuple[list[dict], int]:
    """Führt Daten- und Count-Query aus und gibt (records, total) zurück."""
    result_data, result_count = await asyncio.gather(
        ckan_request("datastore_search_sql", {"sql": _strb_data_sql(where, limit)}),
        ckan_request("datastore_search_sql", {"sql": _strb_count_sql(where)}),
    )

    records = result_data.get("records", [])
    total = int(result_count["records"][0]["cnt"]) if result_count.get("records") else 0
    return records, total


def _format_strb_record(rec: dict) -> dict:
    """Normalisiert einen STRB-Datensatz für die Ausgabe."""
    return {
        "beschlussnummer": rec.get("Beschlussnummer", ""),
        "titel": rec.get("Titel", ""),
        "datum": rec.get("Beschlussdatum", ""),
        "departement": rec.get("Federfuhrendes Departement", ""),
        "link": rec.get("Link", ""),
    }


def _format_strb_markdown(records: list[dict], total: int, titel: str) -> str:
    """Formatiert STRB-Ergebnisse als lesbare Markdown-Liste."""
    lines = [
        f"## {titel}",
        "",
        f"**{total} Beschlüsse** gefunden (zeige {len(records)})",
        "",
    ]
    for rec in records:
        r = _format_strb_record(rec)
        lines.append(f"### [{r['beschlussnummer']}] {r['titel']}")
        lines.append(f"- **Datum:** {r['datum']}")
        lines.append(f"- **Departement:** {r['departement']}")
        lines.append(f"- **Link:** {r['link']}")
        lines.append("")
    return "\n".join(lines)


class SearchSTRBInput(BaseModel):
    """Input für die Volltextsuche in Stadtratsbeschlüssen."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(
        ...,
        description=(
            "Suchbegriff im Beschlusstitel (nicht im Beschlusstext), z.B. 'Volksschule', "
            "'Tagesschule', 'Baukredite'. Gross-/Kleinschreibung irrelevant. Gesucht wird "
            "als Teilstring: 'Schul' findet auch 'Schulhaus' und 'Volksschule'."
        ),
        min_length=1,
        max_length=200,
    )
    departement: str | None = Field(
        default=None,
        description=(
            "Optionaler Departement-Filter: Kürzel oder Name. Die Kürzel "
            + ", ".join(f"'{k}'" for k in STRB_DEPARTEMENTE)
            + " werden auf den Departementsnamen abgebildet und finden beide "
            "Schreibweisen der Quelle (mit und ohne Klammerzusatz) samt gemeinsam "
            "geführter Beschlüsse. Jede andere Eingabe wird als Teilstring im "
            "Departementsfeld gesucht, z.B. 'Allgemeine Verwaltung'."
        ),
        max_length=100,
    )
    datum_von: str | None = Field(
        default=None,
        description="Frühestes Beschlussdatum (ISO-Format: YYYY-MM-DD), z.B. '2025-01-01'.",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    datum_bis: str | None = Field(
        default=None,
        description="Spätestes Beschlussdatum (ISO-Format: YYYY-MM-DD), z.B. '2025-12-31'.",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    limit: int = Field(
        default=20,
        description="Max. Anzahl zurückgegebener Beschlüsse (Standard: 20, max. 100).",
        ge=1,
        le=100,
    )
    format: OutputFormat = Field(
        default="markdown",
        description="Ausgabeformat: 'markdown' (Standard, lesbar) oder 'json' (maschinenlesbar).",
    )


@mcp.tool(
    name="zurich_strb_search",
    annotations=ToolAnnotations(
        title="Stadtratsbeschlüsse durchsuchen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def zurich_strb_search(params: SearchSTRBInput) -> str:
    """Durchsucht die Titel der öffentlichen Stadtratsbeschlüsse (STRB) der Stadt Zürich.

    Nutzt den CKAN Datastore SQL-Endpoint: `query` wird als Teilstring im
    Beschlusstitel gesucht (ILIKE), nicht im Beschlusstext. Optional nach
    Departement und/oder Datumsbereich filtern.

    Archiv: öffentliche Beschlüsse seit dem 4. Januar 2010, wöchentlich nachgeführt.
    Jeder Beschluss erscheint und zählt einmal, auch wo die Quelle ihn doppelt
    führt (zusätzliche Zeile «STRB signiert - …» mit derselben Beschlussnummer).
    Lizenz: CC0 (gemeinfrei, keine Einschränkungen).

    Args:
        params (SearchSTRBInput): Suchparameter mit:
            - query (str): Suchbegriff im Titel (Pflicht)
            - departement (Optional[str]): Kürzel oder Name, z.B. 'SSD', 'FD'
            - datum_von (Optional[str]): Frühestes Datum YYYY-MM-DD
            - datum_bis (Optional[str]): Spätestes Datum YYYY-MM-DD
            - limit (int): Max. Ergebnisse (Standard: 20)
            - format (str): 'markdown' oder 'json'

    Returns:
        str: Formatierte Liste der Beschlüsse. Jeder Eintrag enthält:
            - beschlussnummer: z.B. '1203/2025'
            - titel: Vollständiger Beschlusstitel
            - datum: ISO-Datum des Beschlusses
            - departement: Federführendes Departement (Schreibweise der Quelle,
              mit oder ohne Kürzel)
            - link: Direktlink auf stadt-zuerich.ch
    """
    try:
        where = _strb_where_clause(
            query=params.query,
            departement=params.departement,
            datum_von=params.datum_von,
            datum_bis=params.datum_bis,
        )
        records, total = await _strb_query(where, params.limit)

        if not records:
            return (
                f"Keine Stadtratsbeschlüsse gefunden für: '{params.query}'"
                + (f", Departement: '{params.departement}'" if params.departement else "")
                + (
                    f", Zeitraum: {params.datum_von or '?'} – {params.datum_bis or '?'}"
                    if params.datum_von or params.datum_bis
                    else ""
                )
                + "\n\nNächste Schritte: Gesucht wird nur im Titel, als Teilstring. "
                "Einen kürzeren Wortstamm versuchen ('Schul' statt 'Schulhausneubau'), "
                "dann Departement- und Datumsfilter einzeln weglassen. "
                "Erst danach schliessen, dass es keinen solchen Beschluss gibt.\n" + _ARCHIV
            )

        if params.format == "json":
            return json.dumps(
                {
                    "query": params.query,
                    "total": total,
                    "count": len(records),
                    "beschluesse": [_format_strb_record(r) for r in records],
                },
                indent=2,
                ensure_ascii=False,
            )

        return _format_strb_markdown(records, total, f"Stadtratsbeschlüsse: «{params.query}»")

    except Exception as e:
        return handle_api_error(e, "Stadtratsbeschlüsse-Suche")


@mcp.tool(
    name="search_stadtratsbeschluesse",
    annotations=ToolAnnotations(
        title="Stadtratsbeschlüsse durchsuchen (deprecated)",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def search_stadtratsbeschluesse(params: SearchSTRBInput) -> str:
    """Deprecated: alter Name von ``zurich_strb_search`` — bitte das neue Tool
    verwenden. Dieser Alias verhält sich identisch und wird mit der nächsten
    Major-Version entfernt.
    """
    return await zurich_strb_search(params)


class BeschluesseDepartementInput(BaseModel):
    """Input für Beschlüsse-Abfrage nach Departement."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    departement: str = Field(
        ...,
        description=(
            "Kürzel oder Name des Departements: "
            + ", ".join(f"'{k}' → {v}" for k, v in STRB_DEPARTEMENTE.items())
            + ". Ein Kürzel wird auf den Namen abgebildet und findet beide "
            "Schreibweisen der Quelle (mit und ohne Klammerzusatz) samt gemeinsam "
            "geführter Beschlüsse. Jede andere Eingabe wird als Teilstring im "
            "Departementsfeld gesucht, z.B. 'Allgemeine Verwaltung'."
        ),
        min_length=2,
        max_length=100,
    )
    datum_von: str | None = Field(
        default=None,
        description="Frühestes Beschlussdatum (YYYY-MM-DD).",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    datum_bis: str | None = Field(
        default=None,
        description="Spätestes Beschlussdatum (YYYY-MM-DD).",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    limit: int = Field(
        default=50,
        description="Max. Anzahl zurückgegebener Beschlüsse (Standard: 50, max. 200).",
        ge=1,
        le=200,
    )
    format: OutputFormat = Field(
        default="markdown",
        description="Ausgabeformat: 'markdown' oder 'json'.",
    )


@mcp.tool(
    name="zurich_strb_by_department",
    annotations=ToolAnnotations(
        title="STRB nach Departement abrufen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def zurich_strb_by_department(params: BeschluesseDepartementInput) -> str:
    """Gibt alle öffentlichen Stadtratsbeschlüsse eines Departements zurück.

    Ideal für institutionelle Analysen, z.B. alle Beschlüsse des Schul- und
    Sportdepartements (SSD) in einem bestimmten Quartal oder Jahr. Ein Kürzel
    wie 'SSD' findet beide Schreibweisen der Quelle: «Schul- und
    Sportdepartement» (die Mehrheit) und «Schul- und Sportdepartement (SSD)».

    Archiv: öffentliche Beschlüsse seit dem 4. Januar 2010, wöchentlich nachgeführt.
    Jeder Beschluss erscheint und zählt einmal, auch wo die Quelle ihn doppelt führt.

    Args:
        params (BeschluesseDepartementInput): Parameter mit:
            - departement (str): Kürzel oder Name, z.B. 'SSD' (Pflicht)
            - datum_von (Optional[str]): Frühestes Datum YYYY-MM-DD
            - datum_bis (Optional[str]): Spätestes Datum YYYY-MM-DD
            - limit (int): Max. Ergebnisse (Standard: 50)
            - format (str): 'markdown' oder 'json'

    Returns:
        str: Liste aller Beschlüsse des Departements. Jeder Eintrag enthält:
            - beschlussnummer, titel, datum, departement, link
    """
    try:
        where = _strb_where_clause(
            departement=params.departement,
            datum_von=params.datum_von,
            datum_bis=params.datum_bis,
        )
        records, total = await _strb_query(where, params.limit)

        name = _resolve_departement(params.departement)
        if not records:
            return (
                f"Keine Stadtratsbeschlüsse für Departement '{params.departement}' gefunden"
                + (
                    f", Zeitraum: {params.datum_von or '?'} – {params.datum_bis or '?'}"
                    if params.datum_von or params.datum_bis
                    else ""
                )
                + ".\n\nNächste Schritte: eines dieser Kürzel verwenden, dann den "
                "Datumsfilter weglassen.\n"
                + "\n".join(f"- {k} → {v}" for k, v in STRB_DEPARTEMENTE.items())
                + "\n"
                + _ARCHIV
            )

        if params.format == "json":
            return json.dumps(
                {
                    "departement_filter": params.departement,
                    "departement_name": name,
                    "total": total,
                    "count": len(records),
                    "beschluesse": [_format_strb_record(r) for r in records],
                },
                indent=2,
                ensure_ascii=False,
            )

        titel = f"STRB – Departement: {params.departement}"
        if name != params.departement:
            titel += f" ({name})"
        return _format_strb_markdown(records, total, titel)

    except Exception as e:
        return handle_api_error(e, "STRB Departement-Abfrage")


@mcp.tool(
    name="get_beschluesse_by_departement",
    annotations=ToolAnnotations(
        title="STRB nach Departement abrufen (deprecated)",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def get_beschluesse_by_departement(params: BeschluesseDepartementInput) -> str:
    """Deprecated: alter Name von ``zurich_strb_by_department`` — bitte das
    neue Tool verwenden. Dieser Alias verhält sich identisch und wird mit der
    nächsten Major-Version entfernt.
    """
    return await zurich_strb_by_department(params)


class GetSTRBDetailInput(BaseModel):
    """Input für den Abruf eines einzelnen Stadtratsbeschlusses."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    beschlussnummer: str = Field(
        ...,
        description=(
            "Beschlussnummer im Format 'NNNN/JJJJ', z.B. '1203/2025' oder '472/2026'. "
            "Die Nummer steht im Titel des Beschlussdokuments."
        ),
        min_length=5,
        max_length=20,
        pattern=r"^\d+/\d{4}$",
    )


@mcp.tool(
    name="zurich_strb_detail",
    annotations=ToolAnnotations(
        title="Einzelnen Stadtratsbeschluss abrufen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def zurich_strb_detail(params: GetSTRBDetailInput) -> str:
    """Gibt die Metadaten eines einzelnen Stadtratsbeschlusses anhand der Beschlussnummer zurück.

    Liefert Titel, Datum, Departement und den direkten Link zum vollständigen
    Beschluss auf der offiziellen Website der Stadt Zürich (stadt-zuerich.ch).

    Archiv: öffentliche Beschlüsse seit dem 4. Januar 2010, wöchentlich nachgeführt.
    Führt die Quelle einen Beschluss doppelt (zusätzliche Zeile «STRB signiert - …»),
    kommt die Zeile ohne Präfix zurück.

    Args:
        params (GetSTRBDetailInput): Parameter mit:
            - beschlussnummer (str): Nummer im Format 'NNNN/JJJJ' (z.B. '1203/2025')

    Returns:
        str: Markdown-Detailansicht mit beschlussnummer, titel, datum, departement, link.
             Fehlermeldung samt nächstem Schritt, wenn die Nummer nicht im Datensatz steht.
    """
    try:
        # Dieselbe Abfrage wie die Suche, damit eine doppelt geführte Nummer
        # hier dieselbe Zeile liefert wie dort. Die Nummer ist per Pydantic auf
        # ^\d+/\d{4}$ geprüft und kann kein Anführungszeichen enthalten.
        where = f"\"Beschlussnummer\" = '{params.beschlussnummer}'"
        result = await ckan_request("datastore_search_sql", {"sql": _strb_data_sql(where, 1)})
        records = result.get("records", [])

        if not records:
            return (
                f"Stadtratsbeschluss '{params.beschlussnummer}' nicht im Datensatz.\n\n"
                f"Nächste Schritte:\n"
                f"- Format prüfen: NNNN/JJJJ ohne führende Nullen (z.B. '1203/2025')\n"
                f"- Den Beschluss über `zurich_strb_search` im Titel suchen\n\n"
                f"Der Datensatz enthält nur öffentliche Beschlüsse. " + _ARCHIV
            )

        r = _format_strb_record(records[0])
        return "\n".join(
            [
                f"## Stadtratsbeschluss {r['beschlussnummer']}",
                "",
                f"**Titel:** {r['titel']}",
                f"**Datum:** {r['datum']}",
                f"**Departement:** {r['departement']}",
                f"**Link:** {r['link']}",
            ]
        )

    except Exception as e:
        return handle_api_error(e, f"STRB-Detail {params.beschlussnummer}")


@mcp.tool(
    name="get_stadtratsbeschluss_detail",
    annotations=ToolAnnotations(
        title="Einzelnen Stadtratsbeschluss abrufen (deprecated)",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def get_stadtratsbeschluss_detail(params: GetSTRBDetailInput) -> str:
    """Deprecated: alter Name von ``zurich_strb_detail`` — bitte das neue Tool
    verwenden. Dieser Alias verhält sich identisch und wird mit der nächsten
    Major-Version entfernt.
    """
    return await zurich_strb_detail(params)
