"""respx-backed unit tests for tools/realtime.py (audit M-7 continuation).

Covers the ParkenDD JSON source and the CKAN DataStore-backed tools
(weather, air, water, pedestrian, VBZ) end-to-end without network access.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp import resolver
from zurich_opendata_mcp.config import (
    AIR_QUALITY_DATASET_SLUG,
    AIR_QUALITY_RESOURCE_ID,
    CKAN_API_URL,
    CKAN_BASE_URL,
    METEO_DATASET_SLUG,
    METEO_RESOURCE_ID,
    PARKENDD_URL,
    PEDESTRIAN_DATASET_SLUG,
    PEDESTRIAN_RESOURCE_ID,
    VBZ_HALTESTELLEN_ID,
    WATER_MYTHENQUAI_ID,
    WATER_RELOAD_RETRIES,
    WATER_RELOAD_RETRY_INTERVAL,
    WATER_TIEFENBRUNNEN_ID,
    WATER_TOTAL_BUDGET,
)
from zurich_opendata_mcp.tools import realtime
from zurich_opendata_mcp.tools.realtime import (
    PEDESTRIAN_ROWS_PER_HOUR_MAX,
    AirQualityInput,
    ParkingLiveInput,
    PedestrianInput,
    VBZPassengersInput,
    WaterWeatherInput,
    WeatherLiveInput,
    zurich_air_quality,
    zurich_parking_live,
    zurich_pedestrian_traffic,
    zurich_vbz_passengers,
    zurich_water_weather,
    zurich_weather_live,
)

_DATASTORE = f"{CKAN_API_URL}/datastore_search"
_PACKAGE_SHOW = f"{CKAN_API_URL}/package_show"


def _ckan(result: dict) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "result": result})


@pytest.fixture(autouse=True)
def _seed_resolver_cache():
    """Pin the yearly UGZ resource IDs so the weather/air tests exercise only
    the datastore round-trip. Resolver behaviour (package_show lookup, year
    picking, fallback) is covered in test_resolver.py."""
    deadline = time.monotonic() + 3600
    resolver._cache[METEO_DATASET_SLUG] = (METEO_RESOURCE_ID, deadline)
    resolver._cache[AIR_QUALITY_DATASET_SLUG] = (AIR_QUALITY_RESOURCE_ID, deadline)
    yield
    resolver.clear_cache()


# ─── http_get_json query-string preservation (regression) ────────────────────


@respx.mock
async def test_http_get_json_preserves_url_query_string():
    """Regression: passing an empty dict to httpx replaces the query string,
    which silently dropped query params baked into the URL (e.g. the tourism
    client's `?id=<category>`). `http_get_json` must leave them intact."""
    from zurich_opendata_mcp.http_client import http_get_json

    route = respx.get("https://example.test/data").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    await http_get_json("https://example.test/data?id=166")

    assert dict(route.calls[0].request.url.params) == {"id": "166"}


# ─── ParkenDD parking ────────────────────────────────────────────────────────


@respx.mock
async def test_parking_live_renders_table_sorted():
    respx.get(PARKENDD_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "last_updated": "2026-06-27T10:00:00",
                "lots": [
                    {"name": "Urania", "free": 50, "total": 100, "state": "open"},
                    {"name": "Akku", "free": 0, "total": 200, "state": "closed"},
                ],
            },
        )
    )

    result = await zurich_parking_live()

    assert "## Parkplatzbelegung Zürich" in result
    assert "2026-06-27T10:00:00" in result
    # Sorted alphabetically: Akku before Urania.
    assert result.index("Akku") < result.index("Urania")
    # 50/100 free → 50% occupied; open → green icon.
    assert "| Urania | 50 | 100 | 50% | 🟢 open |" in result
    assert "| Akku | 0 | 200 | 100% | 🔴 closed |" in result
    assert "**Gesamt**: 2 Parkhäuser" in result


@respx.mock
async def test_parking_live_http_error():
    respx.get(PARKENDD_URL).mock(return_value=httpx.Response(503))

    result = await zurich_parking_live()

    assert "Fehler bei Parkplatz-Daten" in result


# ─── Weather (DataStore) ─────────────────────────────────────────────────────


@respx.mock
async def test_weather_live_groups_and_labels():
    route = respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 2,
                "records": [
                    {
                        "Datum": "2026-06-27T09:00",
                        "Standort": "Zch_Stampfenbachstrasse",
                        "Parameter": "T",
                        "Wert": 21.4,
                        "Status": "provisorisch",
                    }
                ],
            }
        )
    )

    result = await zurich_weather_live(
        WeatherLiveInput(station="Zch_Stampfenbachstrasse", parameter="T", limit=5)
    )

    # Correct resource and filters reached the wire.
    sent = route.calls[0].request.url
    assert METEO_RESOURCE_ID in str(sent)
    assert json.loads(dict(sent.params)["filters"]) == {
        "Standort": "Zch_Stampfenbachstrasse",
        "Parameter": "T",
    }
    # Human-readable parameter label + unit; 'provisorisch' status is hidden.
    assert "🌡️ Temperatur" in result
    assert "21.4 °C" in result
    assert "⚠️" not in result


@respx.mock
async def test_weather_live_queries_resolved_yearly_resource():
    """End-to-end wiring: the datastore call uses the resource ID resolved
    from package_show, not the pinned fallback constant."""
    resolver.clear_cache()  # bypass the seeded cache from the autouse fixture
    respx.get(f"{CKAN_API_URL}/package_show").mock(
        return_value=_ckan(
            {
                "resources": [
                    # Years in the past on purpose: the test must not depend
                    # on the wall-clock year, so the newest one wins.
                    {
                        "id": "meteo-2020",
                        "name": "ugz_ogd_meteo_h1_2020.csv",
                        "datastore_active": True,
                    },
                    {
                        "id": "meteo-2021",
                        "name": "ugz_ogd_meteo_h1_2021.csv",
                        "datastore_active": True,
                    },
                ]
            }
        )
    )
    route = respx.get(_DATASTORE).mock(return_value=_ckan({"total": 0, "records": []}))

    await zurich_weather_live(WeatherLiveInput())

    assert dict(route.calls[0].request.url.params)["resource_id"] == "meteo-2021"


@respx.mock
async def test_weather_live_empty():
    respx.get(_DATASTORE).mock(return_value=_ckan({"total": 0, "records": []}))

    result = await zurich_weather_live(WeatherLiveInput())

    assert "Keine Wetterdaten" in result


# ─── Air quality (DataStore) ─────────────────────────────────────────────────


@respx.mock
async def test_air_quality_groups_by_station():
    route = respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "records": [
                    {
                        "Datum": "2026-06-27T09:00",
                        "Standort": "Zch_Rosengartenstrasse",
                        "Parameter": "NO2",
                        "Wert": 18,
                        "Einheit": "µg/m³",
                    }
                ],
            }
        )
    )

    result = await zurich_air_quality(AirQualityInput(limit=10))

    assert AIR_QUALITY_RESOURCE_ID in str(route.calls[0].request.url)
    assert "## 🌬️ Luftqualität Zürich" in result
    assert "**Zch_Rosengartenstrasse**: NO2=18 µg/m³" in result


# ─── Water weather (DataStore) ───────────────────────────────────────────────


@respx.mock
async def test_water_weather_none_becomes_dash():
    route = respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "records": [
                    {
                        "timestamp_cet": "2026-06-27 11:00",
                        "water_temperature": 22.1,
                        "air_temperature": None,
                    }
                ],
            }
        )
    )

    result = await zurich_water_weather(WaterWeatherInput(station="tiefenbrunnen", limit=2))

    assert WATER_TIEFENBRUNNEN_ID in str(route.calls[0].request.url)
    assert "Zürichsee Wetterstation Tiefenbrunnen" in result
    assert "**Wassertemperatur**: 22.1 °C" in result
    # Missing value renders as an en-dash placeholder, not "None".
    assert "**Lufttemperatur**: –" in result
    assert "None" not in result


# ─── Pedestrian (DataStore) ──────────────────────────────────────────────────


@respx.mock
async def test_pedestrian_traffic_table():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "records": [
                    {
                        "timestamp": "2026-06-27T08:00:00",
                        "location_name": "Bahnhofstrasse Mitte",
                        "pedestrians_count": 1234,
                        "temperature": 19,
                        "weather_condition": "sunny",
                    }
                ],
            }
        )
    )

    respx.get(_PACKAGE_SHOW).mock(return_value=_ckan(fixture_json("ckan_fussgaenger_datensatz")))

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=5))

    assert "Passantenfrequenzen Bahnhofstrasse" in result
    assert "Bahnhofstrasse Mitte" in result
    assert "1234" in result
    assert "19°C" in result


# ─── VBZ passengers (DataStore) ──────────────────────────────────────────────


@respx.mock
async def test_vbz_passengers_json_block_and_fields():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "fields": [
                    {"id": "_id", "type": "int"},
                    {"id": "Linienname", "type": "text"},
                    {"id": "Einsteiger", "type": "int"},
                ],
                "records": [{"_id": 1, "Linienname": "4", "Einsteiger": 999}],
            }
        )
    )

    result = await zurich_vbz_passengers(VBZPassengersInput(limit=20))

    assert "## 🚊 VBZ Fahrgastzahlen" in result
    # _id is filtered out of the advertised field list.
    assert "**Felder**: Linienname, Einsteiger" in result
    assert "```json" in result
    assert '"Linienname": "4"' in result


# ─── Coverage: empty + error + filter branches ───────────────────────────────


@respx.mock
async def test_weather_error_path():
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))
    result = await zurich_weather_live(WeatherLiveInput())
    assert "Fehler bei Wetterdaten" in result


@respx.mock
async def test_air_quality_filters_and_empty():
    route = respx.get(_DATASTORE).mock(return_value=_ckan({"total": 0, "records": []}))
    result = await zurich_air_quality(
        AirQualityInput(station="Zch_Rosengartenstrasse", parameter="NO2")
    )
    # station+parameter populate the filters payload.
    sent = dict(route.calls[0].request.url.params)
    assert '"Standort": "Zch_Rosengartenstrasse"' in sent["filters"]
    assert '"Parameter": "NO2"' in sent["filters"]
    assert "Keine Luftqualitätsdaten gefunden." == result


@respx.mock
async def test_air_quality_error_path():
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))
    result = await zurich_air_quality(AirQualityInput())
    assert "Fehler bei Luftqualität" in result


# ─── Water weather: the reload window ───────────────────────────────────────
#
# Recorded 16.12.2026 by scripts/record_reload_window.py, see
# tests/fixtures/PROVENANCE_neuimport.md: what the source returns before,
# during and after a reload, asked exactly as the tool asks.

_RELOAD = fixture_json("ckan_wasser_neuimport")
_STATION_IDS = {"tiefenbrunnen": WATER_TIEFENBRUNNEN_ID, "mythenquai": WATER_MYTHENQUAI_ID}


def _recorded(station: str, which: str) -> httpx.Response:
    entry = _RELOAD["stationen"][station][which]
    return httpx.Response(entry["status"], json=entry["body"])


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    """Record the pauses the water tool takes between asking again.

    Its clock moves by the pauses alone, so requests cost nothing here. The
    two tests on slow requests below bring their own time.
    """
    taken: list[float] = []

    async def _record(seconds: float) -> None:
        taken.append(seconds)

    monkeypatch.setattr(realtime, "_sleep", _record)
    monkeypatch.setattr(realtime, "_monotonic", lambda: sum(taken))
    return taken


def test_the_recording_shows_an_empty_table_reported_as_success():
    """The premise, from the source itself: 200, success, no rows, total 0."""
    for station in _STATION_IDS:
        rec = _RELOAD["stationen"][station]
        assert rec["leer"]["status"] == 200
        assert rec["leer"]["body"]["success"] is True
        assert rec["leer"]["body"]["result"]["records"] == []
        assert rec["leer"]["body"]["result"]["total"] == 0
        assert rec["nachher"]["body"]["result"]["total"] > 1_000_000


def _seconds(start: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def test_the_retries_outlast_the_recorded_window_and_the_client_waits_for_them():
    """The budget is tied to the recording, not to a number someone remembered.

    The window's upper bound is the time from the last full answer before it to
    the first full one after. The retries must outlast it, and the whole wait
    must stay clear of the 60 s after which the TypeScript MCP SDK cancels a
    request by default, with 10 s left for the requests themselves.
    """
    waited = WATER_RELOAD_RETRIES * WATER_RELOAD_RETRY_INTERVAL
    windows = {
        station: _seconds(rec["vorher"]["zeit"], rec["nachher"]["zeit"])
        for station, rec in _RELOAD["stationen"].items()
    }
    assert max(windows.values()) > 20  # the recording holds a real window
    assert waited > max(windows.values())
    assert waited <= 60 - 10


@pytest.mark.parametrize("station", ["tiefenbrunnen", "mythenquai"])
@respx.mock
async def test_the_reload_window_is_asked_again_not_reported_as_no_data(station, sleeps):
    route = respx.get(_DATASTORE).mock(
        side_effect=[_recorded(station, "leer"), _recorded(station, "nachher")]
    )

    result = await zurich_water_weather(WaterWeatherInput(station=station))

    assert route.call_count == 2
    assert sleeps == [WATER_RELOAD_RETRY_INTERVAL]
    assert all(_STATION_IDS[station] in str(c.request.url) for c in route.calls)
    newest = _RELOAD["stationen"][station]["nachher"]["body"]["result"]["records"][0]
    assert f"### {newest['timestamp_cet']}" in result
    assert "leere Messreihe" not in result
    assert "Keine Daten" not in result


@respx.mock
async def test_a_full_table_is_not_asked_twice(sleeps):
    route = respx.get(_DATASTORE).mock(return_value=_recorded("tiefenbrunnen", "nachher"))

    await zurich_water_weather(WaterWeatherInput())

    assert route.call_count == 1
    assert sleeps == []


@respx.mock
async def test_a_table_that_stays_empty_is_not_reported_as_no_data(sleeps):
    route = respx.get(_DATASTORE).mock(return_value=_recorded("mythenquai", "leer"))

    result = await zurich_water_weather(WaterWeatherInput(station="mythenquai"))

    assert route.call_count == WATER_RELOAD_RETRIES + 1
    assert sleeps == [WATER_RELOAD_RETRY_INTERVAL] * WATER_RELOAD_RETRIES
    assert result == (
        "Die Quelle lieferte für Station Mythenquai eine leere Messreihe "
        "(10-mal abgefragt, über 45 s). "
        "Das ist keine Auskunft über die Messwerte: Daraus nicht schliessen, "
        "dass es keine gibt, und keine Werte an ihrer Stelle angeben."
    )
    assert "Keine Daten" not in result


@respx.mock
async def test_slow_empty_answers_stop_before_the_client_gives_up(monkeypatch):
    """Requests count against the budget, not only the pauses.

    Ten empty answers of two seconds each plus nine pauses of five are 65 s,
    past the 60 s after which the client cancels (Codex, PR #156).
    """
    now = 0.0

    async def _pause(seconds: float) -> None:
        nonlocal now
        now += seconds

    def _slow(_request: httpx.Request) -> httpx.Response:
        nonlocal now
        now += 2.0
        return _recorded("mythenquai", "leer")

    monkeypatch.setattr(realtime, "_sleep", _pause)
    monkeypatch.setattr(realtime, "_monotonic", lambda: now)
    route = respx.get(_DATASTORE).mock(side_effect=_slow)

    result = await zurich_water_weather(WaterWeatherInput(station="mythenquai"))

    assert now <= WATER_TOTAL_BUDGET < 60
    assert route.call_count == 8
    assert "(8-mal abgefragt, über 51 s)" in result


@respx.mock
async def test_a_hanging_request_is_cut_at_the_budget_in_real_time(monkeypatch):
    """The clock is real here: a request that hangs must not outlive the budget."""
    monkeypatch.setattr(realtime, "WATER_TOTAL_BUDGET", 0.3)
    monkeypatch.setattr(realtime, "WATER_RELOAD_RETRY_INTERVAL", 0.0)
    calls = 0

    async def _then_hang(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls > 1:
            await asyncio.sleep(5)
        return _recorded("mythenquai", "leer")

    respx.get(_DATASTORE).mock(side_effect=_then_hang)

    started = time.monotonic()
    result = await zurich_water_weather(WaterWeatherInput(station="mythenquai"))

    assert time.monotonic() - started < 2
    assert calls == 2
    # The unanswered request does not count as an empty answer.
    assert "eine leere Messreihe (1-mal abgefragt" in result


@respx.mock
async def test_a_source_that_does_not_answer_is_not_called_empty(monkeypatch, sleeps):
    """`fetch_with_retry` ends in a TimeoutError too; that one is an outage."""
    respx.get(_DATASTORE).mock(
        side_effect=[
            _recorded("mythenquai", "leer"),
            *[httpx.ConnectTimeout("")] * 4,
        ]
    )

    result = await zurich_water_weather(WaterWeatherInput(station="mythenquai"))

    assert "Fehler bei Wasserwetter" in result
    assert "leere Messreihe" not in result


@respx.mock
async def test_an_empty_table_in_json_mode_still_answers_json(sleeps):
    respx.get(_DATASTORE).mock(return_value=_recorded("tiefenbrunnen", "leer"))

    payload = json.loads(await zurich_water_weather(WaterWeatherInput(format="json")))

    assert payload["station"] == "Tiefenbrunnen"
    assert payload["count"] == 0
    assert payload["measurements"] == []
    assert payload["hint"].startswith("Die Quelle lieferte für Station Tiefenbrunnen")
    assert "keine Auskunft über die Messwerte" in payload["hint"]


@respx.mock
async def test_water_error_path_during_a_retry_is_reported_as_error(sleeps):
    respx.get(_DATASTORE).mock(
        side_effect=[_recorded("tiefenbrunnen", "leer"), httpx.Response(500)]
    )
    result = await zurich_water_weather(WaterWeatherInput())
    assert "Fehler bei Wasserwetter" in result


# ─── Water weather: the age of the newest value ─────────────────────────────


def _freeze(monkeypatch, now: datetime) -> None:
    monkeypatch.setattr(realtime, "_utcnow", lambda: now)


def _naive_utc(raw: str) -> datetime:
    return datetime.fromisoformat(raw).replace(tzinfo=UTC)


@respx.mock
async def test_the_age_of_the_newest_value_is_stated(monkeypatch):
    body = _RELOAD["stationen"]["tiefenbrunnen"]["nachher"]["body"]
    newest = body["result"]["records"][0]
    # The recorded timestamp is naive (the import drops the offset): taken as UTC.
    _freeze(monkeypatch, _naive_utc(newest["timestamp_utc"]) + timedelta(minutes=64))
    respx.get(_DATASTORE).mock(return_value=httpx.Response(200, json=body))

    result = await zurich_water_weather(WaterWeatherInput())

    assert (
        f"**Stand:** neuester Messwert vor 64 Min. ({newest['timestamp_cet']} Ortszeit)" in result
    )
    assert "Bei Fragen nach dem aktuellen Wetter dieses Alter mitnennen." in result
    assert "nicht live" in result
    assert "alle 10 Min. aktualisiert" not in result


@respx.mock
async def test_the_age_in_json_mode(monkeypatch):
    body = _RELOAD["stationen"]["mythenquai"]["nachher"]["body"]
    newest = body["result"]["records"][0]
    _freeze(monkeypatch, _naive_utc(newest["timestamp_utc"]) + timedelta(minutes=97))
    respx.get(_DATASTORE).mock(return_value=httpx.Response(200, json=body))

    payload = json.loads(
        await zurich_water_weather(WaterWeatherInput(station="mythenquai", format="json"))
    )

    assert payload["newest_utc"] == newest["timestamp_utc"]
    assert payload["age_minutes"] == 97


@pytest.mark.parametrize(
    ("stamp", "now", "expected"),
    [
        # Past two hours the age reads in hours, not 125 minutes.
        ("2026-12-15T08:00:00", "2026-12-15T10:05:00+00:00", "vor 2 h 5 Min."),
        # An explicit offset is honoured, not overwritten with UTC.
        ("2026-12-15T11:00:00+01:00", "2026-12-15T10:30:00+00:00", "vor 30 Min."),
        # A timestamp ahead of the clock does not produce a negative age.
        ("2026-12-15T10:10:00", "2026-12-15T10:00:00+00:00", "vor 0 Min."),
    ],
)
@respx.mock
async def test_the_age_reads_correctly(monkeypatch, stamp, now, expected):
    _freeze(monkeypatch, datetime.fromisoformat(now))
    respx.get(_DATASTORE).mock(
        return_value=_ckan({"total": 1, "records": [{"timestamp_utc": stamp}]})
    )

    result = await zurich_water_weather(WaterWeatherInput())

    assert f"**Stand:** neuester Messwert {expected} (" in result


@respx.mock
async def test_without_local_time_the_stamp_is_labelled_utc(monkeypatch):
    _freeze(monkeypatch, datetime(2026, 12, 15, 10, 20, tzinfo=UTC))
    respx.get(_DATASTORE).mock(
        return_value=_ckan({"total": 1, "records": [{"timestamp_utc": "2026-12-15T10:00:00"}]})
    )

    result = await zurich_water_weather(WaterWeatherInput())

    # Not passed off as local time: the label says which clock it is.
    assert "**Stand:** neuester Messwert vor 20 Min. (2026-12-15T10:00:00 UTC)" in result


@respx.mock
async def test_an_unreadable_timestamp_says_the_age_is_unknown():
    respx.get(_DATASTORE).mock(
        return_value=_ckan({"total": 1, "records": [{"timestamp_cet": "gestern"}]})
    )

    result = await zurich_water_weather(WaterWeatherInput())
    payload = json.loads(await zurich_water_weather(WaterWeatherInput(format="json")))

    assert "**Stand:** Alter des neuesten Messwerts unbekannt." in result
    assert payload["age_minutes"] is None


def test_the_tool_no_longer_claims_real_time():
    doc = zurich_water_weather.__doc__ or ""
    assert "Echtzeit" not in doc
    assert "nicht live" in doc
    assert "Alter des neuesten Werts" in doc


@respx.mock
async def test_water_error_path():
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))
    result = await zurich_water_weather(WaterWeatherInput())
    assert "Fehler bei Wasserwetter" in result


@respx.mock
async def test_pedestrian_empty_and_error():
    route = respx.get(_DATASTORE).mock(return_value=_ckan({"total": 0, "records": []}))
    result = await zurich_pedestrian_traffic(PedestrianInput())
    assert "Keine Passantenfrequenz-Daten gefunden." == result
    # Ohne Zeitstempel gibt es keine Stunden, nach denen zu fragen wäre.
    assert route.call_count == 1


@respx.mock
async def test_pedestrian_error_path():
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))
    result = await zurich_pedestrian_traffic(PedestrianInput())
    assert "Fehler bei Passantenfrequenzen" in result


@respx.mock
async def test_vbz_query_and_pagination():
    route = respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 100,
                "fields": [{"id": "_id", "type": "int"}, {"id": "Linie", "type": "text"}],
                "records": [{"_id": 1, "Linie": "4"}],
            }
        )
    )
    result = await zurich_vbz_passengers(VBZPassengersInput(query="Paradeplatz", limit=20))
    # Full-text query reaches the wire; total>limit shows the pagination hint.
    assert dict(route.calls[0].request.url.params)["q"] == "Paradeplatz"
    assert "weitere Einträge verfügbar" in result


@respx.mock
async def test_vbz_empty_and_error():
    respx.get(_DATASTORE).mock(return_value=_ckan({"total": 0, "records": [], "fields": []}))
    empty = await zurich_vbz_passengers(VBZPassengersInput())
    assert "Keine VBZ-Fahrgastzahlen gefunden." == empty


@respx.mock
async def test_vbz_error_path():
    respx.get(_DATASTORE).mock(return_value=httpx.Response(500))
    result = await zurich_vbz_passengers(VBZPassengersInput())
    assert "Fehler bei VBZ-Fahrgastzahlen" in result


# ─── format="json" across the realtime family (F-5) ─────────────────────────


@respx.mock
async def test_parking_live_json_format():
    respx.get(PARKENDD_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "last_updated": "2026-06-27T10:00:00",
                "lots": [{"name": "Urania", "free": 50, "total": 100, "state": "open"}],
            },
        )
    )

    payload = json.loads(await zurich_parking_live(ParkingLiveInput(format="json")))

    assert payload["last_updated"] == "2026-06-27T10:00:00"
    assert payload["count"] == 1
    assert payload["lots"][0]["name"] == "Urania"


@respx.mock
async def test_weather_live_json_format_strips_internal_id():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 7,
                "records": [
                    {"_id": 1, "Datum": "2026-06-27T09:00", "Parameter": "T", "Wert": 21.4}
                ],
            }
        )
    )

    payload = json.loads(await zurich_weather_live(WeatherLiveInput(format="json")))

    assert payload["total"] == 7
    assert payload["count"] == 1
    assert payload["measurements"][0]["Wert"] == 21.4
    assert "_id" not in payload["measurements"][0]


@respx.mock
async def test_air_quality_json_format():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "records": [{"_id": 9, "Parameter": "NO2", "Wert": 18, "Einheit": "µg/m³"}],
            }
        )
    )

    payload = json.loads(await zurich_air_quality(AirQualityInput(format="json")))

    assert payload["measurements"] == [{"Parameter": "NO2", "Wert": 18, "Einheit": "µg/m³"}]


@respx.mock
async def test_water_weather_json_format():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "records": [{"timestamp_cet": "2026-06-27 11:00", "water_temperature": 22.1}],
            }
        )
    )

    payload = json.loads(
        await zurich_water_weather(WaterWeatherInput(station="mythenquai", format="json"))
    )

    assert payload["station"] == "Mythenquai"
    assert payload["measurements"][0]["water_temperature"] == 22.1


@respx.mock
async def test_pedestrian_json_format():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 3,
                "records": [
                    {
                        "_id": 4,
                        "timestamp": "2026-06-27T08:00:00Z",
                        "location_name": "Mitte",
                        "pedestrians_count": 1234,
                    }
                ],
            }
        )
    )

    respx.get(_PACKAGE_SHOW).mock(return_value=_ckan(fixture_json("ckan_fussgaenger_datensatz")))

    payload = json.loads(await zurich_pedestrian_traffic(PedestrianInput(format="json")))

    assert payload["total"] == 3
    assert payload["records"] == [
        {"timestamp": "2026-06-27T08:00:00Z", "location_name": "Mitte", "pedestrians_count": 1234}
    ]


# Bis 0.8.5 nannte das Tool keine Lizenz, nur «Daten: data.stadt-zuerich.ch»,
# und seine Beschreibung sprach von drei Standorten. Aufgezeichnet am
# 20.12.2026: Der Datensatz steht unter CC BY, die Messwerte kommen von vier
# Standorten.


# So viele Stunden umfasst die Aufzeichnung der Messwerte.
_RECORDED_HOURS = len(fixture_json("ckan_fussgaenger_messwerte")["filters"]["timestamp"])


def _pedestrian_source(
    dataset: httpx.Response | None = None,
    stamps: list[dict] | None = None,
    rows: list[dict] | None = None,
) -> respx.Route:
    """Die Quelle aus den Aufzeichnungen, mit ihrer Bedeutung von `limit` und `filters`.

    `limit` zählt Zeilen: Die Zeitstempel-Abfrage bekommt so viele Zeilen der
    Aufzeichnung, wie sie verlangt, neueste zuerst. Die Messwert-Abfrage
    bekommt die Zeilen der Stunden, die ihr Filter nennt, und `total` zählt
    alle davon, auch die, die das Limit abschneidet. Ohne Argumente gelten die
    Aufzeichnungen vom 20.12.2026.
    """
    stamp_answer = fixture_json("ckan_fussgaenger_zeitstempel")
    stamp_rows = stamp_answer["records"] if stamps is None else stamps
    row_rows = fixture_json("ckan_fussgaenger_messwerte")["records"] if rows is None else rows

    def answer(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        limit = int(params["limit"])
        if "filters" in params:
            wanted = json.loads(params["filters"])["timestamp"]
            hits = [r for r in row_rows if r["timestamp"] in wanted]
            return _ckan({"total": len(hits), "records": hits[:limit]})
        return _ckan({"total": stamp_answer["total"], "records": stamp_rows[:limit]})

    route = respx.get(_DATASTORE).mock(side_effect=answer)
    respx.get(_PACKAGE_SHOW).mock(
        return_value=dataset or _ckan(fixture_json("ckan_fussgaenger_datensatz"))
    )
    return route


@respx.mock
async def test_pedestrian_names_the_licence_the_source_reports():
    dataset = fixture_json("ckan_fussgaenger_datensatz")
    assert dataset["license_id"] == "cc-by", "Vorbedingung: Die Aufzeichnung ist CC BY"
    _pedestrian_source()

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))

    assert f"**Lizenz**: {dataset['license_title']} (`cc-by`)" in result
    assert f"Herausgeber: {dataset['author']}" in result
    assert f"{CKAN_BASE_URL}/dataset/{dataset['name']}" in result
    assert "Wer die Daten weitergibt oder veröffentlicht, muss die Quelle nennen." in result
    for record in fixture_json("ckan_fussgaenger_messwerte")["records"]:
        assert record["location_name"] in result


@respx.mock
async def test_pedestrian_json_carries_the_licence():
    dataset = fixture_json("ckan_fussgaenger_datensatz")
    _pedestrian_source()

    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    assert payload["dataset"] == dataset["name"]
    assert payload["license"]["id"] == dataset["license_id"]
    assert payload["license"]["title"] == dataset["license_title"]
    assert payload["license"]["author"] == dataset["author"]


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(500),
        _ckan({"name": PEDESTRIAN_DATASET_SLUG}),
        httpx.Response(200, json={"success": True, "result": ["keine", "Zuordnung"]}),
    ],
    ids=["http-500", "ohne-license_id", "keine-zuordnung"],
)
@respx.mock
async def test_pedestrian_without_licence_claims_none(answer):
    _pedestrian_source(answer)

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))
    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    assert "**Lizenz**: nicht ermittelt" in result
    assert "Daraus nicht auf CC0 schliessen" in result
    assert f"`zurich_get_dataset` mit `{PEDESTRIAN_DATASET_SLUG}`" in result
    assert "Lintheschergasse" in result
    assert payload["license"] is None


@pytest.mark.parametrize(
    ("licence_id", "present", "absent"),
    [
        ("cc-zero", None, ["Quelle nennen", "Nicht CC0"]),
        ("cc-by-sa", "Nicht CC0: Die Lizenz kann Bedingungen stellen", ["muss die Quelle"]),
    ],
)
@respx.mock
async def test_pedestrian_licence_conditions_follow_the_licence(licence_id, present, absent):
    _pedestrian_source(_ckan({"license_id": licence_id}))

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))

    url = f"{CKAN_BASE_URL}/dataset/{PEDESTRIAN_DATASET_SLUG}"
    assert f"**Lizenz**: {licence_id} (`{licence_id}`), {url}." in result
    if present:
        assert present in result
    for text in absent:
        assert text not in result


def test_pedestrian_description_names_every_recorded_location():
    description = " ".join((zurich_pedestrian_traffic.__doc__ or "").split())
    places = {r["location_name"] for r in fixture_json("ckan_fussgaenger_messwerte")["records"]}
    assert places, "Vorbedingung: Die Aufzeichnung enthält Standorte"

    missing = sorted(place for place in places if place not in description)

    assert not missing, f"Die Beschreibung nennt diese Standorte nicht: {missing}"


# Bis 0.8.5 ging `limit` unverändert an die Quelle, und dort zählt es Zeilen,
# nicht Stunden. Je Stunde gibt es eine Zeile pro Standort: Die Vorgabe von 24
# «Stundenwerten» lieferte sechs Stunden (gemessen am 20.12.2026).


@respx.mock
async def test_pedestrian_limit_counts_hours_not_rows():
    stamps = fixture_json("ckan_fussgaenger_zeitstempel")["records"]
    newest = sorted({r["timestamp"] for r in stamps}, reverse=True)[:_RECORDED_HOURS]
    recorded = fixture_json("ckan_fussgaenger_messwerte")["records"]
    assert len(recorded) > _RECORDED_HOURS, "Vorbedingung: mehrere Zeilen je Stunde"
    route = _pedestrian_source()

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))

    first, second = (call.request.url.params for call in route.calls)
    assert first["fields"] == "timestamp"
    assert int(first["limit"]) == _RECORDED_HOURS * PEDESTRIAN_ROWS_PER_HOUR_MAX
    assert json.loads(second["filters"]) == {"timestamp": newest}
    assert second["sort"] == "timestamp desc, location_name"
    for record in recorded:
        utc = record["timestamp"][:16].replace("T", " ")
        row = f"| {utc} | {record['location_name']} | "
        assert row in result, f"Zeile fehlt: {row}"
    assert f"*{_RECORDED_HOURS} Stunden, {len(recorded)} Messwerte; " in result
    assert "**Hinweis**" not in result


def test_pedestrian_default_keeps_the_rows_of_before():
    # Bis 0.8.5 lieferte die Vorgabe 24 Zeilen, an vier Standorten also sechs
    # Stunden. Eine Vorgabe von 24 Stunden wären 96 Zeilen, im JSON-Format rund
    # 155 kB (20.12.2026): mehr, als viele Clients von einem Tool annehmen.
    assert PedestrianInput().limit == 6


@respx.mock
async def test_pedestrian_json_counts_hours():
    recorded = fixture_json("ckan_fussgaenger_messwerte")["records"]
    _pedestrian_source()

    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    assert payload["hours"] == _RECORDED_HOURS
    assert payload["count"] == len(recorded)
    assert payload["total"] == fixture_json("ckan_fussgaenger_zeitstempel")["total"]
    assert payload["hint"] is None


@respx.mock
async def test_pedestrian_says_when_the_source_has_fewer_hours():
    # Die Quelle hat nur die Zeilen der zwei aufgezeichneten Stunden, etwa
    # während eines Neuimports. Verlangt sind drei.
    stamps = fixture_json("ckan_fussgaenger_zeitstempel")["records"]
    newest = sorted({r["timestamp"] for r in stamps}, reverse=True)[:_RECORDED_HOURS]
    _pedestrian_source(stamps=[r for r in stamps if r["timestamp"] in newest])

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS + 1))
    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS + 1, format="json"))
    )

    note = (
        f"Nur {_RECORDED_HOURS} von {_RECORDED_HOURS + 1} verlangten Stunden: "
        "Mehr Zeilen führt die Quelle im Moment nicht."
    )
    assert f"**Hinweis**: {note}" in result
    assert f"*{_RECORDED_HOURS} Stunden, " in result
    assert payload["hint"] == note
    assert payload["hours"] == _RECORDED_HOURS


@respx.mock
async def test_pedestrian_says_when_an_hour_has_more_rows_than_expected():
    # Erfunden, nicht gemessen: mehr Zeilen je Stunde, als das Tool abfragt.
    # Dann decken die Zeitstempel weniger Stunden ab, und die Antwort muss es
    # sagen, statt still weniger zu liefern.
    stamp = fixture_json("ckan_fussgaenger_zeitstempel")["records"][0]
    _pedestrian_source(stamps=[stamp] * (2 * PEDESTRIAN_ROWS_PER_HOUR_MAX))

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=2))

    assert "**Hinweis**: Nur 1 von 2 verlangten Stunden: Die Quelle führt mehr als " in result
    assert f'`resource_id="{PEDESTRIAN_RESOURCE_ID}"`' in result
    assert "Mehr Zeilen führt die Quelle im Moment nicht" not in result


@respx.mock
async def test_pedestrian_says_when_rows_are_cut():
    # Erfunden, nicht gemessen: Die neueste Stunde hat mehr Zeilen, als die
    # zweite Abfrage holt.
    stamps = fixture_json("ckan_fussgaenger_zeitstempel")["records"]
    newest = max(r["timestamp"] for r in stamps)
    hour = [
        r for r in fixture_json("ckan_fussgaenger_messwerte")["records"] if r["timestamp"] == newest
    ]
    rows = hour * PEDESTRIAN_ROWS_PER_HOUR_MAX
    _pedestrian_source(rows=rows)

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=1))

    shown = PEDESTRIAN_ROWS_PER_HOUR_MAX
    assert f"**Hinweis**: Gekürzt: {shown} von {len(rows)} Zeilen dieser Stunden." in result
    assert "Nur " not in result


# Bis 0.8.5 zeigte die Tabelle «2026-12-20T06:00» ohne das `Z` der Quelle, und
# der Kopf behauptete «stündlich aktualisiert». Gemessen am 20.12.2026: Die
# Zeitpunkte sind UTC, um 13:40 UTC war der neueste Wert 7 h 40 Min. alt, und
# die neuesten 32 Zeilen führt die Quelle als ungeprüft.


def _recorded_newest() -> str:
    newest = max(r["timestamp"] for r in fixture_json("ckan_fussgaenger_messwerte")["records"])
    assert newest.endswith("Z"), "Vorbedingung: Die Aufzeichnung trägt die Zeitzone"
    return newest


@respx.mock
async def test_pedestrian_states_utc_and_age(monkeypatch):
    newest = _recorded_newest()
    moment = datetime.strptime(newest, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    monkeypatch.setattr(realtime, "_utcnow", lambda: moment + timedelta(hours=7, minutes=40))
    _pedestrian_source()

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))
    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    utc = newest[:16].replace("T", " ")
    assert "stündlich aktualisiert" not in result
    assert "*hystreet.com Laserscanner – Zeitpunkte in UTC, nicht live*" in result
    assert f"**Stand:** neuester Messwert vor 7 h 40 Min. ({utc} UTC)." in result
    assert "| Zeitpunkt (UTC) | Standort |" in result
    assert f"| {utc} | " in result
    assert payload["newest_utc"] == newest
    assert payload["age_minutes"] == 7 * 60 + 40


@pytest.mark.parametrize(
    "change",
    [lambda ts: ts.removesuffix("Z"), lambda ts: f"Stunde {ts[11:13]}"],
    ids=["ohne-zeitzone", "unlesbar"],
)
@respx.mock
async def test_pedestrian_without_timezone_claims_no_utc(change):
    # Erfunden, nicht gemessen: dieselben Zeilen ohne lesbare Zeitzone. «UTC»
    # wäre dann eine Annahme.
    rows = [
        {**r, "timestamp": change(r["timestamp"])}
        for r in fixture_json("ckan_fussgaenger_messwerte")["records"]
    ]
    _pedestrian_source(stamps=[{"timestamp": r["timestamp"]} for r in rows], rows=rows)

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))
    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    newest = change(_recorded_newest())
    assert "**Stand:** Alter des neuesten Messwerts unbekannt" in result
    assert f"| {newest} (Zeitzone unbekannt) | " in result
    assert " UTC)." not in result
    assert payload["newest_utc"] is None
    assert payload["age_minutes"] is None


@pytest.mark.parametrize(
    "checked_hours", [0, 1, _RECORDED_HOURS], ids=["aufgezeichnet", "teils-geprueft", "geprueft"]
)
@respx.mock
async def test_pedestrian_counts_unverified_rows(checked_hours):
    rows = fixture_json("ckan_fussgaenger_messwerte")["records"]
    assert all(r["unverified"] == "True" for r in rows), "Vorbedingung: alles ungeprüft"
    checked = set(sorted({r["timestamp"] for r in rows})[:checked_hours])
    rows = [{**r, "unverified": "False"} if r["timestamp"] in checked else r for r in rows]
    _pedestrian_source(rows=rows)

    result = await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS))
    payload = json.loads(
        await zurich_pedestrian_traffic(PedestrianInput(limit=_RECORDED_HOURS, format="json"))
    )

    expected = sum(r["unverified"] == "True" for r in rows)
    line = (
        f"*Vorläufig: {expected} der {len(rows)} Messwerte führt die Quelle "
        "als ungeprüft (`unverified`).*"
    )
    if expected:
        assert line in result
    else:
        assert "Vorläufig" not in result
    assert payload["unverified"] == expected


def test_pedestrian_description_says_utc_and_not_live():
    description = " ".join((zurich_pedestrian_traffic.__doc__ or "").split())
    assert "Die Zeitpunkte sind in UTC; Zürich ist UTC+1, in der Sommerzeit UTC+2." in description
    assert "Die Werte sind nicht live" in description
    assert "dieses Alter mitnennen" in description


@respx.mock
async def test_vbz_json_format_includes_fields():
    respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {
                "total": 1,
                "fields": [{"id": "_id", "type": "int"}, {"id": "Linienname", "type": "text"}],
                "records": [{"_id": 1, "Linienname": "4"}],
            }
        )
    )

    payload = json.loads(await zurich_vbz_passengers(VBZPassengersInput(format="json")))

    assert payload["fields"] == ["Linienname"]
    assert payload["records"] == [{"Linienname": "4"}]


# ─── UGZ station/parameter Literals (F-7) ────────────────────────────────────

from typing import get_args  # noqa: E402

from pydantic import ValidationError  # noqa: E402

from zurich_opendata_mcp.config import (  # noqa: E402
    AIR_PARAMETERS,
    METEO_PARAMETERS,
    UGZ_STATIONS,
    AirParameter,
    MeteoParameter,
    UgzStation,
)


def test_ugz_literals_match_runtime_lists():
    assert list(get_args(UgzStation)) == UGZ_STATIONS
    assert list(get_args(MeteoParameter)) == METEO_PARAMETERS
    assert list(get_args(AirParameter)) == AIR_PARAMETERS


def test_invalid_station_and_parameter_rejected_upfront():
    # Previously documented-but-nonexistent values (Zch_Kaserne, SO2) used to
    # slip through and return "Keine Daten gefunden"; now Pydantic rejects
    # them before any HTTP call.
    with pytest.raises(ValidationError):
        WeatherLiveInput(station="Zch_Kaserne")
    with pytest.raises(ValidationError):
        WeatherLiveInput(parameter="XY")
    with pytest.raises(ValidationError):
        AirQualityInput(parameter="SO2")


@pytest.mark.live
async def test_live_ugz_literals_match_distinct_values():
    """Drift alarm: fails when the UGZ measurement network or parameter set
    changes, so the Literal types can be updated."""
    from zurich_opendata_mcp import resolver
    from zurich_opendata_mcp.config import (
        AIR_QUALITY_DATASET_SLUG,
        AIR_QUALITY_RESOURCE_PREFIX,
        METEO_DATASET_SLUG,
        METEO_RESOURCE_PREFIX,
    )
    from zurich_opendata_mcp.http_client import ckan_request

    async def distinct(resource_id: str, column: str) -> list[str]:
        result = await ckan_request(
            "datastore_search_sql",
            {"sql": f'SELECT DISTINCT "{column}" FROM "{resource_id}"'},
        )
        return sorted(rec[column] for rec in result["records"] if rec[column])

    meteo_id = await resolver.resolve_yearly_resource(
        METEO_DATASET_SLUG, METEO_RESOURCE_PREFIX, METEO_RESOURCE_ID
    )
    air_id = await resolver.resolve_yearly_resource(
        AIR_QUALITY_DATASET_SLUG, AIR_QUALITY_RESOURCE_PREFIX, AIR_QUALITY_RESOURCE_ID
    )

    assert await distinct(meteo_id, "Standort") == UGZ_STATIONS
    assert await distinct(meteo_id, "Parameter") == METEO_PARAMETERS
    assert await distinct(air_id, "Standort") == UGZ_STATIONS
    assert await distinct(air_id, "Parameter") == AIR_PARAMETERS


# ─── VBZ line/stop filters (previously dead parameters) ─────────────────────


@respx.mock
async def test_vbz_line_filter_reaches_the_wire():
    route = respx.get(_DATASTORE).mock(
        return_value=_ckan(
            {"total": 1, "fields": [], "records": [{"Linienname": "4", "Einsteiger": 9}]}
        )
    )

    result = await zurich_vbz_passengers(VBZPassengersInput(line="4", limit=5))

    sent = dict(route.calls[0].request.url.params)
    assert json.loads(sent["filters"]) == {"Linienname": "4"}
    assert "**Linie**: 4" in result


@respx.mock
async def test_vbz_stop_resolves_haltestellen_ids():
    def handler(request: httpx.Request) -> httpx.Response:
        p = dict(request.url.params)
        if p["resource_id"] == VBZ_HALTESTELLEN_ID:
            assert p["q"] == "Paradeplatz"
            return _ckan(
                {
                    "records": [
                        {
                            "Haltestellen_Id": "206",
                            "Haltestellenlangname": "Zürich, Paradeplatz",
                        }
                    ]
                }
            )
        # Second call: REISENDE filtered by the resolved ID list.
        assert json.loads(p["filters"]) == {"Haltestellen_Id": ["206"]}
        return _ckan(
            {
                "total": 2,
                "fields": [{"id": "Linienname", "type": "text"}],
                "records": [{"Linienname": "7"}],
            }
        )

    respx.get(_DATASTORE).mock(side_effect=handler)

    result = await zurich_vbz_passengers(VBZPassengersInput(stop="Paradeplatz"))

    assert "**Haltestelle(n)**: Zürich, Paradeplatz" in result


@respx.mock
async def test_vbz_unknown_stop_short_circuits():
    route = respx.get(_DATASTORE).mock(return_value=_ckan({"records": []}))

    result = await zurich_vbz_passengers(VBZPassengersInput(stop="Nirgendwo"))

    assert "Keine VBZ-Haltestelle gefunden für 'Nirgendwo'" in result
    # The REISENDE query is never sent.
    assert route.call_count == 1


@respx.mock
async def test_vbz_many_stops_truncate_and_json_payload():
    stops = [{"Haltestellen_Id": str(i), "Haltestellenlangname": f"Halt {i}"} for i in range(7)]

    def handler(request: httpx.Request) -> httpx.Response:
        p = dict(request.url.params)
        if p["resource_id"] == VBZ_HALTESTELLEN_ID:
            return _ckan({"records": stops})
        return _ckan({"total": 1, "fields": [], "records": [{"Einsteiger": 1}]})

    respx.get(_DATASTORE).mock(side_effect=handler)

    md = await zurich_vbz_passengers(VBZPassengersInput(stop="Halt"))
    assert "(+2 weitere)" in md

    payload = json.loads(
        await zurich_vbz_passengers(VBZPassengersInput(stop="Halt", line="4", format="json"))
    )
    assert payload["line"] == "4"
    assert payload["haltestellen"][0] == "Halt 0"
    assert len(payload["haltestellen"]) == 7
