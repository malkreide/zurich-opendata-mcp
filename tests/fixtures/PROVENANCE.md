# Herkunft der Fixtures

**Erzeugt von `scripts/record_fixtures.py`. Nicht von Hand pflegen.**

Aufgezeichnet am **2026-12-14** von `https://data.stadt-zuerich.ch/api/3/action`.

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
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** vollstaendig, 21 Kategorien
- **Groesse:** 11839 B
- **SHA-256:** `76f3d89d76efcc308dd8d431f91f5cba70f0534176709a97305684b63cc13ca7`

## `ckan_group_show.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/group_show?id=mobilitat&include_datasets=true`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Kategorie «mobilitat»; `packages` auf die ersten 3 von 10 gekuerzt, `package_count` unveraendert
- **Groesse:** 15655 B
- **SHA-256:** `a7a6f35ff22a3a62c2953a9c0ab2c11122ae6396609d9b84fbf614a888e9c2ba`

## `ckan_package_search.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr&rows=3`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Suche «verkehr» mit explizitem rows=3; `count` ist der echte Gesamtbestand der Suche (107), `results` sind 3
- **Groesse:** 39418 B
- **SHA-256:** `073c60b918fe92e32ae40a5ce029ed4d0bbed013b73c6d3137f866ecdcc7ec13`

## `ckan_package_search_no_rows.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr (ohne rows)`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** nur die beiden Zahlen: wie viele es gibt und wie viele ohne `rows` kommen. Der Beleg dafuer, dass das Weglassen des Parameters eine willkuerliche Teilmenge liefert und keine Vollmenge
- **Groesse:** 37 B
- **SHA-256:** `4b67bcdf5ccc5bae482e6ef9d3efe652a9b5b4d28706b282f604efdb048fd944`

## `ckan_datastore_sql.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT * FROM "90410203-4b4f-4a65-9015-1fca2792e04d" LIMIT 3`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Luftqualitaet stuendlich, `SELECT *` mit LIMIT 3; vollstaendig, samt der internen Spalten `_id` und `_full_text`
- **Groesse:** 1795 B
- **SHA-256:** `cdac6e5035446ad46b67c3e33795b23869c897afcff651ce2c90298b4ee519af`

## `ckan_strb_departemente.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS n, MIN("Beschlussdatum") AS von, MAX("Beschlussdatum") AS bis FROM "35c97bec-f8de-4521-814e-704dc98f71a2" GROUP BY 1 ORDER BY 1`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Stadtratsbeschluesse: jede Schreibweise des federfuehrenden Departements mit Anzahl und erstem/letztem Datum; vollstaendig, 42 Schreibweisen
- **Groesse:** 6193 B
- **SHA-256:** `72548631ceaa828f08861ae4634862cf439c46904cf4e8ea694d10ac2b284291`

## `ckan_strb_detail_zwilling.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=35c97bec-f8de-4521-814e-704dc98f71a2&filters={"Beschlussnummer": "3803/2026"}&limit=10`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Stadtratsbeschluss 3803/2026 mit den Parametern von `zurich_strb_detail`; vollstaendig, beide Zeilen (mit und ohne «STRB signiert» im Titel)
- **Groesse:** 1990 B
- **SHA-256:** `3fc31e022fba67f42cc6bbe599922e9a3ee5ae2b87dfc36a2bfa2b2fdb2afc3d`

## `ckan_strb_filter_mit_escape.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%SSD%' ESCAPE '!' AND "Beschlussdatum" >= '2026-11-01' AND "Beschlussdatum" <= '2026-11-30' ORDER BY "Beschlussdatum" DESC LIMIT 5`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Stadtratsbeschluesse, Filter {'departement': 'SSD', 'datum_von': '2026-11-01', 'datum_bis': '2026-11-30'} in der Form von 0.8.0 (`ESCAPE '!'`); vollstaendig, Status und Antwortkoerper
- **Groesse:** 799 B
- **SHA-256:** `dc4eab9bb051b4aa5cd98a7d20ce07b8d756915e9785315ac960ce74958af875`

## `ckan_strb_filter_ohne_escape.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE ("Federfuhrendes Departement" ILIKE '%Schul- und Sportdepartement%' AND "Beschlussdatum" >= '2026-11-01' AND "Beschlussdatum" <= '2026-11-30') AND NOT ("Titel" ILIKE 'STRB signiert%' AND EXISTS (SELECT 1 FROM "35c97bec-f8de-4521-814e-704dc98f71a2" AS zwilling WHERE zwilling."Beschlussnummer" = "35c97bec-f8de-4521-814e-704dc98f71a2"."Beschlussnummer" AND zwilling."Titel" NOT ILIKE 'STRB signiert%')) ORDER BY "Beschlussdatum" DESC, "_id" DESC LIMIT 5`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Stadtratsbeschluesse, derselbe Filter {'departement': 'SSD', 'datum_von': '2026-11-01', 'datum_bis': '2026-11-30'} mit der SQL von `_strb_sql` (LIMIT 5); vollstaendig, Status und Antwortkoerper
- **Groesse:** 3471 B
- **SHA-256:** `e27198a30ba17ee605392a9963b2c7e956358d5f7bd9255c44fd79ec86d8e454`

## `ckan_ungueltige_anfragen.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql, /datastore_search, /datastore_serach (Parameter je Fall in der Datei)`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** ungueltige Anfragen mit falsch geschriebenem Spalten- und Feldnamen und unfertigem WHERE (je 409), dieselben korrigiert (je 200), ein unbekannter Aktionsname (400); vollstaendig, Status und Antwortkoerper
- **Groesse:** 5611 B
- **SHA-256:** `6ea14eca07c688d8befb949f47d32ae9369724ef572cd903c09edf6f94423c12`

## `ckan_nicht_gefunden.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_show, /datastore_search, /datastore_search_sql (Parameter je Fall in der Datei)`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Datensatz sid_dav_verkehrszaehlung_miv_od2031: der Katalogeintrag, gekuerzt auf ID, Name und je Ressource id, format, datastore_active, derselbe per Paket-ID (200, gekuerzt auf ID und Name); dazu unbekannter Datensatz, Ressourcen-ID statt Datensatzname, unbekannte Ressource, Datensatzname statt Ressourcen-ID, CSV ausserhalb des DataStore (je 404, per SQL 409), die Ressource im DataStore (200); per SQL dazu eine Datei anderen Formats ausserhalb (409), ein JOIN mit ihr (409), mit einer unbekannten ID (404) und mit einer zweiten Ressource im DataStore (200), die ID im DataStore gross geschrieben (404), dieselbe Ressource per CTE (404) und als Unterabfrage (200), ein CTE, der nicht gelesen wird (200), und einer, der verschachtelt, im JOIN und rekursiv gelesen wird (je 404); Ressourcen-ID, Datensatzname und Paket-ID gross geschrieben (je 404); vollstaendig, Status und Antwortkoerper
- **Groesse:** 23569 B
- **SHA-256:** `ccd92b92c47db241ddd7e947d6aecd34c504548d609ffec883ed52aebf345044`

## `ckan_schreibweise.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_list, /package_search?rows=1000&start=…`
- **Aufgezeichnet:** 2026-12-14
- **Auswahl:** Zusammenfassung ueber den ganzen Katalog: Anzahl Namen, Pakete und Ressourcen, dazu jeder Name und jede ID mit Grossbuchstaben
- **Groesse:** 288 B
- **SHA-256:** `1e3d1508a89261c1bc977d38b724dc7fae23588a502833d9dded47d692094fc4`
