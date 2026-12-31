"""Endpoints, layer maps and other static configuration."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from typing import Literal

CKAN_BASE_URL = "https://data.stadt-zuerich.ch"
CKAN_API_URL = f"{CKAN_BASE_URL}/api/3/action"
PARKENDD_URL = "https://api.parkendd.de/Zuerich"
WFS_BASE_URL = "https://www.ogd.stadt-zuerich.ch/wfs/geoportal"
PARIS_API_URL = "https://www.gemeinderat-zuerich.ch/api"
ZT_API_URL = "https://www.zuerich.com/en/api/v2/data"
SPARQL_URL = "https://ld.stadt-zuerich.ch/query"

REQUEST_TIMEOUT = 30.0

# Connection setup gets its own, shorter ceiling. With REQUEST_TIMEOUT alone,
# connect sat at 30s, above the 25s budget in `retry.py`: a connection that
# never completes used up the whole budget in one attempt and was never retried
# (GitHub runner, 2026-12-14: one attempt, 25.0s, hung in `connect_tcp`). At
# 10s two full connect attempts fit, the jittered wait between them included.
# httpcore applies it to the TCP connect and the TLS handshake separately.
# How long a connect normally takes from an unproxied network is not measured;
# a handshake that needs more than 10s is not one a 25s budget could carry.
CONNECT_TIMEOUT = 10.0

try:
    PACKAGE_VERSION = version("zurich-opendata-mcp")
except PackageNotFoundError:  # pragma: no cover - only when running from a non-installed tree
    PACKAGE_VERSION = "0.0.0+local"

# Public, because two outbound identities are built from it: the HTTP
# ``User-Agent`` towards the upstream APIs, and — since Spec 2026-07-28 stamps
# ``io.modelcontextprotocol/serverInfo`` into *every* result — the identity this
# server hands its own clients. One source, so the two cannot disagree.
REPO_URL = "https://github.com/malkreide/zurich-opendata-mcp"

USER_AGENT = f"ZurichOpenDataMCP/{PACKAGE_VERSION} (+{REPO_URL})"

ZURICH_GROUPS = [
    "arbeit-und-erwerb",
    "basiskarten",
    "bauen-und-wohnen",
    "bevolkerung",
    "bildung",
    "energie",
    "finanzen",
    "freizeit",
    "gesundheit",
    "kriminalitat",
    "kultur",
    "mobilitat",
    "politik",
    "preise",
    "soziales",
    "tourismus",
    "umwelt",
    "verwaltung",
    "volkswirtschaft",
]

# Geoportal WFS layers – dataset name → (WFS service name, primary typename, description)
GEOPORTAL_LAYERS: dict[str, tuple[str, str, str]] = {
    "schulanlagen": (
        "Schulanlagen",
        "poi_kindergarten_view",
        "Schulstandorte (Kindergärten, Schulhäuser, Horte)",
    ),
    "schulkreise": ("Schulkreise", "adm_schulkreise_a", "Schulkreis-Grenzen (Polygone)"),
    "schulwege": (
        "Schulweguebergaenge",
        "poi_schulweg_att",
        "Schulweg-Übergänge und Gefahrenstellen",
    ),
    "stadtkreise": ("Stadtkreise", "adm_stadtkreise_a", "Stadtkreis-Grenzen (Polygone)"),
    "spielplaetze": (
        "POI_oeffentliche_Spielplaetze",
        "poi_oeffentl_spielplatz_view",
        "Öffentliche Spielplätze",
    ),
    "kreisbuero": ("Kreisbuero", "poi_kreisbuero_view", "Kreisbüros der Stadt Zürich"),
    "sammelstelle": ("Sammelstelle", "poi_sammelstelle_view", "Abfall-Sammelstellen"),
    "sport": ("Sport", "poi_sport_view", "Sportanlagen und -einrichtungen"),
    "klimadaten": (
        "Klimadaten",
        "klimadaten_raster",
        "Klimadaten (Raster, Temperaturen, Hitzeinseln)",
    ),
    "lehrpfade": ("Lehrpfade", "poi_lehrpfad_view", "Lehrpfade und Bildungswege"),
    "stimmlokale": ("Stimmlokale", "poi_stimmlokale_view", "Abstimmungs- und Wahllokale"),
    "sozialzentrum": ("Sozialzentrum", "poi_sozialzentrum_view", "Sozialzentren"),
    "velopruefstrecken": (
        "Velopruefstrecken",
        "poi_velopruefstrecke_view",
        "Veloprüfstrecken für Schulen",
    ),
    "familienberatung": (
        "Treffpunkt_Familienberatung",
        "poi_familienberatung_view",
        "Familienberatungs-Treffpunkte",
    ),
}

PARIS_NAMESPACES = {
    "sr": "http://www.cmiag.ch/cdws/searchDetailResponse",
    "g": "http://www.cmiag.ch/cdws/Geschaeft",
    "k": "http://www.cmiag.ch/cdws/Kontakt",
    "b": "http://www.cmiag.ch/cdws/Behoerdenmandat",
}

# Major ZT category IDs for quick reference
ZT_CATEGORIES = {
    "uebernachten": 71,
    "aktivitaeten": 99,
    "restaurants": 166,
    "shopping": 130,
    "nachtleben": 139,
    "kultur": 145,
    "events": 136,
    "touren": 189,
    "natur": 157,
    "sport": 159,
    "familien": 175,
    "museen": 152,
}

# --- Resource IDs for realtime DataStore sources ---
# The two UGZ datasets publish one resource per calendar year, so their IDs
# are resolved at runtime via resolver.resolve_yearly_resource(). The pinned
# IDs below are only the fallback for when CKAN itself is unreachable.
METEO_DATASET_SLUG = "ugz_meteodaten_stundenmittelwerte"
METEO_RESOURCE_PREFIX = "ugz_ogd_meteo_h1_"
METEO_RESOURCE_ID = "f9aa1373-404f-443b-b623-03ff02d2d0b7"  # ugz_ogd_meteo_h1_2026
AIR_QUALITY_DATASET_SLUG = "ugz_luftschadstoffmessung_stundenwerte"
AIR_QUALITY_RESOURCE_PREFIX = "ugz_ogd_air_h1_"
AIR_QUALITY_RESOURCE_ID = "90410203-4b4f-4a65-9015-1fca2792e04d"  # ugz_ogd_air_h1_2026
WATER_TIEFENBRUNNEN_ID = "f86b3581-6fbc-4337-ab1a-b6ead9d15daf"
WATER_MYTHENQUAI_ID = "61e26c94-c521-473f-b7bf-bb0d73f21e9f"
# The city reloads both water-weather tables in batches, with no fixed cadence
# (16.12.2026: none for four hours between 06:04 and 10:04 UTC). Minutes after
# an upload, `datastore_search` answers HTTP 200, success=true, with an EMPTY
# table. Measured from the first to the last empty probe: 14-16 s and at least
# 12 s on 15.12.2026, 18.6 s and 26.5 s on 16.12.2026 — never a half-loaded
# state, the table goes old -> empty -> new. So an empty answer is asked again,
# up to WATER_RELOAD_RETRIES times at this interval: 45 s, about 1.5 times the
# longest window. Not more: the TypeScript MCP SDK, which many clients build
# on, cancels a request after 60 s by default (DEFAULT_REQUEST_TIMEOUT_MSEC).
WATER_RELOAD_RETRY_INTERVAL = 5.0
WATER_RELOAD_RETRIES = 9
# The pauses are not the whole wait: requests take time too, up to 25 s each
# (`retry.TOTAL_BUDGET_SECONDS`). This bounds both together, below those 60 s.
WATER_TOTAL_BUDGET = 55.0
PEDESTRIAN_RESOURCE_ID = "ec1fc740-8e54-4116-aab7-3394575b4666"  # hystreet
# Der Datensatz dazu. Er steht als einziger der fest verdrahteten Echtzeit-
# Datensätze nicht unter CC0 (20.12.2026: `cc-by`), deshalb liest
# `zurich_pedestrian_traffic` Lizenz und Herausgeber bei jedem Aufruf hier nach.
PEDESTRIAN_DATASET_SLUG = "hystreet_fussgaengerfrequenzen"
VBZ_REISENDE_ID = "38b0c1e5-1f4e-444d-975c-61a462aa8ca6"
VBZ_LINIE_ID = "463f92e0-5b20-44b3-b27f-59499e331e8d"
VBZ_HALTESTELLEN_ID = "948b6347-8988-4705-9b08-45f0208a15da"

# UGZ measurement network (shared by the meteo and air-quality datasets).
# Values verified against SELECT DISTINCT on the live current-year resources;
# a live-marked drift test in tests/test_realtime.py alarms when the
# measurement network or parameter set changes. Keep the lists sorted.
UGZ_STATIONS = [
    "Zch_Heubeeribüel",
    "Zch_Rosengartenstrasse",
    "Zch_Schimmelstrasse",
    "Zch_Stampfenbachstrasse",
]
METEO_PARAMETERS = ["Hr", "RainDur", "StrGlo", "T", "WD", "WVs", "WVv", "p"]
AIR_PARAMETERS = ["NO", "NO2", "NOx", "O3", "PM10", "PM2.5"]

# Stadtratsbeschlüsse (STRB)
STRB_RESOURCE_ID = "35c97bec-f8de-4521-814e-704dc98f71a2"

# Kürzel → die Formen, unter denen ein Departement im Feld
# "Federfuhrendes Departement" steht. Das Feld trägt das Kürzel erst seit dem
# 26.02.2025 ("Schul- und Sportdepartement (SSD)"), davor nur den Namen
# ("Schul- und Sportdepartement"); die Stadtkanzlei schon seit 2012. Ein Filter
# auf das Kürzel allein fand deshalb nur die Beschlüsse ab Februar 2025.
# Gefiltert wird auf den Namen, der in beiden Schreibweisen steckt — und in
# Mehrfachnennungen wie "Allgemeine Verwaltung, Schul- und Sportdepartement".
# Weitere Formen sind Ämter und Sonderfälle, die das Feld an Stelle des
# Departements führt (gemessen am 13.12.2026, je 1–2 Beschlüsse). Der erste
# Name je Eintrag ist die Bezeichnung des Departements.
STRB_DEPARTEMENT_NAMEN: dict[str, tuple[str, ...]] = {
    "DIB": ("Departement der Industriellen Betriebe", "Verkehrsbetriebe"),
    "FD": ("Finanzdepartement",),
    "GUD": ("Gesundheits- und Umweltdepartement",),
    "HBD": ("Hochbaudepartement", "Amt für Städtebau"),
    "PRD": ("Präsidialdepartement",),
    "RK": ("Rechtskonsulent",),
    "SSD": ("Schul- und Sportdepartement",),
    "SID": ("Sicherheitsdepartement",),
    "SD": ("Sozialdepartement",),
    "SKZ": ("Stadtkanzlei", "SKZ-GEVER"),
    "TED": ("Tiefbau- und Entsorgungsdepartement", "Tiefbauamt"),
}

STRB_DEPARTEMENTE = sorted(
    f"{namen[0]} ({kuerzel})" for kuerzel, namen in STRB_DEPARTEMENT_NAMEN.items()
)

# Literal aliases for Pydantic input models. Keep in sync with the runtime
# lists/dicts above — a drift test in tests/test_server.py asserts equality.

ZurichGroup = Literal[
    "arbeit-und-erwerb",
    "basiskarten",
    "bauen-und-wohnen",
    "bevolkerung",
    "bildung",
    "energie",
    "finanzen",
    "freizeit",
    "gesundheit",
    "kriminalitat",
    "kultur",
    "mobilitat",
    "politik",
    "preise",
    "soziales",
    "tourismus",
    "umwelt",
    "verwaltung",
    "volkswirtschaft",
]

GeoLayerId = Literal[
    "schulanlagen",
    "schulkreise",
    "schulwege",
    "stadtkreise",
    "spielplaetze",
    "kreisbuero",
    "sammelstelle",
    "sport",
    "klimadaten",
    "lehrpfade",
    "stimmlokale",
    "sozialzentrum",
    "velopruefstrecken",
    "familienberatung",
]

UgzStation = Literal[
    "Zch_Heubeeribüel",
    "Zch_Rosengartenstrasse",
    "Zch_Schimmelstrasse",
    "Zch_Stampfenbachstrasse",
]
MeteoParameter = Literal["Hr", "RainDur", "StrGlo", "T", "WD", "WVs", "WVv", "p"]
AirParameter = Literal["NO", "NO2", "NOx", "O3", "PM10", "PM2.5"]

WaterStation = Literal["tiefenbrunnen", "mythenquai"]
TourismLanguage = Literal["de", "en", "fr", "it"]
OutputFormat = Literal["markdown", "json"]
