"""respx-backed unit tests for tools/strb.py (audit M-7).

The SQL-escape and WHERE-clause builders are unit-tested in test_server.py;
these cover the HTTP round-trip and rendering (markdown + json) for all three
STRB tools, including the data/count two-query split in `_strb_query`.

Die Tests im Abschnitt «Aufgezeichnete Antworten» stehen auf echten Antworten
der Quelle (tests/fixtures/strb/, Herkunft in PROVENANCE.md). Die Attrappe
beantwortet dort nur exakt die aufgezeichnete SQL: Sendet ein Tool eine andere,
bleibt es ohne Antwort und der Test faellt.
"""

from __future__ import annotations

import json
import re

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import CKAN_API_URL, STRB_DEPARTEMENTE, STRB_RESOURCE_ID
from zurich_opendata_mcp.http_client import ckan_request
from zurich_opendata_mcp.tools.strb import (
    _ARCHIV,
    BeschluesseDepartementInput,
    GetSTRBDetailInput,
    SearchSTRBInput,
    _resolve_departement,
    _strb_where_clause,
    get_beschluesse_by_departement,
    get_stadtratsbeschluss_detail,
    search_stadtratsbeschluesse,
    zurich_strb_by_department,
    zurich_strb_detail,
    zurich_strb_search,
)

_SQL = f"{CKAN_API_URL}/datastore_search_sql"

_REC = {
    "Titel": "Tagesschule 2025 Ausbau",
    "Beschlussnummer": "1203/2025",
    "Beschlussdatum": "2025-03-14",
    "Federfuhrendes Departement": "Schul- und Sportdepartement (SSD)",
    "Link": "https://stadt-zuerich.ch/strb/1203-2025",
}


def _ckan(result: dict) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "result": result})


def _sql_side_effect(records: list[dict], total: int):
    """Route the data query and the COUNT query to different payloads."""

    def handler(request: httpx.Request) -> httpx.Response:
        sql = dict(request.url.params)["sql"]
        if sql.startswith("SELECT COUNT("):
            return _ckan({"records": [{"cnt": total}]})
        return _ckan({"records": records})

    return handler


# ─── search_stadtratsbeschluesse ─────────────────────────────────────────────


@respx.mock
async def test_strb_search_markdown():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=5))

    result = await search_stadtratsbeschluesse(SearchSTRBInput(query="Tagesschule"))

    assert "## Stadtratsbeschlüsse: «Tagesschule»" in result
    assert "**5 Beschlüsse** gefunden (zeige 1)" in result
    assert "### [1203/2025] Tagesschule 2025 Ausbau" in result
    assert "Schul- und Sportdepartement (SSD)" in result
    assert "https://stadt-zuerich.ch/strb/1203-2025" in result


@respx.mock
async def test_strb_search_json_format():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=1))

    result = await search_stadtratsbeschluesse(SearchSTRBInput(query="Tagesschule", format="json"))

    payload = json.loads(result)
    assert payload["query"] == "Tagesschule"
    assert payload["total"] == 1
    assert payload["beschluesse"][0]["beschlussnummer"] == "1203/2025"
    assert payload["beschluesse"][0]["departement"] == ("Schul- und Sportdepartement (SSD)")


@respx.mock
async def test_strb_search_empty():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await search_stadtratsbeschluesse(SearchSTRBInput(query="nichts"))

    assert "Keine Stadtratsbeschlüsse gefunden für: 'nichts'" in result
    # Ein nächster Schritt statt einer Erklärung (mcp-data-fidelity, Regel 3/4).
    assert "Nächste Schritte" in result
    assert "kürzeren Wortstamm" in result
    assert _ARCHIV in result


@respx.mock
async def test_strb_search_http_error():
    respx.get(_SQL).mock(return_value=httpx.Response(500))

    result = await search_stadtratsbeschluesse(SearchSTRBInput(query="x"))

    assert "Fehler bei Stadtratsbeschlüsse-Suche" in result


# ─── get_beschluesse_by_departement ──────────────────────────────────────────


@respx.mock
async def test_strb_by_departement_markdown():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=1))

    result = await get_beschluesse_by_departement(BeschluesseDepartementInput(departement="SSD"))

    assert "## STRB – Departement: SSD (Schul- und Sportdepartement)" in result
    assert "[1203/2025]" in result


@respx.mock
async def test_strb_by_departement_json_format():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=2))

    result = await get_beschluesse_by_departement(
        BeschluesseDepartementInput(departement="SSD", format="json")
    )

    payload = json.loads(result)
    assert payload["departement_filter"] == "SSD"
    assert payload["departement_name"] == "Schul- und Sportdepartement"
    assert payload["total"] == 2
    assert payload["beschluesse"][0]["beschlussnummer"] == "1203/2025"


@respx.mock
async def test_strb_by_departement_unmapped_input_is_not_repeated():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=1))

    result = await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="Allgemeine Verwaltung")
    )

    assert "## STRB – Departement: Allgemeine Verwaltung\n" in result


@respx.mock
async def test_strb_by_departement_http_error():
    respx.get(_SQL).mock(return_value=httpx.Response(500))

    result = await get_beschluesse_by_departement(BeschluesseDepartementInput(departement="SSD"))

    assert "Fehler bei STRB Departement-Abfrage" in result


@respx.mock
async def test_strb_by_departement_empty_lists_departments():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await get_beschluesse_by_departement(BeschluesseDepartementInput(departement="ZZ"))

    assert "Keine Stadtratsbeschlüsse für Departement 'ZZ' gefunden." in result
    # Falls back to listing the known abbreviations with their names.
    assert "- FD → Finanzdepartement" in result
    assert _ARCHIV in result


@respx.mock
async def test_strb_by_departement_empty_names_the_period():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="SSD", datum_von="2009-01-01")
    )

    assert "Zeitraum: 2009-01-01 – ?" in result
    assert "Datumsfilter weglassen" in result


# ─── get_stadtratsbeschluss_detail ───────────────────────────────────────────


@respx.mock
async def test_strb_detail_found():
    route = respx.get(_SQL).mock(return_value=_ckan({"records": [_REC]}))

    result = await get_stadtratsbeschluss_detail(GetSTRBDetailInput(beschlussnummer="1203/2025"))

    # One request: the exact number, filtered server-side through the same
    # deduplicating query as the search.
    assert route.call_count == 1
    sql = dict(route.calls[0].request.url.params)["sql"]
    assert "WHERE \"Beschlussnummer\" = '1203/2025' " in sql
    assert 'DISTINCT ON ("Beschlussnummer")' in sql
    assert "## Stadtratsbeschluss 1203/2025" in result
    assert "**Titel:** Tagesschule 2025 Ausbau" in result
    assert "**Departement:** Schul- und Sportdepartement (SSD)" in result


@respx.mock
async def test_strb_detail_not_found():
    respx.get(_SQL).mock(return_value=_ckan({"records": []}))

    result = await get_stadtratsbeschluss_detail(GetSTRBDetailInput(beschlussnummer="9999/2025"))

    assert "'9999/2025' nicht im Datensatz" in result
    assert "zurich_strb_search" in result
    assert _ARCHIV in result


@respx.mock
async def test_strb_detail_http_error():
    respx.get(_SQL).mock(return_value=httpx.Response(500))

    result = await get_stadtratsbeschluss_detail(GetSTRBDetailInput(beschlussnummer="1203/2025"))

    assert "Fehler bei STRB-Detail 1203/2025" in result


# ─── zurich_strb_* names + deprecated aliases ────────────────────────────────


def test_strb_tools_registered_under_new_and_old_names():
    from zurich_opendata_mcp.app import mcp

    tools = {t.name: t for t in mcp._tool_manager.list_tools()}
    pairs = {
        "zurich_strb_search": "search_stadtratsbeschluesse",
        "zurich_strb_by_department": "get_beschluesse_by_departement",
        "zurich_strb_detail": "get_stadtratsbeschluss_detail",
    }
    for new_name, old_name in pairs.items():
        assert new_name in tools, f"missing new tool name: {new_name}"
        assert old_name in tools, f"missing alias: {old_name}"
        # The alias advertises its deprecation to clients in both the
        # description and the human-readable title.
        assert "Deprecated" in (tools[old_name].description or "")
        assert "deprecated" in tools[old_name].annotations.title
        assert "deprecated" not in (tools[new_name].annotations.title or "")


@respx.mock
async def test_new_names_behave_like_old_ones():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=1))

    assert "«Tagesschule»" in await zurich_strb_search(SearchSTRBInput(query="Tagesschule"))
    assert "[1203/2025]" in await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="SSD")
    )
    assert "## Stadtratsbeschluss 1203/2025" in await zurich_strb_detail(
        GetSTRBDetailInput(beschlussnummer="1203/2025")
    )


# ─── Kürzel → Name ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "eingabe",
    ["SSD", "ssd", " SSD ", "Schul- und Sportdepartement", "Schul- und Sportdepartement (SSD)"],
)
def test_resolve_departement_maps_abbreviation_and_name(eingabe):
    assert _resolve_departement(eingabe) == "Schul- und Sportdepartement"


@pytest.mark.parametrize("eingabe", ["Allgemeine Verwaltung", "Schul", "SDSV", "ZZ"])
def test_resolve_departement_leaves_everything_else_alone(eingabe):
    assert _resolve_departement(eingabe) == eingabe


# ─── Aufgezeichnete Antworten (tests/fixtures/strb/) ─────────────────────────


def _recorded(*names: str):
    """Attrappe, die nur die aufgezeichnete SQL beantwortet.

    Gibt (handler, verfehlt) zurück; `verfehlt` sammelt jede SQL, für die es
    keine Aufnahme gibt. So prüft der Test, dass das Tool genau die Abfrage
    sendet, deren echte Antwort aufgezeichnet ist.
    """
    by_sql = {}
    for name in names:
        rec = fixture_json(f"strb/{name}")
        by_sql[rec["sql"]] = rec["result"]
    verfehlt: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sql = dict(request.url.params)["sql"]
        if sql not in by_sql:
            verfehlt.append(sql)
            return httpx.Response(500)
        return _ckan(by_sql[sql])

    return handler, verfehlt


def _like_regex(pattern: str) -> re.Pattern[str]:
    """Ein SQL-ILIKE-Muster mit Standard-Escape (Backslash) als Regex."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        out.append(".*" if c == "%" else "." if c == "_" else re.escape(c))
        i += 1
    return re.compile("".join(out), re.IGNORECASE | re.DOTALL)


def _matched(where: str, werte: list[str]) -> set[str]:
    """Welche Departementswerte das ILIKE der WHERE-Klausel trifft."""
    m = re.fullmatch(r"\"Federfuhrendes Departement\" ILIKE '(.*)'", where)
    assert m, f"unerwartete WHERE-Klausel: {where}"
    rx = _like_regex(m.group(1).replace("''", "'"))
    return {w for w in werte if rx.fullmatch(w)}


def _verteilung() -> dict[str, int]:
    rec = fixture_json("strb/departemente")
    return {r["departement"]: r["zeilen"] for r in rec["result"]["records"]}


def test_jedes_kuerzel_trifft_alle_schreibweisen_seines_departements():
    """Befund 2, gegen die echte Verteilung vom 2026-12-13.

    Für jedes Kürzel muss der Filter genau die Werte treffen, die den Namen
    enthalten — mit und ohne Klammerzusatz, samt gemeinsam geführter
    Beschlüsse —, und keinen anderen.
    """
    verteilung = _verteilung()
    werte = list(verteilung)
    for kuerzel, name in STRB_DEPARTEMENTE.items():
        erwartet = {w for w in werte if name in w}
        getroffen = _matched(_strb_where_clause(departement=kuerzel), werte)
        assert getroffen == erwartet, kuerzel

    ssd = _matched(_strb_where_clause(departement="SSD"), werte)
    assert sum(verteilung[w] for w in ssd) == 585
    assert "Schul- und Sportdepartement" in ssd  # die Mehrheit, ohne Kürzel


def test_das_kuerzel_als_teilstring_verfehlte_die_mehrheit_und_kollidierte():
    """Das Gegenstück: der Filter vor der Korrektur, auf dieselben Daten."""
    verteilung = _verteilung()
    werte = list(verteilung)

    def alt(kuerzel: str) -> set[str]:
        return _matched(f"\"Federfuhrendes Departement\" ILIKE '%{kuerzel}%'", werte)

    assert sum(verteilung[w] for w in alt("SSD")) == 64
    assert "Sicherheitsdepartement" in alt("SD")
    assert "Tiefbau- und Entsorgungsdepartement" in alt("SD")
    assert "Präsidialdepartement" in alt("SID")
    assert "Verkehrsbetriebe" in alt("RK")


def test_strb_departemente_deckt_die_quelle():
    """Drift-Wache für config.STRB_DEPARTEMENTE gegen die Aufnahme.

    Jeder Wert der Quelle mit einem bekannten Kürzel in Klammern muss den
    abgebildeten Namen tragen, und jeder Name muss in der Quelle vorkommen.
    """
    werte = list(_verteilung())
    geprueft = 0
    for wert in werte:
        m = re.fullmatch(r"(.+) \((\w+)\)", wert)
        if m and m.group(2) in STRB_DEPARTEMENTE:
            assert m.group(1) == STRB_DEPARTEMENTE[m.group(2)], wert
            geprueft += 1
    assert geprueft == len(STRB_DEPARTEMENTE)
    for name in STRB_DEPARTEMENTE.values():
        assert any(name in w for w in werte), f"{name!r} kommt in der Quelle nicht vor"


@respx.mock
async def test_by_department_zaehlt_und_zeigt_jeden_beschluss_einmal():
    """Befund 3 am aufgezeichneten Fall: Stadtkanzlei, 2026-10-21."""
    handler, verfehlt = _recorded("skz_20261021_daten", "skz_20261021_zaehlung")
    respx.get(_SQL).mock(side_effect=handler)

    payload = json.loads(
        await zurich_strb_by_department(
            BeschluesseDepartementInput(
                departement="SKZ", datum_von="2026-10-21", datum_bis="2026-10-21", format="json"
            )
        )
    )

    assert verfehlt == []
    nummern = [b["beschlussnummer"] for b in payload["beschluesse"]]
    assert sorted(nummern) == ["3604/2026", "3605/2026", "3606/2026"]
    assert payload["total"] == 3
    assert not any("signiert" in b["titel"].lower() for b in payload["beschluesse"])


def test_die_quelle_fuehrt_diese_beschluesse_doppelt():
    """Das Gegenstück ohne Deduplikation, dieselbe Auswahl.

    Fünf Zeilen für drei Beschlüsse, und keines der beiden Doppel trägt das
    Präfix «STRB signiert - »: Ein Ausschluss nach diesem Titelmuster hätte
    beide verfehlt. Deshalb wird nach Nummer dedupliziert.
    """
    roh = fixture_json("strb/skz_20261021_roh")["result"]["records"]
    zaehlung = fixture_json("strb/skz_20261021_roh_zaehlung")["result"]["records"][0]

    nummern = [r["Beschlussnummer"] for r in roh]
    assert len(nummern) == 5
    assert len(set(nummern)) == 3
    assert zaehlung["cnt"] == 5
    signiert = [r["Titel"] for r in roh if r["Titel"].lower().startswith("strb signiert")]
    assert len(signiert) == 2
    assert not any(t.startswith("STRB signiert - ") for t in signiert)


@respx.mock
async def test_detail_liefert_die_zeile_ohne_signatur_praefix():
    handler, verfehlt = _recorded("detail_3605_2026")
    respx.get(_SQL).mock(side_effect=handler)

    result = await zurich_strb_detail(GetSTRBDetailInput(beschlussnummer="3605/2026"))

    assert verfehlt == []
    assert "**Titel:** Stadtkanzlei, Nachrücken von Carolin Hürlimann" in result
    assert "signiert" not in result.lower()


def test_escape_klausel_wird_von_ckan_verweigert():
    """Warum `_sql_escape` ohne ESCAPE-Klausel auskommt — aufgezeichnet.

    Die Abfrageform bis 2026-12-13 trug `ESCAPE '!'`. CKAN lehnt sie mit 403
    ab, weil die Klausel pg_catalog.like_escape aufruft. Das Tool meldete
    daraus «Zugriff verweigert» — bei jedem Aufruf.
    """
    rec = fixture_json("strb/escape_verweigert")
    assert rec["result"]["status"] == 403
    assert "like_escape" in rec["result"]["body"]["error"]["message"]
    assert "ESCAPE" in rec["sql"]

    assert "ESCAPE" not in _strb_where_clause(query="100%", departement="SSD")


def test_archivbeginn_steht_so_in_den_tool_beschreibungen():
    """Befund 1: Die Archivangabe muss zur gemessenen Quelle passen."""
    from zurich_opendata_mcp.app import mcp

    umfang = fixture_json("strb/umfang")["result"]["records"][0]
    assert umfang["erstes"] == "2010-01-04"
    assert "4. Januar 2010" in _ARCHIV

    tools = {t.name: t for t in mcp._tool_manager.list_tools()}
    for name in ("zurich_strb_search", "zurich_strb_by_department", "zurich_strb_detail"):
        beschreibung = tools[name].description or ""
        assert "4. Januar 2010" in beschreibung, name
        assert "Februar 2025" not in beschreibung, name


# ─── Live ────────────────────────────────────────────────────────────────────


@pytest.mark.live
async def test_live_strb_tools_antworten():
    """Hätte den 403 gefangen: Bis 2026-12-13 scheiterte jeder Aufruf der
    beiden Such-Tools an der ESCAPE-Klausel, und kein Live-Test fuhr sie."""
    suche = await zurich_strb_search(SearchSTRBInput(query="Schul", departement="SSD", limit=3))
    departement = await zurich_strb_by_department(BeschluesseDepartementInput(departement="SSD"))
    detail = await zurich_strb_detail(GetSTRBDetailInput(beschlussnummer="1/2010"))

    for result in (suche, departement, detail):
        assert not result.startswith("Fehler"), result
    assert "Beschlüsse** gefunden" in suche
    assert "## Stadtratsbeschluss 1/2010" in detail


@pytest.mark.live
async def test_live_strb_kuerzel_und_archiv_passen_zur_quelle():
    """Drift-Alarm für STRB_DEPARTEMENTE, den Archivbeginn und den Recall.

    - Kein Wert mit «(KÜRZEL)» ausserhalb des abgebildeten Namens — sonst hat
      eine Reorganisation das Kürzel einem neuen Namen gegeben.
    - Das erste Beschlussdatum ist das dokumentierte.
    - Recall-Untergrenze für das SSD: am 2026-12-13 waren es 584 Beschlüsse,
      der Kürzel-Teilstring traf 64. Die Hälfte als Boden fängt einen Rückfall.
    """
    for kuerzel, name in STRB_DEPARTEMENTE.items():
        sql = (
            f'SELECT COUNT(*) AS cnt FROM "{STRB_RESOURCE_ID}" '
            f"WHERE \"Federfuhrendes Departement\" LIKE '%({kuerzel})%' "
            f"AND \"Federfuhrendes Departement\" NOT LIKE '%{name}%'"
        )
        result = await ckan_request("datastore_search_sql", {"sql": sql})
        assert int(result["records"][0]["cnt"]) == 0, f"({kuerzel}) steht bei einem anderen Namen"

    sql = f'SELECT MIN("Beschlussdatum") AS erstes FROM "{STRB_RESOURCE_ID}"'
    result = await ckan_request("datastore_search_sql", {"sql": sql})
    assert result["records"][0]["erstes"] == "2010-01-04", "Archivbeginn geändert: _ARCHIV prüfen"

    payload = json.loads(
        await zurich_strb_by_department(
            BeschluesseDepartementInput(departement="SSD", format="json")
        )
    )
    assert payload["total"] >= 290


@pytest.mark.live
async def test_live_strb_jede_nummer_einmal():
    """Positivkontrolle zuerst: Die neuesten 200 Zeilen der Quelle enthalten
    doppelte Nummern. Erst dann sagt «die Tool-Antwort hat keine», dass die
    Deduplikation wirkt. Fällt die Kontrolle, hat die Quelle aufgeräumt —
    eine Information, kein Fehlalarm: dann die Begründung in tools/strb.py prüfen.
    """
    sql = (
        f'SELECT "Beschlussnummer" FROM "{STRB_RESOURCE_ID}" '
        f'ORDER BY "Beschlussdatum" DESC LIMIT 200'
    )
    result = await ckan_request("datastore_search_sql", {"sql": sql})
    roh = [r["Beschlussnummer"] for r in result["records"]]
    assert len(set(roh)) < len(roh), "Quelle führt keine Doppel mehr"

    payload = json.loads(
        await zurich_strb_search(SearchSTRBInput(query="Stadtkanzlei", limit=100, format="json"))
    )
    nummern = [b["beschlussnummer"] for b in payload["beschluesse"]]
    assert len(nummern) == len(set(nummern))
