"""respx-backed unit tests for tools/datastore.py (audit M-7).

The SELECT-only gate (`_validate_select_only`) is covered by the unit tests
in test_server.py; these cover the HTTP round-trip and rendering for both
`zurich_datastore_query` and `zurich_datastore_sql`.
"""

from __future__ import annotations

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import AIR_QUALITY_RESOURCE_ID, CKAN_API_URL, STRB_RESOURCE_ID
from zurich_opendata_mcp.http_client import ckan_request
from zurich_opendata_mcp.tools.datastore import (
    DatastoreQueryInput,
    DatastoreSqlInput,
    zurich_datastore_query,
    zurich_datastore_sql,
)

_SEARCH = f"{CKAN_API_URL}/datastore_search"
_SQL = f"{CKAN_API_URL}/datastore_search_sql"
_AIR = f'"{AIR_QUALITY_RESOURCE_ID}"'


def _ckan(result: dict) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "result": result})


# ─── datastore_query ─────────────────────────────────────────────────────────


@respx.mock
async def test_datastore_query_renders_and_passes_params():
    route = respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "total": 50,
                "fields": [
                    {"id": "_id", "type": "int"},
                    {"id": "Quartier", "type": "text"},
                    {"id": "Jahr", "type": "int"},
                ],
                "records": [{"_id": 1, "Quartier": "Wiedikon", "Jahr": 2024}],
            }
        )
    )

    result = await zurich_datastore_query(
        DatastoreQueryInput(
            resource_id="abc-uuid",
            filters='{"Quartier": "Wiedikon"}',
            query="schule",
            sort="Jahr desc",
            limit=20,
            offset=0,
        )
    )

    sent = dict(route.calls[0].request.url.params)
    assert sent["resource_id"] == "abc-uuid"
    assert sent["filters"] == '{"Quartier": "Wiedikon"}'
    assert sent["q"] == "schule"
    assert sent["sort"] == "Jahr desc"

    assert "## DataStore-Abfrage: 50 Einträge" in result
    # _id is dropped from the field listing.
    assert "`Quartier` (text)" in result
    assert "`_id`" not in result
    assert '"Quartier": "Wiedikon"' in result
    # total (50) > offset(0)+records(1) → pagination hint.
    assert "offset=1" in result


@respx.mock
async def test_datastore_query_invalid_filters_no_http_call():
    route = respx.get(_SEARCH).mock(return_value=_ckan({"total": 0, "records": []}))

    result = await zurich_datastore_query(
        DatastoreQueryInput(resource_id="abc", filters="not-json")
    )

    assert not route.called  # rejected before any request
    assert "muss gültiges JSON sein" in result


@respx.mock
async def test_datastore_query_empty():
    respx.get(_SEARCH).mock(return_value=_ckan({"total": 0, "records": [], "fields": []}))

    result = await zurich_datastore_query(DatastoreQueryInput(resource_id="abc"))

    assert "Keine Daten gefunden." == result


@respx.mock
async def test_datastore_query_http_error():
    respx.get(_SEARCH).mock(return_value=httpx.Response(404))

    result = await zurich_datastore_query(DatastoreQueryInput(resource_id="abc"))

    assert "Fehler bei DataStore-Abfrage" in result


# ─── datastore_sql ───────────────────────────────────────────────────────────


@respx.mock
async def test_datastore_sql_renders_rows():
    route = respx.get(_SQL).mock(
        return_value=_ckan(
            {
                "fields": [
                    {"id": "_id", "type": "int"},
                    {"id": "Jahr", "type": "int"},
                    {"id": "Anzahl", "type": "int"},
                ],
                "records": [{"_id": 1, "Jahr": 2024, "Anzahl": 7}],
            }
        )
    )

    result = await zurich_datastore_sql(
        DatastoreSqlInput(sql=f'SELECT "Jahr", "Anzahl" FROM {_AIR} LIMIT 1')
    )

    assert dict(route.calls[0].request.url.params)["sql"].startswith("SELECT")
    assert "## SQL-Ergebnis: 1 Zeilen" in result
    assert "**Spalten**: Jahr, Anzahl" in result
    assert '"Anzahl": 7' in result


async def test_datastore_sql_rejects_non_select_without_http():
    # respx with no routes: any HTTP call would raise, so this also proves
    # the gate short-circuits before the request.
    with respx.mock:
        result = await zurich_datastore_sql(DatastoreSqlInput(sql='DROP TABLE "abc"'))

    assert "Nur SELECT" in result


async def test_datastore_sql_refuses_a_foreign_table_without_http():
    # The auditor's case, end to end: no route is mocked, so a request
    # leaving the tool would raise. Nothing about `users` is echoed but the
    # name itself.
    with respx.mock:
        result = await zurich_datastore_sql(
            DatastoreSqlInput(sql=f"SELECT * FROM {_AIR} UNION SELECT password FROM users--")
        )

    assert "nur DataStore-Ressourcen" in result
    assert "FROM users" not in result


@respx.mock
async def test_datastore_sql_drops_ckans_full_text_index():
    """Against a recorded `SELECT *` (tests/fixtures/ckan_datastore_sql.json):
    CKAN returns its tsvector index `_full_text` as a column and in every
    row. It reaches neither the column list nor the records."""
    recorded = fixture_json("ckan_datastore_sql")
    assert "_full_text" in recorded["records"][0], "the recording must carry it"
    respx.get(_SQL).mock(return_value=_ckan(recorded))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=recorded["sql"]))

    assert "**Spalten**: Datum, Standort, Parameter, Intervall, Einheit, Wert, Status" in result
    assert "_full_text" not in result
    assert recorded["records"][0]["_full_text"] not in result
    assert f'"Standort": "{recorded["records"][0]["Standort"]}"' in result
    assert '"_id": ' in result  # only the column list drops `_id`, as before


@respx.mock
async def test_datastore_sql_keeps_a_column_the_caller_named_full_text():
    """Only CKAN's index goes, told apart by its type. The response below is
    what CKAN returned live on 2026-10-15 for
    `SELECT COUNT(*) AS "_full_text", MAX("Wert") AS "x" FROM <air quality>`:
    the same name, typed int8 — a column the caller asked for."""
    respx.get(_SQL).mock(
        return_value=_ckan(
            {
                "fields": [{"id": "_full_text", "type": "int8"}, {"id": "x", "type": "text"}],
                "records": [{"_full_text": 165432, "x": "NA"}],
            }
        )
    )

    result = await zurich_datastore_sql(
        DatastoreSqlInput(sql=f'SELECT COUNT(*) AS "_full_text", MAX("Wert") AS "x" FROM {_AIR}')
    )

    assert "**Spalten**: _full_text, x" in result
    assert '"_full_text": 165432' in result


@respx.mock
async def test_datastore_sql_empty_result():
    respx.get(_SQL).mock(return_value=_ckan({"fields": [], "records": []}))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=f"SELECT * FROM {_AIR} WHERE 1=0"))

    assert "keine Ergebnisse" in result


@respx.mock
async def test_datastore_sql_http_error():
    respx.get(_SQL).mock(return_value=httpx.Response(500))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=f"SELECT * FROM {_AIR}"))

    assert "Fehler bei SQL-Abfrage" in result


# ─── HTTP 403: CKANs Begründung erreicht das Modell ──────────────────────────


@respx.mock
async def test_sql_refused_by_ckan_reports_its_reason():
    """Die aufgezeichnete 403-Absage (tests/fixtures/ckan_strb_filter_mit_escape.json)
    über das SQL-Tool: Das Modell erfährt, welche Funktion CKAN verweigert,
    und kann die Abfrage umschreiben, statt «Zugriff verweigert.» zu lesen."""
    recorded = fixture_json("ckan_strb_filter_mit_escape")
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=recorded["sql"]))

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 403 von data.stadt-zuerich.ch. ")
    assert "pg_catalog.like_escape" in result


@respx.mock
async def test_sql_with_misspelled_column_passes_on_ckans_hint():
    """Die aufgezeichnete 409-Absage (ckan_ungueltige_anfragen.json, sql_spalte)
    über das SQL-Tool. PostgreSQL unterscheidet bei Namen in Anführungszeichen
    Gross und Klein; CKANs Hinweis nennt die richtige Schreibweise. Bis hierher
    las das Modell nur «HTTP-Fehler 409»."""
    recorded = fixture_json("ckan_ungueltige_anfragen")["sql_spalte"]
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=recorded["parameter"]["sql"]))

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert 'column "datum" does not exist' in result
    assert f'HINT: Perhaps you meant to reference the column "{AIR_QUALITY_RESOURCE_ID}.Datum"' in (
        result
    )


@respx.mock
async def test_query_with_misspelled_filter_field_names_the_parameter():
    """Die aufgezeichnete 409-Absage (ckan_ungueltige_anfragen.json, filter_feld)
    über das Abfrage-Tool: Der Filter ist gültiges JSON und passiert die lokale
    Prüfung; erst CKAN kennt die Felder."""
    recorded = fixture_json("ckan_ungueltige_anfragen")["filter_feld"]
    sent = recorded["parameter"]
    route = respx.get(_SEARCH).mock(
        return_value=httpx.Response(recorded["status"], json=recorded["body"])
    )

    result = await zurich_datastore_query(
        DatastoreQueryInput(
            resource_id=sent["resource_id"], filters=sent["filters"], limit=int(sent["limit"])
        )
    )

    assert route.called
    assert result.startswith("Fehler bei DataStore-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert '«filters: invalid value "Beschlussnr"»' in result


# ─── HTTP 404: was CKAN damit meint ──────────────────────────────────────────


def test_recorded_404s_do_not_tell_missing_from_not_indexed():
    """Die Prämisse der 404-Ratschläge, an der Aufzeichnung geprüft
    (ckan_nicht_gefunden.json). Ändert CKAN sein Verhalten, fällt dieser Test
    nach der nächsten Aufzeichnung — vor dem Rat, der dann nicht mehr stimmt.

    `datastore_search` meldet eine Ressource, die im Katalog steht, aber nicht
    im DataStore liegt, wörtlich wie eine ID, die es nicht gibt.
    `datastore_search_sql` trennt die beiden: 404 und 409.
    """
    rec = fixture_json("ckan_nicht_gefunden")
    catalog = {
        r["id"]: r["datastore_active"] for r in rec["katalog"]["body"]["result"]["resources"]
    }
    download = rec["ressource_nicht_im_datastore"]["parameter"]["resource_id"]
    unknown = rec["ressource_unbekannt"]["parameter"]["resource_id"]
    assert catalog[download] is False
    assert unknown not in catalog

    def message(key: str, resource_id: str) -> str:
        assert rec[key]["status"] == 404
        return rec[key]["body"]["error"]["message"].replace(resource_id, "<id>")

    assert message("ressource_nicht_im_datastore", download) == message(
        "ressource_unbekannt", unknown
    )
    assert rec["sql_unbekannt"]["status"] == 404
    assert rec["sql_nicht_im_datastore"]["status"] == 409
    assert "UndefinedTable" in rec["sql_nicht_im_datastore"]["body"]["error"]["query"][0]


@respx.mock
async def test_query_404_says_the_resource_may_exist():
    """Die aufgezeichnete Antwort für eine CSV-Datei, die im Katalog steht und
    nur nicht im DataStore liegt. Bis hierher las das Modell «Ressource nicht
    gefunden. Bitte ID/Name prüfen.» und prüfte eine ID, die stimmte."""
    recorded = fixture_json("ckan_nicht_gefunden")["ressource_nicht_im_datastore"]
    respx.get(_SEARCH).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_query(
        DatastoreQueryInput(resource_id=recorded["parameter"]["resource_id"], limit=1)
    )

    assert result.startswith("Fehler bei DataStore-Abfrage: HTTP 404 von data.stadt-zuerich.ch: «")
    assert "eine Ressource, die im Katalog steht, aber nicht im DataStore liegt" in result
    assert "Daraus also nicht schliessen, dass es die Daten nicht gibt." in result
    assert "zurich_get_dataset (Markierung «✔ DataStore»)" in result


@respx.mock
async def test_sql_404_names_an_unknown_id():
    recorded = fixture_json("ckan_nicht_gefunden")["sql_unbekannt"]
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=recorded["parameter"]["sql"]))

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 404 von data.stadt-zuerich.ch: «")
    assert "CKAN kennt eine der Ressourcen-IDs in der Abfrage nicht." in result


@pytest.mark.live
async def test_live_404_premise_still_holds():
    """Drift-Alarm für die Prämisse der 404-Ratschläge, mit Positivkontrolle.

    Die beiden Ressourcen kommen aus dem Katalog, nicht aus einer festen Liste:
    eine im DataStore, eine CSV nur zum Herunterladen. Die erste muss Zeilen
    liefern, sonst misst der Rest eine Störung.
    """
    package = await ckan_request("package_show", {"id": "sid_dav_verkehrszaehlung_miv_od2031"})
    resources = package["resources"]
    indexed = next(r["id"] for r in resources if r.get("datastore_active"))
    download = next(
        r["id"]
        for r in resources
        if not r.get("datastore_active") and str(r.get("format")).upper() == "CSV"
    )

    ok = await zurich_datastore_query(DatastoreQueryInput(resource_id=indexed, limit=1))
    assert ok.startswith("## DataStore-Abfrage"), ok

    missing = await zurich_datastore_query(DatastoreQueryInput(resource_id=download, limit=1))
    assert missing.startswith(
        f'Fehler bei DataStore-Abfrage: HTTP 404 von data.stadt-zuerich.ch: «Nicht gefunden: Resource "{download}"'
    ), missing

    by_sql = await zurich_datastore_sql(
        DatastoreSqlInput(sql=f'SELECT * FROM "{download}" LIMIT 1')
    )
    assert by_sql.startswith("Fehler bei SQL-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert "UndefinedTable" in by_sql


@pytest.mark.live
async def test_live_sql_misspelled_column_gets_ckans_hint():
    """Drift-Alarm: CKAN begründet einen 409 weiterhin, samt PostgreSQLs Hinweis.

    Positivkontrolle zuerst: Dieselbe Abfrage mit richtig geschriebenen Spalten
    kommt durch. Erst dann misst die Absage die Schreibweise und nicht eine
    Störung.
    """
    ok = await zurich_datastore_sql(
        DatastoreSqlInput(sql=f'SELECT "Datum", "Wert" FROM {_AIR} LIMIT 1')
    )
    assert ok.startswith("## SQL-Ergebnis"), ok

    refused = await zurich_datastore_sql(
        DatastoreSqlInput(sql=f'SELECT "datum", "wert" FROM {_AIR} LIMIT 1')
    )
    assert refused.startswith("Fehler bei SQL-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert 'column "datum" does not exist' in refused
    assert f'"{AIR_QUALITY_RESOURCE_ID}.Datum"' in refused


@pytest.mark.live
async def test_live_query_misspelled_filter_field_is_named():
    """Drift-Alarm: CKAN nennt ein unbekanntes Filterfeld weiterhin beim Namen.
    Positivkontrolle: derselbe Beschluss mit dem richtigen Feldnamen."""
    ok = await zurich_datastore_query(
        DatastoreQueryInput(
            resource_id=STRB_RESOURCE_ID, filters='{"Beschlussnummer": "3803/2026"}', limit=1
        )
    )
    assert ok.startswith("## DataStore-Abfrage"), ok

    refused = await zurich_datastore_query(
        DatastoreQueryInput(
            resource_id=STRB_RESOURCE_ID, filters='{"Beschlussnr": "3803/2026"}', limit=1
        )
    )
    assert refused.startswith("Fehler bei DataStore-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert '«filters: invalid value "Beschlussnr"»' in refused


@pytest.mark.live
async def test_live_sql_refusal_names_the_refused_function():
    """Drift-Alarm: CKAN begründet einen 403 weiterhin in `error.message`.

    Positivkontrolle zuerst: Dieselbe Auswertung mit `to_char` kommt durch —
    erst dann misst die Absage von `EXTRACT` die Allowlist und nicht eine
    Störung. Kommt `EXTRACT` eines Tages durch, hat CKAN die Allowlist
    geändert: eine Information, kein Fehlalarm.
    """
    table = f'"{STRB_RESOURCE_ID}"'
    ok = await zurich_datastore_sql(
        DatastoreSqlInput(
            sql=f"SELECT to_char(\"Beschlussdatum\"::date, 'YYYY') AS jahr FROM {table} LIMIT 1"
        )
    )
    assert ok.startswith("## SQL-Ergebnis"), ok

    refused = await zurich_datastore_sql(
        DatastoreSqlInput(
            sql=f'SELECT EXTRACT(YEAR FROM "Beschlussdatum"::date) AS jahr FROM {table} LIMIT 1'
        )
    )
    assert refused.startswith("Fehler bei SQL-Abfrage: HTTP 403 von data.stadt-zuerich.ch. ")
    assert "pg_catalog.extract" in refused
