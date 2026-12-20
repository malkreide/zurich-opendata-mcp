# Herkunft der Fixtures

**Erzeugt von `scripts/record_fixtures.py`. Nicht von Hand pflegen.**

Aufgezeichnet am **2026-12-20** von `https://data.stadt-zuerich.ch/api/3/action`.

Ohne Datum ist «aufgezeichnet» nach zwei Jahren von «ausgedacht» nicht
mehr zu unterscheiden — die Datei sieht gleich aus, und niemand weiss,
ob sie den Stand von gestern zeigt oder den von vor drei
Schema-Wechseln.

**Es sind Ausschnitte, keine Vollabzuege.** Die Auswahlregel steht je
Datei dabei. Wo gekuerzt wurde, bleiben die Zaehlfelder (`count`,
`package_count`) auf dem echten Wert — eine Fixture, die stillschweigend
behauptet, der Bestand sei kleiner, waere genau der Fehler, gegen den
diese Aufzeichnung angeht.

## `ckan_group_list.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/group_list?all_fields=true`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig, 21 Kategorien
- **Groesse:** 11839 B
- **SHA-256:** `bd7afe0c306ed1d06ea140321933f804b0d7aec5e05621db8dce6942da0c44d6`

## `ckan_group_show.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/group_show?id=mobilitat&include_datasets=true`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Kategorie «mobilitat»; `packages` auf die ersten 3 von 10 gekuerzt, `package_count` unveraendert
- **Groesse:** 19632 B
- **SHA-256:** `24283226b575876272e9cee036573b975cbc1dc794538107cd12d95d56eb08ff`

## `ckan_package_search.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr&rows=3`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Suche «verkehr» mit explizitem rows=3; `count` ist der echte Gesamtbestand der Suche (107), `results` sind 3
- **Groesse:** 39826 B
- **SHA-256:** `5219666d00eb4a5113f971d1c34bfd168e9817e4761f9f74cf65ac01f32f6f2b`

## `ckan_package_search_no_rows.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr (ohne rows)`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** nur die beiden Zahlen: wie viele es gibt und wie viele ohne `rows` kommen. Der Beleg dafuer, dass das Weglassen des Parameters eine willkuerliche Teilmenge liefert und keine Vollmenge
- **Groesse:** 37 B
- **SHA-256:** `4b67bcdf5ccc5bae482e6ef9d3efe652a9b5b4d28706b282f604efdb048fd944`

## `ckan_datastore_sql.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT * FROM "90410203-4b4f-4a65-9015-1fca2792e04d" LIMIT 3`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Luftqualitaet stuendlich, `SELECT *` mit LIMIT 3; vollstaendig, samt der internen Spalten `_id` und `_full_text`
- **Groesse:** 1795 B
- **SHA-256:** `cdac6e5035446ad46b67c3e33795b23869c897afcff651ce2c90298b4ee519af`

## `ckan_strb_departemente.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS n, MIN("Beschlussdatum") AS von, MAX("Beschlussdatum") AS bis FROM "35c97bec-f8de-4521-814e-704dc98f71a2" GROUP BY 1 ORDER BY 1`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Stadtratsbeschluesse: jede Schreibweise des federfuehrenden Departements mit Anzahl und erstem/letztem Datum; vollstaendig, 42 Schreibweisen
- **Groesse:** 6193 B
- **SHA-256:** `72548631ceaa828f08861ae4634862cf439c46904cf4e8ea694d10ac2b284291`

## `ckan_strb_detail_zwilling.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=35c97bec-f8de-4521-814e-704dc98f71a2&filters={"Beschlussnummer": "3803/2026"}&limit=10`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Stadtratsbeschluss 3803/2026 mit den Parametern von `zurich_strb_detail`; vollstaendig, beide Zeilen (mit und ohne «STRB signiert» im Titel)
- **Groesse:** 1990 B
- **SHA-256:** `3fc31e022fba67f42cc6bbe599922e9a3ee5ae2b87dfc36a2bfa2b2fdb2afc3d`

## `ckan_strb_filter_mit_escape.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%SSD%' ESCAPE '!' AND "Beschlussdatum" >= '2026-11-01' AND "Beschlussdatum" <= '2026-11-30' ORDER BY "Beschlussdatum" DESC LIMIT 5`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Stadtratsbeschluesse, Filter {'departement': 'SSD', 'datum_von': '2026-11-01', 'datum_bis': '2026-11-30'} in der Form von 0.8.0 (`ESCAPE '!'`); vollstaendig, Status und Antwortkoerper
- **Groesse:** 799 B
- **SHA-256:** `dc4eab9bb051b4aa5cd98a7d20ce07b8d756915e9785315ac960ce74958af875`

## `ckan_strb_filter_ohne_escape.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE ("Federfuhrendes Departement" ILIKE '%Schul- und Sportdepartement%' AND "Beschlussdatum" >= '2026-11-01' AND "Beschlussdatum" <= '2026-11-30') AND NOT ("Titel" ILIKE 'STRB signiert%' AND EXISTS (SELECT 1 FROM "35c97bec-f8de-4521-814e-704dc98f71a2" AS zwilling WHERE zwilling."Beschlussnummer" = "35c97bec-f8de-4521-814e-704dc98f71a2"."Beschlussnummer" AND zwilling."Titel" NOT ILIKE 'STRB signiert%')) ORDER BY "Beschlussdatum" DESC, "_id" DESC LIMIT 5`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Stadtratsbeschluesse, derselbe Filter {'departement': 'SSD', 'datum_von': '2026-11-01', 'datum_bis': '2026-11-30'} mit der SQL von `_strb_sql` (LIMIT 5); vollstaendig, Status und Antwortkoerper
- **Groesse:** 3471 B
- **SHA-256:** `e27198a30ba17ee605392a9963b2c7e956358d5f7bd9255c44fd79ec86d8e454`

## `ckan_ungueltige_anfragen.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql, /datastore_search, /datastore_serach (Parameter je Fall in der Datei)`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** ungueltige Anfragen mit falsch geschriebenem Spalten- und Feldnamen und unfertigem WHERE (je 409), dieselben korrigiert (je 200), ein unbekannter Aktionsname (400); vollstaendig, Status und Antwortkoerper
- **Groesse:** 5611 B
- **SHA-256:** `6ea14eca07c688d8befb949f47d32ae9369724ef572cd903c09edf6f94423c12`

## `ckan_nicht_gefunden.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_show, /datastore_search, /datastore_search_sql (Parameter je Fall in der Datei)`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Datensatz sid_dav_verkehrszaehlung_miv_od2031: der Katalogeintrag, gekuerzt auf ID, Name und je Ressource id, format, datastore_active, derselbe per Paket-ID (200, gekuerzt auf ID und Name); dazu unbekannter Datensatz, Ressourcen-ID statt Datensatzname, unbekannte Ressource, Datensatzname statt Ressourcen-ID, CSV ausserhalb des DataStore (je 404, per SQL 409), die Ressource im DataStore (200); per SQL dazu eine Datei anderen Formats ausserhalb (409), ein JOIN mit ihr (409), mit einer unbekannten ID (404) und mit einer zweiten Ressource im DataStore (200), die ID im DataStore gross geschrieben (404), dieselbe Ressource per CTE (404) und als Unterabfrage (200), ein CTE, der nicht gelesen wird (200), und einer, der verschachtelt, im JOIN und rekursiv gelesen wird (je 404); Ressourcen-ID, Datensatzname und Paket-ID gross geschrieben (je 404); vollstaendig, Status und Antwortkoerper
- **Groesse:** 23569 B
- **SHA-256:** `4be89cad37a7954da3dfa2c248c95eadcbe921a113ae3456870ba46b592d9277`

## `ckan_schreibweise.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_list, /package_search?rows=1000&start=…`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** Zusammenfassung ueber den ganzen Katalog: Anzahl Namen, Pakete und Ressourcen, dazu jeder Name und jede ID mit Grossbuchstaben
- **Groesse:** 288 B
- **SHA-256:** `a7be0428cf091e34a2564bc14bb8df70eb3598f38102bd3c93b2012f355ca9a2`

## `ckan_katalog_statistik.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=*:*&rows=0&facet.field=["license_id", "groups", "res_format"]&facet.limit=-1`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig, wie `zurich_catalog_stats` fragt; 950 Datensaetze, 3 Lizenzen und 21 Kategorien in der Facette
- **Groesse:** 7337 B
- **SHA-256:** `51e0307ba406e7e81278096bd8f460163c85132aab0d576e106caf3eaf340f8e`

## `ckan_katalog_statistik_limit15.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=*:*&rows=0&facet.field=["license_id", "groups", "res_format"]&facet.limit=15`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** wie 0.8.4 fragte, facet.limit=15; 15 von 21 Kategorien
- **Groesse:** 4839 B
- **SHA-256:** `9d1c09fc20d5f861ee6f3006d5187e233e3df1f8e557cfc9eab099e7ed068c8b`

## `ckan_group_list_namen.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/group_list?limit=1000`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig, wie `zurich_catalog_stats` prueft; 21 Kennungen. In der Facette, aber nicht in dieser Liste: bevoelkerung, mobilitaet
- **Groesse:** 328 B
- **SHA-256:** `fb86efb7baf0eaa76bd4860a3752cbc4e8c5569db2c50672c18777e94eeb2c12`

## `ckan_fussgaenger_datensatz.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_show?id=hystreet_fussgaengerfrequenzen`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig; Lizenz `cc-by`, Herausgeber «Stadtentwicklung, Präsidialdepartement»
- **Groesse:** 16090 B
- **SHA-256:** `e2fe54a8120597c3dff85bdbf03b9c72090d7d54f97a33c014c7c4106cdc1233`

## `ckan_fussgaenger_zeitstempel.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=ec1fc740-8e54-4116-aab7-3394575b4666&fields=timestamp&sort=timestamp desc&limit=20`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig, wie `zurich_pedestrian_traffic` fuer 2 Stunden fragt: 20 Zeilen, nur `timestamp`; `total` echt (183204); neueste Stunden: 2026-12-20T06:00:00Z, 2026-12-20T05:00:00Z
- **Groesse:** 1755 B
- **SHA-256:** `1e4efac82d9fe8d71170ba40fd152a91b63a27e0d0d70f9d34fc3744630f3645`

## `ckan_fussgaenger_messwerte.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=ec1fc740-8e54-4116-aab7-3394575b4666&filters={"timestamp": ["2026-12-20T06:00:00Z", "2026-12-20T05:00:00Z"]}&sort=timestamp desc, location_name&limit=20`
- **Aufgezeichnet:** 2026-12-20
- **Auswahl:** vollstaendig: alle Zeilen der 2 neuesten Stunden, wie `zurich_pedestrian_traffic` fragt; 8 Zeilen; Standorte: Bahnhofstrasse (Mitte), Bahnhofstrasse (Nord), Bahnhofstrasse (Süd), Lintheschergasse
- **Groesse:** 16587 B
- **SHA-256:** `6d0e90b6a92f0c2ed34dd34c0f0c5edb8214dbe5cd90c0fed51b9cb1dd376d5b`
