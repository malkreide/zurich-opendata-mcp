"""respx-backed unit tests for the Markdown-only catalog tools (audit M-7).

The three structured-output tools (search/get/analyze) are covered in
test_server.py; these cover the remaining CKAN catalog tools:
list_categories, list_tags, catalog_stats and find_school_data.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import CKAN_API_URL
from zurich_opendata_mcp.tools.catalog import (
    AnalyzeDatasetInput,
    FindSchoolDataInput,
    GetDatasetInput,
    ListGroupInput,
    SearchDatasetsInput,
    TagSearchInput,
    zurich_analyze_datasets,
    zurich_catalog_stats,
    zurich_find_school_data,
    zurich_get_dataset,
    zurich_list_categories,
    zurich_list_tags,
    zurich_search_datasets,
)

_SEARCH = f"{CKAN_API_URL}/package_search"
_DATASTORE = f"{CKAN_API_URL}/datastore_search"
_GROUP_LIST = f"{CKAN_API_URL}/group_list"


def _ckan(result) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "result": result})


def _listed_groups(names: list[str]) -> respx.Route:
    """Die Kategorienliste der Quelle, gegen die `zurich_catalog_stats` prüft."""
    return respx.get(_GROUP_LIST).mock(return_value=_ckan(names))


# ─── list_categories ─────────────────────────────────────────────────────────


@respx.mock
async def test_list_categories_all():
    respx.get(f"{CKAN_API_URL}/group_list").mock(
        return_value=_ckan(
            [
                {"name": "bildung", "title": "Bildung", "package_count": 42},
                {"name": "mobilitat", "title": "Mobilität", "package_count": 17},
            ]
        )
    )

    result = await zurich_list_categories(ListGroupInput())

    assert "## Datenkategorien der Stadt Zürich" in result
    assert "**Bildung** (`bildung`) – 42 Datensätze" in result


@respx.mock
async def test_list_categories_single_group():
    respx.get(f"{CKAN_API_URL}/group_show").mock(
        return_value=_ckan(
            {
                "title": "Bildung",
                "package_count": 2,
                "packages": [
                    {"name": "ssd_schulferien", "title": "Schulferien"},
                ],
            }
        )
    )

    result = await zurich_list_categories(ListGroupInput(group_id="bildung"))

    assert "## Kategorie: Bildung" in result
    assert "**Schulferien** (`ssd_schulferien`)" in result


# ─── list_tags ───────────────────────────────────────────────────────────────


@respx.mock
async def test_list_tags():
    respx.get(f"{CKAN_API_URL}/tag_list").mock(
        return_value=_ckan(["schule", "schulweg", "volksschule"])
    )

    result = await zurich_list_tags(TagSearchInput(query="schul", limit=2))

    assert "## Tags (2 Ergebnisse)" in result
    assert "`schule`" in result
    # Limited to 2 → third tag omitted.
    assert "`volksschule`" not in result


@respx.mock
async def test_list_tags_empty():
    respx.get(f"{CKAN_API_URL}/tag_list").mock(return_value=_ckan([]))

    result = await zurich_list_tags(TagSearchInput(query="zzz"))

    assert "Keine Tags gefunden" in result


# ─── catalog_stats ───────────────────────────────────────────────────────────


@respx.mock
async def test_catalog_stats():
    respx.get(f"{CKAN_API_URL}/package_search").mock(
        return_value=_ckan(
            {
                "count": 900,
                "search_facets": {
                    "groups": {
                        "items": [{"name": "bildung", "display_name": "Bildung", "count": 42}]
                    },
                    "res_format": {"items": [{"name": "CSV", "display_name": "CSV", "count": 500}]},
                },
            }
        )
    )
    _listed_groups(["bildung"])

    result = await zurich_catalog_stats()

    assert "## Open Data Katalog – Stadt Zürich" in result
    assert "**Gesamtzahl Datensätze**: 900" in result
    assert "- **Bildung** (`bildung`): 42\n" in result
    assert "**CSV**: 500" in result
    assert "nicht öffentlich" not in result
    assert "nicht prüfen" not in result


# Bis 0.8.4 behauptete das Tool pauschal «CC0» für den ganzen Katalog. Die
# Aufzeichnung vom 18.12.2026 zeigt 29 von 950 Datensätzen unter CC BY oder
# CC BY-SA: Für sie ist die Quelle zu nennen.


@respx.mock
async def test_catalog_stats_names_every_licence_the_source_reports():
    recorded = fixture_json("ckan_katalog_statistik")
    route = respx.get(_SEARCH).mock(return_value=_ckan(recorded))
    _listed_groups(fixture_json("ckan_group_list_namen"))

    result = await zurich_catalog_stats()

    asked = json.loads(route.calls.last.request.url.params["facet.field"])
    assert "license_id" in asked
    items = recorded["search_facets"]["license_id"]["items"]
    cc0 = next(i["count"] for i in items if i["name"] == "cc-zero")
    other = recorded["count"] - cc0
    assert other > 0, "Vorbedingung: Die Aufzeichnung enthält Datensätze ohne CC0"
    for item in items:
        assert f"- **{item['display_name']}** (`{item['name']}`): {item['count']}" in result
    assert f"{other} von {recorded['count']} Datensätzen stehen nicht unter CC0" in result
    assert "`zurich_get_dataset`" in result
    assert "Open by Default" not in result


@respx.mock
async def test_catalog_stats_says_all_cc0_only_when_the_counts_show_it():
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 5,
                "search_facets": {
                    "license_id": {
                        "items": [
                            {
                                "name": "cc-zero",
                                "display_name": "Creative Commons CCZero",
                                "count": 5,
                            }
                        ]
                    }
                },
            }
        )
    )

    result = await zurich_catalog_stats()

    assert "Alle 5 Datensätze stehen unter CC0." in result
    assert "nicht unter CC0" not in result


@respx.mock
async def test_catalog_stats_without_licence_facet_claims_no_licence():
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 5,
                "search_facets": {
                    "groups": {
                        "items": [{"name": "bildung", "display_name": "Bildung", "count": 5}]
                    }
                },
            }
        )
    )
    _listed_groups(["bildung"])

    result = await zurich_catalog_stats()

    assert "Nicht ermittelt" in result
    assert "Daraus nicht auf CC0 schliessen" in result
    assert "stehen unter CC0" not in result
    assert "- **Bildung** (`bildung`): 5" in result


# Bis 0.8.4 fragte das Tool mit `facet.limit=15`, und die Quelle führt mehr
# Kategorien. Aufgezeichnet sind beide Antworten (20.12.2026): mit der Grenze
# kamen 15 von 21 Kategorien, ohne Bildung, Finanzen, Kriminalität und Preise.
_STATS_BY_LIMIT = {
    "-1": "ckan_katalog_statistik",
    "15": "ckan_katalog_statistik_limit15",
}


def _stats_source(request: httpx.Request) -> httpx.Response:
    """Antwortet wie die Quelle: mit der Aufzeichnung zur gesendeten Grenze."""
    limit = request.url.params.get("facet.limit")
    if limit not in _STATS_BY_LIMIT:
        pytest.fail(
            f"facet.limit={limit!r}: Dafür gibt es keine Aufzeichnung, aufgezeichnet "
            f"sind {sorted(_STATS_BY_LIMIT)}. Ohne den Parameter gilt CKANs Vorgabe "
            "von 50 Einträgen je Facette, eine Grenze, die das Tool nicht sieht."
        )
    return _ckan(fixture_json(_STATS_BY_LIMIT[limit]))


@respx.mock
async def test_catalog_stats_lists_every_category_the_source_has():
    respx.get(_SEARCH).mock(side_effect=_stats_source)
    _listed_groups(fixture_json("ckan_group_list_namen"))
    full = fixture_json("ckan_katalog_statistik")["search_facets"]["groups"]["items"]
    capped = fixture_json("ckan_katalog_statistik_limit15")["search_facets"]["groups"]["items"]
    assert len(capped) < len(full), "Vorbedingung: Die Grenze von 0.8.4 schnitt Kategorien ab"

    result = await zurich_catalog_stats()

    # Mit Kennung: Die Aufzeichnung führt «Bevölkerung» und «Mobilität» je
    # zweimal, unter verschiedenen Kennungen und mit verschiedenen Zahlen.
    for item in full:
        assert f"- **{item['display_name']}** (`{item['name']}`): {item['count']}" in result


# Die Facette zählt auch Kategorien, die die Quelle nicht in ihrer
# Kategorienliste führt. Aufgezeichnet am 20.12.2026: `bevoelkerung` und
# `mobilitaet`, je ein zweites «Bevölkerung» und «Mobilität» neben den
# öffentlichen `bevolkerung` und `mobilitat`.
_HIDDEN = " – nicht öffentlich geführt"


@respx.mock
async def test_catalog_stats_marks_categories_the_source_does_not_list():
    recorded = fixture_json("ckan_katalog_statistik")
    listed = fixture_json("ckan_group_list_namen")
    respx.get(_SEARCH).mock(return_value=_ckan(recorded))
    route = _listed_groups(listed)
    items = recorded["search_facets"]["groups"]["items"]
    hidden = [i for i in items if i["name"] not in listed]
    assert hidden, "Vorbedingung: Die Aufzeichnung zählt Kategorien ausserhalb der Liste"

    result = await zurich_catalog_stats()

    assert "limit" in route.calls.last.request.url.params
    for item in items:
        line = f"- **{item['display_name']}** (`{item['name']}`): {item['count']}"
        if item in hidden:
            assert f"{line}{_HIDDEN}\n" in result
        else:
            assert f"{line}\n" in result
    note = next(line for line in result.splitlines() if line.startswith("Nicht öffentlich"))
    named = note.split(".")[0].removeprefix("Nicht öffentlich geführt: ")
    assert set(named.split(", ")) == {f"`{i['name']}`" for i in hidden}
    example = note.split('`query="groups:')[1].split('"')[0]
    assert example in {i["name"] for i in hidden}


@pytest.mark.parametrize(
    "answer",
    [httpx.Response(500), _ckan({"bildung": 5})],
    ids=["http-500", "keine-liste"],
)
@respx.mock
async def test_catalog_stats_says_when_it_could_not_check_the_category_list(answer):
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 5,
                "search_facets": {
                    "groups": {
                        "items": [{"name": "bildung", "display_name": "Bildung", "count": 5}]
                    }
                },
            }
        )
    )
    respx.get(_GROUP_LIST).mock(return_value=answer)

    result = await zurich_catalog_stats()

    assert "**Gesamtzahl Datensätze**: 5" in result
    assert "- **Bildung** (`bildung`): 5\n" in result
    assert "nicht öffentlich geführt" not in result
    assert "liess sich nicht prüfen" in result


# ─── find_school_data ────────────────────────────────────────────────────────


@respx.mock
async def test_find_school_data_groups_by_author():
    # Every search term hits package_search; one Schulamt dataset + one other.
    respx.get(f"{CKAN_API_URL}/package_search").mock(
        return_value=_ckan(
            {
                "count": 2,
                "results": [
                    {
                        "name": "ssd_schulanlagen",
                        "title": "Schulanlagen",
                        "author": "Schulamt der Stadt Zürich",
                    },
                    {
                        "name": "stat_bevoelkerung",
                        "title": "Bevölkerung",
                        "author": "Statistik Stadt Zürich",
                    },
                ],
            }
        )
    )

    result = await zurich_find_school_data(FindSchoolDataInput())

    assert "## Schulrelevante Datensätze" in result
    # Schulamt author → dedicated section; deduped across the many term queries.
    assert "### Vom Schulamt / SSD" in result
    assert "Schulanlagen" in result
    assert "### Weitere relevante Datensätze" in result
    assert "Bevölkerung" in result


@respx.mock
async def test_find_school_data_with_topic():
    respx.get(f"{CKAN_API_URL}/package_search").mock(
        return_value=_ckan({"count": 0, "results": []})
    )

    result = await zurich_find_school_data(FindSchoolDataInput(topic="Musikschule"))

    assert "## Schulrelevante Datensätze" in result
    assert "**0 Treffer**" in result


# ─── search: sort + filter_group params (coverage) ───────────────────────────


@respx.mock
async def test_search_passes_sort_and_filter_group():
    route = respx.get(_SEARCH).mock(return_value=_ckan({"count": 0, "results": []}))

    await zurich_search_datasets(
        SearchDatasetsInput(query="x", sort="title asc", filter_group="bildung")
    )

    params = dict(route.calls[0].request.url.params)
    assert params["sort"] == "title asc"
    assert params["fq"] == "groups:bildung"


# ─── error paths (handle_api_error branches) ─────────────────────────────────


@respx.mock
async def test_get_dataset_error_path():
    respx.get(f"{CKAN_API_URL}/package_show").mock(return_value=httpx.Response(500))

    result = await zurich_get_dataset(GetDatasetInput(dataset_id="x"))

    assert result.is_error is True
    assert "Fehler bei Datensatz-Details" in result.content[0].text


def test_dataset_id_is_written_in_lowercase():
    assert GetDatasetInput(dataset_id=" SSD_Schulferien ").dataset_id == "ssd_schulferien"


@respx.mock
async def test_get_dataset_sends_a_capitalised_name_in_lowercase():
    """Gross geschrieben kennt CKAN den Datensatz nicht (datensatz_grossgeschrieben:
    404). Die Route antwortet nur auf den klein geschriebenen Namen, mit dem
    aufgezeichneten Katalogeintrag."""
    rec = fixture_json("ckan_nicht_gefunden")
    upper = rec["datensatz_grossgeschrieben"]["parameter"]["id"]
    route = respx.get(f"{CKAN_API_URL}/package_show", params={"id": upper.lower()}).mock(
        return_value=httpx.Response(rec["katalog"]["status"], json=rec["katalog"]["body"])
    )

    result = await zurich_get_dataset(GetDatasetInput(dataset_id=upper))

    assert route.called
    assert result.is_error is not True, result.content[0].text
    assert result.structured_content["dataset"]["id"] == upper.lower()


@respx.mock
async def test_get_dataset_404_explains_a_resource_id():
    """Die aufgezeichnete Antwort (ckan_nicht_gefunden.json), wenn statt des
    Datensatznamens eine Ressourcen-ID kommt — naheliegend, weil dieselben
    Tools beide Sorten ID ausgeben. CKAN sagt nur «Nicht gefunden»."""
    recorded = fixture_json("ckan_nicht_gefunden")["datensatz_mit_ressourcen_id"]
    respx.get(f"{CKAN_API_URL}/package_show").mock(
        return_value=httpx.Response(recorded["status"], json=recorded["body"])
    )

    result = await zurich_get_dataset(GetDatasetInput(dataset_id=recorded["parameter"]["id"]))

    text = result.content[0].text
    assert result.is_error is True
    assert text.startswith(
        "Fehler bei Datensatz-Details: HTTP 404 von data.stadt-zuerich.ch: «Nicht gefunden». "
    )
    assert "zurich_search_datasets liefert sie" in text
    assert "Eine Ressourcen-ID bezeichnet eine Datei in einem Datensatz" in text


@respx.mock
async def test_list_categories_error_path():
    respx.get(f"{CKAN_API_URL}/group_list").mock(return_value=httpx.Response(500))

    result = await zurich_list_categories(ListGroupInput())

    assert "Fehler bei Kategorien" in result


@respx.mock
async def test_list_tags_error_path():
    respx.get(f"{CKAN_API_URL}/tag_list").mock(return_value=httpx.Response(500))

    result = await zurich_list_tags(TagSearchInput(query="x"))

    assert "Fehler bei Tag-Suche" in result


@respx.mock
async def test_catalog_stats_error_path():
    respx.get(_SEARCH).mock(return_value=httpx.Response(500))

    result = await zurich_catalog_stats()

    assert "Fehler bei Katalog-Statistiken" in result


@respx.mock
async def test_find_school_data_error_path():
    respx.get(_SEARCH).mock(return_value=httpx.Response(500))

    result = await zurich_find_school_data(FindSchoolDataInput())

    assert "Fehler bei Schuldaten-Suche" in result


# ─── catalog_stats: facets returned as lists (legacy shape) ──────────────────


@respx.mock
async def test_catalog_stats_facets_as_lists():
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 10,
                # Legacy `facets` (not `search_facets`) with list values.
                "facets": {
                    "groups": [{"name": "bildung", "count": 5}],
                    "res_format": [{"name": "CSV", "count": 8}],
                },
            }
        )
    )
    _listed_groups(["bildung"])

    result = await zurich_catalog_stats()

    assert "- **bildung** (`bildung`): 5" in result
    assert "**CSV**: 8" in result


# ─── analyze: empty, structure off, datastore failure, >15 fields, error ─────


@respx.mock
async def test_analyze_empty():
    respx.get(_SEARCH).mock(return_value=_ckan({"count": 0, "results": []}))

    result = await zurich_analyze_datasets(AnalyzeDatasetInput(query="zzz"))

    assert "Keine Datensätze gefunden" in result.content[0].text
    assert result.structured_content["total"] == 0


@respx.mock
async def test_analyze_without_structure():
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 1,
                "results": [{"name": "ds", "title": "DS", "resources": []}],
            }
        )
    )

    result = await zurich_analyze_datasets(AnalyzeDatasetInput(query="x", include_structure=False))

    assert result.structured_content["datasets"][0]["fields"] is None


@respx.mock
async def test_analyze_datastore_failure_is_tolerated():
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 1,
                "results": [
                    {
                        "name": "ds",
                        "title": "DS",
                        "resources": [
                            {"id": "r1", "name": "R", "format": "CSV", "datastore_active": True}
                        ],
                    }
                ],
            }
        )
    )
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))

    result = await zurich_analyze_datasets(AnalyzeDatasetInput(query="x"))

    # datastore_search failing → field info simply absent, tool still succeeds.
    assert result.structured_content["datasets"][0]["datastore_records"] is None


@respx.mock
async def test_analyze_truncates_long_field_list():
    fields = [{"id": "_id", "type": "int"}] + [{"id": f"f{i}", "type": "text"} for i in range(17)]
    respx.get(_SEARCH).mock(
        return_value=_ckan(
            {
                "count": 1,
                "results": [
                    {
                        "name": "ds",
                        "title": "DS",
                        "resources": [
                            {"id": "r1", "name": "R", "format": "CSV", "datastore_active": True}
                        ],
                    }
                ],
            }
        )
    )
    respx.get(_DATASTORE).mock(return_value=_ckan({"fields": fields, "total": 1}))

    result = await zurich_analyze_datasets(AnalyzeDatasetInput(query="x"))

    # 17 non-_id fields → markdown notes the 2 beyond the first 15.
    assert "und 2 weitere" in result.content[0].text


@respx.mock
async def test_analyze_error_path():
    respx.get(_SEARCH).mock(return_value=httpx.Response(500))

    result = await zurich_analyze_datasets(AnalyzeDatasetInput(query="x"))

    assert result.is_error is True
    assert "Fehler bei Datensatz-Analyse" in result.content[0].text


# ─── Aufgezeichnete Fixtures ─────────────────────────────────────────────────


@respx.mock
async def test_list_categories_against_the_recorded_catalogue():
    """Die Kategorienliste gegen die echte Antwort, nicht gegen zwei Handeintraege.

    Vorher standen hier zwei erfundene Gruppen mit runden Zahlen. Die echte
    Antwort traegt alle Kategorien der Stadt Zuerich; Herkunft und Datum stehen
    in tests/fixtures/PROVENANCE.md.
    """
    groups = fixture_json("ckan_group_list")
    respx.get(f"{CKAN_API_URL}/group_list").mock(return_value=_ckan(groups))

    result = await zurich_list_categories(ListGroupInput())

    assert "## Datenkategorien der Stadt Zürich" in result
    # Aus der Fixture abgeleitet statt hingeschrieben: eine feste Zeile waere
    # beim naechsten Aufzeichnen falsch, ohne dass sich etwas Geprueftes
    # geaendert haette.
    first = groups[0]
    assert f"**{first['title']}** (`{first['name']}`)" in result


async def test_ckan_returns_ten_rows_when_the_parameter_is_omitted():
    """Regel 1, am Gruendungsfall dieses Skills — und hier gemessen.

    CKANs `package_search` liefert ohne `rows` genau 10 Treffer, unabhaengig
    davon, wie viele es gibt. Aufgezeichnet am 2026-08-07: `q=verkehr` meldet
    **count 102** und liefert **10** Ergebnisse.

    Der Server sendet `rows` an jeder Aufrufstelle explizit — diese Zusicherung
    haelt fest, *warum* das noetig ist. Faellt der Beleg eines Tages weg, weil
    CKAN sein Verhalten aendert, ist das eine Information und kein Fehlalarm:
    dann sagt der rote Test, dass die Begruendung nachgefuehrt gehoert.
    """
    measured = fixture_json("ckan_package_search_no_rows")
    assert measured["returned"] < measured["count"], (
        f"Ohne `rows` kamen {measured['returned']} von {measured['count']} "
        "Treffern — der Default liefert also keine Teilmenge mehr. "
        "Neu aufzeichnen und die Begruendung in den Tools pruefen."
    )
    assert measured["returned"] == 10, (
        f"CKAN-Default ist nicht mehr 10, sondern {measured['returned']}"
    )
