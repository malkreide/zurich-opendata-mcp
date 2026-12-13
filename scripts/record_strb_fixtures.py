#!/usr/bin/env python3
"""Zeichnet die STRB-Fixtures von der echten CKAN-Instanz auf.

    uv run python scripts/record_strb_fixtures.py

Schreibt nach `tests/fixtures/strb/`, samt eigener `PROVENANCE.md`. Getrennt
von `scripts/record_fixtures.py`, damit eine Neuaufnahme der STRB-Antworten
nicht die Katalog-Fixtures mit neuem Datum ueberschreibt.

WARUM SQL UND ANTWORT ZUSAMMEN. Jede Datei haelt die gesendete SQL neben der
Antwort der Quelle. Die SQL stammt aus den Produktionsfunktionen
(`_strb_where_clause`, `_strb_data_sql`, `_strb_count_sql`), nicht aus diesem
Skript. Die Unit-Tests beantworten nur genau diese SQL: Sendet das Tool eine
andere — etwa ohne `DISTINCT ON` oder mit `COUNT(*)` —, gibt es keine Antwort
und der Test faellt. So belegt die Aufnahme, was die Quelle auf die Abfrage des
Servers tatsaechlich liefert, statt was ein Mock annimmt.

Aufgezeichnet wird je Abfrageform eine echte Antwort, dazu die Gegenstuecke
ohne die Korrektur (`*_roh*`, `escape_verweigert.json`): Eine Aufzeichnung nur
des korrigierten Falls kann nicht zeigen, dass es etwas zu korrigieren gab.

Gewaehlter Fall: Stadtkanzlei am 2026-10-21. Fuenf Zeilen, drei Beschluesse,
und beide Doppel tragen ein abweichendes Praefix («STRB signiert: … - Kopie»,
«STRB Signiert: …») — ein Ausschluss per 'STRB signiert - %' haette beide
verfehlt.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from zurich_opendata_mcp.config import STRB_RESOURCE_ID
from zurich_opendata_mcp.tools.strb import (
    _STRB_SPALTEN,
    _strb_count_sql,
    _strb_data_sql,
    _strb_where_clause,
)

CKAN = "https://data.stadt-zuerich.ch/api/3/action"
FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "strb"

# Der Fall fuer Suche, Zaehlung und Rohvergleich — entspricht
# zurich_strb_by_department(departement="SKZ", datum_von=TAG, datum_bis=TAG).
DEPARTEMENT = "SKZ"
TAG = "2026-10-21"
LIMIT = 50  # Default von BeschluesseDepartementInput.limit
# Doppelt gefuehrt, Signatur-Zeile «STRB signiert: … - Kopie».
DETAIL_NR = "3605/2026"


def record() -> int:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    recorded_at = datetime.now(UTC).strftime("%Y-%m-%d")
    entries: list[dict] = []

    def write(name: str, sql: str, result: object, rule: str) -> None:
        text = json.dumps({"sql": sql, "result": result}, ensure_ascii=False, indent=2) + "\n"
        (FIXTURES / name).write_text(text, encoding="utf-8")
        entries.append(
            {
                "name": name,
                "sql": sql,
                "rule": rule,
                "bytes": len(text.encode("utf-8")),
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
        )
        print(f"ok  {name:<34} {len(text.encode('utf-8')):>7} B")

    with httpx.Client(timeout=90.0, follow_redirects=True) as c:

        def sql_query(sql: str) -> dict:
            r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": sql})
            r.raise_for_status()
            body = r.json()
            if not body.get("success"):
                raise SystemExit(f"{sql}: CKAN meldet success=false")
            return body["result"]

        # 1) Wie die Quelle die Departemente schreibt — Grundlage des Abgleichs
        #    der Kuerzel-Abbildung in config.STRB_DEPARTEMENTE.
        sql = (
            f'SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS zeilen '
            f'FROM "{STRB_RESOURCE_ID}" GROUP BY 1 ORDER BY 1'
        )
        result = sql_query(sql)
        write(
            "departemente.json",
            sql,
            result,
            f"vollstaendig, {len(result['records'])} verschiedene Schreibweisen",
        )

        # 2) Umfang: Zeilen, Beschluesse, erstes und letztes Beschlussdatum.
        sql = (
            f'SELECT COUNT(*) AS zeilen, COUNT(DISTINCT "Beschlussnummer") AS beschluesse, '
            f'MIN("Beschlussdatum") AS erstes, MAX("Beschlussdatum") AS letztes '
            f'FROM "{STRB_RESOURCE_ID}"'
        )
        result = sql_query(sql)
        u = result["records"][0]
        write(
            "umfang.json",
            sql,
            result,
            f"vollstaendig: {u['zeilen']} Zeilen, {u['beschluesse']} Beschluesse, "
            f"{u['erstes']} bis {u['letztes']}",
        )

        # 3) Datenabfrage und Zaehlung des Servers, unveraendert.
        where = _strb_where_clause(departement=DEPARTEMENT, datum_von=TAG, datum_bis=TAG)
        sql = _strb_data_sql(where, LIMIT)
        result = sql_query(sql)
        write(
            "skz_20261021_daten.json",
            sql,
            result,
            f"Datenabfrage von zurich_strb_by_department({DEPARTEMENT}, {TAG}); "
            f"vollstaendig, {len(result['records'])} Beschluesse",
        )
        sql = _strb_count_sql(where)
        result = sql_query(sql)
        write(
            "skz_20261021_zaehlung.json",
            sql,
            result,
            f"Zaehlung desselben Aufrufs; cnt = {result['records'][0]['cnt']}",
        )

        # 4) Dieselbe Auswahl ohne Deduplikation — die Abfrageform vor der Korrektur.
        sql = (
            f'SELECT {_STRB_SPALTEN} FROM "{STRB_RESOURCE_ID}" WHERE {where} '
            f'ORDER BY "Beschlussdatum" DESC LIMIT {LIMIT}'
        )
        result = sql_query(sql)
        write(
            "skz_20261021_roh.json",
            sql,
            result,
            f"Gegenstueck ohne DISTINCT ON; vollstaendig, {len(result['records'])} Zeilen",
        )
        sql = f'SELECT COUNT(*) AS cnt FROM "{STRB_RESOURCE_ID}" WHERE {where}'
        result = sql_query(sql)
        write(
            "skz_20261021_roh_zaehlung.json",
            sql,
            result,
            f"Gegenstueck mit COUNT(*); cnt = {result['records'][0]['cnt']}",
        )

        # 5) Detailabfrage des Servers fuer eine doppelt gefuehrte Nummer.
        sql = _strb_data_sql(f"\"Beschlussnummer\" = '{DETAIL_NR}'", 1)
        result = sql_query(sql)
        write(
            "detail_3605_2026.json",
            sql,
            result,
            f"Detailabfrage von zurich_strb_detail({DETAIL_NR}); in der Quelle zwei Zeilen",
        )

        # 6) Die Abfrageform bis 2026-12-13, unveraendert: ILIKE mit
        #    ESCAPE '!' und dem Kuerzel als Teilstring. CKAN verweigert sie.
        #    Aufgezeichnet wird die Absage selbst, Status und Koerper — sie ist
        #    der Grund, warum `_sql_escape` ohne ESCAPE-Klausel auskommt.
        alt_where = (
            f"\"Federfuhrendes Departement\" ILIKE '%{DEPARTEMENT}%' ESCAPE '!' "
            f"AND \"Beschlussdatum\" >= '{TAG}' AND \"Beschlussdatum\" <= '{TAG}'"
        )
        sql = (
            f'SELECT {_STRB_SPALTEN} FROM "{STRB_RESOURCE_ID}" WHERE {alt_where} '
            f'ORDER BY "Beschlussdatum" DESC LIMIT {LIMIT}'
        )
        r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": sql})
        write(
            "escape_verweigert.json",
            sql,
            {"status": r.status_code, "body": r.json()},
            f"alte Abfrageform mit ESCAPE '!'; HTTP {r.status_code}, Antwortkoerper unveraendert",
        )

    _write_provenance(recorded_at, entries)
    print(f"\nPROVENANCE.md geschrieben, Aufzeichnungsdatum {recorded_at}")
    return 0


def _write_provenance(recorded_at: str, entries: list[dict]) -> None:
    lines = [
        "# Herkunft der STRB-Fixtures",
        "",
        "**Erzeugt von `scripts/record_strb_fixtures.py`. Nicht von Hand pflegen.**",
        "",
        f"Aufgezeichnet am **{recorded_at}** von "
        f"`{CKAN}/datastore_search_sql`, Resource `{STRB_RESOURCE_ID}`",
        "(Datensatz `av_skz_strb_oe_datum`, «Öffentliche Stadtratsbeschlüsse»).",
        "",
        "Jede Datei haelt `sql` (gesendet) und `result` (Antwort der Quelle,",
        "unveraendert). Die SQL der Server-Abfragen stammt aus den",
        "Produktionsfunktionen in `tools/strb.py`; aendert sich dort etwas, passt",
        "die Aufnahme nicht mehr und muss neu gemacht werden.",
        "",
    ]
    for e in entries:
        lines += [
            f"## `{e['name']}`",
            "",
            f"- **SQL:** `{e['sql']}`",
            f"- **Aufgezeichnet:** {recorded_at}",
            f"- **Auswahl:** {e['rule']}",
            f"- **Groesse:** {e['bytes']} B",
            f"- **SHA-256:** `{e['sha256']}`",
            "",
        ]
    (FIXTURES / "PROVENANCE.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        raise SystemExit(record())
    except httpx.HTTPError as exc:
        print(f"FEHLER: Quelle nicht erreichbar: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
