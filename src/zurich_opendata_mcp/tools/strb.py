"""Stadtratsbeschlüsse (STRB) tools — search, by department, single decision."""

from __future__ import annotations

import asyncio
import json

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from ..app import mcp
from ..config import (
    STRB_DEPARTEMENT_NAMEN,
    STRB_DEPARTEMENTE,
    STRB_RESOURCE_ID,
    OutputFormat,
)
from ..formatters import handle_api_error
from ..http_client import ckan_request


def _sql_escape(value: str) -> str:
    # Escapes for use inside an ILIKE '%…%' pattern literal with LIKE's
    # default escape character, the backslash: first the backslash itself
    # (so the ones added below are not doubled again), then the single quote
    # for the string literal, then the LIKE wildcards % and _ so user input
    # always matches literally (audit rerun §2.3). Dates do not flow through
    # here because they are regex-validated at the Pydantic layer
    # (^\d{4}-\d{2}-\d{2}$) and cannot contain any of these.
    #
    # No ESCAPE clause. PostgreSQL rewrites `ILIKE p ESCAPE c` into a call of
    # like_escape(), and CKAN's SQL endpoint refuses it: HTTP 403 "Not
    # authorized to call function pg_catalog.like_escape" (measured
    # 13.12.2026). The clause used to name '!' — verified live when it was
    # introduced, refused since an unknown date, and every filtered STRB query
    # failed with it. An explicit backslash ESCAPE clause was refused with 409
    # before. Without a clause the backslash is the default and no function is
    # called. That needs standard_conforming_strings on, so a doubled
    # backslash reaches LIKE as two characters (measured: length('\\') = 2).
    return value.replace("\\", "\\\\").replace("'", "''").replace("%", "\\%").replace("_", "\\_")


def _departement_kuerzel(departement: str) -> str | None:
    """Gibt das Kürzel zurück, wenn die Eingabe ein Departement benennt.

    'SSD', 'ssd', 'Schul- und Sportdepartement' und
    'Schul- und Sportdepartement (SSD)' ergeben 'SSD'. Alles andere ergibt None.
    """
    eingabe = departement.strip().casefold()
    for kuerzel, namen in STRB_DEPARTEMENT_NAMEN.items():
        bezeichnungen = (kuerzel, namen[0], f"{namen[0]} ({kuerzel})")
        if eingabe in (b.casefold() for b in bezeichnungen):
            return kuerzel
    return None


def _departement_namen(departement: str) -> tuple[str, ...]:
    """Löst ein Kürzel oder eine Departementsbezeichnung auf alle Formen auf.

    Was kein Departement benennt, bleibt Teilname und wird unverändert gesucht.
    """
    kuerzel = _departement_kuerzel(departement)
    return STRB_DEPARTEMENT_NAMEN[kuerzel] if kuerzel else (departement,)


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
        treffer = [
            f"\"Federfuhrendes Departement\" ILIKE '%{_sql_escape(name)}%'"
            for name in _departement_namen(departement)
        ]
        conditions.append(treffer[0] if len(treffer) == 1 else f"({' OR '.join(treffer)})")
    if datum_von:
        conditions.append(f"\"Beschlussdatum\" >= '{datum_von}'")
    if datum_bis:
        conditions.append(f"\"Beschlussdatum\" <= '{datum_bis}'")
    return " AND ".join(conditions) if conditions else "TRUE"


# Seit Mai 2026 führt die Quelle viele Beschlüsse doppelt: eine zweite Zeile
# mit derselben Nummer, demselben Datum und Link, deren Titel mit «STRB
# signiert» beginnt ("STRB signiert - ", "STRB signiert: ", "STRB Signiert: ",
# "STRB signiert- ", teils mit " - Kopie" am Ende). Gemessen am 13.12.2026:
# 67 solche Zeilen, jede mit einem Zwilling ohne Präfix. Ausgeblendet wird eine
# Zeile nur, wenn der Zwilling existiert — ein signierter Beschluss ohne
# Zwilling bleibt sichtbar. Daten- und Count-Query tragen dieselbe Bedingung,
# sonst stimmt die gemeldete Gesamtzahl nicht mit der Liste überein.
_SIGNIERT = "STRB signiert%"
_OHNE_SIGNIERT_DUBLETTE = (
    f"NOT (\"Titel\" ILIKE '{_SIGNIERT}' AND EXISTS ("
    f'SELECT 1 FROM "{STRB_RESOURCE_ID}" AS zwilling '
    f'WHERE zwilling."Beschlussnummer" = "{STRB_RESOURCE_ID}"."Beschlussnummer" '
    f"AND zwilling.\"Titel\" NOT ILIKE '{_SIGNIERT}'))"
)


def _ist_signiert_dublette(rec: dict) -> bool:
    return str(rec.get("Titel", "")).casefold().startswith("strb signiert")


def _strb_sql(where: str, limit: int) -> tuple[str, str]:
    """Baut Daten- und Count-Query, wie sie an CKAN gehen.

    Eine eigene Funktion, damit `scripts/record_fixtures.py` genau diese SQL
    aufzeichnet und ein Test die Aufzeichnung gegen sie prüfen kann.

    Sortiert wird nach Datum und innerhalb eines Tages nach `_id`, neueste
    Zeile zuerst. Ohne zweiten Schlüssel ist die Reihenfolge gleichdatierter
    Zeilen nicht festgelegt, und der Stadtrat beschliesst an einem Tag bis zu
    61 Geschäfte (gemessen am 13.12.2026). Ein LIMIT schneidet dann an einer
    beliebigen Stelle innerhalb des Tages ab, und zwei gleiche Aufrufe können
    verschiedene Beschlüsse zeigen.
    """
    where = f"({where}) AND {_OHNE_SIGNIERT_DUBLETTE}"
    sql_data = (
        f'SELECT "Titel", "Beschlussnummer", "Beschlussdatum", '
        f'"Federfuhrendes Departement", "Link" '
        f'FROM "{STRB_RESOURCE_ID}" '
        f"WHERE {where} "
        f'ORDER BY "Beschlussdatum" DESC, "_id" DESC '
        f"LIMIT {limit}"
    )
    sql_count = f'SELECT COUNT(*) AS cnt FROM "{STRB_RESOURCE_ID}" WHERE {where}'
    return sql_data, sql_count


async def _strb_query(where: str, limit: int) -> tuple[list[dict], int]:
    """Führt Daten- und Count-Query aus und gibt (records, total) zurück."""
    sql_data, sql_count = _strb_sql(where, limit)
    result_data, result_count = await asyncio.gather(
        ckan_request("datastore_search_sql", {"sql": sql_data}),
        ckan_request("datastore_search_sql", {"sql": sql_count}),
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


# Leertreffer tragen einen nächsten Schritt statt einer Deutung (Skill
# mcp-data-fidelity, Regeln 3 und 4): Ein leeres Ergebnis kann heissen, dass es
# den Beschluss nicht gibt, oder dass falsch gefragt wurde. Ein Satz, der die
# Leere erklärt («nicht öffentlich», «vor 2010»), gibt dem Modell eine fertige
# Ausrede und keinen Anlass nachzufassen.
_ARCHIV = "Das Archiv enthält öffentliche Beschlüsse seit Januar 2010."


def _naechste_schritte(schritte: list[str]) -> str:
    return "Nächste Schritte:\n" + "\n".join(f"- {s}" for s in schritte)


class SearchSTRBInput(BaseModel):
    """Input für die Titelsuche in Stadtratsbeschlüssen."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(
        ...,
        description=(
            "Suchbegriff im Beschlusstitel, z.B. 'Volksschule', 'Tagesschule', 'Baukredite'. "
            "Gross-/Kleinschreibung irrelevant. Teilstrings werden gefunden."
        ),
        min_length=1,
        max_length=200,
    )
    departement: str | None = Field(
        default=None,
        description=(
            "Optionaler Departement-Filter: Kürzel wie 'SSD', 'FD', 'PRD' oder die "
            "Bezeichnung, z.B. 'Schul- und Sportdepartement'. Ein Kürzel findet auch "
            "die Beschlüsse vor Februar 2025, die ohne Kürzel erfasst sind. Jede "
            "andere Eingabe gilt als Teilname."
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
    """Sucht im Titel der Stadtratsbeschlüsse (STRB): Was hat der Stadtrat von Zürich beschlossen?

    Der Stadtrat ist die Stadtregierung (Exekutive). Vorstösse und Geschäfte des
    Gemeinderats (Stadtparlament) liefert zurich_parliament_search.

    Nutzt den CKAN Datastore SQL-Endpoint für flexible ILIKE-Suche im Beschlusstitel
    mit optionalen Filtern nach Departement und/oder Datumsbereich.

    Datenverfügbarkeit: öffentliche Beschlüsse seit Januar 2010, wöchentlich aktualisiert.
    Lizenz: CC0 (gemeinfrei, keine Einschränkungen).

    Args:
        params (SearchSTRBInput): Suchparameter mit:
            - query (str): Suchbegriff im Titel (Pflicht)
            - departement (Optional[str]): Kürzel oder Teilname, z.B. 'SSD', 'FD'
            - datum_von (Optional[str]): Frühestes Datum YYYY-MM-DD
            - datum_bis (Optional[str]): Spätestes Datum YYYY-MM-DD
            - limit (int): Max. Ergebnisse (Standard: 20)
            - format (str): 'markdown' oder 'json'

    Returns:
        str: Formatierte Liste der Beschlüsse. Jeder Eintrag enthält:
            - beschlussnummer: z.B. '1203/2025'
            - titel: Vollständiger Beschlusstitel
            - datum: ISO-Datum des Beschlusses
            - departement: Federführendes Departement (Kürzel erst ab Februar 2025)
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
            schritte = [
                "Gesucht wird nur im Titel, als Teilstring. Einen kürzeren Wortstamm "
                "versuchen: 'Schulhaus' findet 'Schulhausneubau', aber nicht "
                "'Schulhäuser'; 'Schulh' findet beide."
            ]
            if params.departement and _departement_kuerzel(params.departement):
                schritte.append(
                    "Den Departementsfilter weglassen; federführend kann ein anderes "
                    "Departement sein."
                )
            elif params.departement:
                schritte.append(
                    "Statt des Teilnamens ein Kürzel verwenden, z.B. 'SSD'; ein Kürzel "
                    "findet beide Schreibweisen des Departements. Oder den Filter weglassen."
                )
            if params.datum_von or params.datum_bis:
                schritte.append("Den Zeitraum erweitern oder weglassen.")
            return (
                f"Keine Stadtratsbeschlüsse gefunden für: '{params.query}'"
                + (f", Departement: '{params.departement}'" if params.departement else "")
                + (
                    f", Zeitraum: {params.datum_von or '?'} – {params.datum_bis or '?'}"
                    if params.datum_von or params.datum_bis
                    else ""
                )
                + "\n\n"
                + _naechste_schritte(schritte)
                + "\n\nErst wenn auch das nichts findet, führt das Archiv keinen solchen "
                "Beschluss; die Lücke nicht mit einem vermuteten Beschluss füllen. " + _ARCHIV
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
            "Kürzel oder Name des Departements. Beispiele: "
            "'SSD' → Schul- und Sportdepartement, "
            "'FD' → Finanzdepartement, "
            "'PRD' → Präsidialdepartement, "
            "'TED' → Tiefbau- und Entsorgungsdepartement, "
            "'HBD' → Hochbaudepartement, "
            "'GUD' → Gesundheits- und Umweltdepartement, "
            "'SID' → Sicherheitsdepartement, "
            "'SD' → Sozialdepartement, "
            "'SKZ' → Stadtkanzlei, "
            "'DIB' → Departement der Industriellen Betriebe, "
            "'RK' → Rechtskonsulent. "
            "Ein Kürzel findet auch die Beschlüsse vor Februar 2025, die ohne Kürzel "
            "erfasst sind. Jede andere Eingabe gilt als Teilname, z.B. 'Allgemeine "
            "Verwaltung' (2010–2023, keinem Departement zugeordnet)."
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
    Sportdepartements (SSD) in einem bestimmten Quartal oder Jahr. Archiv seit
    Januar 2010; ein Kürzel findet beide Schreibweisen des Departements.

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

        if not records:
            zeitraum = ""
            schritte = []
            if params.datum_von or params.datum_bis:
                zeitraum = f" im Zeitraum {params.datum_von or '?'} – {params.datum_bis or '?'}"
                schritte.append("Den Zeitraum erweitern oder weglassen.")
            schritte.append(
                "Ein Kürzel aus dieser Liste verwenden; es findet beide Schreibweisen "
                "des Departements:\n" + "\n".join(f"  - {d}" for d in STRB_DEPARTEMENTE)
            )
            return (
                f"Keine Stadtratsbeschlüsse für Departement '{params.departement}'"
                f"{zeitraum} gefunden.\n\n" + _naechste_schritte(schritte) + "\n\n" + _ARCHIV
            )

        if params.format == "json":
            return json.dumps(
                {
                    "departement_filter": params.departement,
                    "total": total,
                    "count": len(records),
                    "beschluesse": [_format_strb_record(r) for r in records],
                },
                indent=2,
                ensure_ascii=False,
            )

        return _format_strb_markdown(records, total, f"STRB – Departement: {params.departement}")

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

    Args:
        params (GetSTRBDetailInput): Parameter mit:
            - beschlussnummer (str): Nummer im Format 'NNNN/JJJJ' (z.B. '1203/2025')

    Returns:
        str: Markdown-Detailansicht mit beschlussnummer, titel, datum, departement, link.
             Fehlermeldung wenn Beschluss nicht gefunden oder ausserhalb des Archivs (vor 2010).
    """
    try:
        result = await ckan_request(
            "datastore_search",
            {
                "resource_id": STRB_RESOURCE_ID,
                # Must be a JSON string: a raw dict would be urlencoded as its
                # Python repr (single quotes), which CKAN rejects with a 409.
                "filters": json.dumps({"Beschlussnummer": params.beschlussnummer}),
                # Nicht 1: Zu einer Nummer kann die Quelle zwei Zeilen führen,
                # die zweite mit «STRB signiert» im Titel (siehe oben). Die
                # Reihenfolge ist nicht zugesichert (CKAN meldet kein `sort`),
                # also alle holen und die Zeile ohne Präfix wählen.
                "limit": 10,
            },
        )
        records = result.get("records", [])

        if not records:
            return (
                f"Stadtratsbeschluss '{params.beschlussnummer}' nicht gefunden.\n\n"
                + _naechste_schritte(
                    [
                        "Die Nummer prüfen: NNNN/JJJJ ohne führende Nullen, z.B. "
                        "'472/2026' statt '0472/2026'.",
                        "Den Beschluss mit `zurich_strb_search` über ein Stichwort aus "
                        "dem Titel suchen; die Nummer selbst ist dort nicht durchsuchbar.",
                    ]
                )
                + "\n\nAus diesem einen Leertreffer nicht schliessen, der Beschluss "
                "existiere nicht oder sei nicht öffentlich. " + _ARCHIV
            )

        rec = next((r for r in records if not _ist_signiert_dublette(r)), records[0])
        r = _format_strb_record(rec)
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
