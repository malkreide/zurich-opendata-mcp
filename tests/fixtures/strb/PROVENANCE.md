# Herkunft der STRB-Fixtures

**Erzeugt von `scripts/record_strb_fixtures.py`. Nicht von Hand pflegen.**

Aufgezeichnet am **2026-12-13** von `https://data.stadt-zuerich.ch/api/3/action/datastore_search_sql`, Resource `35c97bec-f8de-4521-814e-704dc98f71a2`
(Datensatz `av_skz_strb_oe_datum`, «Öffentliche Stadtratsbeschlüsse»).

Jede Datei haelt `sql` (gesendet) und `result` (Antwort der Quelle,
unveraendert). Die SQL der Server-Abfragen stammt aus den
Produktionsfunktionen in `tools/strb.py`; aendert sich dort etwas, passt
die Aufnahme nicht mehr und muss neu gemacht werden.

## `departemente.json`

- **SQL:** `SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS zeilen FROM "35c97bec-f8de-4521-814e-704dc98f71a2" GROUP BY 1 ORDER BY 1`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** vollstaendig, 42 verschiedene Schreibweisen
- **Groesse:** 4508 B
- **SHA-256:** `6cf225d5496ba38769a09210422561c1818eb93dcfb9284163f104194156d5a3`

## `umfang.json`

- **SQL:** `SELECT COUNT(*) AS zeilen, COUNT(DISTINCT "Beschlussnummer") AS beschluesse, MIN("Beschlussdatum") AS erstes, MAX("Beschlussdatum") AS letztes FROM "35c97bec-f8de-4521-814e-704dc98f71a2"`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** vollstaendig: 13987 Zeilen, 13920 Beschluesse, 2010-01-04 bis 2026-12-02
- **Groesse:** 880 B
- **SHA-256:** `6366e2ca7306fd36777ac24b8d646fa51abf4fd3ece9c91d44ab168fa432c1b5`

## `skz_20261021_daten.json`

- **SQL:** `SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM (SELECT DISTINCT ON ("Beschlussnummer") "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link", "_id" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%Stadtkanzlei%' AND "Beschlussdatum" >= '2026-10-21' AND "Beschlussdatum" <= '2026-10-21' ORDER BY "Beschlussnummer", ("Titel" ILIKE 'STRB signiert%'), "_id") AS b ORDER BY "Beschlussdatum" DESC, "_id" DESC LIMIT 50`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Datenabfrage von zurich_strb_by_department(SKZ, 2026-10-21); vollstaendig, 3 Beschluesse
- **Groesse:** 2888 B
- **SHA-256:** `8554deb2bf54e9e7ef4e7ee5871914fd5310d0e52f961101a236c7211ae2769a`

## `skz_20261021_zaehlung.json`

- **SQL:** `SELECT COUNT(DISTINCT "Beschlussnummer") AS cnt FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%Stadtkanzlei%' AND "Beschlussdatum" >= '2026-10-21' AND "Beschlussdatum" <= '2026-10-21'`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Zaehlung desselben Aufrufs; cnt = 3
- **Groesse:** 655 B
- **SHA-256:** `cc748fd93196af86473cc95890fb66f5a54ead7fcf00b30d22dc9c35ff32e458`

## `skz_20261021_roh.json`

- **SQL:** `SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%Stadtkanzlei%' AND "Beschlussdatum" >= '2026-10-21' AND "Beschlussdatum" <= '2026-10-21' ORDER BY "Beschlussdatum" DESC LIMIT 50`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Gegenstueck ohne DISTINCT ON; vollstaendig, 5 Zeilen
- **Groesse:** 3296 B
- **SHA-256:** `e11a2ccfb0cc2d755dea36ebe7b75a471a9f75b70dc63094e48ba228692623f5`

## `skz_20261021_roh_zaehlung.json`

- **SQL:** `SELECT COUNT(*) AS cnt FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%Stadtkanzlei%' AND "Beschlussdatum" >= '2026-10-21' AND "Beschlussdatum" <= '2026-10-21'`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Gegenstueck mit COUNT(*); cnt = 5
- **Groesse:** 601 B
- **SHA-256:** `f73a71db114c3b0658ea08cd185fabd577398dde3233d506a9a695c40f752e3f`

## `detail_3605_2026.json`

- **SQL:** `SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM (SELECT DISTINCT ON ("Beschlussnummer") "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link", "_id" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Beschlussnummer" = '3605/2026' ORDER BY "Beschlussnummer", ("Titel" ILIKE 'STRB signiert%'), "_id") AS b ORDER BY "Beschlussdatum" DESC, "_id" DESC LIMIT 1`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** Detailabfrage von zurich_strb_detail(3605/2026); in der Quelle zwei Zeilen
- **Groesse:** 1815 B
- **SHA-256:** `c2c6d833dba948894e0e3158d57e8446324df3af6256cecad6d69f2840ecce1b`

## `escape_verweigert.json`

- **SQL:** `SELECT "Titel", "Beschlussnummer", "Beschlussdatum", "Federfuhrendes Departement", "Link" FROM "35c97bec-f8de-4521-814e-704dc98f71a2" WHERE "Federfuhrendes Departement" ILIKE '%SKZ%' ESCAPE '!' AND "Beschlussdatum" >= '2026-10-21' AND "Beschlussdatum" <= '2026-10-21' ORDER BY "Beschlussdatum" DESC LIMIT 50`
- **Aufgezeichnet:** 2026-12-13
- **Auswahl:** alte Abfrageform mit ESCAPE '!'; HTTP 403, Antwortkoerper unveraendert
- **Groesse:** 691 B
- **SHA-256:** `d87a54d637de98bd56cfe5d31b3f28422488e6ca8c525aefdf9b2c4f019d2934`
