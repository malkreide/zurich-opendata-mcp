> 🇨🇭 **Teil des [Swiss Public Data MCP Portfolios](https://github.com/malkreide)**

# 🏙️ Zurich Open Data MCP Server

[![PyPI](https://img.shields.io/pypi/v/zurich-opendata-mcp)](https://pypi.org/project/zurich-opendata-mcp/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![MCP](https://img.shields.io/badge/MCP-Model%20Context%20Protocol-purple)](https://modelcontextprotocol.io/)
[![No Auth Required](https://img.shields.io/badge/auth-none%20required-brightgreen)](https://github.com/malkreide/zurich-opendata-mcp)
![CI](https://github.com/malkreide/zurich-opendata-mcp/actions/workflows/ci.yml/badge.svg)

🌐 **[English](README.md)** | **Deutsch**

MCP (Model Context Protocol) Server für den KI-gestützten Zugriff auf **Open Data der Stadt Zürich**.

> Ermöglicht Claude, ChatGPT und anderen MCP-kompatiblen KI-Assistenten den direkten Zugriff auf rund 950 Datensätze (davon rund 250 des Kantons Zürich), Geodaten, Parlamentsgeschäfte, Stadtratsbeschlüsse, Tourismusdaten, Linked Data und Echtzeit-Umwelt-/Mobilitätsinformationen der Stadt Zürich. **23 Tools (+3 deprecated Aliase), 5 Resources, 6 APIs.**

### Demo

![Demo: Claude nutzt zurich_parking_live und zurich_air_quality](docs/assets/demo.svg)

## ✨ Features

### CKAN Open Data (data.stadt-zuerich.ch)
- **`zurich_search_datasets`** – Volltextsuche mit Solr-Syntax über rund 950 Datensätze
- **`zurich_get_dataset`** – Vollständige Metadaten und Download-URLs eines Datensatzes
- **`zurich_datastore_query`** – Tabellarische Daten direkt abfragen (Filter, Sortierung)
- **`zurich_datastore_sql`** – SQL-Abfragen auf dem DataStore
- **`zurich_list_categories`** – 19 thematische Kategorien durchsuchen
- **`zurich_list_tags`** – Tags für thematische Suche

### Echtzeit-Umweltdaten
- **`zurich_weather_live`** – 🌤️ Aktuelle Wetterdaten (Temperatur, Feuchte, Druck, Regen) von 4 UGZ-Stationen
- **`zurich_air_quality`** – 🌬️ Live-Luftqualität (NO₂, O₃, PM10, PM2.5) mit WHO-Grenzwerten
- **`zurich_water_weather`** – 🌊 Zürichsee-Daten (Wassertemperatur, Pegel, Wind) im 10-Minuten-Raster; die Stadt veröffentlicht sie in Schüben, die Ausgabe nennt deshalb das Alter des neuesten Werts

### Echtzeit-Mobilitätsdaten
- **`zurich_pedestrian_traffic`** – 🚶 Passantenfrequenzen Bahnhofstrasse und Lintheschergasse (4 Standorte, Stundenwerte in UTC, nicht live; Lizenz CC BY, Quelle nennen)
- **`zurich_vbz_passengers`** – 🚊 VBZ-Fahrgastzahlen (800'000+ Datensätze, alle Linien/Haltestellen)
- **`zurich_parking_live`** – 🅿️ Echtzeit-Belegung von 36 Parkhäusern (ParkenDD)

### Geoportal (WFS Geodaten)
- **`zurich_geo_layers`** – 📍 14 verfügbare Geodaten-Layer auflisten
- **`zurich_geo_features`** – 📍 GeoJSON-Features abrufen (Schulanlagen, Quartiere, Spielplätze, Klimadaten u.v.m.)

### Gemeinderat (Paris API)
- **`zurich_parliament_search`** – 🏛️ Gemeinderatsgeschäfte durchsuchen (Interpellationen, Motionen, Postulate)
- **`zurich_parliament_members`** – 🏛️ Ratsmitglieder suchen (Partei, Kommissionen, Mandate)

### Zürich Tourismus
- **`zurich_tourism`** – 🏨 Attraktionen, Restaurants, Hotels, Events (Schema.org-Daten, 4 Sprachen)

### Linked Data (SPARQL)
- **`zurich_sparql`** – 📊 SPARQL-Abfragen auf dem statistischen Linked Data Endpoint *(Endpunkt noch nicht produktiv — das Tool ist **standardmässig nicht registriert**; Opt-in via Umgebungsvariable `ZURICH_OPENDATA_ENABLE_SPARQL=1`)*

### Stadtratsbeschlüsse
- **`zurich_strb_search`** – 📜 Volltextsuche in öffentlichen Stadtratsbeschlüssen (Titel, Departement, Datumsbereich)
- **`zurich_strb_by_department`** – 📜 Alle Beschlüsse eines Departements (z.B. `SSD`, `FD`, `PRD`)
- **`zurich_strb_detail`** – 📜 Einzelner Beschluss anhand der `NNNN/JJJJ`-Nummer

*(Die bisherigen Namen `search_stadtratsbeschluesse`, `get_beschluesse_by_departement` und `get_stadtratsbeschluss_detail` bleiben bis zur nächsten Major-Version als deprecated Aliase verfügbar.)*

### Analyse-Tools
- **`zurich_analyze_datasets`** – Umfassende Analyse: Relevanz, Aktualität, Datenstruktur
- **`zurich_catalog_stats`** – Katalog-Übersicht mit Statistiken, auch wie viele Datensätze unter welcher Lizenz stehen
- **`zurich_find_school_data`** – Kuratierte Suche nach schulrelevanten Datensätzen

### MCP Resources
- `zurich://dataset/{name}` – Datensatz-Metadaten
- `zurich://category/{group_id}` – Kategorie-Details
- `zurich://parking` – Aktuelle Parkplatzdaten
- `zurich://geo/{layer_id}` – GeoJSON-Geodaten (14 Layer)
- `zurich://tourism/categories` – Tourismus-Kategorien

## 🚀 Installation

### Voraussetzungen
- Python 3.11+
- pip oder uv
- `mcp[cli]` 2.x — wird automatisch installiert; der Server nutzt die 2.x-API
  (`mcp.server.mcpserver`) und läuft nicht mit `mcp` 1.x

> **Version 0.6.0 oder neuer verwenden.** Release `0.5.1` deklarierte
> `mcp[cli]>=1.28.1` ohne Obergrenze. Nachdem `mcp` 2.0.0 das Modul
> `mcp.server.fastmcp` entfernt hatte, löste jede Neuinstallation von `0.5.1`
> auf 2.0.0 auf und scheiterte beim Import mit `ModuleNotFoundError`. `0.6.0`
> nutzt die 2.x-API und pinnt `>=2.0.0,<3`. Wer auf `0.5.1` festgepinnt ist,
> sollte aktualisieren — für dieses Release existiert keine funktionierende
> Konfiguration mehr.

### Installation
```bash
# Klonen
git clone https://github.com/malkreide/zurich-opendata-mcp.git
cd zurich-opendata-mcp

# Installieren
pip install -e .

# Oder mit uv
uv pip install -e .
```

## ⚙️ Konfiguration

### Claude Desktop

Editiere `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

```json
{
  "mcpServers": {
    "zurich-opendata": {
      "command": "python",
      "args": ["-m", "zurich_opendata_mcp.server"],
      "env": {}
    }
  }
}
```

Alternativ mit dem installierten Kommando:

```json
{
  "mcpServers": {
    "zurich-opendata": {
      "command": "zurich-opendata-mcp"
    }
  }
}
```

### Claude Code (CLI)

```bash
claude mcp add zurich-opendata -- python -m zurich_opendata_mcp.server
```

### Cursor / VS Code

Füge zu `.vscode/settings.json` hinzu:

```json
{
  "mcpServers": {
    "zurich-opendata": {
      "command": "python",
      "args": ["-m", "zurich_opendata_mcp.server"]
    }
  }
}
```

## 💬 Beispiel-Abfragen

Nach der Konfiguration kannst du in Claude fragen:

### Open Data
- *«Welche Datensätze gibt es zu Schulen in Zürich?»*
- *«Zeig mir die Schulferien der Volksschule»*
- *«Analysiere die verfügbaren Geodaten»*

### Echtzeit-Daten
- *«Wie warm ist es gerade in Zürich?»* → `zurich_weather_live`
- *«Wie ist die Luftqualität heute?»* → `zurich_air_quality`
- *«Was ist die aktuelle Wassertemperatur im Zürichsee?»* → `zurich_water_weather`
- *«Wie viele freie Parkplätze gibt es gerade?»* → `zurich_parking_live`
- *«Wie viele Leute sind gerade auf der Bahnhofstrasse?»* → `zurich_pedestrian_traffic`

### Geodaten
- *«Zeig mir alle Schulanlagen in Zürich als GeoJSON»* → `zurich_geo_features`
- *«Welche Geodaten-Layer gibt es?»* → `zurich_geo_layers`
- *«Wo sind die Spielplätze in Zürich?»*

### Gemeinderat
- *«Welche Vorstösse zum Thema Schule gab es im Gemeinderat?»* → `zurich_parliament_search`
- *«Welche Ratsmitglieder gehören der SP an?»* → `zurich_parliament_members`

### Stadtratsbeschlüsse
- *«Such Stadtratsbeschlüsse zur Volksschule aus 2025»* → `zurich_strb_search`
- *«Liste alle SSD-Beschlüsse im Jahr 2025»* → `zurich_strb_by_department`
- *«Zeig Stadtratsbeschluss 1203/2025»* → `zurich_strb_detail`

### Tourismus
- *«Welche Restaurants empfiehlt Zürich Tourismus?»* → `zurich_tourism`

## 🔗 Datenquellen

| API | Endpoint | Daten |
|-----|----------|-------|
| **CKAN** | data.stadt-zuerich.ch/api/3/ | rund 950 Open-Data-Datensätze, davon rund 250 des Kantons Zürich (Stand Dezember 2026) |
| **Geoportal WFS** | ogd.stadt-zuerich.ch/wfs/geoportal | 14 Geodaten-Layer (GeoJSON) |
| **Paris API** | gemeinderat-zuerich.ch/api | Parlamentsgeschäfte & Mitglieder |
| **Zürich Tourismus** | zuerich.com/en/api/v2/data | Attraktionen, Restaurants, Hotels |
| **SPARQL** | ld.stadt-zuerich.ch/query | Linked Open Data / Statistiken |
| **ParkenDD** | api.parkendd.de/Zuerich | Echtzeit-Parkplatzbelegung |

## 📊 Verfügbare Datenkategorien

| Kategorie | ID |
|-----------|-----|
| Arbeit und Erwerb | `arbeit-und-erwerb` |
| Basiskarten | `basiskarten` |
| Bauen und Wohnen | `bauen-und-wohnen` |
| Bevölkerung | `bevolkerung` |
| **Bildung** | **`bildung`** |
| Energie | `energie` |
| Finanzen | `finanzen` |
| Freizeit | `freizeit` |
| Gesundheit | `gesundheit` |
| Kriminalität | `kriminalitat` |
| Kultur | `kultur` |
| Mobilität | `mobilitat` |
| Politik | `politik` |
| Preise | `preise` |
| Soziales | `soziales` |
| Tourismus | `tourismus` |
| Umwelt | `umwelt` |
| Verwaltung | `verwaltung` |
| Volkswirtschaft | `volkswirtschaft` |

## 📍 Verfügbare Geo-Layer

Single Source of Truth: `GEOPORTAL_LAYERS` in [`src/zurich_opendata_mcp/config.py`](src/zurich_opendata_mcp/config.py).

| Layer-ID | Beschreibung |
|----------|-------------|
| `schulanlagen` | Schulstandorte (Kindergärten, Schulhäuser, Horte) |
| `schulkreise` | Schulkreis-Grenzen (Polygone) |
| `schulwege` | Schulweg-Übergänge und Gefahrenstellen |
| `stadtkreise` | Stadtkreis-Grenzen (Polygone) |
| `spielplaetze` | Öffentliche Spielplätze |
| `kreisbuero` | Kreisbüros der Stadt Zürich |
| `sammelstelle` | Abfall-Sammelstellen |
| `sport` | Sportanlagen und -einrichtungen |
| `klimadaten` | Klimadaten (Raster, Temperaturen, Hitzeinseln) |
| `lehrpfade` | Lehrpfade und Bildungswege |
| `stimmlokale` | Abstimmungs- und Wahllokale |
| `sozialzentrum` | Sozialzentren |
| `velopruefstrecken` | Veloprüfstrecken für Schulen |
| `familienberatung` | Familienberatungs-Treffpunkte |

## 🏗️ Projektstruktur

```
zurich-opendata-mcp/
├── src/zurich_opendata_mcp/
│   ├── __init__.py
│   ├── app.py               # Geteilte FastMCP-Instanz
│   ├── server.py            # Konsolen-Entrypoint + Backwards-Compat-Reexports
│   ├── config.py            # Endpunkte, Layer-Maps, Resource-IDs
│   ├── http_client.py       # Geteilter httpx-Client + CKAN-Wrapper
│   ├── formatters.py        # Markdown- + Fehlerformatierung
│   ├── clients/             # API-Clients: paris, sparql, tourism, wfs
│   └── tools/               # @mcp.tool-Implementierungen:
│                            #   catalog, datastore, geo, parliament,
│                            #   realtime, sparql, strb, tourism,
│                            #   resources (zurich:// URIs)
├── tests/                   # respx-Round-Trip-, Unit- und live-markierte Tests
├── audits/                  # Audit-Reports
├── .github/workflows/       # ci.yml + publish.yml (Trusted Publisher)
├── pyproject.toml
├── README.md / README.de.md
├── CONTRIBUTING.md / .de.md
├── SECURITY.md / .de.md
├── CHANGELOG.md
├── CLAUDE.md                # Projekt-Konventionen für Claude
├── LICENSE
└── claude_desktop_config.json
```

## 🧪 Entwicklung

```bash
# Dev-Dependencies installieren
pip install -e ".[dev]"

# Unit- + Validierungstests (kein Netzwerk)
pytest tests/ -m "not live"

# Live-Integrationstests (gegen Live-APIs — opt-in)
pytest tests/ -m live

# Linting
ruff check src/ tests/
```

## 🌐 HTTP-Transport

Standardmässig spricht der Server MCP über stdio. Mit `--http` wird stattdessen
Streamable HTTP bedient:

```bash
zurich-opendata-mcp --http --port 8000              # bindet 127.0.0.1 (Default)
zurich-opendata-mcp --http --host 0.0.0.0 --port 8000
```

| Option | Bedeutung | Default |
|---|---|---|
| `--http` | Streamable HTTP statt stdio | _(aus → stdio)_ |
| `--host` | Bind-Adresse | `127.0.0.1` |
| `--port` | Bind-Port (1–65535) | `8000` |
| `MCP_ALLOWED_HOSTS` | Kommagetrennte Namen, unter denen dieser Server erreichbar ist, **mit Port** (z. B. `zurich.example.ch:8000`). Anfragen unter einem anderen `Host` erhalten **421**; Loopback bleibt erlaubt, damit Container-Health-Checks weiter funktionieren. | _(nicht gesetzt)_ |

**Der Loopback-Default ist Absicht.** Ein Bind auf `0.0.0.0` macht den Server auf
allen Interfaces erreichbar, für jeden mit Zugriff auf die Maschine — eine
Authentisierung ist nicht vorgeschaltet.

**Setze `MCP_ALLOWED_HOSTS`, sobald du über Loopback hinaus bindest.** Es
schützt vor **DNS-Rebinding**: Eine Seite in deinem Netz lässt ihren eigenen
Hostnamen auf die Adresse dieses Servers auflösen und spricht ihn dann aus dem
Browser an. Aus Sicht des Browsers ist diese Anfrage Same-Origin, keine
Origin-Regel greift also — nur die `Host`-Prüfung tut es.

Bleibt die Variable bei einem Nicht-Loopback-Bind ungesetzt, ist die Prüfung
**aus** und es wird gewarnt. Das ist nur dann der richtige Default, wenn etwas
Vorgelagertes den `Host` validiert. Geraten wird sie bewusst nicht: bei `0.0.0.0`
ist der erreichbare Name im Prozess nicht bekannt, und ein falscher Rateversuch
würde genau das Deployment, das er schützen soll, mit 421 auf jede Anfrage
abweisen.

## MCP-Protokollversion

Dieser Server bedient **zwei Protokoll-Aeren** ueber denselben Endpunkt. Die
erste Anfrage einer Verbindung entscheidet, welche gilt; ein spaeterer Anspruch
aus der jeweils anderen Aera wird abgewiesen.

| Aera | Revision | Wer sie erreicht |
|---|---|---|
| `initialize`-Handshake | `2024-11-05` … **`2025-11-25`** | Was heutige Clients sprechen. Der Server antwortet mit der angefragten Revision — oder mit der Obergrenze `2025-11-25`, wenn die Anfrage etwas Neueres verlangt. |
| Pro-Request-Envelope | **`2026-07-28`** | Eine Anfrage mit dem `2026-07-28`-`_meta`-Envelope oeffnet eine moderne Verbindung. |

Beide Revisionen sind in
[`tests/test_protocol_version.py`](tests/test_protocol_version.py) gepinnt, und
das Gate prueft sie doppelt: es **misst** die Revision, die ein
In-Prozess-`mcp.Client` gegen diesen Server tatsaechlich aushandelt (beide
Aeren, ueber einen Speicher-Transport — ohne ASGI, ohne Netz), und es **liest**
die SDK-Konstanten, damit ein Dependabot-Bump von `mcp` keine der beiden still
verschieben kann. Der gemessene Teil ist der lasttragende: er faellt auch dann,
wenn eine Aera nicht mehr bedient wird, waehrend ihre Konstante unveraendert
bleibt.

Zu beachten: `LATEST_PROTOCOL_VERSION` im SDK ist ein Alias auf die **moderne**
Aera, nicht auf die Handshake-Aera — wer nur dagegen pinnt, laesst genau die
Aera frei wandern, die heutige Clients tatsaechlich aushandeln.

### Was dieser Server auf `2026-07-28` nativ tut

Die Revision ist nicht bloss eine Zahl, die das SDK erreicht. Drei ihrer
Aenderungen verlangen etwas vom Server selbst; dieser beantwortet alle drei:

| Spec-Aenderung | Was dieser Server tut |
|---|---|
| **SEP-2549** — `ttlMs` / `cacheScope` auf den auflistenden Methoden | `tools/list`, `resources/list`, `resources/templates/list` und `server/discover` tragen `ttlMs` 300000, `cacheScope` `public`. Ohne sie antwortet das SDK «sofort veraltet, nie geteilt» — fuer Verzeichnisse, die beim Import feststehen. `resources/read` bleibt bewusst ohne Hinweis: das waere eine Zusicherung ueber den Inhalt statt ueber das Verzeichnis. |
| **SEP-2575** — kein `initialize` mehr, Identitaet reist pro Resultat | Das `_meta` jedes Resultats traegt `io.modelcontextprotocol/serverInfo` mit Name, Titel, **Version**, Beschreibung und `websiteUrl`. Ein `MCPServer` ohne `version=` stempelt auf jede einzelne Antwort einen leeren String, und das SDK setzt nichts ein. |
| **SEP-2575** — `server/discover` ist der einzig verbliebene Ort fuer die Anleitung | Der Server liefert `instructions` mit; auch ein zustandsloser Aufrufer, der nie ein `initialize` schickt, erfaehrt die Reihenfolge Katalog → Resource-UUID → DataStore und wie lange ein Echtzeitwert gilt. |

Minor #3 (`tools/list` **SOLL** deterministisch sortiert sein) ist ueber die
Einfuegereihenfolge des Tool-Managers erfuellt, die der in `server.py`
festgelegten Importreihenfolge folgt; ein Test haelt die Draht-Reihenfolge
dagegen.

Eine Eigenschaft gehoert dem SDK, nicht diesem Server: weil
`subscriptions/listen` bedient wird, meldet der Capability-Block `listChanged`
und `resources.subscribe`. Die Verzeichnisse dieses Servers stehen beim Import
fest, er sendet nie eine Aenderungsmeldung. Das ist nachgemessen und bewusst so
belassen — die Capability sagt, dass die Methode bedient wird, und das stimmt.

**Update-Politik.** Faellt das Gate, die Konstante nicht blind nachziehen: erst
das Spec-Changelog zwischen den beiden Revisionen lesen, pruefen, ob sich der
Server weiterhin richtig verhaelt, dann Konstante, diesen Abschnitt, `README.md`
und [`CHANGELOG.md`](CHANGELOG.md) gemeinsam bewegen.

## Sicherheit & Grenzen

- **Nur-Lesen:** Alle Tools verwenden ausschliesslich HTTP-GET-Anfragen — es werden keine Daten geschrieben, verändert oder gelöscht.
- **Keine Personendaten:** Die APIs liefern offene Stadtdatensätze (Parkplatzbelegung, Wettermessungen, Parlamentsgeschäfte). Keine personenbezogenen Daten werden durch diesen Server verarbeitet oder gespeichert.
- **Rate Limits:** CKAN-Suche und ParkenDD sind öffentliche APIs ohne dokumentierte Rate Limits; `rows`- und `limit`-Parameter konservativ einsetzen. Jede Anfrage an eine Quelle hat ein Budget von 25 Sekunden, Wiederholungen eingeschlossen. Darin werden Verbindungsfehler, Timeouts, HTTP 5xx und 429 mit gestreutem, exponentiell wachsendem Abstand wiederholt (höchstens 4 Versuche, `Retry-After` wird beachtet); andere 4xx-Antworten nicht. Der Verbindungsaufbau bricht nach 10 Sekunden ab, sodass eine Verbindung, die nie zustande kommt, mindestens zweimal versucht wird.
- **Datenaktualität:** Echtzeit-Tools (Parkplätze, Wetter, Luftqualität) spiegeln den Upstream-Stand zum Abfragezeitpunkt wider. Messdaten werden nie gecacht; einzig die Auflösung der aktuellen Jahres-Ressourcen-ID der UGZ-Datensätze (Wetter/Luftqualität) wird 24h im Prozess gecacht.
- **Nutzungsbedingungen:** Die Daten unterliegen den Nutzungsbedingungen der jeweiligen Quelle — [data.stadt-zuerich.ch](https://data.stadt-zuerich.ch), [ParkenDD](https://github.com/offenesdresden/ParkAPI), [gemeinderat-zuerich.ch](https://www.gemeinderat-zuerich.ch). Der grösste Teil des Katalogs steht unter CC0 (Open by Default seit 2021), aber nicht alles: Im Dezember 2026 standen 29 von 950 Datensätzen unter CC BY oder CC BY-SA. Diese verlangen die Nennung der Quelle, CC BY-SA zusätzlich die Weitergabe unter derselben Lizenz. `zurich_get_dataset` nennt die Lizenz je Datensatz, `zurich_catalog_stats` die aktuelle Verteilung.
- **Nur aus der Schweiz erreichbar (gemessen am 31.12.2026):** Das Geoportal-WFS (`www.ogd.stadt-zuerich.ch`) und die Paris API (`www.gemeinderat-zuerich.ch`) liegen im eigenen Netz der Stadt Zürich. Am 31.12.2026 antwortete dieses Netz nur den beiden Messpunkten in Zürich; Messpunkte in Österreich, Deutschland, den Niederlanden, Serbien, Japan, den USA und Kanada bekamen keine Verbindung. Am 18.12.2026 waren erst die USA und Kanada gesperrt. Läuft der Server ausserhalb der Schweiz, auch in einer ausländischen Cloud-Region oder auf einem GitHub-Runner, liefern `zurich_geo_features`, `zurich_parliament_search` und `zurich_parliament_members` deshalb keine Daten: Sie melden, dass die Quelle innerhalb von 25 Sekunden nicht geantwortet hat, und die Resource `zurich://geo/{layer_id}` gibt einen Fehler zurück. Ob die Sperre gewollt ist und wie lange sie gilt, ist nicht bekannt; siehe [#151](https://github.com/malkreide/zurich-opendata-mcp/issues/151). CKAN auf `data.stadt-zuerich.ch`, ParkenDD und Zürich Tourismus liegen anderswo und sind nicht betroffen.
- **Keine Gewähr:** Dieses Projekt ist eine Community-Initiative ohne Verbindung zur Stadt Zürich oder den API-Anbietern. Verfügbarkeit hängt von den vorgelagerten APIs ab.

---

## 🤝 Mitwirken

Beiträge sind willkommen — siehe [CONTRIBUTING.de.md](CONTRIBUTING.de.md) ([English](CONTRIBUTING.md)).

## 🔒 Sicherheit

Nur lesend, keine Personendaten, keine Authentifizierung, eine feste Menge von
Public-Data-Endpunkten. Den vollständigen Sicherheitsstatus und die akzeptierten
Restrisiken finden Sie in [SECURITY.de.md](SECURITY.de.md) ([English](SECURITY.md)).

## 📜 Lizenz

MIT License — siehe [LICENSE](LICENSE). Alle genutzten Daten stehen unter offenen
Lizenzen, die meisten unter CC0 (Open by Default seit 2021); einzelne Datensätze
verlangen die Nennung der Quelle (CC BY, CC BY-SA).

## 👤 Autorin

Hayal Oezkan · [malkreide](https://github.com/malkreide)

---

*Powered by [Model Context Protocol](https://modelcontextprotocol.io/) • 6 APIs • 23 Tools • 5 Resources*
