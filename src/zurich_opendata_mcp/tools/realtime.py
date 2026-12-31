"""Real-time tools: parking, weather, air quality, water, pedestrians, VBZ."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from ..app import mcp
from ..config import (
    AIR_QUALITY_DATASET_SLUG,
    AIR_QUALITY_RESOURCE_ID,
    AIR_QUALITY_RESOURCE_PREFIX,
    CKAN_BASE_URL,
    METEO_DATASET_SLUG,
    METEO_RESOURCE_ID,
    METEO_RESOURCE_PREFIX,
    PARKENDD_URL,
    PEDESTRIAN_DATASET_SLUG,
    PEDESTRIAN_RESOURCE_ID,
    UGZ_STATIONS,
    VBZ_HALTESTELLEN_ID,
    VBZ_LINIE_ID,
    VBZ_REISENDE_ID,
    WATER_MYTHENQUAI_ID,
    WATER_RELOAD_RETRIES,
    WATER_RELOAD_RETRY_INTERVAL,
    WATER_TIEFENBRUNNEN_ID,
    WATER_TOTAL_BUDGET,
    AirParameter,
    MeteoParameter,
    OutputFormat,
    UgzStation,
    WaterStation,
)
from ..formatters import FORMAT_FIELD_DESC as _FORMAT_FIELD_DESC
from ..formatters import handle_api_error, md_cell
from ..formatters import json_out as _json_out
from ..http_client import ckan_request, http_get_json
from ..resolver import resolve_yearly_resource

# Module aliases, so tests patch them here and not in the stdlib: setting
# `asyncio.sleep` on the `asyncio` module would disarm it for the whole process.
_sleep = asyncio.sleep
_monotonic = time.monotonic


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _strip_ids(records: list[dict]) -> list[dict]:
    """Drop the CKAN-internal `_id` column from records for JSON output."""
    return [{k: v for k, v in r.items() if k != "_id"} for r in records]


class ParkingLiveInput(BaseModel):
    """Input für Echtzeit-Parkplatzdaten."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


@mcp.tool(
    name="zurich_parking_live",
    annotations=ToolAnnotations(
        title="Echtzeit-Parkplatzdaten Zürich",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_parking_live(params: ParkingLiveInput | None = None) -> str:
    """Zeigt in Echtzeit, wo es in Zürich freie Parkplätze gibt (Parkhäuser und Parkplätze).

    Liefert aktuelle Daten von 36 Parkhäusern und Parkplätzen:
    freie Plätze, Gesamtkapazität, Standort und Status.
    Datenquelle: ParkenDD API.

    Returns:
        Markdown-Tabelle mit aktuellen Parkhaus-Belegungen (oder JSON
        bei format='json')
    """
    params = params or ParkingLiveInput()
    try:
        data = await http_get_json(PARKENDD_URL)
        lots = data.get("lots", [])
        last_updated = data.get("last_updated", "unbekannt")

        if params.format == "json":
            return _json_out({"last_updated": last_updated, "count": len(lots), "lots": lots})

        lines = [
            "## Parkplatzbelegung Zürich",
            f"*Stand: {last_updated}*\n",
            "| Parkhaus | Frei | Total | Belegt % | Status |",
            "|----------|------|-------|----------|--------|",
        ]

        for lot in sorted(lots, key=lambda x: x.get("name", "")):
            name = md_cell(lot.get("name", "?"))
            free = lot.get("free", 0)
            total = lot.get("total", 0)
            state = lot.get("state", "?")
            pct = round((1 - free / total) * 100) if total > 0 else 0
            status_icon = "🟢" if state == "open" else "🔴"
            lines.append(f"| {name} | {free} | {total} | {pct}% | {status_icon} {md_cell(state)} |")

        lines.append(f"\n**Gesamt**: {len(lots)} Parkhäuser")
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Parkplatz-Daten")


class WeatherLiveInput(BaseModel):
    """Input für Live-Wetterdaten."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    station: UgzStation | None = Field(
        default=None,
        description=(
            "Messstation filtern. Verfügbar: " + ", ".join(UGZ_STATIONS) + ". "
            "Leer = alle Stationen."
        ),
    )
    parameter: MeteoParameter | None = Field(
        default=None,
        description=(
            "Messparameter filtern: 'T' (Temperatur °C), 'Hr' (Luftfeuchte %), "
            "'p' (Luftdruck hPa), 'RainDur' (Regendauer min), "
            "'StrGlo' (Globalstrahlung W/m²), 'WD' (Windrichtung °), "
            "'WVs'/'WVv' (Windgeschwindigkeit m/s). Leer = alle."
        ),
    )
    limit: int = Field(default=20, description="Anzahl Messwerte (max. 100)", ge=1, le=100)
    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


@mcp.tool(
    name="zurich_weather_live",
    annotations=ToolAnnotations(
        title="Aktuelle Wetterdaten Zürich",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_weather_live(params: WeatherLiveInput) -> str:
    """Liefert stündlich aktualisierte Wetterdaten aus Zürich: Temperatur, Luftfeuchte, Regendauer.

    Datenquelle: Umwelt- und Gesundheitsschutz Stadt Zürich (UGZ).
    Messstationen: Stampfenbachstrasse, Schimmelstrasse, Rosengartenstrasse,
    Heubeeribüel.

    Returns:
        Aktuelle Temperatur, Luftfeuchte, Luftdruck, Regendauer je Station
    """
    try:
        resource_id = await resolve_yearly_resource(
            METEO_DATASET_SLUG, METEO_RESOURCE_PREFIX, METEO_RESOURCE_ID
        )
        api_params: dict = {
            "resource_id": resource_id,
            "sort": "Datum desc",
            "limit": params.limit,
        }
        filters: dict[str, str] = {}
        if params.station:
            filters["Standort"] = params.station
        if params.parameter:
            filters["Parameter"] = params.parameter
        if filters:
            api_params["filters"] = json.dumps(filters)

        result = await ckan_request("datastore_search", api_params)
        records = result.get("records", [])

        if not records:
            return "Keine Wetterdaten gefunden. Standort/Parameter prüfen."

        if params.format == "json":
            return _json_out(
                {
                    "total": result.get("total", 0),
                    "count": len(records),
                    "measurements": _strip_ids(records),
                }
            )

        lines = ["## 🌤️ Aktuelle Wetterdaten Zürich\n"]
        lines.append(f"*Quelle: UGZ Messnetz – {result.get('total', '?')} Messwerte total*\n")

        # Group by timestamp for better readability
        by_time: dict[str, list] = {}
        for r in records:
            ts = r.get("Datum", "?")
            by_time.setdefault(ts, []).append(r)

        for ts, measurements in list(by_time.items())[:5]:
            lines.append(f"### {ts}")
            for m in measurements:
                station = m.get("Standort", "?")
                param = m.get("Parameter", "?")
                value = m.get("Wert", "?")
                status = m.get("Status", "")

                # Human-readable parameter names
                param_names = {
                    "T": "🌡️ Temperatur",
                    "Hr": "💧 Luftfeuchte",
                    "p": "📊 Luftdruck",
                    "RainDur": "🌧️ Regendauer",
                    "StrGlo": "☀️ Globalstrahlung",
                    "WD": "🧭 Windrichtung",
                    "WVs": "💨 Windgeschwindigkeit (Skalar)",
                    "WVv": "💨 Windgeschwindigkeit (Vektor)",
                }
                display = param_names.get(param, param)
                unit = {
                    "T": "°C",
                    "Hr": "%",
                    "p": "hPa",
                    "RainDur": "min",
                    "StrGlo": "W/m²",
                    "WD": "°",
                    "WVs": "m/s",
                    "WVv": "m/s",
                }.get(param, "")
                status_str = f" ⚠️ {status}" if status and status != "provisorisch" else ""

                lines.append(f"- **{station}** – {display}: **{value} {unit}**{status_str}")
            lines.append("")

        lines.append("---")
        lines.append("*Daten: data.stadt-zuerich.ch – stündlich aktualisiert*")
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Wetterdaten")


class AirQualityInput(BaseModel):
    """Input für Live-Luftqualitätsdaten."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    station: UgzStation | None = Field(
        default=None,
        description=(
            "Messstation filtern. Verfügbar: " + ", ".join(UGZ_STATIONS) + ". Leer = alle."
        ),
    )
    parameter: AirParameter | None = Field(
        default=None,
        description=(
            "Schadstoff: 'NO2' (Stickstoffdioxid), 'O3' (Ozon), "
            "'PM10' (Feinstaub), 'PM2.5', 'NO', 'NOx'. Leer = alle."
        ),
    )
    limit: int = Field(default=30, description="Anzahl Messwerte (max. 100)", ge=1, le=100)
    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


@mcp.tool(
    name="zurich_air_quality",
    annotations=ToolAnnotations(
        title="Luftqualität Zürich (Echtzeit)",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_air_quality(params: AirQualityInput) -> str:
    """Zeigt die Luftqualität in Zürich, stündlich aktualisiert: Feinstaub, Ozon, Stickoxide.

    Datenquelle: Umwelt- und Gesundheitsschutz Stadt Zürich (UGZ).
    Parameter: NO, NO2, NOx (Stickoxide), O3 (Ozon), PM10, PM2.5 (Feinstaub).

    Returns:
        Aktuelle Schadstoffwerte je Station mit Einheiten
    """
    try:
        resource_id = await resolve_yearly_resource(
            AIR_QUALITY_DATASET_SLUG, AIR_QUALITY_RESOURCE_PREFIX, AIR_QUALITY_RESOURCE_ID
        )
        api_params: dict = {
            "resource_id": resource_id,
            "sort": "Datum desc",
            "limit": params.limit,
        }
        filters: dict[str, str] = {}
        if params.station:
            filters["Standort"] = params.station
        if params.parameter:
            filters["Parameter"] = params.parameter
        if filters:
            api_params["filters"] = json.dumps(filters)

        result = await ckan_request("datastore_search", api_params)
        records = result.get("records", [])

        if not records:
            return "Keine Luftqualitätsdaten gefunden."

        if params.format == "json":
            return _json_out(
                {
                    "total": result.get("total", 0),
                    "count": len(records),
                    "measurements": _strip_ids(records),
                }
            )

        lines = ["## 🌬️ Luftqualität Zürich\n"]
        lines.append(f"*Quelle: UGZ Messnetz – {result.get('total', '?')} Messwerte total*\n")

        # Group by timestamp
        by_time: dict[str, list] = {}
        for r in records:
            ts = r.get("Datum", "?")
            by_time.setdefault(ts, []).append(r)

        for ts, measurements in list(by_time.items())[:3]:
            lines.append(f"### {ts}")

            # Sub-group by station
            by_station: dict[str, list] = {}
            for m in measurements:
                st = m.get("Standort", "?")
                by_station.setdefault(st, []).append(m)

            for station, meas in by_station.items():
                values = []
                for m in meas:
                    param = m.get("Parameter", "?")
                    value = m.get("Wert", "?")
                    unit = m.get("Einheit", "")
                    if value is not None and value != "":
                        values.append(f"{param}={value} {unit}")
                if values:
                    lines.append(f"- **{station}**: {', '.join(values)}")
            lines.append("")

        # WHO guideline hints
        lines.append("---")
        lines.append("*WHO-Grenzwerte (24h): PM2.5 ≤15 µg/m³, PM10 ≤45 µg/m³, NO₂ ≤25 µg/m³*")
        lines.append("*Daten: data.stadt-zuerich.ch – stündlich aktualisiert*")
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Luftqualität")


class WaterWeatherInput(BaseModel):
    """Input für Wasserschutzpolizei-Wetterstationen."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    station: WaterStation = Field(
        default="tiefenbrunnen",
        description="Messstation: 'tiefenbrunnen' oder 'mythenquai'",
    )
    limit: int = Field(default=6, description="Anzahl Messwerte (max. 50)", ge=1, le=50)
    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


def _water_empty_message(station_name: str, answers: int, waited: float) -> str:
    return (
        f"Die Quelle lieferte für Station {station_name} eine leere Messreihe "
        f"({answers}-mal abgefragt, über {waited:.0f} s). "
        "Das ist keine Auskunft über die Messwerte: Daraus nicht schliessen, "
        "dass es keine gibt, und keine Werte an ihrer Stelle angeben."
    )


def _age_minutes(record: dict) -> int | None:
    """Minutes since this measurement, or None without a readable UTC timestamp.

    The DataStore returns `timestamp_utc` without an offset (the source CSV
    carries `+00:00`, the import drops it), so a naive value is taken as UTC.
    """
    try:
        ts = datetime.fromisoformat(str(record.get("timestamp_utc")))
    except ValueError:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return _minutes_since(ts)


def _minutes_since(ts: datetime) -> int:
    """Minutes from a timezone-aware moment until now, never negative."""
    return max(0, int((_utcnow() - ts).total_seconds() // 60))


def _format_age(minutes: int) -> str:
    if minutes < 120:
        return f"{minutes} Min."
    return f"{minutes // 60} h {minutes % 60} Min."


@mcp.tool(
    name="zurich_water_weather",
    annotations=ToolAnnotations(
        title="See-/Wasserwetter Zürich",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_water_weather(params: WaterWeatherInput) -> str:
    """Zeigt die zuletzt veröffentlichten Werte vom Zürichsee: Wassertemperatur, Wind, Wasserstand.

    Stationen der Wasserschutzpolizei: Tiefenbrunnen und Mythenquai.
    Messraster 10 Minuten mit See- und Lufttemperatur, Wind, Wasserstand,
    Niederschlag, Luftdruck, Taupunkt, Globalstrahlung.

    Die Werte sind nicht live: Die Stadt veröffentlicht die Reihe in Schüben,
    nicht im Messtakt. Die Ausgabe nennt das Alter des neuesten Werts; bei
    Fragen nach dem aktuellen Wetter dieses Alter mitnennen.

    Returns:
        Neueste veröffentlichte See-Messwerte samt Alter des neuesten Werts
    """
    try:
        resource_id = (
            WATER_TIEFENBRUNNEN_ID if params.station == "tiefenbrunnen" else WATER_MYTHENQUAI_ID
        )
        station_name = "Tiefenbrunnen" if params.station == "tiefenbrunnen" else "Mythenquai"
        query = {
            "resource_id": resource_id,
            "sort": "timestamp_utc desc",
            "limit": params.limit,
        }

        # While the source reloads it, the table is briefly empty (see config).
        # An empty answer is asked again instead of being reported as "no data".
        # The budget covers pauses and requests, so the answer arrives before
        # the client gives up on the call.
        records: list[dict] = []
        started = _monotonic()
        answers = 0
        while True:
            remaining = WATER_TOTAL_BUDGET - (_monotonic() - started)
            try:
                async with asyncio.timeout(remaining) as budget:
                    result = await ckan_request("datastore_search", query)
            except TimeoutError:
                # `ckan_request` times out on its own as well. That is a source
                # that does not answer, not an empty table: report it as such.
                if not (budget.expired() and answers):
                    raise
                break
            answers += 1
            records = result.get("records", [])
            if records or answers > WATER_RELOAD_RETRIES:
                break
            elapsed = _monotonic() - started
            if elapsed + WATER_RELOAD_RETRY_INTERVAL >= WATER_TOTAL_BUDGET:
                break
            await _sleep(WATER_RELOAD_RETRY_INTERVAL)

        if not records:
            message = _water_empty_message(station_name, answers, _monotonic() - started)
            if params.format == "json":
                return _json_out(
                    {"station": station_name, "count": 0, "measurements": [], "hint": message}
                )
            return message

        newest = records[0]
        age = _age_minutes(newest)

        if params.format == "json":
            return _json_out(
                {
                    "station": station_name,
                    "count": len(records),
                    "newest_utc": newest.get("timestamp_utc"),
                    "age_minutes": age,
                    "measurements": _strip_ids(records),
                }
            )

        lines = [f"## 🌊 Zürichsee Wetterstation {station_name}\n"]
        lines.append(
            "*Wasserschutzpolizei Zürich – Messraster 10 Min., "
            "von der Stadt in Schüben veröffentlicht, nicht live*\n"
        )
        if age is None:
            lines.append("**Stand:** Alter des neuesten Messwerts unbekannt.\n")
        else:
            stamp = (
                f"{newest['timestamp_cet']} Ortszeit"
                if newest.get("timestamp_cet")
                else f"{newest['timestamp_utc']} UTC"
            )
            lines.append(
                f"**Stand:** neuester Messwert vor {_format_age(age)} ({stamp}). "
                "Bei Fragen nach dem aktuellen Wetter dieses Alter mitnennen.\n"
            )

        for r in records:
            ts = r.get("timestamp_cet", r.get("timestamp_utc", "?"))
            lines.append(f"### {ts}")

            def v(key: str, unit: str = "") -> str:
                """Format value, replacing None with '–'."""
                val = r.get(key)
                return f"{val} {unit}".strip() if val is not None else "–"

            lines.append(f"- 🌊 **Wassertemperatur**: {v('water_temperature', '°C')}")
            lines.append(f"- 🌡️ **Lufttemperatur**: {v('air_temperature', '°C')}")
            lines.append(f"- 📊 **Wasserstand**: {v('water_level', 'm ü.M.')}")
            wind_speed = v("wind_speed_avg_10min", "m/s")
            wind_gust = v("wind_gust_max_10min", "m/s")
            lines.append(f"- 💨 **Wind**: {wind_speed} (Böen: {wind_gust})")
            lines.append(f"- 🧭 **Windrichtung**: {v('wind_direction', '°')}")
            lines.append(f"- 💧 **Luftfeuchte**: {v('humidity', '%')}")
            lines.append(f"- 🌧️ **Niederschlag**: {v('precipitation', 'mm')}")
            lines.append(f"- 📏 **Luftdruck**: {v('barometric_pressure_qfe', 'hPa')}")
            lines.append(f"- 🌡️ **Taupunkt**: {v('dew_point', '°C')}")
            lines.append(f"- ☀️ **Globalstrahlung**: {v('global_radiation', 'W/m²')}")
            lines.append("")

        lines.append("---")
        lines.append("*Daten: data.stadt-zuerich.ch – Messraster 10 Min.*")
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Wasserwetter")


async def _dataset_licence(slug: str) -> dict[str, str] | None:
    """Lizenz und Herausgeber eines Datensatzes, wie `package_show` sie führt.

    ``None``, wenn die Quelle sie nicht geliefert hat. Die Messwerte sollen
    daran nicht scheitern; die Antwort sagt dann, dass die Lizenz nicht
    ermittelt ist, statt eine anzunehmen.
    """
    try:
        dataset = await ckan_request("package_show", {"id": slug})
    except Exception:
        return None
    if not isinstance(dataset, dict) or not dataset.get("license_id"):
        return None
    licence_id = str(dataset["license_id"])
    return {
        "id": licence_id,
        "title": str(dataset.get("license_title") or licence_id),
        "author": str(dataset.get("author") or ""),
        "url": f"{CKAN_BASE_URL}/dataset/{slug}",
    }


def _licence_line(licence: dict[str, str] | None, slug: str) -> str:
    """Zeile «Lizenz» unter den Messwerten."""
    if licence is None:
        return (
            "**Lizenz**: nicht ermittelt, die Quelle hat sie nicht geliefert. Daraus "
            f"nicht auf CC0 schliessen; `zurich_get_dataset` mit `{slug}` nennt sie."
        )
    line = f"**Lizenz**: {licence['title']} (`{licence['id']}`)"
    if licence["author"]:
        line += f", Herausgeber: {licence['author']}"
    line += f", {licence['url']}."
    if licence["id"] == "cc-by":
        line += " Wer die Daten weitergibt oder veröffentlicht, muss die Quelle nennen."
    elif licence["id"] != "cc-zero":
        line += " Nicht CC0: Die Lizenz kann Bedingungen stellen; vor dem Weiterverwenden prüfen."
    return line


# Mit so vielen Zeilen je Stunde rechnet die Abfrage der Zeitstempel. Die Quelle
# führt je Stunde eine Zeile pro Standort; gemessen am 20.12.2026: vier, ohne
# Lücke über die neuesten 178 Stunden. Der Faktor lässt Platz für weitere
# Standorte. Reicht er nicht, sagt die Antwort, dass weniger Stunden kamen.
PEDESTRIAN_ROWS_PER_HOUR_MAX = 10


def _pedestrian_stamp_params(hours: int) -> dict[str, str | int]:
    """Erste Abfrage: die Zeitstempel der neuesten Zeilen, genug für `hours` Stunden.

    `limit` zählt bei der Quelle Zeilen, nicht Stunden. Bis 0.8.5 ging das
    `limit` des Tools unverändert hinaus, und 24 «Stunden» waren sechs.
    `distinct` hilft nicht: Die Quelle wendet es erst nach dem Limit an
    (20.12.2026: `limit=24` ergab sechs Zeitstempel, nicht 24).
    """
    return {
        "resource_id": PEDESTRIAN_RESOURCE_ID,
        "fields": "timestamp",
        "sort": "timestamp desc",
        "limit": hours * PEDESTRIAN_ROWS_PER_HOUR_MAX,
    }


def _newest_hours(records: list[dict], hours: int) -> list[str]:
    """Die `hours` neuesten Zeitstempel, jeder einmal, neueste zuerst."""
    stamps = {str(r["timestamp"]) for r in records if r.get("timestamp")}
    return sorted(stamps, reverse=True)[:hours]


def _pedestrian_rows_params(stamps: list[str]) -> dict[str, str | int]:
    """Zweite Abfrage: alle Zeilen genau dieser Stunden, je Stunde nach Standort."""
    return {
        "resource_id": PEDESTRIAN_RESOURCE_ID,
        "filters": json.dumps({"timestamp": stamps}),
        "sort": "timestamp desc, location_name",
        "limit": len(stamps) * PEDESTRIAN_ROWS_PER_HOUR_MAX,
    }


def _pedestrian_shortfall(
    requested: int, stamps: list[str], source_exhausted: bool, shown: int, total: int
) -> str | None:
    """Was an den verlangten Stunden fehlt, oder ``None``, wenn nichts fehlt."""
    notes = []
    if len(stamps) < requested:
        note = f"Nur {len(stamps)} von {requested} verlangten Stunden: "
        if source_exhausted:
            note += "Mehr Zeilen führt die Quelle im Moment nicht."
        else:
            note += (
                f"Die Quelle führt mehr als {PEDESTRIAN_ROWS_PER_HOUR_MAX} Zeilen je Stunde, "
                "mit denen dieses Tool rechnet. `zurich_datastore_query` mit "
                f'`resource_id="{PEDESTRIAN_RESOURCE_ID}"` und '
                '`filters={"timestamp": "<Zeitstempel>"}` liefert alle Zeilen einer Stunde.'
            )
        notes.append(note)
    if total > shown:
        notes.append(f"Gekürzt: {shown} von {total} Zeilen dieser Stunden.")
    return " ".join(notes) or None


def _aware_utc(value: object) -> datetime | None:
    """Der Zeitpunkt in UTC, aber nur, wenn die Quelle ihn mit Zeitzone liefert.

    Die Passantenfrequenzen tragen `Z` (20.12.2026: `2026-12-20T06:00:00Z`).
    Bis 0.8.5 schnitt die Ausgabe es ab, und «06:00» las sich wie Zürcher
    Zeit. Ohne Zeitzone wäre «UTC» eine Annahme; dann gibt es keine Angabe.
    """
    try:
        ts = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return ts.astimezone(UTC) if ts.tzinfo is not None else None


def _utc_cell(value: object) -> str:
    """Tabellenzelle «2026-12-20 06:00» in einer Spalte, die UTC ausweist."""
    ts = _aware_utc(value)
    return ts.strftime("%Y-%m-%d %H:%M") if ts else f"{md_cell(str(value))} (Zeitzone unbekannt)"


class PedestrianInput(BaseModel):
    """Input für Passantenfrequenzen."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    # Vorgabe 6: Bis 0.8.5 lieferte die Vorgabe 24 «Stundenwerte» 24 Zeilen,
    # also sechs Stunden. Mit 6 bleibt der Aufruf ohne Argumente bei denselben
    # Zeilen; mit 24 wüchse er im JSON-Format auf rund 155 kB (20.12.2026).
    limit: int = Field(
        default=6,
        description=(
            "Anzahl Stunden, neueste zuerst (max. 168 = eine Woche). Je Stunde kommt "
            "eine Zeile pro Standort, heute vier: 24 Stunden sind 96 Zeilen."
        ),
        ge=1,
        le=168,
    )
    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


@mcp.tool(
    name="zurich_pedestrian_traffic",
    annotations=ToolAnnotations(
        title="Passantenfrequenzen Bahnhofstrasse und Lintheschergasse",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_pedestrian_traffic(params: PedestrianInput) -> str:
    """Liefert stündliche Passantenfrequenzen an der Zürcher Bahnhofstrasse.

    Datenquelle: Laserscanner von hystreet.com an vier Standorten:
    Bahnhofstrasse (Nord), Bahnhofstrasse (Mitte), Bahnhofstrasse (Süd) und
    Lintheschergasse. Misst die Anzahl Fussgänger:innen pro Stunde inkl.
    Richtung und Wetter.

    Die Zeitpunkte sind in UTC; Zürich ist UTC+1, in der Sommerzeit UTC+2.
    Die Werte sind nicht live: Der Katalog der Stadt gibt «stündlich» an, am
    20.12.2026 war der neueste Wert aber über sieben Stunden alt. Die Ausgabe
    nennt das Alter des neuesten Werts; bei Fragen nach dem aktuellen Betrieb
    dieses Alter mitnennen. Die neuesten Werte führt die Quelle als ungeprüft
    (`unverified`), die Ausgabe zählt sie.

    Die Daten stehen unter CC BY, nicht unter CC0: Wer sie weitergibt oder
    veröffentlicht, muss die Quelle nennen. Die Antwort nennt Lizenz und
    Herausgeber, wie die Quelle sie führt.

    Returns:
        Die neuesten `limit` Stunden, je Stunde eine Zeile pro Standort
        (neueste zuerst), samt Alter des neuesten Werts. Kommen weniger
        Stunden als verlangt, sagt die Antwort es und warum.
    """
    try:
        stamp_params = _pedestrian_stamp_params(params.limit)
        stamp_result, licence = await asyncio.gather(
            ckan_request("datastore_search", stamp_params),
            _dataset_licence(PEDESTRIAN_DATASET_SLUG),
        )
        stamp_rows = stamp_result.get("records", [])
        stamps = _newest_hours(stamp_rows, params.limit)
        result = (
            await ckan_request("datastore_search", _pedestrian_rows_params(stamps))
            if stamps
            else {}
        )
        records = result.get("records", [])

        if not records:
            return "Keine Passantenfrequenz-Daten gefunden."

        hours = len({r.get("timestamp") for r in records})
        shortfall = _pedestrian_shortfall(
            params.limit,
            stamps,
            source_exhausted=len(stamp_rows) < int(stamp_params["limit"]),
            shown=len(records),
            total=int(result.get("total") or 0),
        )
        newest = _aware_utc(records[0].get("timestamp"))
        age = _minutes_since(newest) if newest else None
        unverified = sum(1 for r in records if str(r.get("unverified")) == "True")

        if params.format == "json":
            return _json_out(
                {
                    "total": stamp_result.get("total", 0),
                    "hours": hours,
                    "count": len(records),
                    "newest_utc": newest.strftime("%Y-%m-%dT%H:%M:%SZ") if newest else None,
                    "age_minutes": age,
                    "unverified": unverified,
                    "hint": shortfall,
                    "records": _strip_ids(records),
                    "dataset": PEDESTRIAN_DATASET_SLUG,
                    "license": licence,
                }
            )

        lines = ["## 🚶 Passantenfrequenzen Bahnhofstrasse und Lintheschergasse, Zürich\n"]
        lines.append("*hystreet.com Laserscanner – Zeitpunkte in UTC, nicht live*\n")
        if newest is None or age is None:
            lines.append(
                "**Stand:** Alter des neuesten Messwerts unbekannt: Die Quelle liefert "
                "seinen Zeitpunkt ohne lesbare Zeitzone.\n"
            )
        else:
            lines.append(
                f"**Stand:** neuester Messwert vor {_format_age(age)} "
                f"({newest:%Y-%m-%d %H:%M} UTC). "
                "Bei Fragen nach dem aktuellen Betrieb dieses Alter mitnennen.\n"
            )

        lines.append("| Zeitpunkt (UTC) | Standort | Passanten | Temp. | Wetter |")
        lines.append("| --- | --- | ---: | ---: | --- |")
        for r in records:
            ts = _utc_cell(r.get("timestamp", "?"))
            loc = md_cell(r.get("location_name", "?"))
            count = r.get("pedestrians_count", "?")
            temp = r.get("temperature", "?")
            weather = md_cell(r.get("weather_condition", "?"))
            lines.append(f"| {ts} | {loc} | {count} | {temp}°C | {weather} |")

        lines.append("")
        lines.append(
            f"*{hours} Stunden, {len(records)} Messwerte; "
            f"{stamp_result.get('total', '?')} Messwerte total*"
        )
        if unverified:
            lines.append(
                f"*Vorläufig: {unverified} der {len(records)} Messwerte führt die Quelle "
                "als ungeprüft (`unverified`).*"
            )
        if shortfall:
            lines.append(f"**Hinweis**: {shortfall}")
        lines.append(f"*Daten: data.stadt-zuerich.ch, Datensatz `{PEDESTRIAN_DATASET_SLUG}`*\n")
        lines.append(_licence_line(licence, PEDESTRIAN_DATASET_SLUG))
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "Passantenfrequenzen")


class VBZPassengersInput(BaseModel):
    """Input für VBZ-Fahrgastzahlen."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    line: str | None = Field(
        default=None,
        description=(
            "Liniennummer filtern (exakter Linienname), z.B. '4' (Tram 4), '33' (Bus 33). "
            "Leer = alle Linien."
        ),
    )
    stop: str | None = Field(
        default=None,
        description=(
            "Haltestelle filtern (Name oder Teilname), z.B. 'Paradeplatz', 'Central', "
            "'Bellevue'. Wird über das Haltestellenverzeichnis aufgelöst. Leer = alle."
        ),
    )
    query: str | None = Field(
        default=None,
        description="Volltextsuche über alle Felder",
    )
    limit: int = Field(default=20, description="Anzahl Ergebnisse (max. 100)", ge=1, le=100)
    format: OutputFormat = Field(default="markdown", description=_FORMAT_FIELD_DESC)


@mcp.tool(
    name="zurich_vbz_passengers",
    annotations=ToolAnnotations(
        title="VBZ Fahrgastzahlen",
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def zurich_vbz_passengers(params: VBZPassengersInput) -> str:
    """Zeigt, wie viele Fahrgäste mit Tram und Bus der VBZ fahren, je Linie und Haltestelle.

    Jährlich aktualisierte Ein-/Aussteiger-Zahlen pro Linie und Haltestelle.
    Die Daten umfassen Tram, Bus, Trolleybus und Seilbahnen.

    Returns:
        Fahrgastzahlen mit Linien- und Haltestellendetails
    """
    try:
        api_params: dict = {
            "resource_id": VBZ_REISENDE_ID,
            "limit": params.limit,
        }

        filters: dict = {}
        if params.line:
            filters["Linienname"] = params.line
        stop_names: list[str] = []
        if params.stop:
            # The REISENDE table only carries Haltestellen_Id; resolve the
            # human-readable stop name via the HALTESTELLEN directory first.
            hst = await ckan_request(
                "datastore_search",
                {
                    "resource_id": VBZ_HALTESTELLEN_ID,
                    "q": params.stop,
                    "limit": 50,
                },
            )
            hst_records = hst.get("records", [])
            if not hst_records:
                return (
                    f"Keine VBZ-Haltestelle gefunden für '{params.stop}'. "
                    "Namen oder Teilnamen prüfen, z.B. 'Paradeplatz'."
                )
            filters["Haltestellen_Id"] = [r["Haltestellen_Id"] for r in hst_records]
            stop_names = [r.get("Haltestellenlangname", "?") for r in hst_records]
        if filters:
            api_params["filters"] = json.dumps(filters)
        if params.query:
            api_params["q"] = params.query

        result = await ckan_request("datastore_search", api_params)
        records = result.get("records", [])
        fields = result.get("fields", [])

        if not records:
            return "Keine VBZ-Fahrgastzahlen gefunden."

        field_names = [f["id"] for f in fields if f["id"] != "_id"]

        if params.format == "json":
            payload: dict = {
                "total": result.get("total", 0),
                "count": len(records),
                "fields": field_names,
                "records": _strip_ids(records),
            }
            if params.line:
                payload["line"] = params.line
            if stop_names:
                payload["haltestellen"] = stop_names
            return _json_out(payload)

        lines = ["## 🚊 VBZ Fahrgastzahlen\n"]
        lines.append(f"*Verkehrsbetriebe Zürich – {result.get('total', '?')} Einträge*\n")
        if params.line:
            lines.append(f"**Linie**: {params.line}\n")
        if stop_names:
            shown = ", ".join(stop_names[:5])
            more = f" (+{len(stop_names) - 5} weitere)" if len(stop_names) > 5 else ""
            lines.append(f"**Haltestelle(n)**: {shown}{more}\n")
        lines.append(f"**Felder**: {', '.join(field_names)}\n")

        # Render data
        lines.append("```json")
        lines.append(json.dumps(records, indent=2, ensure_ascii=False, default=str))
        lines.append("```")

        if result.get("total", 0) > params.limit:
            lines.append(f"\n*→ {result['total'] - params.limit} weitere Einträge verfügbar*")

        lines.append("\n---")
        lines.append(
            f"*Tipp: Für Haltestellendetails `zurich_datastore_query` mit Resource `{VBZ_HALTESTELLEN_ID}` verwenden.*"
        )
        lines.append(f"*Für Liniendetails: Resource `{VBZ_LINIE_ID}`*")
        return "\n".join(lines)

    except Exception as e:
        return handle_api_error(e, "VBZ-Fahrgastzahlen")
