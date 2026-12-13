# Herkunft der Fixtures

**Erzeugt von `scripts/record_fixtures.py`. Nicht von Hand pflegen.**

Aufgezeichnet am **2026-12-13** von `https://data.stadt-zuerich.ch/api/3/action`.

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
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** vollstaendig, 21 Kategorien
- **Groesse:** 11837 B
- **SHA-256:** `c3a01c6e952a9c438e2e1e268f31ced7a7715ea2fc8005be6ed3aca2173cfc2e`

## `ckan_group_show.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/group_show?id=mobilitat&include_datasets=true`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Kategorie «mobilitat»; `packages` auf die ersten 3 von 10 gekuerzt, `package_count` unveraendert
- **Groesse:** 22254 B
- **SHA-256:** `06bbcf93c254b1ec4b747588c017c93ac60fef06a551b2bb769ce8b3cc22474a`

## `ckan_package_search.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr&rows=3`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Suche «verkehr» mit explizitem rows=3; `count` ist der echte Gesamtbestand der Suche (89), `results` sind 3
- **Groesse:** 99889 B
- **SHA-256:** `cb8c86a4c93ae455b23d2bf189ee1fc26319c0debe975906118bddc63e00e064`

## `ckan_package_search_no_rows.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/package_search?q=verkehr (ohne rows)`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** nur die beiden Zahlen: wie viele es gibt und wie viele ohne `rows` kommen. Der Beleg dafuer, dass das Weglassen des Parameters eine willkuerliche Teilmenge liefert und keine Vollmenge
- **Groesse:** 36 B
- **SHA-256:** `2eeaea6fdc7734f14efd9017c67ff6a19cca62edd8c5685a7310bb190b07805c`

## `ckan_datastore_sql.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT * FROM "90410203-4b4f-4a65-9015-1fca2792e04d" LIMIT 3`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Luftqualitaet stuendlich, `SELECT *` mit LIMIT 3; vollstaendig, samt der internen Spalten `_id` und `_full_text`
- **Groesse:** 1795 B
- **SHA-256:** `cdac6e5035446ad46b67c3e33795b23869c897afcff651ce2c90298b4ee519af`

## `ckan_strb_departemente.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql?sql=SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS n, MIN("Beschlussdatum") AS von, MAX("Beschlussdatum") AS bis FROM "35c97bec-f8de-4521-814e-704dc98f71a2" GROUP BY 1 ORDER BY 1`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Stadtratsbeschluesse: jede Schreibweise des federfuehrenden Departements mit Anzahl und erstem/letztem Datum; vollstaendig, 42 Schreibweisen
- **Groesse:** 6193 B
- **SHA-256:** `72548631ceaa828f08861ae4634862cf439c46904cf4e8ea694d10ac2b284291`

## `ckan_strb_detail_zwilling.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=35c97bec-f8de-4521-814e-704dc98f71a2&filters={"Beschlussnummer": "3803/2026"}&limit=10`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Stadtratsbeschluss 3803/2026 mit den Parametern von `zurich_strb_detail`; vollstaendig, beide Zeilen (mit und ohne «STRB signiert» im Titel)
- **Groesse:** 1990 B
- **SHA-256:** `3fc31e022fba67f42cc6bbe599922e9a3ee5ae2b87dfc36a2bfa2b2fdb2afc3d`
