"""respx-backed unit tests for tools/datastore.py (audit M-7).

The SELECT-only gate (`_validate_select_only`) is covered by the unit tests
in test_server.py; these cover the HTTP round-trip and rendering for both
`zurich_datastore_query` and `zurich_datastore_sql`.
"""

from __future__ import annotations

import json
import re

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import AIR_QUALITY_RESOURCE_ID, CKAN_API_URL, STRB_RESOURCE_ID
from zurich_opendata_mcp.formatters import _NO_ANSWER
from zurich_opendata_mcp.http_client import ckan_request
from zurich_opendata_mcp.tools.catalog import GetDatasetInput, zurich_get_dataset
from zurich_opendata_mcp.tools.datastore import (
    DatastoreQueryInput,
    DatastoreSqlInput,
    _validate_select_only,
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


# ─── HTTP 409 «relation … does not exist»: im Katalog, nicht im DataStore ────

_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
_UNDEFINED = re.compile(r'\(psycopg2\.errors\.UndefinedTable\) relation "(.+)" does not exist')


def _catalog(rec: dict) -> dict[str, dict]:
    return {r["id"]: r for r in rec["katalog"]["body"]["result"]["resources"]}


def test_recorded_sql_reaches_the_database_only_for_catalogue_resources():
    """Die Prämisse des Rats zu «relation … does not exist», an der Aufzeichnung
    geprüft (ckan_nicht_gefunden.json): CKAN prüft jede Ressourcen-ID einer
    SQL-Abfrage, bevor die Datenbank sie sieht, und zwar exakt. Kennt es eine
    nicht — auch nur in anderer Schreibweise —, antwortet es 404; liegt eine
    bekannte nicht im DataStore, 409 mit genau ihr als Relation; sonst 200.
    """
    rec = fixture_json("ckan_nicht_gefunden")
    catalog = _catalog(rec)
    statuses = set()
    named_formats = set()
    for key, case in rec.items():
        # CTE-Namen prüft CKAN ebenso als Ressource; ihre Fälle prüft
        # test_recorded_cte_read_as_a_table_is_refused.
        if case["aktion"] != "datastore_search_sql" or key.startswith("sql_cte"):
            continue
        tables = _UUID.findall(case["parameter"]["sql"])
        unknown = [t for t in tables if t not in catalog]
        outside = [t for t in tables if t in catalog and not catalog[t]["datastore_active"]]
        statuses.add(case["status"])
        if unknown:
            assert case["status"] == 404, key
        elif outside:
            assert case["status"] == 409, key
            first_line = case["body"]["error"]["query"][0].splitlines()[0]
            relation = _UNDEFINED.fullmatch(first_line)
            assert relation and relation.group(1) in outside, key
            named_formats.add(str(catalog[relation.group(1)]["format"]).upper())
        else:
            assert case["status"] == 200, key
    assert statuses == {200, 404, 409}
    # Nicht an CSV gebunden, und «exakt» heisst: Die gross geschriebene ID
    # gehört zu einer Ressource im DataStore, CKAN kennt sie trotzdem nicht.
    assert "CSV" in named_formats and len(named_formats) > 1
    (upper,) = _UUID.findall(rec["sql_im_datastore_grossgeschrieben"]["parameter"]["sql"])
    assert upper not in catalog and catalog[upper.lower()]["datastore_active"]
    # Jeder Tabellenname zählt, auch der eines CTE: als Unterabfrage 200.
    assert rec["sql_cte"]["status"] == 404
    assert rec["sql_unterabfrage"]["status"] == 200


@pytest.mark.parametrize(
    "key",
    [
        "sql_nicht_im_datastore",
        "sql_andere_datei_nicht_im_datastore",
        "sql_join_mit_ressource_ausserhalb",
    ],
)
@respx.mock
async def test_sql_outside_the_datastore_says_the_resource_exists(key):
    """Die aufgezeichneten 409 für Ressourcen, die im Katalog stehen und nur
    keine Tabelle im DataStore haben — CSV, parquet, im JOIN neben einer, die
    eine hat. Bis hierher schloss die Meldung mit «die Anfrage so ändern, dass
    sie behebt, was die Begründung nennt», und die nennt eine Relation, die es
    nicht gibt: Das Modell suchte einen Tippfehler in einer richtigen ID."""
    rec = fixture_json("ckan_nicht_gefunden")
    recorded = rec[key]
    sql = recorded["parameter"]["sql"]
    catalog = _catalog(rec)
    (outside,) = [t for t in _UUID.findall(sql) if not catalog[t]["datastore_active"]]
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=sql))

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert f"Die Ressource {outside} steht im Katalog, liegt aber nicht im DataStore." in result
    assert "zurich_get_dataset mit «✔ DataStore» markiert" in result
    assert "«Ressourcen / Downloads» mit ihrer URL" in result
    assert result.endswith("Daraus also nicht schliessen, dass es die Daten nicht gibt.")
    assert "Die Anfrage so ändern" not in result


@pytest.mark.parametrize("key", ["sql_syntax", "sql_spalte"])
@respx.mock
async def test_other_sql_409s_keep_the_general_advice(key):
    recorded = fixture_json("ckan_ungueltige_anfragen")[key]
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=recorded["body"]))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=recorded["parameter"]["sql"]))

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 409 von data.stadt-zuerich.ch. ")
    assert result.endswith("Die Anfrage so ändern, dass sie behebt, was die Begründung nennt.")


@respx.mock
async def test_undefined_relation_that_is_no_resource_id_gets_no_advice():
    """Abgeleitet, nicht aufgezeichnet: die Absage für die CSV ausserhalb des
    DataStore, mit einem Namen statt ihrer ID als Relation. Über CKAN ist das
    nicht zu erreichen — es prüft jeden Tabellennamen als Ressource, auch den
    eines CTE (sql_cte: 404). Kommt es doch, wäre nicht belegt, dass der Name
    im Katalog steht, und die Meldung behauptet es nicht."""
    recorded = fixture_json("ckan_nicht_gefunden")["sql_nicht_im_datastore"]
    sql = recorded["parameter"]["sql"]
    (resource_id,) = _UUID.findall(sql)
    body = json.loads(json.dumps(recorded["body"]).replace(resource_id, "messwerte"))
    respx.get(_SQL).mock(return_value=httpx.Response(recorded["status"], json=body))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=sql))

    assert 'relation "messwerte" does not exist' in result
    assert result.endswith("Die Anfrage so ändern, dass sie behebt, was die Begründung nennt.")
    assert "steht im Katalog" not in result


@respx.mock
async def test_sql_timeout_has_no_response_to_read():
    """Ein Timeout hat keine Antwort, aus der sich ein Rat lesen liesse. Der
    Rat wird trotzdem vor ``handle_api_error`` berechnet und darf daran nicht
    scheitern."""
    respx.get(_SQL).mock(side_effect=httpx.ReadTimeout("zu langsam"))

    result = await zurich_datastore_sql(DatastoreSqlInput(sql=f"SELECT * FROM {_AIR}"))

    assert result == (
        "Fehler bei SQL-Abfrage: Keine Antwort von data.stadt-zuerich.ch "
        f"innerhalb von 25 s (4 Versuche). {_NO_ANSWER}"
    )


# ─── CTE: CKAN prüft auch ihren Namen als Ressource ──────────────────────────


def test_recorded_cte_read_as_a_table_is_refused():
    """Das Gate weist genau ab, was CKAN abweist (ckan_nicht_gefunden.json):
    jeden aufgezeichneten CTE, der als Tabelle gelesen wird — 404 «Nicht
    gefunden», ohne dass die Abfrage läuft —, und keinen, der durchgeht: den
    CTE, der nur definiert ist, und denselben Ausschnitt als Unterabfrage."""
    rec = fixture_json("ckan_nicht_gefunden")
    keys = [k for k in rec if k.startswith(("sql_cte", "sql_unterabfrage"))]
    statuses = set()
    for key in keys:
        case = rec[key]
        statuses.add(case["status"])
        refusal = _validate_select_only(case["parameter"]["sql"])
        if case["status"] == 200:
            assert refusal is None, key
        else:
            assert case["status"] == 404, key
            assert case["body"]["error"]["message"] == "Nicht gefunden", key
            assert refusal is not None and refusal.startswith(
                "Fehler: Ein CTE lässt sich hier nicht als Tabelle lesen."
            ), key
    assert statuses == {200, 404}
    assert len(keys) == 6


async def test_sql_reading_a_cte_is_refused_before_any_request():
    """Bis hierher ging die Abfrage an CKAN, kam mit 404 zurück, und der Rat
    lautete, CKAN kenne eine der Ressourcen-IDs nicht — obwohl alle stimmten."""
    sql = fixture_json("ckan_nicht_gefunden")["sql_cte"]["parameter"]["sql"]
    # respx ohne Routen: Jede Anfrage schlüge fehl.
    with respx.mock:
        result = await zurich_datastore_sql(DatastoreSqlInput(sql=sql))

    assert result.startswith("Fehler: Ein CTE lässt sich hier nicht als Tabelle lesen.")
    assert result.endswith("Als CTE gelesen: erste")


# ─── Schreibweise: CKAN unterscheidet sie, die Tools schreiben klein ─────────


def test_recorded_case_matters_to_ckan_and_lowercase_loses_nothing():
    """Die Prämisse der Kleinschreibung, an der Aufzeichnung geprüft. Derselbe
    Wert ergibt klein geschrieben 200, gross geschrieben 404, bei Ressourcen-ID,
    SQL, Datensatzname und Paket-ID. Und im ganzen Katalog trägt kein Name und
    keine ID Grossbuchstaben (ckan_schreibweise.json): Klein schreiben verliert
    also nichts. Ändert sich eines davon, fällt dieser Test nach der nächsten
    Aufzeichnung."""
    rec = fixture_json("ckan_nicht_gefunden")
    pairs = [
        ("ressource_im_datastore", "ressource_im_datastore_grossgeschrieben", "resource_id"),
        ("sql_im_datastore", "sql_im_datastore_grossgeschrieben", "sql"),
        ("katalog", "datensatz_grossgeschrieben", "id"),
        ("datensatz_per_id", "datensatz_id_grossgeschrieben", "id"),
    ]
    for lower, upper, param in pairs:
        small = _UUID.findall(rec[lower]["parameter"][param]) or [rec[lower]["parameter"][param]]
        big = _UUID.findall(rec[upper]["parameter"][param]) or [rec[upper]["parameter"][param]]
        assert big != small and [b.lower() for b in big] == small, upper
        assert (rec[lower]["status"], rec[upper]["status"]) == (200, 404), upper

    summary = fixture_json("ckan_schreibweise")
    found = summary["package_search"]
    # Der ganze Katalog, nicht eine Seite davon.
    assert found["pakete"] == found["count"] > 0 and found["ressourcen"] > 0
    assert summary["package_list"]["namen"] > 0
    assert summary["package_list"]["mit_grossbuchstaben"] == []
    for key in (
        "namen_mit_grossbuchstaben",
        "paket_ids_mit_grossbuchstaben",
        "ressourcen_ids_mit_grossbuchstaben",
    ):
        assert found[key] == [], key


def test_only_a_uuid_is_written_in_lowercase():
    """Eine UUID ist unabhängig von der Schreibweise dieselbe. Was keine ist,
    bleibt, wie es kam: Deren Schreibweise ist nicht gemessen."""
    upper = f"  {AIR_QUALITY_RESOURCE_ID.upper()} "
    assert DatastoreQueryInput(resource_id=upper).resource_id == AIR_QUALITY_RESOURCE_ID
    assert DatastoreQueryInput(resource_id="Kein_UUID").resource_id == "Kein_UUID"


@respx.mock
async def test_query_sends_a_capitalised_resource_id_in_lowercase():
    """Bis hierher ging eine ID in Grossbuchstaben so an CKAN und kam mit 404
    zurück (ressource_im_datastore_grossgeschrieben), samt dem Rat, die ID
    gebe es vielleicht nicht. Die Route antwortet nur auf die klein
    geschriebene, mit der aufgezeichneten Antwort."""
    rec = fixture_json("ckan_nicht_gefunden")
    recorded = rec["ressource_im_datastore"]
    upper = rec["ressource_im_datastore_grossgeschrieben"]["parameter"]["resource_id"]
    route = respx.get(_SEARCH, params={"resource_id": upper.lower()}).mock(
        return_value=httpx.Response(recorded["status"], json=recorded["body"])
    )

    result = await zurich_datastore_query(DatastoreQueryInput(resource_id=upper, limit=1))

    assert route.called
    assert result.startswith("## DataStore-Abfrage"), result


async def test_sql_with_a_capitalised_resource_id_is_refused_before_any_request():
    sql = fixture_json("ckan_nicht_gefunden")["sql_im_datastore_grossgeschrieben"]["parameter"][
        "sql"
    ]
    (upper,) = _UUID.findall(sql)
    # respx ohne Routen: Jede Anfrage schlüge fehl.
    with respx.mock:
        result = await zurich_datastore_sql(DatastoreSqlInput(sql=sql))

    assert result.startswith("Fehler: Ressourcen-IDs klein schreiben.")
    assert result.endswith(f'Richtig geschrieben: "{upper.lower()}"')


@pytest.mark.live
async def test_live_capitalised_ids_reach_the_resource_through_the_tools():
    """Drift-Alarm mit Positivkontrolle: Direkt gefragt, kennt CKAN die ID in
    Grossbuchstaben nicht. Über die Tools kommt dieselbe Ressource, derselbe
    Datensatz trotzdem, weil sie klein schreiben."""
    name = "sid_dav_verkehrszaehlung_miv_od2031"
    package = await ckan_request("package_show", {"id": name})
    indexed = next(r["id"] for r in package["resources"] if r.get("datastore_active"))

    with pytest.raises(httpx.HTTPStatusError) as refused:
        await ckan_request("datastore_search", {"resource_id": indexed.upper(), "limit": 1})
    assert refused.value.response.status_code == 404

    rows = await zurich_datastore_query(DatastoreQueryInput(resource_id=indexed.upper(), limit=1))
    assert rows.startswith("## DataStore-Abfrage"), rows
    dataset = await zurich_get_dataset(GetDatasetInput(dataset_id=name.upper()))
    assert dataset.is_error is not True, dataset.content[0].text
    assert dataset.structured_content["dataset"]["id"] == name


@pytest.mark.live
async def test_live_ckan_still_refuses_to_read_a_cte():
    """Drift-Alarm für die CTE-Regel des Gates, mit Positivkontrolle. Liest
    CKAN einen CTE eines Tages, fällt dieser Test, und das Gate weist eine
    Abfrage ab, die ginge. Die Abfragen gehen direkt an CKAN: Das Tool
    schickt einen gelesenen CTE gar nicht erst los."""
    package = await ckan_request("package_show", {"id": "sid_dav_verkehrszaehlung_miv_od2031"})
    indexed = next(r["id"] for r in package["resources"] if r.get("datastore_active"))
    part = f'SELECT "_id" FROM "{indexed}" LIMIT 1'

    sub = await ckan_request("datastore_search_sql", {"sql": f'SELECT s."_id" FROM ({part}) s'})
    assert len(sub["records"]) == 1, sub

    with pytest.raises(httpx.HTTPStatusError) as refused:
        await ckan_request(
            "datastore_search_sql", {"sql": f"WITH erste AS ({part}) SELECT * FROM erste"}
        )
    assert refused.value.response.status_code == 404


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
    assert f"Die Ressource {download} steht im Katalog" in by_sql, by_sql

    # Positivkontrolle per SQL, dann dieselbe ID gross geschrieben: CKAN prüft
    # die IDs exakt, bevor die Datenbank sie sieht. Hält das nicht mehr, kann
    # «relation … does not exist» auch eine ID meinen, die CKAN nicht kennt.
    # Direkt an CKAN: Das Tool schickt eine solche ID gar nicht erst los.
    indexed_sql = f'SELECT "_id" FROM "{indexed}" LIMIT 1'
    ok_sql = await zurich_datastore_sql(DatastoreSqlInput(sql=indexed_sql))
    assert ok_sql.startswith("## SQL-Ergebnis: 1 Zeilen"), ok_sql
    with pytest.raises(httpx.HTTPStatusError) as upper:
        await ckan_request(
            "datastore_search_sql", {"sql": indexed_sql.replace(indexed, indexed.upper())}
        )
    assert upper.value.response.status_code == 404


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
