# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Tool-Beschreibungen in Alltagssprache.** Zehn Tools nennen jetzt auch die
  Wörter, mit denen Leute fragen (Stadtparlament, Feinstaub, Parkhäuser,
  Schulhäuser). Stadtrat (Stadtregierung) und Gemeinderat (Stadtparlament)
  verweisen aufeinander. `zurich_strb_search` heisst nicht mehr «Volltext»:
  Gesucht wird nur im Titel. Der Parametertext von `party` sagt neu, dass der
  Filter zusammen mit `commission` nicht wirkt. Namen, Parameter und
  Antworten bleiben gleich.

- **Beide READMEs: Geoportal und Paris API antworten nur noch aus der
  Schweiz** (#151). Der Hinweis vom 18.12.2026 nannte die USA und Kanada und
  hielt Europa und Asien für unbetroffen. Das stimmt nicht mehr: Am 31.12.2026
  verbanden sich über check-host.net nur die zwei Messpunkte in Zürich, die
  zehn übrigen (Österreich, Deutschland, Niederlande, Serbien, Japan, USA,
  Kanada) nicht. Positivkontrolle im selben Durchgang:
  `geodesy.geo.admin.ch` antwortete allen zwölf mit 200. Am Code ändert sich
  nichts.

### Fixed

- **`zurich_water_weather` antwortet, bevor der Client aufgibt.** Lädt die
  Quelle ihre Tabelle neu, fragt das Tool bis zu neunmal nach. Begrenzt waren
  nur die Pausen (45 s), nicht die Abfragen dazwischen. Mit 2 s je Abfrage
  ergab das simuliert 65 s, und viele Clients brechen nach 60 s ab. Neu gilt
  ein Budget von 55 s für Pausen und Abfragen zusammen
  (`WATER_TOTAL_BUDGET`). Der Hinweis auf die leere Messreihe nennt die
  tatsächliche Zahl der Abfragen und die tatsächliche Dauer. Befund aus dem
  Codex-Review zu PR #156.

### Security

- `sqlparse` auf 0.6.1 gehoben, im Lock und als Floor (`>=0.6.0` ->
  `>=0.6.1`). 0.6.0 trägt CVE-2026-112307: Mit `output_format='php'` kann
  fremdes SQL PHP-Code in den erzeugten Schnipsel einschleusen. Dieser Server
  ruft nur `sqlparse.parse()` auf und nutzt die PHP-Ausgabe nicht.

## [0.8.6] - 2026-12-20

Patch für die Fussgängerfrequenzen. `zurich_pedestrian_traffic` lieferte
weniger, als es versprach, und sagte zu wenig über das, was es lieferte.
`limit` zählte Zeilen statt Stunden, die Vorgabe «24 Stundenwerte» ergab also
sechs Stunden. Die Zeitpunkte sahen aus wie Zürcher Zeit, waren aber UTC. Das
Tool nannte die Werte «stündlich aktualisiert», obwohl der neueste am
20.12.2026 über sieben Stunden alt war. Es verschwieg auch, dass die Daten
unter CC BY stehen, und kannte nur drei der vier Standorte.

Jetzt zählt `limit` Stunden. Die Ausgabe weist die Zeitpunkte als UTC aus,
nennt das Alter des neuesten Werts, die Zahl der ungeprüften Werte und die
Lizenz samt Herausgeber. **Eine Vorgabe ändert sich:** `limit` steht auf 6
Stunden statt 24. Ohne Argument kommen damit dieselben 24 Zeilen wie bisher.
Wer `limit` ausdrücklich setzt, bekommt jetzt rund viermal so viele Zeilen:
`limit=24` ergibt 24 Stunden, also 96 Zeilen statt 24. Name und Bereich
(1 bis 168) bleiben. Die JSON-Ausgabe hat sieben neue Felder, entfernt wird
keines.

Gemessen auf dem Release-Stand: 537 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen. Die Unit-Suite läuft auch mit den neusten Versionen von `mcp`,
`httpx` und `pydantic` durch, die eine freie Installation heute zieht. Das
Wheel installiert sich frei aufgelöst in ein leeres venv und schliesst einen
MCP-Handshake ab (26 Tools); seine Metadaten-Version 2.5 nimmt die
Publish-Action an. Gegen die Quelle grün sind 29 von 32 Live-Tests, darunter
die Fussgängerfrequenzen und beide UGZ-Driftalarme. Rot sind weiterhin die
drei zu Geoportal und Gemeinderat: Aus der Cloud-Umgebung setzen beide Hosts
die Verbindung nach rund 13 s zurück, bevor TLS zustande kommt (Issue #151).
Ihr Code ist seit 0.8.3 unverändert.

### Fixed

- **`zurich_pedestrian_traffic` weist die Zeitpunkte als UTC aus und nennt das
  Alter des neuesten Werts.** Die Quelle liefert die Zeitpunkte in UTC
  (`2026-12-20T06:00:00Z`). Die Tabelle schnitt das `Z` ab und zeigte
  «2026-12-20T06:00», was sich wie Zürcher Zeit las, eine Stunde daneben,
  im Sommer zwei. Dazu stand im Kopf «stündlich aktualisiert». Der Katalog
  der Stadt gibt zwar `stuendlich` an, gemessen am 20.12.2026 war der
  neueste Wert aber von 06:00 UTC, zuletzt aktualisiert um 06:53 UTC. Um
  11:03, 11:24 und 13:40 UTC war er immer noch der neueste, zuletzt 7 h
  40 Min. alt. Ein Modell, das nach dem aktuellen Betrieb gefragt wurde,
  konnte also Werte von heute früh als aktuell ausgeben.

  Jetzt steht in der Spalte «Zeitpunkt (UTC)» die Zeit als «2026-12-20
  06:00». Darüber steht eine Zeile **Stand** mit dem Alter des neuesten
  Werts und der Bitte, es bei Fragen nach dem aktuellen Betrieb
  mitzunennen, wie beim Wasserwetter. Der Kopf sagt «Zeitpunkte in UTC,
  nicht live». Die Beschreibung nennt den Abstand Zürichs zu UTC. Liefert
  die Quelle einen Zeitpunkt ohne lesbare Zeitzone, behauptet das Tool
  kein UTC: Die Zelle trägt dann «(Zeitzone unbekannt)», und die Stand-Zeile
  sagt, dass das Alter unbekannt ist. Die Umrechnung in Zürcher Zeit ist
  bewusst nicht enthalten. Sie bräuchte unter Windows das Paket `tzdata`,
  das keine Abhängigkeit ist.

  Neu gezählt werden ungeprüfte Werte. Die neuesten 32 Zeilen, ab 19.12.,
  23:00 UTC, führt die Quelle als `unverified`, alle älteren als geprüft.
  Die Ausgabe sagt, wie viele der gezeigten es sind. Die JSON-Ausgabe hat
  drei neue Felder: `newest_utc`, `age_minutes` und `unverified`.

  Belegt mit den Aufzeichnungen vom 20.12.2026, die die Zeitzone und
  `unverified` tragen. Der Live-Test schlägt an, wenn die Quelle die
  Zeitzone nicht mehr liefert.

- **`zurich_pedestrian_traffic`: `limit` zählt Stunden, wie beschrieben,
  nicht Zeilen.** Das Feld hiess «Anzahl Stundenwerte (max. 168)», ging aber
  unverändert an die Quelle, und dort zählt `limit` Zeilen. Je Stunde gibt es
  eine Zeile pro Standort. Gemessen am 20.12.2026: vier Zeilen je Stunde,
  ohne Lücke über die neuesten 178 Stunden. Die Vorgabe 24 lieferte also sechs
  Stunden, das Maximum 168 nur 42 statt einer Woche. Wer nach den letzten 24
  Stunden fragte, bekam still ein Viertel davon.

  Jetzt fragt das Tool zuerst die Zeitstempel der neuesten Zeilen ab, nur
  diese Spalte. Danach holt es alle Zeilen genau der neuesten `limit` Stunden,
  mit einem Filter auf diese Zeitstempel und je Stunde nach Standort sortiert.
  `distinct` hilft dabei nicht: Die Quelle wendet es erst nach dem Limit an,
  `limit=24` ergab sechs Zeitstempel. Die Ausgabe nennt jetzt Stunden und
  Messwerte («24 Stunden, 96 Messwerte»). Die JSON-Ausgabe hat zwei neue
  Felder, `hours` und `hint`.

  Kommen weniger Stunden als verlangt, sagt die Antwort es und nennt den
  Grund. Entweder führt die Quelle im Moment nicht mehr Zeilen, etwa während
  eines Neuimports, oder eine Stunde hat mehr Zeilen, als das Tool abfragt
  (zehn je Stunde). Werden Zeilen gekürzt, sagt sie auch das.

  **Die Vorgabe ist jetzt 6 Stunden statt 24.** Der Aufruf ohne Argumente
  liefert damit dieselben 24 Zeilen wie bisher, jetzt korrekt beschriftet.
  Mit 24 Stunden wüchse er im JSON-Format von rund 36 kB auf rund 155 kB.
  Wer mehr will, gibt `limit` an: 24 Stunden sind 96 Zeilen, eine Woche 672.
  Im JSON-Format ist eine Woche rund 1 MB gross, weil jede Zeile alle rund 40
  Felder der Quelle mitbringt.

  Belegt mit zwei neu **aufgezeichneten** Antworten, Stand 2026-12-20:
  `ckan_fussgaenger_zeitstempel.json` mit den Zeitstempeln für zwei Stunden
  und `ckan_fussgaenger_messwerte.json` mit den Zeilen dieser Stunden, gefiltert
  nach Zeitstempel. `scripts/record_fixtures.py` nimmt die Parameter dafür aus
  `tools/realtime.py`. Die Unit-Tests bilden die Bedeutung von `limit` und
  `filters` der Quelle nach. Der Live-Test schlägt an, wenn `limit=3` nicht
  drei Stunden an allen Standorten liefert.

- **`zurich_pedestrian_traffic` nennt die Lizenz der Daten: CC BY, nicht
  CC0.** Unter den Messwerten stand bisher nur «Daten: data.stadt-zuerich.ch».
  Der Datensatz `hystreet_fussgaengerfrequenzen` ist der einzige der fest
  verdrahteten Echtzeit-Datensätze, der nicht unter CC0 steht. Gemessen am
  20.12.2026: `cc-by`, Herausgeber «Stadtentwicklung, Präsidialdepartement».
  Meteo, Luft, Wasser, VBZ und STRB stehen unter `cc-zero`. Wer die Zahlen
  weitergibt oder veröffentlicht, muss also die Quelle nennen. Ein Modell
  konnte das aus der Antwort nicht erfahren.

  Jetzt fragt das Tool neben den Messwerten auch `package_show` ab, beides
  gleichzeitig. Es nennt Lizenz, Herausgeber und den Link zum Datensatz, bei
  CC BY mit dem Satz, dass die Quelle zu nennen ist. Bei jeder anderen Lizenz
  ausser CC0 steht ein Prüfhinweis. Die JSON-Ausgabe hat dafür zwei neue
  Felder, `dataset` und `license`. Liefert die Quelle keine Lizenz, kommen die
  Messwerte trotzdem. Die Antwort sagt dann «nicht ermittelt», warnt davor,
  auf CC0 zu schliessen, und nennt `zurich_get_dataset` als nächsten Schritt;
  `license` ist dann `null`.

- **`zurich_pedestrian_traffic` beschreibt vier Standorte, nicht drei.** Die
  Beschreibung nannte «3 Standorte (Nord, Mitte, Süd)», Titel und READMEs nur
  die Bahnhofstrasse. Die Quelle misst seit dem 13.03.2024 auch an der
  Lintheschergasse; am 20.12.2026 führte der Datastore vier Standorte mit je
  45 801 Messwerten. In der Ausgabe stand die Lintheschergasse schon immer.
  Nur die Beschreibung kannte sie nicht, und ein Modell wählt das Tool danach
  aus und deutet danach die Antwort. Die Beschreibung des Datensatzes selbst
  spricht noch von «drei Messgebieten» und zählt dann vier auf.

  Belegt mit zwei neuen **aufgezeichneten** Antworten
  (`ckan_fussgaenger_datensatz.json`, `ckan_fussgaenger_messwerte.json`,
  Stand 2026-12-20). `scripts/record_fixtures.py` nimmt Datensatz und
  Ressource aus `config.py`. Der Live-Test schlägt an, wenn die Quelle keine
  Lizenz mehr liefert oder diese nicht mehr `cc-by` ist. Er schlägt auch an,
  wenn ein Standort auftaucht, den die Beschreibung nicht nennt. Korrigiert
  auch in beiden READMEs.

## [0.8.5] - 2026-12-20

Patch für die Katalogübersicht. `zurich_catalog_stats` behauptete, der ganze
Katalog stehe unter CC0, und zeigte nur 15 von 21 Kategorien. Es fehlte unter
anderem Bildung. Jetzt liest das Tool die Lizenzen aus der Quelle: 29 von 950
Datensätzen stehen unter CC BY oder CC BY-SA, für sie ist die Quelle zu
nennen. Es zeigt alle Kategorien mit ihrer Kennung und markiert die zwei, die
die Quelle zählt, aber nicht öffentlich führt. Dafür stellt es eine zweite
Anfrage. Keine Signatur eines Tools ändert sich. Die Textausgabe von
`zurich_catalog_stats` hat einen neuen Abschnitt «Lizenzen», und die
Kategorienzeilen tragen jetzt die Kennung. Dazu kommen zwei
Doku-Korrekturen: die Zahl der Datensätze und ein Hinweis, was aus
Nordamerika nicht erreichbar ist.

Gemessen auf dem Release-Stand: 516 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen. Das Wheel installiert sich frei aufgelöst in ein leeres venv und
schliesst einen MCP-Handshake ab (26 Tools); seine Metadaten-Version 2.5
nimmt die Publish-Action an. Gegen die Quelle grün sind 29 von 32 Live-Tests,
darunter die Katalogstatistik und beide UGZ-Driftalarme. Rot sind weiterhin
die drei zu Geoportal und Gemeinderat: Aus der Cloud-Umgebung setzen beide
Hosts die Verbindung nach rund 13 s zurück, bevor TLS zustande kommt (Issue
#151). Ihr Code ist seit 0.8.3 unverändert.

### Changed

- **Beide READMEs nennen, was aus Nordamerika nicht erreichbar ist** (#151).
  Das Geoportal-WFS und die Paris API liegen im eigenen Netz der Stadt
  Zürich, und dieses nimmt seit Mitte Dezember 2026 keine Verbindungen aus
  den USA und Kanada an. Gemessen am 18.12.2026 über check-host.net: TCP 443
  aus fünf US-Standorten und aus Vancouver ohne Verbindungsaufbau, aus
  Europa und Asien normal; `data.stadt-zuerich.ch` war im selben Lauf von
  überall erreichbar. Betroffen sind `zurich_geo_features`,
  `zurich_parliament_search`, `zurich_parliament_members` und die Resource
  `zurich://geo/{layer_id}`. Am Code ändert sich nichts: Die Tools melden
  schon heute, dass die Quelle nicht antwortet, und die drei roten
  Live-Tests zeigen an, wann die Sperre fällt. Dann fällt auch der Hinweis.

- **`zurich_catalog_stats` markiert Kategorien, die die Quelle nicht
  öffentlich führt.** Die Facette `groups` zählt jede Kategorie, an der ein
  öffentlicher Datensatz hängt, auch eine, die in der Kategorienliste der
  Quelle fehlt. Am 20.12.2026 waren das `bevoelkerung` (3 Datensätze, darunter
  `ssd_schulferien`) und `mobilitaet` (1). Sie standen als zweites
  «Bevölkerung» und zweites «Mobilität» in der Übersicht, und `group_show`
  verweigert sie mit HTTP 403. Das Tool fragt dafür zusätzlich `group_list`
  ab, mit ausdrücklichem `limit`. Es markiert solche Zeilen mit «nicht
  öffentlich geführt» und nennt als nächsten Schritt die Suche
  `query="groups:<Kennung>"`, die ihre Datensätze findet. Scheitert die
  Abfrage, steht die Übersicht trotzdem; sie sagt dann, dass die Prüfung
  nicht möglich war, statt alle Kategorien stillschweigend als öffentlich
  auszugeben.

  Belegt mit einer neuen **aufgezeichneten** Antwort auf genau diese Abfrage
  (`ckan_group_list_namen.json`, 21 Kennungen); `scripts/record_fixtures.py`
  nimmt die Parameter dafür aus `tools/catalog.py`. Der Live-Test schlägt an,
  wenn eine Kategorie aus der Liste als nicht öffentlich markiert wird oder
  die Prüfung nicht lief.

### Fixed

- **Die Zahl der Katalog-Datensätze stimmt wieder: rund 950, davon rund 250
  des Kantons Zürich.** Am 14.12.2026 hat die Stadt 251 Datensätze des
  Kantons in ihren Katalog übernommen. Sie tragen das Kürzel `ktzh_`, als
  Herausgeber kantonale Ämter und als Organisation «Stadt Zürich»; gepflegt
  werden sie von «Open Data Zürich», und die Übernahme wird täglich
  aufgefrischt. Am 18.12.2026 meldeten `package_search` und die Webseite des
  Katalogs übereinstimmend 950 Datensätze: 253 des Kantons und 697 der Stadt.

  Korrigiert in beiden READMEs, `EXAMPLES.md` und im Modul-Docstring von
  `server.py`. Keine Tool-Beschreibung nennt die Zahl, und die Ausgabe der
  Suche weist die Herkunft schon heute unter «Autor» aus.

- **`zurich_catalog_stats` behauptet nicht mehr, der ganze Katalog stehe unter
  CC0.** Die Zeile «Lizenz: Creative Commons CC0» war fest eingetragen. Am
  18.12.2026 standen 29 von 950 Datensätzen unter CC BY oder CC BY-SA, 12
  davon von Dienststellen der Stadt, 11 von Zürich Tourismus. Für sie ist die
  Quelle zu nennen, bei CC BY-SA zusätzlich unter derselben Lizenz
  weiterzugeben. Ein Modell, das der Pauschalangabe folgte, konnte das
  Gegenteil raten.

  Jetzt fragt das Tool die Facette `license_id` ab und nennt jede Lizenz mit
  ihrer Anzahl, dazu wie viele Datensätze nicht unter CC0 stehen und dass
  `zurich_get_dataset` die Lizenz je Datensatz nennt. Liefert die Quelle die
  Facette nicht, meldet es «Nicht ermittelt» und behauptet nichts. Die
  Facette `tags` wird nicht mehr angefragt: Das Tool zeigte sie nie an,
  seine Beschreibung versprach sie aber.

  Belegt mit einer neuen **aufgezeichneten** Antwort auf genau die Anfrage
  des Tools (`ckan_katalog_statistik.json`); `scripts/record_fixtures.py`
  nimmt die Parameter dafür aus `tools/catalog.py`. Weil das Skript nur
  gesamthaft aufzeichnet, sind die übrigen Katalog-Fixtures mit neu
  aufgezeichnet (Stand 2026-12-18). Der Live-Test schlägt an, wenn die
  Quelle die Facette nicht mehr liefert. Korrigiert auch in beiden READMEs
  und `EXAMPLES.md`.

- **`zurich_catalog_stats` zeigt alle Kategorien, nicht nur 15.** Die Anfrage
  begrenzte jede Facette mit `facet.limit=15`, und die Quelle führt mehr
  Kategorien. Gemessen am 20.12.2026: Mit der Grenze kamen 15 von 21
  Einträgen zurück, es fehlten **Bildung**, Finanzen, Kriminalität und
  Preise. Die Übersicht sah vollständig aus und sagte nichts über den
  Schnitt. Jetzt geht `facet.limit=-1` hinaus; CKAN liest einen negativen
  Wert als «ohne Grenze». Ohne den Parameter gälte CKANs Vorgabe von 50
  Einträgen je Facette, heute genug, aber eine Grenze, die das Tool nicht
  sieht. Die Formate bleiben auf die zehn häufigsten gekürzt, so wie die
  Überschrift es sagt.

  Jede Kategorie steht jetzt mit ihrer Kennung da, etwa
  «**Bildung** (`bildung`): 9». Der Anzeigename ist nicht eindeutig: Die
  Facette führt «Bevölkerung» und «Mobilität» je zweimal. `bevoelkerung` (3
  Datensätze) und `mobilitaet` (1) stehen nicht in der Kategorienliste der
  Quelle, und `group_show` verweigert sie mit HTTP 403; an `bevoelkerung`
  hängt unter anderem `ssd_schulferien`. Das Tool zeigt sie, wie die Quelle
  sie zählt.

  Belegt mit **beiden** aufgezeichneten Antworten, mit und ohne die Grenze
  (`ckan_katalog_statistik.json`, `ckan_katalog_statistik_limit15.json`);
  der Unit-Test antwortet je nach gesendeter Grenze mit der passenden
  Aufzeichnung. Der Live-Test prüft, dass jede Kategorie, die die Quelle mit
  Datensätzen führt, in der Übersicht steht. Mit der Grenze von 0.8.4
  schlägt er an und nennt die vier fehlenden. Die übrigen Fixtures sind mit
  neu aufgezeichnet (Stand 2026-12-20).

## [0.8.4] - 2026-12-17

Patch für das Wasserwetter. Während die Stadt die Messreihen neu einspielt,
liefert die Quelle bis knapp 30 s lang eine leere Tabelle, und das Tool
meldete daraus «Keine Daten». Jetzt fragt es bis zu 45 s nach. Bleibt die
Tabelle leer, sagt es, dass das keine Auskunft über die Messwerte ist. Zudem
nennt es das Alter des neuesten Werts, statt Echtzeit zu behaupten: Die Stadt
veröffentlicht in Schüben, gemessen lag das Alter zwischen 17 Minuten und
4 h 46 Min. Keine Signatur eines Tools ändert sich. Die JSON-Ausgabe von
`zurich_water_weather` erhält die Felder `newest_utc` und `age_minutes`, im
Leerfall `hint`.

Gemessen auf dem Release-Stand: 509 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen. Das Wheel installiert sich in ein leeres venv und schliesst einen
MCP-Handshake ab (26 Tools). Gegen die Quelle grün sind 29 von 32 Live-Tests,
darunter das Wasserwetter und beide UGZ-Driftalarme. Rot sind weiterhin die
drei zu Geoportal und Gemeinderat: Aus der Cloud-Umgebung bricht die
Verbindung zu beiden Hosts ab, bevor sie antworten (Issue #151). Ihr Code ist
seit 0.8.3 unverändert.

### Fixed

- **`zurich_water_weather` meldet während des Neuimports der Quelle nicht mehr
  «Keine Daten».** Die Stadt lädt beide Messreihen in Schüben neu, ohne festen
  Takt: am 15.12.2026 um 09:03, 10:07, 11:03 und 13:04 UTC, am 16.12.2026
  zwischen 06:04 und 10:04 UTC vier Stunden lang keiner. Einige Minuten nach
  einem Upload antwortet `datastore_search` mit HTTP 200, `success: true` und
  einer leeren Tabelle. Gemessen von der ersten bis zur letzten leeren Probe:
  am 15.12.2026 14 bis 16 s bei Tiefenbrunnen und mindestens 12 s bei
  Mythenquai, am 16.12.2026 18,6 s und 26,5 s, 5,5 bis 7 Minuten nach dem
  Upload. Einen halb geladenen Zustand gab es nie, die Tabelle springt von alt
  über leer auf neu. Das Tool machte daraus «Keine Daten für Station …
  gefunden.», eine Aussage über die Messwerte, die die Quelle nicht gemacht
  hatte. Daran scheiterte am 15.12.2026 der Live-Test vor dem Release 0.8.3.

  Neu fragt das Tool eine leere Tabelle erneut ab, bis zu neunmal im Abstand
  von 5 s, zusammen 45 s, etwa das Anderthalbfache des längsten gemessenen
  Fensters (`WATER_RELOAD_RETRIES`, `WATER_RELOAD_RETRY_INTERVAL`). Mehr nicht:
  Das TypeScript-SDK für MCP, auf dem viele Clients aufbauen, bricht eine
  Anfrage standardmässig nach 60 s ab. Bleibt die Tabelle leer, sagt die
  Meldung das so und hält das Modell an, daraus nicht zu schliessen, dass es
  keine Werte gibt, und keine an ihrer Stelle anzugeben. Mit `format=json`
  kommt auch dann JSON zurück, mit `count: 0` und einem Feld `hint`; bisher kam
  dort Fliesstext. Die Tests stehen auf aufgezeichneten Antworten der Quelle
  vor, während und nach einem Import (`scripts/record_reload_window.py`,
  `tests/fixtures/PROVENANCE_neuimport.md`).

### Changed

- **`zurich_water_weather` nennt das Alter des neuesten Werts und behauptet
  keine Echtzeit mehr.** Tooltext, Ausgabe und beide READMEs versprachen
  «Echtzeit» und «alle 10 Min. aktualisiert». Die Werte liegen im
  10-Minuten-Raster vor, die Stadt veröffentlicht sie aber in Schüben.
  Gemessen am 16.12.2026: Die hochgeladene Datei reicht bis etwa 15 Minuten
  vor den Upload, die Tabelle, die das Tool liest, zieht 2 bis 7 Minuten
  danach nach. Das Alter kommt also vor allem aus den Lücken zwischen den
  Uploads; über zwei Stunden Messung lag es zwischen 17 Minuten und
  4 h 46 Min. Die Ausgabe trägt jetzt eine Zeile wie «Stand: neuester
  Messwert vor 64 Min. (… Ortszeit)», berechnet aus `timestamp_utc`, und
  `format=json` die Felder `newest_utc` und `age_minutes`. Ist der Zeitstempel
  nicht lesbar, steht dort «Alter unbekannt», statt zu schweigen. Eine feste
  Kadenz steht bewusst nicht im Text für das Modell: Das berechnete Alter
  stimmt auch dann, wenn die Stadt einmal länger nichts nachliefert.

## [0.8.3] - 2026-12-15

Patch für Quellen, die nicht antworten. Bisher bekam das Modell dann
«TimeoutError: », ohne Host und ohne Text. Zudem verbrauchte ein hängender
Verbindungsaufbau das ganze Budget von 25 s in einem einzigen Versuch. Jetzt
nennt die Meldung Host, Budget und Zahl der Versuche und rät nicht mehr blind
zur Wiederholung. Der Verbindungsaufbau bricht nach 10 s ab, sodass ein zweiter
Versuch ins Budget passt. Keine Signatur eines Tools ändert sich.

Gemessen auf dem Release-Stand: 494 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen. Das Wheel installiert sich in ein leeres venv und schliesst einen
MCP-Handshake ab (26 Tools). Gegen die Quelle grün sind die Live-Tests zu
Katalog, DataStore, STRB, Echtzeitdaten, Tourismus und SPARQL sowie beide
UGZ-Driftalarme. Das Wasserwetter war erst im zweiten Anlauf grün: Der erste
fiel in ein Neueinspielen der Quelle. Rot sind die drei Live-Tests zu Geoportal
und Gemeinderat: Beide Hosts antworten seit dem 14.12.2026 weder einem
GitHub-Runner noch einer Cloud-Umgebung, im Browser aber schon (Issue #151).

### Fixed

- **Eine Quelle, die nicht antwortet, hinterlässt keine leere Meldung mehr.**
  Im Live-Lauf vom 14.12.2026 bekam das Modell «Fehler bei Geodaten-Abfrage:
  TimeoutError: », nach dem Doppelpunkt stand nichts. Der Verbindungsaufbau zu
  `www.ogd.stadt-zuerich.ch` hing, bis das Zeitbudget von 25 s ablief, und
  `asyncio.timeout` wirft dann ein `TimeoutError` ohne Host und ohne Text. Das
  galt für jedes Tool: Weil das Budget (25 s) unter dem Timeout je Operation
  (30 s) lag, endete so jede hängende Anfrage. Die Timeouts von httpx kamen
  gar nicht erst zum Zug (zum Verbindungsaufbau siehe «Changed»). Neu wirft `fetch_with_retry` dafür einen
  `UpstreamTimeoutError` (weiterhin ein `TimeoutError`) mit Host, Budget und
  Zahl der Versuche. Die Meldung lautet etwa «Keine Antwort von
  www.ogd.stadt-zuerich.ch innerhalb von 25 s (1 Versuch).» Bei
  Transportfehlern von httpx (`ConnectError`, `ReadTimeout` und andere) nennt
  sie Host und Fehlertyp. Ist der Text des Fehlers leer, endet die Meldung
  nicht mehr auf einen Doppelpunkt.

  «Zeitüberschreitung. Bitte erneut versuchen.» entfällt. Der Server hat
  bereits wiederholt, soweit das Budget reichte, und ob die Quelle gestört ist
  oder nur von diesem Netz aus nicht erreichbar, lässt sich aus dem Fehler
  nicht ablesen. Am 14. und 15.12.2026 hing es am Netz, aus dem gefragt wurde:
  Dieselben Adressen antworteten im Browser, aber weder einem GitHub-Runner
  noch einer Cloud-Umgebung. Die Meldung sagt das jetzt so und hält das Modell
  an, keine Werte an Stelle der Daten anzugeben. Welcher Schritt hing, nennt
  sie bewusst nicht: Der Client sieht nur den nächsten Hop. Ein GitHub-Runner
  hing im TCP-Verbindungsaufbau, hinter einem Proxy stand die Verbindung nach
  0,03 s, und die Antwort blieb aus.

### Changed

- **Eine Verbindung, die nie zustande kommt, wird jetzt ein zweites Mal
  versucht.** Der Verbindungsaufbau hat ein eigenes Timeout von 10 s
  (`CONNECT_TIMEOUT`). Bisher galten auch dafür die 30 s je Operation, also
  mehr als das Budget von 25 s für den ganzen Aufruf: Ein hängender
  Verbindungsaufbau verbrauchte das Budget in einem einzigen Versuch, so wie
  am 14.12.2026 gegen das Geoportal. Mit 10 s passen zwei volle Versuche samt
  Wartezeit hinein. Gemessen an einem lokalen Port, an dem der Aufbau hängt,
  mit den Produktionswerten: dreimal zwei Versuche, Ende nach 21,1 bis 22,6 s.
  Lesen, Schreiben und Pool behalten 30 s; dort beendet weiterhin das Budget
  den Aufruf.

  Damit endet dieselbe hängende Verbindung mal in einem `ConnectTimeout` von
  httpx und mal im Budget. Eine Simulation mit dem echten Backoff ergibt 75 zu
  25. Damit der Aufrufer keinen Münzwurf sieht, kommt jedes Timeout jetzt als
  `UpstreamTimeoutError` heraus, mit Host, Budget und Zahl der Versuche; der
  Fehler von httpx steht in `__cause__`. Die Meldung bleibt dieselbe, etwa
  «Keine Antwort von … innerhalb von 25 s (2 Versuche)». Andere Fehler laufen
  weiterhin unverpackt durch. Das Protokoll nennt jetzt, nach wie vielen
  Versuchen aufgegeben wurde, und den letzten Fehlertyp.

## [0.8.2] - 2026-12-14

Patch für die Fehlermeldungen und das SQL-Gate. Bisher machte
`handle_api_error` aus HTTP 403, 404 und 409 Sätze, die eine falsche Ursache
nahelegten: «Zugriff verweigert», «Bitte ID/Name prüfen» und «HTTP-Fehler
409». Jetzt nennen die Meldungen CKANs eigene Begründung. Einen Rat geben sie
nur noch, wo er gemessen ist. `zurich_datastore_sql` weist zwei Abfragen vor
der Anfrage ab: einen CTE, der als Tabelle gelesen wird, und eine
Ressourcen-ID mit Grossbuchstaben. Auf beide antwortete CKAN am 2026-12-14 mit
404. Die Meldung des Gates sagt jetzt, wie es richtig geht.
`zurich_get_dataset` und `zurich_datastore_query` schreiben IDs klein und
finden damit Ressourcen, für die sie bisher 404 meldeten. Keine Signatur eines
Tools ändert sich.

Gemessen auf dem Release-Stand: 479 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen. Gegen die Quelle grün sind die Live-Tests zu Katalog, DataStore und
STRB sowie beide UGZ-Driftalarme.

### Fixed

- **HTTP 403 nennt jetzt, wer abgelehnt hat und warum.** `handle_api_error`
  übersetzte jeden 403 in «Zugriff verweigert.», und zwar für alle Tools. Das
  liest sich wie ein fehlender Schlüssel, und es verschluckte CKANs Begründung.
  Die STRB-Ausfälle, die 0.8.1 behebt, meldeten genau diesen Satz, obwohl CKAN
  die abgewiesene Funktion beim Namen nannte («Not authorized to call function
  pg_catalog.like_escape»). Neu trägt die Meldung den Host und unterscheidet
  zwei Fälle:

  - **Mit Begründung.** CKANs Fehlerumschlag liegt vor (`success: false`, mit
    `error.message` als Zeichenkette). Dann wird diese Begründung zitiert, und
    nur sie, nie der Antwortkörper. Leerraum wird zusammengezogen, die Länge ist
    auf 300 Zeichen begrenzt. Dazu sagt die Meldung, dass es nichts ändert,
    dieselbe Anfrage erneut zu senden: Die Absage ist deterministisch.
  - **Ohne Begründung.** Der Körper ist leer, HTML oder fremdes JSON. Dann sagt
    die Meldung, dass der 403 keine Auskunft über die Daten gibt. Ob die Quelle
    oder etwas auf dem Weg abgewiesen hat und ob eine Wiederholung hilft, lässt
    sie offen.

  In beiden Fällen steht dabei, dass Zugangsdaten nicht helfen, weil der Server
  keine sendet.

  Am meisten nützt das `zurich_datastore_sql`. CKANs SQL-Endpunkt weist einzelne
  Funktionen ab. Gemessen am 2026-12-13 sind das `EXTRACT`
  (`pg_catalog.extract`), `substring(… from … for …)` und die `ESCAPE`-Klausel
  (`like_escape`). `to_char` und `date_trunc` gehen durch. Mit der Begründung
  kann das Modell auf eine erlaubte Funktion ausweichen. Ein Live-Test prüft
  beide Seiten: `to_char` liefert Zeilen, `EXTRACT` die Absage samt
  Funktionsnamen. Zum Statuscode 409 siehe den nächsten Eintrag; 400 erscheint
  wie bisher als «HTTP-Fehler 400».

- **HTTP 409 nennt CKANs Begründung.** Bisher hiess jede ungültige Anfrage
  «HTTP-Fehler 409». CKAN meldet mit diesem Status jeden Validierungsfehler und
  nennt dabei die Ursache. Gemessen am 2026-12-14:

  - eine Spalte in falscher Schreibweise, etwa `"datum"` statt `"Datum"`.
    PostgreSQL unterscheidet bei Namen in Anführungszeichen Gross und Klein,
    und sein Hinweis nennt die richtige Spalte.
  - ein Filter- oder Sortierfeld, das es nicht gibt:
    `filters: invalid value "Beschlussnr"`.
  - ein SQL-Syntaxfehler: «Invalid SQL: syntax error at end of input».

  Neu stehen Host und Begründung in der Meldung, dazu der Hinweis, dass es
  nichts ändert, dieselbe Anfrage erneut zu senden. Das gilt für alle Tools,
  die CKAN abfragen. Ohne CKANs Fehlerumschlag bleibt es bei «HTTP-Fehler 409».

  Dafür liest die Begründung jetzt auch CKANs zweite Form: Fehler je
  Parameter, mit dem Parameternamen davor. Von mehrzeiligen Meldungen zählen
  die erste Zeile und PostgreSQLs `HINT:`-Zeilen. Das SQL, wie CKAN es
  umgebaut hat (`… AS blah LIMIT 32001`), und das Feld `info` bleiben draussen.
  Das gilt auch für den 403 aus dem Eintrag oben; dessen gemessene
  Begründungen sind einzeilig und ändern sich nicht.

  HTTP 400 bleibt unverändert. CKAN antwortet damit gemessen nur auf einen
  unbekannten Aktionsnamen, als blosse Zeichenkette ohne Umschlag. Die Tools
  erreichen das nicht, weil ihre Aktionsnamen fest sind.

  `scripts/record_fixtures.py` zeichnet neu `ckan_ungueltige_anfragen.json`
  auf: drei Absagen (409), je neben derselben Anfrage in korrigierter Form
  (200), und den 400. Die übrigen Fixtures sind dabei neu aufgezeichnet worden,
  Stand 2026-12-14. Eine Kategorie zählt einen Datensatz mehr, und die Suche
  «verkehr» hat an dritter Stelle einen anderen Treffer. Zwei Live-Tests prüfen
  die Absagen an Spalte und Filterfeld, je mit Positivkontrolle.

- **HTTP 404 behauptet nicht mehr, die ID sei falsch.** Bisher hiess jeder 404
  «Ressource nicht gefunden. Bitte ID/Name prüfen.». Gemessen am 2026-12-14
  stimmt das in zwei Fällen nicht.

  - **Die Ressource gibt es.** `zurich_datastore_query` bekommt denselben 404
    für eine CSV-Datei, die im Katalog steht und nur nicht im DataStore liegt,
    wie für eine ID, die es nicht gibt. Auch ein Datensatzname statt einer
    Ressourcen-ID bekommt ihn. CKANs Text ist in allen drei Fällen derselbe:
    «Nicht gefunden: Resource "…" was not found.».
  - **Die ID stammt aus der Konfiguration.** Bei den meisten Tools, etwa
    Wetter, Luftqualität und Stadtratsbeschlüsse, kommt die ID nicht vom
    Aufrufer. Ein 404 dort heisst, dass die Konfiguration des Servers veraltet
    ist. Das Modell hat dann nichts zu prüfen.

  Neu nennt die Meldung den Host und zitiert CKANs Text. Meist ist das nur
  «Nicht gefunden». Dazu kommt der Hinweis, dass es nichts ändert, dieselbe
  Anfrage erneut zu senden. Einen Rat geben nur noch die drei Tools, bei denen
  die ID vom Aufrufer kommt, und er nennt nur gemessene Fälle:

  - `zurich_datastore_query` nennt die drei Fälle, die CKAN gleich beantwortet,
    und dass `zurich_get_dataset` die Ressourcen im DataStore markiert.
  - `zurich_datastore_sql` sagt, dass CKAN eine der IDs nicht kennt. Eine
    Ressource ausserhalb des DataStore beantwortet CKAN hier anders, mit 409
    «relation … does not exist».
  - `zurich_get_dataset` verweist auf `zurich_search_datasets` und darauf, dass
    eine Ressourcen-ID hier ebenfalls nicht gefunden wird.

  Ohne CKANs Fehlerumschlag sagt die Meldung nur, dass sich aus der Antwort
  nicht ablesen lässt, ob der Eintrag fehlt oder die Adresse des Dienstes nicht
  mehr stimmt. Einen Rat gibt es dann nicht.

  `scripts/record_fixtures.py` zeichnet neu `ckan_nicht_gefunden.json` auf: den
  Katalogeintrag eines Datensatzes, der beide Arten von Ressourcen führt, dazu
  jeden der Fälle oben und die Ressource im DataStore als Positivkontrolle. Die
  beiden Ressourcen wählt das Skript bei jeder Aufzeichnung aus dem Katalog. Ein
  Test prüft an der Aufzeichnung die Prämisse der Ratschläge: Er fällt, sobald
  CKAN die Fälle unterscheidet. Ein Live-Test prüft dieselbe Prämisse an der
  Quelle.

- **`zurich_datastore_sql`: «relation … does not exist» heisst nicht, dass
  die ID falsch ist.** Fragt eine SQL-Abfrage eine Ressource ab, die im
  Katalog steht, aber keine Tabelle im DataStore hat, antwortet CKAN mit 409
  und PostgreSQLs `(psycopg2.errors.UndefinedTable) relation "<id>" does not
  exist`. Die Meldung schloss bisher mit dem allgemeinen Rat, die Anfrage so zu
  ändern, dass sie behebt, was die Begründung nennt. Das schickt das Modell auf
  die Suche nach einem Tippfehler in einer ID, die stimmt.

  Neu sagt die Meldung an dieser Stelle, dass die genannte Ressource im Katalog
  steht und nicht im DataStore liegt. Per SQL abfragen lassen sich nur
  Ressourcen, die `zurich_get_dataset` mit «✔ DataStore» markiert. Die übrigen
  führt es unter «Ressourcen / Downloads» mit ihrer URL. Im JOIN nennt die
  Meldung genau die Ressource ausserhalb. Andere 409 behalten den allgemeinen
  Rat, ebenso eine Relation, die keine Ressourcen-ID ist.

  Dass die Ressource im Katalog steht, ist gemessen (2026-12-14) und keine
  Annahme. CKAN prüft jeden Tabellennamen als Ressource, bevor die Datenbank
  ihn sieht, und zwar exakt. Eine unbekannte ID beantwortet es mit 404, auch
  im JOIN neben einer bekannten. Dasselbe gilt für eine bekannte ID in
  Grossbuchstaben und für den Namen eines CTE. Bis zur Datenbank kommt nur
  eine Ressource ohne Tabelle, als CSV ebenso wie als parquet.

  `handle_api_error` nimmt dafür neu `invalid=` an. Ein Tool, das eine
  409-Begründung besser lesen kann, ersetzt damit den allgemeinen Schlusssatz.
  `scripts/record_fixtures.py` zeichnet in `ckan_nicht_gefunden.json` sieben
  weitere SQL-Fälle auf, mit zwei Positivkontrollen: einem JOIN zweier
  Ressourcen im DataStore und einer Unterabfrage statt des CTE. Ein Test prüft
  an der Aufzeichnung die Prämisse. Der bestehende Live-Test prüft zusätzlich
  den Rat und die exakte Prüfung der IDs an der Quelle.

- **`zurich_datastore_sql` schickt keinen CTE mehr los, den CKAN abweist
  (M-8).** Das SQL-Gate liess einen CTE als Tabelle durch, und seine Meldung
  zu Nicht-SELECT-Statements warb dafür: «CTEs mit WITH … SELECT ebenfalls».
  So hatte es der Fix zu M-8 vorgesehen. CKAN prüft aber jeden Namen, der als
  Tabelle gelesen wird, als Ressourcen-ID, auch den eines CTE. Auf jeden
  anderen Namen antwortet es mit 404 «Nicht gefunden», ohne die Abfrage
  auszuführen. Der 404-Rat des Tools aus dem Eintrag zu HTTP 404 («CKAN kennt
  eine der Ressourcen-IDs in der Abfrage nicht») führte dann in die Irre, denn
  alle IDs stimmten.

  Gemessen am 2026-12-14:

  - **404:** ein CTE, der gelesen wird, und zwar an jeder Stelle — direkt,
    verschachtelt in einer Unterabfrage, im JOIN neben einer Ressource und
    rekursiv.
  - **200:** derselbe Ausschnitt als Unterabfrage, und ein CTE, der nur
    definiert und nie gelesen wird.

  Das Gate weist jetzt genau den gelesenen CTE ab, vor jeder Anfrage. Die
  Meldung nennt die CTE-Namen und rät, denselben Ausschnitt als Unterabfrage
  zu schreiben: `FROM (SELECT …) AS name`. Wie bei fremden Tabellen nennt sie
  jeden Namen einmal, höchstens drei und je nur das erste Wort. Liest eine
  Abfrage zugleich eine fremde Tabelle, geht deren Meldung vor.

  Ein `WITH`, das nicht gelesen wird, geht weiter durch, ebenso `WITH` in einem
  Typnamen (`timestamp with time zone`). sqlparse liest dieses `with` als
  CTE-Schlüsselwort, eine Regel «kein WITH» wiese also gültige Abfragen ab. Die
  Meldung zu Nicht-SELECT-Statements wirbt nicht mehr für CTEs. Die
  Beschreibung des Tools rät zu Unterabfragen.

  `scripts/record_fixtures.py` zeichnet in `ckan_nicht_gefunden.json` die vier
  weiteren CTE-Fälle auf. Ein Test prüft, dass das Gate jeden aufgezeichneten
  Fall so behandelt wie CKAN. Ein Live-Test schlägt Alarm, sobald CKAN einen
  CTE liest; dann wiese das Gate eine Abfrage ab, die ginge. Seine
  Positivkontrolle ist dieselbe Abfrage als Unterabfrage.

- **IDs und Namen in Grossbuchstaben finden ihre Ressource.** CKAN
  unterscheidet Gross- und Kleinschreibung. Gemessen am 2026-12-14 ist
  derselbe Wert gross geschrieben unbekannt (404), klein geschrieben nicht
  (200): bei der Ressourcen-ID in `datastore_search` und im SQL, beim
  Datensatznamen und bei der Paket-ID in `package_show`. Das galt auch für
  gemischte Schreibweise. Das Modell bekam dazu den 404-Rat, der drei andere
  Fälle aufzählt, und keiner davon war seiner.

  Im ganzen Katalog trägt am selben Tag keiner der 1127 Namen, keine der 952
  Paket-IDs und keine der 4514 Ressourcen-IDs Grossbuchstaben. Klein
  schreiben verliert also nichts. Neu:

  - `zurich_get_dataset` schreibt den Namen oder die ID klein.
  - `zurich_datastore_query` schreibt die Ressourcen-ID klein, wenn sie eine
    UUID ist. Eine UUID ist unabhängig von der Schreibweise dieselbe. Andere
    Werte bleiben, wie sie kamen, denn deren Schreibweise ist nicht gemessen.
  - `zurich_datastore_sql` weist eine Ressourcen-ID mit Grossbuchstaben ab,
    vor jeder Anfrage, und nennt die richtige Schreibweise. Das Gate schreibt
    die Abfrage des Aufrufers nicht um, es schickt sie so, wie sie geschrieben
    ist. Fremde Tabellen und gelesene CTEs gehen in der Meldung vor.

  `scripts/record_fixtures.py` zeichnet in `ckan_nicht_gefunden.json` die drei
  gross geschriebenen Fälle auf, neben ihren klein geschriebenen
  Positivkontrollen. Dafür trägt der Katalogeintrag jetzt die Paket-ID, und
  derselbe Datensatz ist per Paket-ID aufgezeichnet. Ein neuer Schritt fasst
  die Schreibweise im ganzen Katalog in `ckan_schreibweise.json` zusammen. Ein
  Test prüft beides an der Aufzeichnung. Ein Live-Test fragt CKAN direkt (404)
  und holt dieselbe Ressource und denselben Datensatz über die Tools. Der
  Live-Test zur 404-Prämisse fragt die gross geschriebene ID jetzt direkt an
  CKAN, weil das Tool sie nicht mehr losschickt.

## [0.8.1] - 2026-12-13

Patch, vor allem für die Stadtratsbeschlüsse. In 0.8.0 fallen
`zurich_strb_search` und `zurich_strb_by_department` bei jedem Aufruf aus:
CKAN verweigert die ESCAPE-Klausel ihrer Filter mit HTTP 403, seit einem
Zeitpunkt, der nicht gemessen ist. Dazu kommen ein Sicherheits-Nachtrag zum
SELECT-Gate von `zurich_datastore_sql` und der `mcp`-Floor 2.2.0 wegen
Advisories, die den `--http`-Modus betreffen. Leere STRB-Ergebnisse nennen
neu einen nächsten Schritt, und Beschlüsse vom selben Tag kommen in fester
Reihenfolge. Keine Signatur eines Tools ändert sich.

**Eine Verhaltensänderung, die Aufmerksamkeit verdient:** `zurich_datastore_sql`
nimmt CKAN-Aliasnamen für Ressourcen nicht mehr an, nur noch die Ressourcen-ID
(siehe Security). Wer Abfragen mit einem Alias gespeichert hat, muss die ID
einsetzen; `zurich_get_dataset` liefert sie.

Gemessen auf dem Release-Stand: 408 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen, die STRB-Live-Tests gegen die Quelle grün.

### Changed

- **Leere STRB-Ergebnisse nennen einen nächsten Schritt statt einer Deutung.**
  Bisher stand bei leerer Suche nur, wie weit das Archiv zurückreicht. Beim
  Detail standen «Mögliche Gründe», darunter «Nicht-öffentliche Beschlüsse sind
  nicht im Datensatz enthalten». Solche Sätze geben dem Modell eine fertige
  Erklärung für die Leere und keinen Anlass nachzufassen (Skill
  `mcp-data-fidelity`, Regeln 3 und 4).

  Jetzt steht dort, was als Nächstes zu tun ist, und nur zu Filtern, die auch
  gesetzt sind. In der Suche ist das zuerst ein kürzerer Wortstamm, denn gesucht
  wird als Teilstring im Titel: «Schulhaus» findet «Schulhausneubau», aber
  nicht «Schulhäuser». Danach folgen Departementsfilter und Zeitraum. In der
  Departements-Abfrage sind es der Zeitraum und die Liste der Kürzel, im Detail
  die Nummer ohne führende Nullen und die Titelsuche. Dazu kommt ausdrücklich,
  aus einem Leertreffer nicht zu schliessen, es gebe den Beschluss nicht.

  Gemessen am 2026-12-13: Keine Beschlussnummer beginnt mit einer Null, und 24
  Titel enthalten «Schulhäuser», aber nicht «Schulhaus». Übernommen aus dem
  parallelen Entwurf PR #140.

### Removed

- **Das Codex-Gate ist entfernt.** Weg sind `.github/workflows/codex-gate.yml`,
  `scripts/check_codex_verdict.py`, `tests/test_codex_gate.py` und der
  Fixture-Ordner `tests/fixtures/codex/` (13 aufgezeichnete Antworten samt
  `PROVENANCE.md`). Dazu die Codex-Zeile im PR-Template, der Abschnitt zum
  Check `Codex-Verdikt` in beiden CONTRIBUTING-Dateien, der Abschnitt «Wenn
  Codex gar nicht erst hinsieht» in `CLAUDE.md` (349 Zeilen) und der
  Gate-Block in Teil 2 (133 Zeilen).

  Der Check war nie scharf: `CLAUDE.md` hielt zum Stand 20.9.2026 fest, dass
  er in keinem Ruleset als Required Status Check eingetragen war. Es gibt
  hier also nichts nachzufuehren — anders als in Repos, in denen ein required
  Kontext ohne Berichterstatter zurueckbliebe.

  Stehen bleiben die Herkunftsangabe in `tests/test_werkzeug_versionen.py`,
  die Branch-Namen der Zwei-Agenten-Anekdote und die bisherigen Eintraege hier.

### Fixed

- **`zurich_strb_search` und `zurich_strb_by_department` antworten wieder.**
  Beide schlugen bei jedem Aufruf fehl, mit «Zugriff verweigert». Ihre Filter
  trugen `ILIKE … ESCAPE '!'`; PostgreSQL macht aus der Klausel einen Aufruf von
  `like_escape()`, und CKANs SQL-Endpunkt weist den ab: HTTP 403, «Not
  authorized to call function pg_catalog.like_escape» (gemessen am
  2026-12-13). Die Suche braucht immer einen Suchbegriff, die
  Departements-Abfrage immer ein Departement — beide waren also ganz
  ausgefallen. Nur `zurich_strb_detail` lief, weil es `datastore_search` nutzt.
  Bei der Einführung (audit rerun §2.3) war `ESCAPE '!'` live geprüft; seit wann
  CKAN es verweigert, ist nicht gemessen. Aufgefallen ist es nicht, weil kein
  Live-Test die STRB-Filter abfragte; der wöchentliche Lauf blieb grün.

  Jetzt ohne `ESCAPE`-Klausel: `%`, `_` und der Backslash werden mit LIKEs
  Standard-Escape-Zeichen maskiert, dem Backslash. Damit bleibt §2.3 erfüllt —
  live belegt: `_` als Suchbegriff trifft die Titel mit Unterstrich, nicht alle
  13 920 Beschlüsse.

  Für denselben Filter (SSD, November 2026) sind beide Antworten aufgezeichnet,
  mit und ohne die Klausel. `ckan_strb_filter_mit_escape.json` hält die SQL von
  0.8.0 fest, mit Status 403 und Antwortkörper. `ckan_strb_filter_ohne_escape.json`
  hält die SQL fest, die `_strb_sql` heute baut, mit Status 200 und Zeilen. Ein
  Test prüft, dass der Server genau diese SQL sendet. `record_fixtures.py`
  bricht ab, falls CKAN die Form von 0.8.0 nicht mehr mit 403 abweist.
  Übernommen aus PR #140.

- **Ein Departementskürzel findet die Beschlüsse vor Februar 2025.** Das Feld
  «Federfuhrendes Departement» trägt das Kürzel erst seit dem 26.02.2025
  («Schul- und Sportdepartement (SSD)»), davor nur den Namen. Der Filter suchte
  die Eingabe als Teilstring, `SSD` fand also 64 von 585 Zeilen. Dazu traf `SD`
  auch das SSD. Kürzel und Bezeichnungen werden jetzt über
  `STRB_DEPARTEMENT_NAMEN` (`config.py`) auf den Namen aufgelöst, der in beiden
  Schreibweisen steht, samt Mehrfachnennungen und vier Sonderformen, die das
  Feld an Stelle des Departements führt (drei Ämter, eine GEVER-Stelle der
  Stadtkanzlei). Jede andere Eingabe bleibt ein Teilname.
  `STRB_DEPARTEMENTE` wird daraus abgeleitet.

- **Doppelt geführte Stadtratsbeschlüsse erscheinen einmal.** Seit Mai 2026
  führt die Quelle 67 Beschlüsse doppelt: eine zweite Zeile mit derselben
  Nummer, demselben Datum und Link, deren Titel mit «STRB signiert» beginnt.
  Suche und Departements-Abfrage blenden diese Zeile aus, wenn es den Beschluss
  auch ohne Präfix gibt, in der Datenabfrage und im `COUNT(*)` gleich. Ein
  signierter Beschluss ohne Zwilling bliebe sichtbar. `zurich_strb_detail` holt
  alle Zeilen einer Nummer statt einer und zeigt die ohne Präfix; die
  Reihenfolge sichert CKAN nicht zu.

- **Gleichdatierte Stadtratsbeschlüsse kommen in fester Reihenfolge.** Suche
  und Departements-Abfrage sortierten nur nach Datum. An einem Tag fallen aber
  bis zu 61 Beschlüsse an (gemessen am 2026-12-13, für den 24.08.2011). In
  welcher Reihenfolge sie kamen, war nicht festgelegt, ein `LIMIT` konnte also
  an beliebiger Stelle innerhalb des Tages abschneiden. Beobachtet ist ein
  Wechsel nicht, zugesichert war die Reihenfolge aber auch nicht. Jetzt wird
  zusätzlich nach `_id` absteigend sortiert, die zuletzt erfasste Zeile zuerst.
  Übernommen aus PR #140.

- **Das STRB-Archiv beginnt im Januar 2010, nicht im Februar 2025.** So stand es
  in den Tool-Beschreibungen, in den Hinweisen bei leerem Ergebnis und in
  `EXAMPLES.md`. Gemessen: 13 987 Zeilen vom 04.01.2010 bis 02.12.2026; die
  Metadaten nennen «04.01.2010 – heute». Februar 2025 ist der Beginn der
  Kürzel-Schreibweise — vermutlich wurde die Angabe aus einer Abfrage mit
  Kürzel abgelesen.

  Belegt mit zwei neuen **aufgezeichneten** Antworten: alle Schreibweisen des
  Departementsfelds samt Zeitraum (`ckan_strb_departemente.json`) und ein
  doppelt geführter Beschluss, abgefragt wie `zurich_strb_detail`
  (`ckan_strb_detail_zwilling.json`). Weil `scripts/record_fixtures.py` nur
  gesamthaft aufzeichnet, sind die Katalog-Fixtures mit neu aufgezeichnet
  (Stand 2026-12-13). Neue Live-Tests schlagen an, wenn die Quelle eine
  Schreibweise einführt, die keinem Departement zugeordnet ist, wenn sie die
  Dubletten bereinigt oder wenn die Maskierung wieder abgewiesen wird.

- **Die Zahl der Katalog-Datensätze stimmt wieder: rund 700 statt «900+».**
  Am 2026-12-13 meldete `package_search` 697 Datensätze, `package_list` 872
  Einträge. Die Differenz von 175 ist einzeln nachgeprüft (`package_show`):
  162 Showcases (Apps und Artikel, die auf den Daten aufbauen) und 13
  Harvest-Quellen, kein einziger Datensatz. Die Suche, über die alle Tools
  gehen, sieht also 697; mehr als 900 sind es nach keiner der beiden Zählungen.

  Korrigiert in beiden READMEs, `EXAMPLES.md` und im Modul-Docstring von
  `server.py`. Aus der Tool-Beschreibung von `zurich_search_datasets`, die das
  Modell liest, ist die Zahl ganz entfernt: Sie veraltet dort ungesehen, und
  den aktuellen Stand liefert `zurich_catalog_stats`.

- **`zurich_datastore_sql` gibt CKANs Volltextindex nicht mehr weiter.** Ein
  `SELECT *` liefert die interne Spalte `_full_text` mit, einen tsvector wie
  `'+0100':6 '-01':2,3 '/m3':12 …`, in der Spaltenliste und in jedem Datensatz.
  Das Tool filterte `_id` aus der Spaltenliste, diesen Index nicht. Er kostet
  Tokens und bedeutet für Lesende nichts. Jetzt fehlt er in beiden; `_id` bleibt
  wie bisher in den Datensätzen. Erkannt wird der Index an Name **und** Typ
  (`tsvector`): eine Spalte, die jemand selbst `_full_text` nennt, etwa
  `COUNT(*) AS "_full_text"` (`int8`), bleibt stehen. Aufgefallen ist es
  mcp-continuous-auditor am 2026-10-14, als dessen Fixture zum ersten Mal von
  der echten Tabelle stammte.

  Belegt mit einer neuen **aufgezeichneten** Antwort
  (`tests/fixtures/ckan_datastore_sql.json`, `SELECT *` auf die stündliche
  Luftqualität), erzeugt von `scripts/record_fixtures.py`. Bisher gab es für
  `datastore_search_sql` nur handgeschriebene Antworten, und in keiner kam
  `_full_text` vor.

### Security

- **`mcp` mindestens 2.2.0; `certifi` und `opentelemetry-api` im Lock
  gehoben.** pip-audit meldete im Wochenlauf vom 2026-12-07 neun Advisories
  in drei Paketen. Gegen diesen Server gelesen:

  | Paket | Advisory | trifft diesen Server? |
  |---|---|---|
  | `mcp` 2.0.0 | CVE-2026-59951: Streamable-HTTP-Sitzungen wurden nie freigegeben, unbegrenzt viele | **ja**, im `--http`-Modus (Speicher erschöpfbar) |
  | `opentelemetry-api` 1.44.0 | CVE-2026-114603, CVE-2026-126360: ReDoS in `tracestate`/`traceparent` | **ja**, im `--http`-Modus: das SDK liest den Trace-Kontext aus dem `_meta` jeder Anfrage |
  | `certifi` 2026.6.17 | PYSEC-2026-4320: Wurzel `emSign ECC Root CA - G3` mit kompromittierten Zwischenzertifikaten | **ja**: httpx prüft jede Upstream-Verbindung gegen `certifi.where()` |
  | `mcp` 2.0.0 | CVE-2026-116684: Bearer-Auth prüft die Audience nicht | nein, der Server nutzt keine SDK-Auth |
  | `mcp` 2.0.0 | CVE-2026-116685, -116686, -115563: Redirects, `$ref`-Auflösung und OAuth im SDK-*Client* | nein, der Client läuft nur in den Tests |

  Für `mcp`, die einzige direkte Abhängigkeit der drei, ist der **Floor**
  gehoben (`>=2.0.0` -> `>=2.2.0`), nach dem Muster von `sqlparse`. Gegenprobe:
  `pip install <wheel> mcp[cli]==2.0.0` endet jetzt in `ResolutionImpossible`.
  Positivkontrolle an der Untergrenze: Mit genau `mcp` 2.2.0 startet das
  installierte Wheel und schliesst den MCP-Handshake ab (26 Tools).

  `uv lock` bewegte vier Pakete: `mcp` und `mcp-types` 2.0.0 -> 2.3.0,
  `certifi` -> 2026.11.20, `opentelemetry-api` -> 1.46.1. Danach meldet
  pip-audit keine Advisories mehr. `certifi` und `opentelemetry-api` sind
  transitiv und tragen keinen eigenen Floor: Eine frische Installation zieht
  ohnehin die neuen Versionen, eine bestehende Umgebung behält die alten.

- **`zurich_datastore_sql` liest nur noch DataStore-Ressourcen** (Nachtrag zu
  M-8). Das SELECT-Gate liess jedes einzelne SELECT durch, also auch
  `SELECT * FROM "x" UNION SELECT password FROM users--`. Gemessen hat das
  mcp-continuous-auditor am 2026-10-14: Die Abfrage ging unverändert an CKAN.
  Den Schaden begrenzt CKAN selbst (lesende Rolle, Berechtigung pro Ressource),
  aber das Tool gab weiter, wofür es nicht gebaut ist.

  Jetzt muss jede Tabelle, die eine Abfrage liest, eine Ressourcen-ID in
  Anführungszeichen sein oder ein CTE derselben Abfrage. Geprüft wird die
  Position, nicht der Tokentyp: nach `FROM`, `JOIN`, `TABLE` und nach jedem
  Komma einer FROM-Liste, auch in Unterabfragen, CTE-Rümpfen und
  Funktionsargumenten. `UNION`, JOINs, CTEs und Unterabfragen über Ressourcen
  bleiben erlaubt; `EXTRACT(… FROM …)`, `SUBSTRING(… FROM …)` und
  `IS DISTINCT FROM` gelten nicht als Tabellenangabe.

  Abgelehnt wird vor jeder Anfrage, mit einem Hinweis auf
  `zurich_get_dataset` und höchstens drei Namen, je auf das erste Wort
  gekürzt. Was der Leser nicht einordnen kann, lehnt er ab: Schema-Namen,
  Tabellenfunktionen, geklammerte JOINs, von sqlparse als Schlüsselwort
  gelesene Namen wie `user` oder `role`.

  **Verhaltensänderung:** CKAN-Aliasnamen für Ressourcen werden nicht mehr
  angenommen, nur die ID. Funktionen prüft das Gate nicht; dafür bleibt CKAN
  zuständig (die Stadt betreibt 2.11.6, laut CKAN-Dokumentation mit einer
  Allowlist für Funktionen). 56 neue Testfälle; jede
  Bedingung des Gates wurde einzeln neutralisiert, alle 23 Mutanten fallen.

## [0.8.0] - 2026-09-19

Minor: der Server beantwortet jetzt selbst, was Spec `2026-07-28` von ihm
verlangt, statt die Revision nur ueber das SDK zu sprechen. Dazu eine
Neufassung der Retry-Politik gegenueber den Quellen und zwei
Sicherheits-Bewegungen. Keine Signatur eines Tools aendert sich, keine
Konfiguration wird ungueltig.

**Eine Verhaltensaenderung, die Aufmerksamkeit verdient:** ein glattes HTTP 500
einer Quelle wird jetzt wiederholt (bisher galt es als deterministische
Antwort), ebenso 429 und Timeouts. Dafuer gilt neu ein Gesamtbudget von 25
Sekunden pro Aufruf. Wer sich darauf verlassen hat, dass ein 500 sofort
durchschlaegt, sieht jetzt eine langsamere, aber haeufiger erfolgreiche
Antwort.

Gemessen auf dem Release-Stand: 303 Tests bei 100 % Coverage, `mypy` ohne
Ausnahmen, `pip-audit` ohne Befund, und das installierte Artefakt vollzieht
einen echten MCP-Handshake.

### Added


- **Frischehinweise auf den auflistenden Methoden** (SEP-2549, Spec
  `2026-07-28`): `ttlMs` 300000, `cacheScope` `public`. Das SDK setzt beides auf
  «sofort veraltet, nie geteilt» — wer nichts übergibt, lässt jeden Client bei
  jeder Verbindung neu auflisten. `resources/read` und `prompts/get` bleiben
  ohne Hinweis: das wäre eine Zusicherung über den Inhalt statt über das
  Verzeichnis.

- **Protokoll-Gate: beide Spec-Aeren gepinnt und geprueft**
  (`tests/test_protocol_version.py`). `mcp` 2.x bedient zwei Aeren ueber
  denselben Server — den `initialize`-Handshake, der bei `2025-11-25`
  deckelt, und den Pro-Request-Envelope, der `2026-07-28` erreicht.
  `LATEST_PROTOCOL_VERSION` ist ein Alias auf die **moderne** Aera; wer nur
  dagegen pinnt, laesst genau die Aera frei wandern, die heutige Clients
  aushandeln. Beide sind jetzt einzeln gepinnt, ein Dependabot-Bump von
  `mcp` kann keine davon still verschieben.

  Das Gate prueft beides: es **misst** ueber eine In-Prozess-`mcp.Client`-
  Verbindung, welche Revision dieser Server je Aera tatsaechlich aushandelt,
  und es **liest** daneben die SDK-Konstanten. Der gemessene Teil faellt auch
  dann, wenn eine Aera gar nicht mehr bedient wird, waehrend ihre Konstante
  unveraendert im SDK steht. (Hier stand vorher, das Repo baue keine ASGI-App
  und koenne deshalb nur die Konstanten pruefen. Das war falsch: `mcp.Client`
  spricht ueber einen Speicher-Transport direkt mit der `MCPServer`-Instanz
  und handelt dabei wirklich aus — ohne ASGI, ohne Netz.)

  Beide READMEs beschreiben die Aeren; ein Test haelt jede Sprache einzeln
  dagegen — im Portfolio sind EN und DE desselben Repos schon dreimal
  auseinandergelaufen, weil nur eine Fassung nachgezogen wurde.

- **Server-Identitaet auf jedem Resultat** (SEP-2575, Spec `2026-07-28`):
  `MCPServer` bekommt `version`, `title`, `description` und `website_url`.

  Das ist kein Kosmetik-Feld. `2026-07-28` streicht `initialize`; damit faellt
  die eine Stelle weg, an der eine Verbindung bisher einmalig `serverInfo`
  bekam, und die Identitaet wandert in das `_meta` JEDES Resultats
  (`io.modelcontextprotocol/serverInfo`). Nachgemessen: ohne `version=`
  stempelte dieser Server auf jede einzelne Antwort
  `{"name": "zurich_opendata_mcp", "version": ""}` — das SDK setzt nichts ein
  («the SDK never substitutes its own»). Ein zustandsloser Aufrufer erfuhr
  also bei keiner Antwort, welche Fassung geantwortet hat.

  Eine Quelle: `config.PACKAGE_VERSION` und das neue `config.REPO_URL` speisen
  jetzt sowohl den `User-Agent` nach aussen als auch die Identitaet nach innen.

  `scripts/smoke_installed.py` weist die Version jetzt zurueck, wenn sie leer
  ist oder auf `+local` endet. Das ist die einzige Stelle, an der der Fallback
  auffallen kann: `PACKAGE_VERSION` liest die Distributionsmetadaten, und in
  der Suite laeuft das immer aus einem editierbaren Install heraus, wo der
  Lesevorgang nie scheitert. Nur der Fresh-Install-Job fuehrt das Artefakt
  aus, das ein Fremder herunterlaedt.

- **`instructions` fuer `server/discover`** (SEP-2575). In der Handshake-Aera
  reiste die Anleitung im `initialize`-Resultat; die moderne Aera hat kein
  `initialize`, `server/discover` ist der einzig verbliebene Ort. Der Text war
  leer, ein zustandsloser Client sah also nur die Tool-Liste. Er nennt jetzt
  den dreistufigen Einstieg (Katalog → Resource-UUID → DataStore), die
  Haltbarkeit der Echtzeitwerte und die drei veralteten Aliase. Eine
  Drift-Wache prueft, dass jeder darin genannte Tool-Name auch registriert ist
  — sonst schickt der Server eine Anleitung auf Werkzeuge, die es nicht gibt,
  und die Tool-Zahl bliebe dabei unveraendert.

- **Reihenfolge der Tool-Liste festgehalten** (Spec `2026-07-28`, Minor #3:
  `tools/list` SOLL deterministisch sortiert sein). Erfuellt ueber die
  Einfuegereihenfolge des `ToolManager`-Dicts, die der Importreihenfolge in
  `server.py` folgt; ein Test haelt die Draht-Reihenfolge dagegen und stellt
  zugleich sicher, dass sie nicht zufaellig alphabetisch ist — sonst koennte
  er ein sortierendes SDK nicht von einem reihenfolgetreuen unterscheiden.

  Nicht geaendert, aber nachgemessen und benannt: weil das SDK
  `subscriptions/listen` bedient, meldet der Capability-Block `listChanged`
  und `resources.subscribe`, obwohl dieser Server nie eine Aenderungsmeldung
  sendet. Die Capability sagt, dass die Methode bedient wird — das stimmt, und
  ohne Eingriff in `_request_handlers` ist sie auch nicht abschaltbar.

#### Die CKAN-Fixtures sind aufgezeichnet, nicht mehr ausgedacht


**`scripts/record_fixtures.py`** zeichnet `group_list`, `group_show` und
`package_search` von `data.stadt-zuerich.ch` auf und schreibt
`tests/fixtures/*` samt `PROVENANCE.md` mit Quelle, **Aufzeichnungsdatum**,
Auswahlregel und SHA-256 je Datei.

Ohne Datum ist «aufgezeichnet» nach zwei Jahren von «ausgedacht» nicht mehr zu
unterscheiden — die Datei sieht gleich aus.

Wo gekuerzt wurde, bleiben die **Zaehlfelder auf dem echten Wert** (`count`,
`package_count`). Eine Fixture, die stillschweigend behauptet, der Bestand sei
kleiner, waere genau der Fehler, gegen den diese Aufzeichnung angeht.

**Regel 1 ist jetzt belegt statt begruendet.** Der Server sendet `rows` an jeder
Aufrufstelle explizit — das war schon richtig, stand aber ohne Messung da.
Aufgezeichnet am 2026-08-07: `package_search?q=verkehr` meldet **count 102** und
liefert ohne `rows` genau **10** Ergebnisse. Genau dieser CKAN-Default ist der
Gruendungsfall von Regel 1 des Skills
[`mcp-data-fidelity`](https://github.com/malkreide/mcp-data-fidelity-skill).
`test_ckan_returns_ten_rows_when_the_parameter_is_omitted` haelt beide Zahlen
gegeneinander. Faellt der Beleg eines Tages, weil CKAN sein Verhalten aendert,
ist der rote Test eine Information und kein Fehlalarm: Dann gehoert die
Begruendung in den Tools nachgefuehrt.

**Kein Befund am Produktivcode.** Anders als in `zh-education-mcp`,
`bag-health-mcp` und `register-mcp` hat das Aufzeichnen hier nichts
Kaputtes freigelegt — die 246 Tests laufen unveraendert durch, die 100-%-Marke
haelt. Das gehoert genauso berichtet wie ein Fund.

Gegenprobe gefuehrt: Mit einer Fixture, die `returned == count` behauptet,
faellt der Regel-1-Test; mit einer leeren Kategorienliste faellt der
Katalog-Test.

### Changed


- **Retry policy against the source: bounded, spread, obedient (`ARCH-014`).**
  A portfolio-wide run of the audit catalogue on 2026-08-07 read all 43 servers
  against `ARCH-014` and this one failed on every count the check makes.

  What was there: `http_get()` retried **once** on 502/503/504 after a fixed
  `asyncio.sleep(1.0)`. Underneath it, the shared client was built with
  `AsyncHTTPTransport(retries=2)`.

  | Property | Before | Now |
  |---|---|---|
  | What is retried | 502/503/504 only; a 500 was called deterministic | 5xx, 429, timeouts and connection errors; 4xx except 429 fails fast |
  | How fast | fixed 1.0s, no spread | exponential 2/4/8s, jittered into `[0.5x, 1.5x]` |
  | `Retry-After` | not read | read (both RFC 9110 forms) and it beats our curve |
  | The cap | none | `MAX_DELAY_SECONDS`, applied **after** the jitter |
  | How long | one retry; no time bound at all | 25s wall-clock budget on `asyncio.timeout` |
  | Levels retrying | **two** — this loop *and* the transport | exactly one |

  Three of those are worth spelling out.

  **The stacking was invisible.** `AsyncHTTPTransport(retries=2)` under a loop
  of 2 is 3 x 2 attempts, not 3 + 2, and neither number appeared anywhere. The
  transport is now at `retries=0` and a test asserts it, because the value is
  one edit away from coming back and nothing else would notice.

  **A fixed 1.0s wait is a retry storm.** Every client that hits the same
  outage comes back at the same moment, and the load returns as a wave exactly
  when the source recovers.

  **`REQUEST_TIMEOUT` was never a budget.** httpx bounds each *operation*, and
  its read timeout restarts with every chunk — a slowly trickling response
  outlives any budget without a single read expiring. The 25s ceiling now hangs
  off `asyncio.timeout`, and it is below the MCP SDK's 30s default so the
  server stops working before the caller stops listening.

  The policy is adopted from the `mcp-data-source-probe` reference template
  (`reference/retry_backoff.py`) and lives in a new `retry.py`. It raises the
  original upstream exception unwrapped; the one case with no exception to
  re-raise — budget already spent before the first request — gets its own
  `UpstreamUnavailableError` rather than a bare `RuntimeError`.

  **Behaviour change to be aware of:** a plain 500 is now retried. The old
  docstring called it a deterministic answer; `ARCH-014` treats all 5xx as
  retryable, and a 500 from a gateway under load is exactly the transient case.

  Counter-checks were run against all six properties — see the pull request.

#### Der ruff-Pin steht an einer Stelle statt an zweien


`pyproject.toml` `[dev]` pinnt `ruff==0.16.1`, `uv.lock` haelt dieselbe
Version, und `ci.yml` ruft `uv run ruff` ohne `--with` auf.

Vorher stand im `dev`-Extra `ruff>=0.15.12`, im Lock aufgeloest auf `0.15.18`,
waehrend die CI ihre beiden ruff-Schritte per `uv run --with ruff==0.16.1`
fuhr. Das ueberschrieb nur diese zwei Aufrufe: Wer lokal `uv run ruff check`
fuhr, lintete mit **0.15.18** gegen ein Gate, das **0.16.1** fuhr — und die
Abweichungen, die dabei auftauchen, hat niemand verursacht.

Gemessen, nicht geschlossen: `uv run ruff --version` meldet nach der Aenderung
`0.16.1`, `uv lock` bewegte genau ein Paket (`ruff 0.15.18 -> 0.16.1`), und
`ruff check` / `ruff format --check` / `mypy` / `pytest` (259 passed,
100% Coverage) laufen gruen durch.

### Security

#### anyio, httpx2 und httpcore2 aus dem Lock gehoben


`pip-audit` meldete neun Advisories in drei Paketen:

```
anyio     4.14.0  CVE-2026-63374, CVE-2026-64847, CVE-2026-63349   -> 4.14.2
httpcore2 2.9.1   PYSEC-2026-3844                                  -> 2.10.0
httpx2    2.9.1   PYSEC-2026-3845..3849 (fuenf)                    -> 2.12.0
```

Gehoben auf `anyio 4.15.1`, `httpcore2 2.13.0`, `httpx2 2.13.0`. Danach
antwortet `pip-audit` mit «No known vulnerabilities found»; `mcp` bleibt auf
`2.0.0`, dessen Spannen tragen die neuen Fassungen.

**Nur der Lock, kein Floor — und das ist hier der Unterschied zum
`sqlparse`-Fall darunter.** Keines der drei Pakete steht in `pyproject.toml`:
`httpx2` und `httpcore2` kommen ueber `mcp` herein, `anyio` ueber `httpx`,
`mcp`, `starlette` und `sse-starlette`. Ein Fremdinstall loest deshalb frei
auf und zieht ohnehin die neuesten — verwundbar blieben die Versionen einzig,
weil `uv.lock` sie festhielt. Bei `sqlparse` lag es umgekehrt: direkte
Abhaengigkeit, vom Code importiert, also musste die Spanne mit. Hier waeren
drei neue Direkteintraege bloss dazu da, einen Floor zu tragen — und wuerden
behaupten, der Code importiere sie.

Der Lauf war nie ein Merge-Blocker (`audit` traegt `continue-on-error: true`)
und das Rot stand schon auf `main`, auf genau dem Commit, der die Basis dieses
Branches ist. Behoben wird es trotzdem hier: ein Alarm, den man mitschleppt,
ist nach der dritten Woche keiner mehr.

Nachgemessen statt vermutet: der Fehlschlag wurde lokal mit demselben Befehl
reproduziert, den die CI faehrt (`uv run --with pip-audit pip-audit`), und
nach dem Bump derselbe Befehl gruen gesehen.

Ein neuer Eintrag im Lock ohne Wirkung hier: `httpx2-jsfetch 1.0`, von
`httpx2` unter dem Marker `sys_platform == 'emscripten'` gezogen. `uv` sperrt
das gesamte Marker-Universum, installiert wird es ausserhalb von Pyodide nie.

Die Suite meldet seither eine `DeprecationWarning` — `starlette` benutzt
`anyio.abc.BlockingPortal`, das `anyio 4.15` zugunsten von
`anyio.from_thread.BlockingPortal` abgekuendigt hat. Fremder Code, hier nicht
zu beheben; benannt, damit niemand sie spaeter fuer eine eigene haelt.

#### sqlparse auf 0.6.0, Floor mitgezogen


`sqlparse 0.5.5` traegt vier Advisories (CVE-2026-71491, CVE-2026-59894,
CVE-2026-59893, CVE-2026-54284), alle behoben in `0.6.0`. Das ist keine
Randabhaengigkeit: `tools/datastore.py` parst mit `sqlparse` das SQL, das den
Guard aus H-1 traegt.

Gehoben wurde der **Floor** in `pyproject.toml` (`>=0.5.5` -> `>=0.6.0`), nicht
nur der Lock. `uv.lock` gilt fuer die Entwicklung hier; ein Fremdinstall loest
aus der Spanne auf, und die soll die verwundbaren Versionen gar nicht erst
zulassen. `uv lock` bewegte genau ein Paket.

Gemessen, nicht geschlossen: Die Gates laufen gegen die installierte `0.6.0`
gruen durch — `ruff check`, `ruff format --check`, `mypy`, `pytest`
(263 passed, 100% Coverage) und `check_version_sync.py`. Der Fresh-Resolve-Job
zog `sqlparse 0.6.0` schon vorher, weil die Spanne offen war; rot war allein
`pip-audit`, das gegen den Lock misst.

## [0.7.0] - 2026-07-31

Minor: two new configuration surfaces, no existing behaviour changed. The
loopback bind default is unchanged by design — `--host` has to be given for the
server to reach the network, so upgrading cannot widen an existing deployment's
exposure.

### Added

- **Configurable HTTP bind address (`--host`, default `127.0.0.1`).** The
  Streamable-HTTP transport could not be offered beyond loopback: `main()`
  called `mcp.run(transport="streamable-http", port=…)` with no `host=`, so
  uvicorn always bound `127.0.0.1` and there was no flag to change it.
  Measured before the change — `Uvicorn running on http://127.0.0.1:41778` —
  and after, where `--host 0.0.0.0` binds `0.0.0.0`.

  The default stays loopback. A server that starts listening on every
  interface after an update would be a security regression, not a feature, so
  reaching the network is an explicit `--host` away and nothing else changes.

- **Inbound Host/Origin allow-list (`MCP_ALLOWED_HOSTS`).** Comma-separated and
  compared verbatim, so an entry carries its port (`zurich.example.ch:8000`).
  Anything else is answered with 421; loopback stays allowed so container
  health checks keep working.

  This is not a bonus feature but the other half of the `--host` fix. The SDK
  derives its DNS-rebinding allow-list from the bind address:

  ```python
  if transport_security is None and host in ("127.0.0.1", "localhost", "::1"):
      transport_security = TransportSecuritySettings(...)   # loopback list
  ```

  So passing `host` through on its own would have had a silent side effect —
  on a `0.0.0.0` bind `transport_security` stays `None` and Host validation is
  not merely misconfigured but **entirely off**. That is a posture change
  nobody would have decided; it is now decided explicitly, in three cases:

  - `MCP_ALLOWED_HOSTS` set → that list plus loopback, protection on.
  - loopback bind, no list → loopback only. Same protection the SDK would have
    inferred, now stated rather than dependent on that inference.
  - non-loopback bind, no list → off, and `main()` warns. That is the
    gateway-fronted deployment, where whatever terminates TLS validates `Host`.

  The last case is deliberately not a guess: on `0.0.0.0` the reachable name is
  unknowable in-process, and a guessed list rejects the very deployment it is
  meant to protect — 421 on every real request.

  Follows `malkreide/bag-health-mcp#51` and `malkreide/swiss-transport-mcp#25`,
  minus their CORS-origin folding: this server has no configurable origin list,
  so the transport's origins are derived from the host list alone rather than
  inventing an `MCP_CORS_ORIGINS` that nothing here reads.

  22 new tests. The load-bearing one is **right hostname, wrong port** —
  `evil.invalid` alone proves little, because a fallback loopback-only policy
  rejects that too; only the wrong-port case tells a port-exact allow-list
  apart from one that lets everything through. Verified end-to-end against a
  running `0.0.0.0` instance as well: allowed name 200, foreign name 421,
  right-name-wrong-port 421, loopback 200.

- **`[tool.mcp_auditor.boot.commands]` in `pyproject.toml`.** An external
  auditor could not start this server over HTTP automatically, because the
  transport is chosen by CLI flag rather than by environment variable, so
  setting an env var boots nothing. The stdio and streamable-http commands are
  now declared; a test pins them against the console-script entry point so the
  two cannot drift apart.

## [0.6.0] - 2026-07-31

**Release this because 0.5.1 on PyPI is unusable.** The two entries below were
already on `main` but had never been published: the version in the repo, the
git tag and PyPI all read `0.5.1`, so every version comparison reported "in
sync" while the artifact users actually download stayed broken. Reproduced on
2026-07-31 against the published wheel:

```
$ uv run --with 'zurich-opendata-mcp==0.5.1' python -c "import zurich_opendata_mcp.app"
installed zurich-opendata-mcp: 0.5.1
installed mcp               : 2.0.0
ModuleNotFoundError: No module named 'mcp.server.fastmcp'
```

Minor, not patch. Two consumer-visible changes make this more than a bugfix:
the install requirement moved to a new major of a dependency
(`mcp[cli]>=1.28.1` → `>=2.0.0,<3`), so an environment holding `mcp` 1.x can no
longer install this package — a patch release should stay installable wherever
its predecessor was — and 2.x-aware clients now negotiate a newer protocol era
(see below). The tool surface is unchanged, so it is not a major.

### Changed

- **Migrated to the `mcp` 2.x server API.** The pin moved from `>=1.28.1,<2`
  to `>=2.0.0,<3`. The floor is hard: 2.0.0 removed `mcp.server.fastmcp` with
  no compatibility shim, so this code cannot run on 1.x at all. `FastMCP` →
  `MCPServer` (`mcp.server.mcpserver`).

  Existing clients see no difference: the legacy `initialize` handshake still
  caps at 2025-11-25 — measured, not inferred from a constant name; a client
  asking for `2026-07-28` gets `2025-11-25` back. mcp 2.x does, however, serve
  a second "modern" era over the same server (per-request envelope, the
  client's first request picks the era) which reaches 2026-07-28. So a
  2.x-aware client negotiates the newer revision. Not a break, but not a
  protocol no-op either.

  Two moved APIs, with different failure modes:

  - `MCPServer.settings` no longer carries `host`/`port`; they are `run()`
    kwargs. Reading raises `AttributeError`, assigning raises `ValueError`, so
    a missed call site is loud rather than a server quietly bound to the wrong
    address. `main()` passes the port to `run()`.
  - `mcp_types` snake_cased its model fields (`structuredContent` →
    `structured_content`, `isError` → `is_error`). The camelCase names survive
    as pydantic aliases, so the old kwargs kept working and the test suite
    stayed green — only `mypy` caught them. The wire format is unchanged
    either way, since the aliases are what gets serialised.

  `ToolManager.call_tool()` now requires a `Context`; the affected test calls
  the public `MCPServer.call_tool()` instead of reaching into the manager.

  Verified: 195 passed / 22 deselected, identical to the 1.x baseline;
  `ruff check`, `mypy` and a fresh-venv install clean; `uv.lock` relocked
  (`mcp` 1.28.1 → 2.0.0, adds `mcp-types`/`httpx2`, drops `pydantic-settings`
  — not imported here).

### Fixed

- **Capped `mcp` at `<2`.** `mcp` 2.0.0, published 2026-07-28, removed
  `mcp.server.fastmcp` — the module this server imports. With the previous
  unbounded `>=1.28.1` every fresh resolve picked 2.0.0 and failed at import
  with `ModuleNotFoundError`, in CI and for anyone running `pip install` alike.
  Verified in both directions: 2.0.0 fails, `<2` resolves to 1.29.0 and imports
  cleanly. Migrating to the 2.x API (`mcp.server.mcpserver`) stays a separate,
  deliberate piece of work.

### Added

- **CI now installs the built wheel from a free resolve and starts it**
  (`fresh-install` job in `ci.yml`, plus `scripts/smoke_installed.py`). This
  closes the hole that let 0.5.1 ship broken and stay broken.

  The existing `check` job runs `uv sync`, which resolves from `uv.lock`. A
  lockfile is a *frozen* resolve: while `uv.lock` pinned `mcp` 1.28.1, CI kept
  installing 1.28.1 and passing, no matter what the declared range allowed. A
  user running `pip install zurich-opendata-mcp` gets a *free* resolve, took
  `mcp` 2.0.0 the day it appeared, and hit `ModuleNotFoundError`. CI was green
  and the artifact was dead, and neither fact contradicted the other.

  The new job builds the wheel, installs it into a fresh venv with
  `--no-cache-dir` and no lockfile, then runs a real stdio handshake against
  the `zurich-opendata-mcp` console script and asserts the tool list is
  non-empty. Importing alone would not have been enough here — it is the same
  distinction that made the defect invisible, so the check exercises the thing
  users actually run. It runs on every PR, so an upstream release that breaks
  the declared range turns CI red on the next PR instead of on a user's
  machine.

- **`tests/test_packaging.py`** — guards the declared dependency range itself.
  The `mcp` requirement must carry both a floor and an upper cap: the
  unbounded `>=1.28.1` is exactly what let a resolver walk into a major
  version that had removed the imported module. The tests also assert that
  what the range promises and what the code imports stay the same claim —
  `src/` must import `mcp.server.mcpserver` and must not reference
  `mcp.server.fastmcp` — and that the installed `mcp` satisfies the declared
  specifier, which catches the lockfile drifting out of the declared range.

## [0.5.1] - 2026-07-24

### Security
- Bumped the `mcp[cli]` lower bound from `>=1.27.1` to `>=1.28.1` (and
  relocked `uv.lock` to `mcp 1.28.1`) to pull in the fix for
  CVE-2026-59950, which affected `mcp` 1.28.0. `pip-audit` now reports no
  known vulnerabilities.

## [0.5.0] - 2026-07-05

This release closes all 13 findings of the July 2026 solution review
(F-1 – F-13) across PRs #40–#54, including three production bugs the
review surfaced (STRB detail 409, dead VBZ filters, broken `--http`).

### Added
- `format: 'markdown' | 'json'` parameter (default `markdown`) for the
  parliament, geo and tourism tools — `zurich_parliament_search`,
  `zurich_parliament_members`, `zurich_geo_layers`, `zurich_geo_features`
  and `zurich_tourism`. JSON output returns normalised records with
  `total`/`count` metadata; `zurich_geo_features` returns the raw GeoJSON
  FeatureCollection (bounded by `max_features`). Together with the STRB
  and realtime tools, every data-bearing tool of the server now offers a
  machine-readable output mode. `zurich_geo_layers` gained an optional
  input model for this; calling it without arguments behaves as before.
  Shared helpers (`json_out`, `FORMAT_FIELD_DESC`) moved to
  `formatters.py`. (Solution-review finding F-5, part 2 — completes F-5.)

- `format: 'markdown' | 'json'` parameter (default `markdown`, matching
  the existing STRB tools) for all six realtime tools —
  `zurich_parking_live`, `zurich_weather_live`, `zurich_air_quality`,
  `zurich_water_weather`, `zurich_pedestrian_traffic` and
  `zurich_vbz_passengers`. With `format='json'` the tools return a
  machine-readable payload (records with the CKAN-internal `_id`
  stripped, plus `total`/`count` metadata) instead of Markdown, so
  agents no longer have to parse Markdown tables to post-process
  measurements. `zurich_parking_live` gained an optional input model
  for this; calling it without arguments behaves as before.
  (Solution-review finding F-5, part 1 — realtime family.)

### Changed
- mypy now checks the entire source surface: the per-module
  `ignore_errors` exemption list in `pyproject.toml` (9 modules) is
  gone. All 33 outstanding errors fixed: tool `annotations` are passed
  as `mcp.types.ToolAnnotations` instances instead of plain dicts,
  `ckan_request` is honestly typed `Any` (CKAN returns lists for
  `group_list`/`tag_list`), and the weather/air filter dicts carry
  explicit types. (Solution-review finding F-13.)

- Package description in `pyproject.toml` corrected from "20 tools" to
  the actual 23 (and mentions council resolutions instead of the
  opt-in SPARQL tool). Accompanying docs-only fixes: PyPI-driven
  version badge instead of the hardcoded 0.3.0 badge, tool/resource
  counts in README and SECURITY aligned with the registered surface
  (23 tools + 3 deprecated aliases, 5 resources), UGZ station count
  corrected to 4, stale "v0.2.0" removed from the `server.py`
  docstring. Two new drift-guard tests pin the registered tool and
  resource counts so future changes must update the docs in the same
  PR. (Solution-review finding F-12.)

- `station` and `parameter` on `zurich_weather_live` and
  `zurich_air_quality` are now `Literal`-typed against the actual UGZ
  measurement network (verified via `SELECT DISTINCT` on the live
  current-year resources): stations Heubeeribüel, Rosengartenstrasse,
  Schimmelstrasse, Stampfenbachstrasse; meteo parameters incl. the
  previously undocumented `StrGlo`/`WD`/`WVs`/`WVv`; air parameters
  `NO`/`NO2`/`NOx`/`O3`/`PM10`/`PM2.5`. Typos and stale values that the
  docstrings used to advertise (`Zch_Kaserne`, `SO2`, `CO` do not exist
  in the current data) are now rejected by Pydantic with the list of
  valid values instead of silently returning "Keine Daten gefunden".
  A `live`-marked drift test alarms when the measurement network
  changes. (Solution-review finding F-7.)

- The three Stadtratsbeschlüsse tools now follow the `zurich_` naming
  convention of the rest of the tool surface: `zurich_strb_search`,
  `zurich_strb_by_department` and `zurich_strb_detail`. Behaviour,
  input models and output are unchanged. (Solution-review finding F-4.)

- Upstream calls are now retried on transient failures: connect errors
  are retried at the httpx transport layer (`retries=2`), and the new
  central `http_client.http_get()` helper retries once (1s backoff) when
  an upstream answers 502/503/504. All requests are idempotent GETs, so
  retries are safe; 4xx and plain 500 responses are never retried. All
  API clients (CKAN, ParkenDD, Paris, WFS, Tourism) route through the
  helper. (Solution-review finding F-3.)

- All upstream HTTP calls now share one process-wide `httpx.AsyncClient`
  (pooled TCP/TLS connections) instead of creating and closing a client
  per request; the pool is closed on shutdown via a FastMCP lifespan hook
  in `app.py`. `http_client.get_client()` now returns the shared client
  and `close_client()` disposes it. The STRB tools additionally run their
  data and COUNT(*) queries concurrently via `asyncio.gather`, halving
  the round-trip latency of `search_stadtratsbeschluesse` and
  `get_beschluesse_by_departement`. (Solution-review finding F-2.)

### Deprecated
- The former STRB tool names `search_stadtratsbeschluesse`,
  `get_beschluesse_by_departement` and `get_stadtratsbeschluss_detail`
  remain registered as fully functional aliases, marked as deprecated in
  their descriptions/titles. They will be removed in the next major
  release.

### Removed
- `zurich_sparql` is no longer registered by default. The Linked-Data
  endpoint is still not productive, so the tool only ever returned a
  static notice while occupying tool-list context in every MCP client
  and inviting useless calls. It can be re-enabled with
  `ZURICH_OPENDATA_ENABLE_SPARQL=1`; the implementation and the
  `server.py` re-export remain in place. (Solution-review finding F-6.)

### Fixed
- The `--http` transport crashed on startup with a `TypeError`:
  `FastMCP.run()` accepts no `port` keyword — the port must be set via
  `mcp.settings.port`. The only test for this path monkeypatched
  `mcp.run` and asserted the (invalid) kwarg, hiding the bug. Found by
  the mypy ratchet below; verified end-to-end (server boots on the
  configured port and answers an MCP `initialize` with HTTP 200).

- The `line` and `stop` parameters of `zurich_vbz_passengers` were
  declared but never used — only `query` ever reached the API, so
  line/stop filtering silently returned unfiltered data. `line` now
  filters on `Linienname`; `stop` is resolved via the VBZ
  Haltestellen directory (the REISENDE table only carries
  `Haltestellen_Id`) and filters on the matching ID list. Unknown stop
  names return a clear message instead of unfiltered results; resolved
  stop names are shown in the output (`haltestellen` in JSON). Found
  during the F-5 review; verified live (line 7 @ Paradeplatz).

- `zurich_strb_detail` (formerly `get_stadtratsbeschluss_detail`) always
  failed against the live CKAN API with HTTP 409: the `filters` value
  was passed as a Python dict, which httpx urlencodes as its `repr()`
  (single quotes) instead of JSON. The filter is now serialised with
  `json.dumps`, and the regression test asserts the wire format is
  valid JSON. Found during the live verification of the F-4 rename.

- `zurich_weather_live` and `zurich_air_quality` were pinned to the 2026
  resource UUIDs of the per-year UGZ datasets (`ugz_ogd_meteo_h1_2026`,
  `ugz_ogd_air_h1_2026`) and would have silently served stale data from
  January 2027 on. The resource ID is now resolved at call time from the
  dataset's resource list (new `resolver.resolve_yearly_resource()`):
  prefer the current calendar year, else the newest year available, with
  a 24h in-process cache and the pinned IDs kept as fallback when CKAN is
  unreachable. Adds `respx` tests for the resolver and the tool wiring,
  plus a `live`-marked stale alarm that fails if the UGZ naming scheme
  changes. (Solution-review finding F-1.)

### Security
- Paris-API XML responses are now parsed with `defusedxml` instead of
  stdlib `xml.etree`: DTDs, entity expansion (billion laughs) and
  external entity references in upstream XML are rejected and surface
  as a handled tool error. Low practical risk (fixed, trusted host over
  HTTPS), but the hardening is one dependency away. New runtime
  dependency `defusedxml>=0.7.1`. (Solution-review finding F-9.)

- STRB search terms containing the LIKE wildcards `%`/`_` no longer act
  as wildcards (audit rerun §2.3): `_sql_escape` now also escapes `%`,
  `_` and the escape character itself, and the ILIKE conditions carry
  `ESCAPE '!'`. A bare `%` used to match every resolution; it now
  matches only titles containing a literal `%`. `!` was chosen as the
  escape character because CKAN's SQL endpoint rejects a backslash
  `ESCAPE` clause with HTTP 409 (verified live). (Solution-review
  finding F-8.)

## [0.4.0] - 2026-06-27

### Added
- Structured (JSON) output for the three ID-bearing catalog tools —
  `zurich_search_datasets`, `zurich_get_dataset` and
  `zurich_analyze_datasets`. Each now returns both a Markdown `content`
  block (human-readable fallback) and a validated `structuredContent`
  payload via `Annotated[CallToolResult, Model]`, so dataset and resource
  IDs travel machine-readably into follow-up calls instead of being parsed
  out of prose. New Pydantic output models live in
  `zurich_opendata_mcp/models.py` (`SearchResult`, `GetDatasetResult`,
  `AnalysisResult` and friends); MCP clients now see an `outputSchema` for
  these tools. Added `respx`-backed tests covering the dual output, the
  empty-result case, and the schema-valid error path.
- `respx`-backed unit tests for `tools/parliament.py`, `tools/realtime.py`
  and `tools/tourism.py` (audit M-7 continuation), covering the full
  HTTP round-trip — request building, response rendering, empty results
  and error handling — without network access.

### Fixed
- `http_get_json` dropped any query string baked into the request URL: it
  passed an empty `dict` to httpx, which httpx interprets as "replace the
  query params", stripping e.g. the tourism client's `?id=<category>`. As a
  result `zurich_tourism` ignored the requested category and always hit the
  default endpoint. Now passes `params` through as `None` so the URL's own
  query is preserved. Regression test added.

### Changed
- Split the CKAN-dict → Markdown formatting in `formatters.py` into a
  model layer (`to_dataset_summary`, `to_resource_info`) and a renderer
  (`render_dataset_summary`); `format_dataset_summary` is retained as a
  thin wrapper for the remaining Markdown-only tools.

## [0.3.3] - 2026-06-07

### Changed
- Moved the MCP Registry name declaration (`io.github.malkreide/zurich-opendata-mcp`)
  from `pyproject.toml` into `README.md` to establish MCP Registry / PyPI
  ownership.

## [0.3.2] - 2026-06-07

(0.3.1 was never released — the version went straight from 0.3.0 to 0.3.2.)

### Added
- `mcp-name` metadata in `pyproject.toml` to claim MCP Registry ownership.

### Changed
- Bumped runtime and dev-dependency floors in `pyproject.toml` (#17,
  Dependabot grouped update): `mcp[cli]>=1.27.1`, `httpx>=0.28.1`,
  `pydantic>=2.13.4`, `uvicorn>=0.46.0`, `sqlparse>=0.5.5` (picks up
  CVE-2024-4340 fix), and dev tools `pytest>=9.0.3`,
  `pytest-asyncio>=1.3.0`, `pytest-cov>=7.1.0`, `respx>=0.23.1`,
  `ruff>=0.15.12`. CI green on Python 3.11 / 3.12 / 3.13.
- Bumped GitHub Actions versions (Dependabot actions group, 3 updates).
- Aligned the repository docs with the portfolio structure (English README
  primary, German README/CONTRIBUTING/SECURITY linked).

## [0.3.0] - 2026-05-11

This release closes every finding from the
[`mcp-audit-skill`](https://github.com/malkreide/mcp-audit-skill) audit
(`audits/zurich-opendata-mcp-audit.md`) and its rerun
(`audits/zurich-opendata-mcp-audit-rerun.md`) — 2 High, 8 Medium and
14 Low — and adds 49 unit-level tests plus a coverage gate.

### Security
- Fixed SQL-injection in `tools/strb.py` (audit finding H-1). The `query`
  and `departement` parameters of `search_stadtratsbeschluesse` and
  `get_beschluesse_by_departement` were f-string-interpolated into the
  `WHERE` clause sent to CKAN's `datastore_search_sql`. Quote-closing
  payloads (`x%' OR 1=1 OR '%`) bypassed the title filter. Now escaped
  via a PostgreSQL string-literal escape (`'` → `''`, `\` → `\\`); date
  inputs are already regex-validated upstream by Pydantic and pass
  through unchanged.
- Fixed CQL-injection in `tools/parliament.py` (audit rerun finding H-2).
  Six f-string interpolations into Paris-API CQL queries
  (`zurich_parliament_search`, `zurich_parliament_members`) were missing
  escaping. Payloads like `query='foo" OR Titel any "bar'` produced two
  CQL predicates instead of one. Now neutralised by a `cql_escape()`
  helper in `clients/paris.py` (escapes `\` then `"`); int-typed
  `year_from`/`year_to` continue to pass through because Pydantic bounds
  them. Inline CQL building extracted into `_build_geschaeft_cql`,
  `_build_behoerdenmandat_cql`, and `_build_kontakt_cql` so the escaping
  is unit-testable.

### Added
- `formatters.md_cell()` — escapes `|` and collapses line breaks for safe
  Markdown-table interpolation. Applied in `zurich_parking_live` and
  `zurich_pedestrian_traffic` so a `|` or newline in upstream data no
  longer splits table columns (audit M-6).
- `tests/test_server.py`: 49 non-live tests (up from one functional smoke
  test). New coverage: SQL/CQL escape helpers + injection regressions,
  Pydantic Literal drift, `_validate_select_only` (plain SELECT, CTE,
  stacked, DROP/INSERT/UPDATE/DELETE, empty), `md_cell` edge cases,
  `idempotentHint` invariant for live-data tools, `analyze_datasets`
  no-N+1 with monkey-patched `ckan_request`, argparse port validation,
  console-script entry-point shape, `handle_api_error` logging.
- `.github/dependabot.yml` — weekly grouped updates for GitHub Actions
  and pip (audit L-18; auto-pins by SHA on first PR).

### Changed
- Refactored monolithic `server.py` (2654 lines) into a domain-organized
  package: `app.py` (FastMCP instance), `config.py`, `http_client.py`,
  `formatters.py`, `clients/{wfs,paris,tourism,sparql}.py`,
  `tools/{catalog,datastore,realtime,geo,parliament,tourism,sparql,strb,resources}.py`.
  No behaviour change — `server.py` re-exports public symbols for
  backwards compatibility.
- `zurich_datastore_sql`'s SELECT-only gate now uses `sqlparse`:
  multi-statement payloads (`SELECT 1; DROP TABLE foo`) are rejected up
  front, and CTEs (`WITH … SELECT …`) — previously misclassified as
  non-SELECT — are now accepted (audit M-8). `sqlparse>=0.4` added as a
  runtime dependency.
- Tightened tool input schemas with `typing.Literal` so the JSON Schema
  exposed to MCP clients lists allowed values and Pydantic rejects typos
  at validation time (audit L-9 through L-13):
  - `SearchDatasetsInput.filter_group` and `ListGroupInput.group_id` →
    `ZurichGroup` (19 CKAN categories).
  - `GeoFeaturesInput.layer_id` → `GeoLayerId` (14 WFS layers).
  - `WaterWeatherInput.station` → `WaterStation`
    (`tiefenbrunnen` / `mythenquai`); the old fuzzy lookup mapped typos
    like `"Tienfenbrunnen"` to Mythenquai. Now rejected.
  - `TourismSearchInput.language` → `TourismLanguage`
    (`de` / `en` / `fr` / `it`).
  - `SearchSTRBInput.format` and `BeschluesseDepartementInput.format` →
    `OutputFormat` (`markdown` / `json`); previously any non-`json`
    string silently rendered Markdown.
  Drift tests assert each Literal still matches its runtime list/dict.
- Corrected `idempotentHint` on the five live-data tools that return
  upstream timestamps (`zurich_weather_live`, `zurich_air_quality`,
  `zurich_water_weather`, `zurich_pedestrian_traffic`,
  `zurich_vbz_passengers`): flipped `True` → `False` to match the MCP
  same-input-same-output contract.
- `USER_AGENT` is now sourced from
  `importlib.metadata.version("zurich-opendata-mcp")` instead of a
  hard-coded `0.3` string, and points at the correct repo URL
  (`github.com/malkreide/zurich-opendata-mcp` — the previous
  `github.com/schulamt-zurich` did not exist). Closes M-1 / L-4.
- `tools/sparql.py`: removed ~50 lines of unreachable code after the
  disabled-endpoint early `return`; flipped `idempotentHint` to `True`
  (the function now returns a constant) and `openWorldHint` to `False`.
  Module docstring explains the disabled state and how to restore the
  implementation from git history. Closes M-4 / L-15.
- `tools/realtime.py`: parking-lot names and pedestrian-traffic
  `location_name` / `weather_condition` cells now go through
  `md_cell()`. Closes M-6.
- Renamed `http_client._get_client` to `http_client.get_client` and made
  it synchronous (it never awaited anything). Updated callers in
  `clients/{wfs,sparql,paris}.py` and the internal `ckan_request` /
  `http_get_json` helpers. Closes L-5/L-6.
- `formatters.handle_api_error` now logs a `WARNING` (with traceback)
  at logger `zurich_opendata_mcp.formatters` before returning the
  user-facing string, so silent upstream failures leave an audit trail.
  Closes L-7.
- `clients/wfs.py`: documented why WFS 1.1.0 is pinned (singular
  `typename` parameter is rejected by 2.0.0; Stadt-Zürich Geoserver
  still serves 1.1.0 layers). Closes L-17.
- `server.main()` now calls `logging.basicConfig(stream=stderr)` so
  the `WARNING` records from `handle_api_error` surface in stdio
  deployments. Level is configurable via `ZURICH_OPENDATA_LOG_LEVEL`.
  Closes audit rerun L-C.
- CI: `cache: pip` on `setup-python` and `--cov-fail-under=30` as a
  regression gate (long-term goal: 80% once `respx`-mocked tests for
  the live-API tools land). Closes L-19.

### Fixed
- `zurich_analyze_datasets` no longer issues a redundant `package_show`
  per dataset and runs the per-dataset `datastore_search` calls
  concurrently (`asyncio.gather` with a `Semaphore(5)` cap). For
  `max_datasets=20` this drops worst-case CKAN traffic from ~41
  sequential requests to 1 + up to 20 parallel. Closes M-5.
- Console-script entry point now targets `main()` instead of the bound
  `mcp.run` method, so `zurich-opendata-mcp --http --port 8080`
  actually takes effect when launched from the installed script.
  Closes L-1.
- `server.main()` now uses `argparse` instead of hand-rolled
  `sys.argv` parsing. `--port abc`, `--port 0`, `--port 65536` and a
  bare `--port` now fail with a clean usage message instead of
  `ValueError` / `IndexError`. `--help` is auto-generated. Closes
  audit rerun L-B.
- Removed unreachable runtime layer-id check in `tools/geo.py` —
  Pydantic `Literal` enforcement now rejects unknown layers before
  the branch can run. Closes audit rerun L-A.

### Documentation
- Synced `README.md` and `README.de.md` with the post-refactor reality
  (audit findings M-2 / M-3 / L-14):
  - Tool count `20` → `24`, resource count `6` → `5` in tagline + footer.
  - New §"Stadtratsbeschlüsse / Council Resolutions" with the three STRB
    tools and example queries.
  - "Project Structure" tree replaced with the current `app.py` /
    `clients/` / `tools/` layout.
  - "Development" section: `pytest tests/ -m "not live"` /
    `pytest tests/ -m live` instead of the non-existent
    `python tests/test_integration.py`.
  - Geo-layer table regenerated from `GEOPORTAL_LAYERS` in `config.py`.
  - `zurich_sparql` flagged as "currently disabled" to match runtime.
- Added `CLAUDE.md` documenting the per-change CHANGELOG convention and
  the audit follow-up tracking.
- Added `audits/zurich-opendata-mcp-audit.md` and
  `audits/zurich-opendata-mcp-audit-rerun.md`.

## [0.2.0] - 2026-03-22

### Added
- Initial PyPI publication
- 20 tools for Zurich Open Data (CKAN, geodata, parliament, tourism, SPARQL, real-time)
- Dual stdio/Streamable HTTP transport
- GitHub Actions CI/CD with Trusted Publisher
- **Geoportal WFS** — 2 tools (`zurich_geo_layers`, `zurich_geo_features`) for 14 geodata layers
- **City Parliament Paris API** — 2 tools (`zurich_parliament_search`, `zurich_parliament_members`)
- **Zurich Tourism API** — `zurich_tourism` tool with 12 categories and 4 languages (de/en/fr/it)
- **SPARQL Linked Data** — `zurich_sparql` tool for statistical queries
- 2 MCP resources (`zurich://geo/{layer_id}`, `zurich://tourism/categories`)
- 6 integration tests (tests 15–20)
- Bilingual documentation (EN/DE): README, CONTRIBUTING
- CHANGELOG.md, LICENSE, .gitignore, CONTRIBUTING.md
- GitHub Actions CI workflow (lint, test, build)

### Changed
- README.md fully rewritten with all 20 tools and 6 APIs
- pyproject.toml expanded with GitHub URLs and metadata

## [0.1.0] - 2026-02-21

### Added
- **CKAN API** — 6 tools for dataset search, metadata, DataStore queries, SQL
- **Real-time environmental data** — Weather, air quality, Lake Zurich data (3 tools)
- **Real-time mobility data** — Pedestrian counts, VBZ ridership (2 tools)
- **ParkenDD** — Real-time parking occupancy
- **Analysis tools** — Dataset analysis, catalog statistics, school data search (3 tools)
- 3 MCP resources (dataset, category, parking)
- 14 integration tests
- Full README with installation guide

[Unreleased]: https://github.com/malkreide/zurich-opendata-mcp/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/malkreide/zurich-opendata-mcp/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/malkreide/zurich-opendata-mcp/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/malkreide/zurich-opendata-mcp/releases/tag/v0.1.0
