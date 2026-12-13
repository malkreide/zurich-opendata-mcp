"""respx-backed unit tests for tools/strb.py (audit M-7).

The SQL-escape and WHERE-clause builders are unit-tested in test_server.py;
these cover the HTTP round-trip and rendering (markdown + json) for all three
STRB tools, including the data/count two-query split in `_strb_query`.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import CKAN_API_URL, STRB_DEPARTEMENT_NAMEN, STRB_RESOURCE_ID
from zurich_opendata_mcp.http_client import ckan_request
from zurich_opendata_mcp.tools.strb import (
    _OHNE_SIGNIERT_DUBLETTE,
    BeschluesseDepartementInput,
    GetSTRBDetailInput,
    SearchSTRBInput,
    _departement_namen,
    _strb_sql,
    _strb_where_clause,
    get_beschluesse_by_departement,
    get_stadtratsbeschluss_detail,
    search_stadtratsbeschluesse,
    zurich_strb_by_department,
    zurich_strb_detail,
    zurich_strb_search,
)

_SQL = f"{CKAN_API_URL}/datastore_search_sql"
_SEARCH = f"{CKAN_API_URL}/datastore_search"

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
    """Route the data query and the COUNT(*) query to different payloads."""

    def handler(request: httpx.Request) -> httpx.Response:
        sql = dict(request.url.params)["sql"]
        if "COUNT(*)" in sql:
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
    assert "seit Januar 2010" in result
    assert "2025" not in result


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

    assert "## STRB – Departement: SSD" in result
    assert "[1203/2025]" in result


@respx.mock
async def test_strb_by_departement_json_format():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=2))

    result = await get_beschluesse_by_departement(
        BeschluesseDepartementInput(departement="SSD", format="json")
    )

    payload = json.loads(result)
    assert payload["departement_filter"] == "SSD"
    assert payload["total"] == 2
    assert payload["beschluesse"][0]["beschlussnummer"] == "1203/2025"


@respx.mock
async def test_strb_by_departement_http_error():
    respx.get(_SQL).mock(return_value=httpx.Response(500))

    result = await get_beschluesse_by_departement(BeschluesseDepartementInput(departement="SSD"))

    assert "Fehler bei STRB Departement-Abfrage" in result


@respx.mock
async def test_strb_by_departement_empty_lists_departments():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await get_beschluesse_by_departement(BeschluesseDepartementInput(departement="ZZ"))

    assert "Keine Stadtratsbeschlüsse für Departement 'ZZ'" in result
    # Falls back to listing the known departments.
    assert "Finanzdepartement (FD)" in result


# ─── get_stadtratsbeschluss_detail ───────────────────────────────────────────


@respx.mock
async def test_strb_detail_found():
    route = respx.get(_SEARCH).mock(return_value=_ckan({"records": [_REC]}))

    result = await get_stadtratsbeschluss_detail(GetSTRBDetailInput(beschlussnummer="1203/2025"))

    # The exact beschlussnummer is filtered server-side — and the filter must
    # be valid JSON on the wire (a dict's Python repr gets a CKAN 409).
    assert json.loads(dict(route.calls[0].request.url.params)["filters"]) == {
        "Beschlussnummer": "1203/2025"
    }
    assert "## Stadtratsbeschluss 1203/2025" in result
    assert "**Titel:** Tagesschule 2025 Ausbau" in result
    assert "**Departement:** Schul- und Sportdepartement (SSD)" in result


@respx.mock
async def test_strb_detail_not_found():
    respx.get(_SEARCH).mock(return_value=_ckan({"records": []}))

    result = await get_stadtratsbeschluss_detail(GetSTRBDetailInput(beschlussnummer="9999/2025"))

    assert "'9999/2025' nicht gefunden" in result
    assert "seit Januar 2010" in result
    assert "Februar 2025" not in result


@respx.mock
async def test_strb_detail_http_error():
    respx.get(_SEARCH).mock(return_value=httpx.Response(500))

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
    respx.get(_SEARCH).mock(return_value=_ckan({"records": [_REC]}))

    assert "«Tagesschule»" in await zurich_strb_search(SearchSTRBInput(query="Tagesschule"))
    assert "[1203/2025]" in await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="SSD")
    )
    assert "## Stadtratsbeschluss 1203/2025" in await zurich_strb_detail(
        GetSTRBDetailInput(beschlussnummer="1203/2025")
    )


# ─── Departement: Kürzel findet beide Schreibweisen ──────────────────────────
#
# Das Feld "Federfuhrendes Departement" trägt das Kürzel erst seit Februar
# 2025. Der Filter suchte vorher die Eingabe als Teilstring: 'SSD' fand nur
# "Schul- und Sportdepartement (SSD)" und verfehlte alle Beschlüsse davor;
# 'SD' traf zusätzlich das SSD. Geprüft wird gegen die aufgezeichnete Liste
# aller Schreibweisen (tests/fixtures/PROVENANCE.md), nicht gegen eine
# ausgedachte.

# Schreibweisen, die keinem Departement gehören. Kommt eine neue hinzu, die
# weder hier steht noch von einem Kürzel getroffen wird, schlägt der Test an.
_OHNE_DEPARTEMENT = {"Allgemeine Verwaltung", "Behörden und Organe"}


def _ilike(name: str, wert: str) -> bool:
    """Was `"Feld" ILIKE '%name%'` für einen Wert ergibt."""
    return name.casefold() in wert.casefold()


def _getroffen(eingabe: str, schreibweisen: list[dict]) -> list[dict]:
    namen = _departement_namen(eingabe)
    return [s for s in schreibweisen if any(_ilike(n, s["departement"]) for n in namen)]


def _nicht_zugeordnet(schreibweisen: list[dict]) -> list[str]:
    return [
        s["departement"]
        for s in schreibweisen
        if s["departement"] not in _OHNE_DEPARTEMENT
        and not any(_getroffen(k, [s]) for k in STRB_DEPARTEMENT_NAMEN)
    ]


def _aufgezeichnete_schreibweisen() -> list[dict]:
    return fixture_json("ckan_strb_departemente")["records"]


def test_ssd_findet_die_beschluesse_vor_februar_2025():
    schreibweisen = _aufgezeichnete_schreibweisen()

    neu = _getroffen("SSD", schreibweisen)
    alt = [s for s in schreibweisen if _ilike("SSD", s["departement"])]

    # Der alte Filter: nur die Schreibweise mit Kürzel, nichts vor 2025.
    assert alt
    assert min(s["von"] for s in alt) >= "2025-02-26"
    # Der neue: dieselbe plus die ohne Kürzel, zurück bis 2010.
    assert {s["departement"] for s in alt} < {s["departement"] for s in neu}
    assert min(s["von"] for s in neu) < "2011-01-01"
    assert sum(s["n"] for s in neu) > 5 * sum(s["n"] for s in alt)


@pytest.mark.parametrize("kuerzel", sorted(STRB_DEPARTEMENT_NAMEN))
def test_jedes_kuerzel_trifft_seine_schreibweise_mit_kuerzel(kuerzel):
    name = STRB_DEPARTEMENT_NAMEN[kuerzel][0]
    getroffen = {s["departement"] for s in _getroffen(kuerzel, _aufgezeichnete_schreibweisen())}

    assert f"{name} ({kuerzel})" in getroffen
    # Der Rechtskonsulent steht erst seit 2025 im Datensatz, nur mit Kürzel.
    if kuerzel != "RK":
        assert name in getroffen


def test_sd_trifft_das_schul_und_sportdepartement_nicht_mehr():
    schreibweisen = _aufgezeichnete_schreibweisen()

    alt = {s["departement"] for s in schreibweisen if _ilike("SD", s["departement"])}
    neu = {s["departement"] for s in _getroffen("SD", schreibweisen)}

    assert "Schul- und Sportdepartement (SSD)" in alt
    assert not any("Schul- und Sport" in d for d in neu)
    assert "Sozialdepartement" in neu


def test_jede_aufgezeichnete_schreibweise_ist_zugeordnet():
    assert _nicht_zugeordnet(_aufgezeichnete_schreibweisen()) == []


@pytest.mark.parametrize(
    "eingabe",
    [
        "SSD",
        "ssd",
        " SSD ",
        "Schul- und Sportdepartement",
        "Schul- und Sportdepartement (SSD)",
        "schul- und sportdepartement (ssd)",
    ],
)
def test_kuerzel_und_bezeichnung_loesen_gleich_auf(eingabe):
    assert _departement_namen(eingabe) == ("Schul- und Sportdepartement",)


@pytest.mark.parametrize("eingabe", ["Schul", "SDSV", "Allgemeine Verwaltung"])
def test_andere_eingaben_bleiben_teilname(eingabe):
    assert _departement_namen(eingabe) == (eingabe,)


def test_where_clause_sucht_den_namen_statt_des_kuerzels():
    assert _strb_where_clause(departement="SSD") == (
        "\"Federfuhrendes Departement\" ILIKE '%Schul- und Sportdepartement%'"
    )


def test_where_clause_klammert_mehrere_namen_vor_dem_and():
    where = _strb_where_clause(departement="HBD", datum_von="2020-01-01")

    assert where == (
        "(\"Federfuhrendes Departement\" ILIKE '%Hochbaudepartement%' "
        "OR \"Federfuhrendes Departement\" ILIKE '%Amt für Städtebau%') "
        "AND \"Beschlussdatum\" >= '2020-01-01'"
    )


# ─── Signiert-Dubletten ──────────────────────────────────────────────────────


@respx.mock
async def test_daten_und_count_query_blenden_signiert_dubletten_aus():
    route = respx.get(_SQL).mock(side_effect=_sql_side_effect([_REC], total=1))

    await zurich_strb_by_department(BeschluesseDepartementInput(departement="HBD"))

    where = _strb_where_clause(departement="HBD")
    sqls = [dict(call.request.url.params)["sql"] for call in route.calls]
    assert len(sqls) == 2
    assert sum("COUNT(*)" in sql for sql in sqls) == 1
    # Beide Abfragen dieselbe Bedingung — sonst meldet die Gesamtzahl die
    # Dubletten mit, die die Liste nicht zeigt. Und der Filter geklammert,
    # damit sein OR die Ausblendung nicht aushebelt.
    for sql in sqls:
        assert f"WHERE ({where}) AND {_OHNE_SIGNIERT_DUBLETTE}" in sql


@pytest.mark.parametrize("reihenfolge", ["aufgezeichnet", "umgekehrt"])
@respx.mock
async def test_detail_waehlt_die_zeile_ohne_signiert_praefix(reihenfolge):
    """Die Reihenfolge der Zeilen ist nicht zugesichert (CKAN meldet kein
    `sort`); aufgezeichnet kam die Zeile ohne Präfix zuerst. Beide Zweige."""
    detail = fixture_json("ckan_strb_detail_zwilling")
    records = detail["records"]
    if reihenfolge == "umgekehrt":
        records = records[::-1]
    route = respx.get(_SEARCH).mock(return_value=_ckan({**detail, "records": records}))
    ohne_praefix = next(r for r in records if not r["Titel"].startswith("STRB signiert"))

    result = await zurich_strb_detail(
        GetSTRBDetailInput(beschlussnummer=ohne_praefix["Beschlussnummer"])
    )

    assert int(dict(route.calls[0].request.url.params)["limit"]) >= len(records)
    assert f"**Titel:** {ohne_praefix['Titel']}" in result
    assert "STRB signiert" not in result


@respx.mock
async def test_detail_zeigt_signierten_beschluss_ohne_zwilling():
    signiert = {**_REC, "Titel": "STRB signiert - Tagesschule 2025 Ausbau"}
    respx.get(_SEARCH).mock(return_value=_ckan({"records": [signiert]}))

    result = await zurich_strb_detail(GetSTRBDetailInput(beschlussnummer="1203/2025"))

    assert "**Titel:** STRB signiert - Tagesschule 2025 Ausbau" in result


# ─── Sortierung und ESCAPE-Klausel ───────────────────────────────────────────


def test_sortierung_ist_innerhalb_eines_tages_festgelegt():
    # An einem Tag fallen bis zu 61 Beschlüsse an. Ohne zweiten Schlüssel
    # schneidet LIMIT an einer beliebigen Stelle innerhalb des Tages ab.
    sql_data, sql_count = _strb_sql("TRUE", 20)

    assert 'ORDER BY "Beschlussdatum" DESC, "_id" DESC LIMIT 20' in sql_data
    assert "ORDER BY" not in sql_count


def test_escape_klausel_von_0_8_0_wird_verweigert():
    f = fixture_json("ckan_strb_filter_mit_escape")

    assert f["version"] == "0.8.0"
    assert "ESCAPE '!'" in f["sql"]
    assert f["status"] == 403
    assert "like_escape" in f["body"]["error"]["message"]


def test_derselbe_filter_ohne_escape_liefert():
    mit = fixture_json("ckan_strb_filter_mit_escape")
    ohne = fixture_json("ckan_strb_filter_ohne_escape")

    # Dieselbe Frage, nur in anderer Form gestellt.
    assert (ohne["parameter"], ohne["limit"]) == (mit["parameter"], mit["limit"])
    assert "ESCAPE" not in ohne["sql"]
    assert ohne["status"] == 200
    # CKAN gibt die ausgeführte SQL zurück: aufgezeichnet ist, was lief.
    assert ohne["body"]["result"]["sql"] == ohne["sql"]
    assert ohne["body"]["result"]["records"]


@respx.mock
async def test_server_sendet_die_aufgezeichnete_sql():
    f = fixture_json("ckan_strb_filter_ohne_escape")
    records = f["body"]["result"]["records"]
    route = respx.get(_SQL).mock(side_effect=_sql_side_effect(records, total=len(records)))

    result = await zurich_strb_by_department(
        BeschluesseDepartementInput(**f["parameter"], limit=f["limit"])
    )

    gesendet = [dict(c.request.url.params)["sql"] for c in route.calls]
    daten_sql = next(sql for sql in gesendet if "COUNT(*)" not in sql)
    assert daten_sql == f["sql"], (
        "tools/strb.py baut eine andere SQL als aufgezeichnet: "
        "`python scripts/record_fixtures.py` erneut laufen lassen"
    )
    for rec in records:
        assert f"[{rec['Beschlussnummer']}]" in result


# ─── Leertreffer: ein nächster Schritt statt einer Deutung ───────────────────


@respx.mock
async def test_leere_suche_nennt_naechste_schritte():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await zurich_strb_search(SearchSTRBInput(query="Schulhäuser"))

    assert "Nächste Schritte:\n- Gesucht wird nur im Titel" in result
    assert "'Schulh' findet beide" in result
    assert "nicht mit einem vermuteten Beschluss füllen" in result
    # Keine Schritte zu Filtern, die gar nicht gesetzt sind.
    assert "Departementsfilter" not in result
    assert "Zeitraum" not in result


@pytest.mark.parametrize(
    ("departement", "erwartet", "unerwartet"),
    [
        ("SSD", "federführend kann ein anderes Departement sein", "Statt des Teilnamens"),
        ("Rechtskonsulent", "federführend kann ein anderes Departement sein", "Statt des"),
        ("Schul", "Statt des Teilnamens ein Kürzel verwenden", "federführend kann"),
    ],
)
@respx.mock
async def test_leere_suche_mit_filtern(departement, erwartet, unerwartet):
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await zurich_strb_search(
        SearchSTRBInput(query="x", departement=departement, datum_bis="2026-01-31")
    )

    assert erwartet in result
    assert unerwartet not in result
    assert "- Den Zeitraum erweitern oder weglassen." in result


@respx.mock
async def test_leere_departementsabfrage_mit_zeitraum():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="SSD", datum_von="2026-01-01")
    )

    assert "für Departement 'SSD' im Zeitraum 2026-01-01 – ? gefunden." in result
    assert "Nächste Schritte:\n- Den Zeitraum erweitern oder weglassen.\n- Ein Kürzel" in result
    assert "  - Schul- und Sportdepartement (SSD)" in result


@respx.mock
async def test_leere_departementsabfrage_ohne_zeitraum():
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))

    result = await zurich_strb_by_department(BeschluesseDepartementInput(departement="ZZ"))

    assert "Zeitraum" not in result
    assert "Nächste Schritte:\n- Ein Kürzel aus dieser Liste" in result


@respx.mock
async def test_leeres_detail_nennt_naechste_schritte():
    respx.get(_SEARCH).mock(return_value=_ckan({"records": []}))

    result = await zurich_strb_detail(GetSTRBDetailInput(beschlussnummer="0472/2026"))

    assert "ohne führende Nullen, z.B. '472/2026' statt '0472/2026'" in result
    assert "mit `zurich_strb_search` über ein Stichwort aus dem Titel" in result
    assert "Aus diesem einen Leertreffer nicht schliessen" in result


@respx.mock
async def test_kein_leertreffer_deutet_die_leere():
    # Regel 4 des Skills mcp-data-fidelity: Ein Satz, der ein leeres Ergebnis
    # erklärt, gibt dem Modell eine fertige Ausrede statt eines Auftrags.
    respx.get(_SQL).mock(side_effect=_sql_side_effect([], total=0))
    respx.get(_SEARCH).mock(return_value=_ckan({"records": []}))

    texte = [
        await zurich_strb_search(SearchSTRBInput(query="x", departement="Schul")),
        await zurich_strb_by_department(BeschluesseDepartementInput(departement="ZZ")),
        await zurich_strb_detail(GetSTRBDetailInput(beschlussnummer="1/2010")),
    ]

    for text in texte:
        assert "Nächste Schritte:" in text
        for deutung in ("Mögliche Gründe", "wahrscheinlich", "meist", "Hinweis:"):
            assert deutung not in text


# ─── Live: Drift-Alarme gegen die Quelle ─────────────────────────────────────


@pytest.mark.live
async def test_live_platzhalter_in_der_eingabe_gelten_woertlich():
    """Ein `_` in der Suche ist ein Unterstrich, kein beliebiges Zeichen.

    Als Platzhalter träfe er jeden Titel (13 920 Beschlüsse), wörtlich nur die
    wenigen mit Unterstrich. Zugleich der Beleg, dass die Quelle die
    Maskierung ohne ESCAPE-Klausel annimmt — mit ihr kam 403.
    """
    result = await zurich_strb_search(SearchSTRBInput(query="_", limit=100, format="json"))

    payload = json.loads(result)
    assert 0 < payload["total"] < 1000
    assert all("_" in b["titel"] for b in payload["beschluesse"])


@pytest.mark.live
async def test_live_ssd_findet_beschluesse_vor_2025():
    result = await zurich_strb_by_department(
        BeschluesseDepartementInput(departement="SSD", datum_bis="2024-12-31", format="json")
    )

    payload = json.loads(result)
    assert payload["total"] > 0
    assert all("Schul- und Sportdepartement" in b["departement"] for b in payload["beschluesse"])


@pytest.mark.live
async def test_live_signiert_dublette_wird_ausgeblendet():
    # Positivkontrolle: Die Quelle führt den Beschluss noch doppelt. Fällt
    # sie, hat die Quelle bereinigt — dann prüft der Rest nichts mehr.
    roh = await ckan_request(
        "datastore_search_sql",
        {
            "sql": f'SELECT COUNT(*) AS n FROM "{STRB_RESOURCE_ID}" '
            "WHERE \"Beschlussnummer\" = '3803/2026'"
        },
    )
    assert int(roh["records"][0]["n"]) == 2

    result = await zurich_strb_search(SearchSTRBInput(query="Ahu Sommer-Koeken", format="json"))

    payload = json.loads(result)
    assert payload["total"] == 1
    assert not payload["beschluesse"][0]["titel"].startswith("STRB signiert")


@pytest.mark.live
async def test_live_jede_departement_schreibweise_ist_zugeordnet():
    result = await ckan_request(
        "datastore_search_sql",
        {
            "sql": 'SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS n '
            f'FROM "{STRB_RESOURCE_ID}" GROUP BY 1'
        },
    )

    assert _nicht_zugeordnet(result["records"]) == []
