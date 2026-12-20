#!/usr/bin/env python3
"""Zeichnet die Unit-Test-Fixtures von der echten CKAN-Instanz auf.

    python scripts/record_fixtures.py

WARUM ES DIESES SKRIPT GIBT. Ein handgeschriebener Mock kodiert die Annahme
seines Autors und kann sie deshalb prinzipiell nicht widerlegen: Produktivcode
und Fixture stammen aus demselben Kopf, derselben Stunde, derselben Lektuere
der Doku. Wo beide irren, irren beide gleich, und die Suite bleibt gruen.

Aufgezeichnet werden die drei CKAN-Antworten, auf denen die Katalog-Tools
stehen: `group_list`, `group_show` und `package_search`, dazu eine Antwort von
`datastore_search_sql` fuer `zurich_datastore_sql` und vier fuer die
Stadtratsbeschluesse (Schreibweisen der Departemente, ein Beschluss mit
Signiert-Dublette, dieselbe Filterabfrage mit und ohne ESCAPE-Klausel),
ungueltige Anfragen neben ihrer korrigierten Form, wofuer CKAN «nicht
gefunden» meldet, die Schreibweise der Namen und IDs im ganzen Katalog und
zuletzt die Katalogstatistik mit der Verteilung der Lizenzen, einmal
vollstaendig und einmal so, wie 0.8.4 sie mit `facet.limit=15` stellte, und
die Kategorienliste, gegen die sie die Kategorien prueft. Dazu die
Passantenfrequenzen: der Datensatz mit seiner Lizenz, die Zeitstempel der
neuesten Zeilen und die Messwerte der neuesten Stunden, so wie
`zurich_pedestrian_traffic` alle drei abfragt. Die Auswahlregel
je Datei steht in `tests/fixtures/PROVENANCE.md` neben dem Abrufdatum — ohne Datum
ist «aufgezeichnet» nach zwei Jahren von «ausgedacht» nicht mehr zu
unterscheiden, weil die Datei gleich aussieht.

**Es sind Ausschnitte, keine Vollabzuege.** Eine Fixture belegt die Form der
Antwort und einen datierten Ausschnitt ihres Inhalts, nicht den Bestand.

`package_search` wird bewusst MIT explizitem `rows` aufgezeichnet und der
`count` daneben festgehalten: CKAN liefert ohne `rows` genau 10 Treffer,
unabhaengig davon, wie viele es gibt (gemessen: `q=verkehr` -> count 102,
results 10). Das ist der Gruendungsfall von Regel 1 des Skills
`mcp-data-fidelity`, und die Fixture soll beide Zahlen tragen, damit ein Test
sie auseinanderhalten kann.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

from zurich_opendata_mcp.config import (
    AIR_QUALITY_RESOURCE_ID,
    PEDESTRIAN_DATASET_SLUG,
    STRB_RESOURCE_ID,
)
from zurich_opendata_mcp.tools.catalog import CATALOG_STATS_PARAMS, PUBLIC_GROUPS_PARAMS
from zurich_opendata_mcp.tools.realtime import (
    _newest_hours,
    _pedestrian_rows_params,
    _pedestrian_stamp_params,
)
from zurich_opendata_mcp.tools.strb import _strb_sql, _strb_where_clause

# Der Import von tools/strb.py legt den MCP-Server an, und der meldet jede
# httpx-Anfrage auf INFO. Die Aufzeichnung nennt ihre Dateien selbst.
logging.getLogger("httpx").setLevel(logging.WARNING)

CKAN = "https://data.stadt-zuerich.ch/api/3/action"
FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

SEARCH_TERM = "verkehr"
SEARCH_ROWS = 3
GROUP = "mobilitat"
# Die stuendliche Luftqualitaet: dieselbe Tabelle, die der Server selbst liest.
# `SELECT *` holt, was CKAN dabei mitliefert, auch die internen Spalten `_id`
# und `_full_text`.
SQL_RESOURCE = AIR_QUALITY_RESOURCE_ID
SQL_LIMIT = 3
# Ein Stadtratsbeschluss, den die Quelle zweimal fuehrt: einmal mit dem
# Titel, einmal mit «STRB signiert - » davor. Abgefragt wie
# `zurich_strb_detail` es tut, mit denselben Parametern.
STRB_ZWILLING = "3803/2026"
STRB_DETAIL_LIMIT = 10
# Eine Filterabfrage der STRB-Tools, zweimal gestellt. Einmal woertlich so, wie
# 0.8.0 sie baute (Tag v0.8.0, tools/strb.py): mit `ESCAPE '!'`, das CKAN mit
# HTTP 403 verweigert. Einmal so, wie tools/strb.py sie heute baut. Nur der
# Fehlschlag aufgezeichnet koennte nicht zeigen, dass er vermeidbar war.
STRB_FILTER = {"departement": "SSD", "datum_von": "2026-11-01", "datum_bis": "2026-11-30"}
STRB_FILTER_LIMIT = 5
STRB_SQL_080 = (
    'SELECT "Titel", "Beschlussnummer", "Beschlussdatum", '
    '"Federfuhrendes Departement", "Link" '
    f'FROM "{STRB_RESOURCE_ID}" '
    "WHERE \"Federfuhrendes Departement\" ILIKE '%SSD%' ESCAPE '!' "
    "AND \"Beschlussdatum\" >= '2026-11-01' AND \"Beschlussdatum\" <= '2026-11-30' "
    f'ORDER BY "Beschlussdatum" DESC LIMIT {STRB_FILTER_LIMIT}'
)
# Die Katalogstatistik, wie 0.8.4 sie stellte: Nur so viele Eintraege je
# Facette, und die Quelle fuehrt mehr Kategorien. Neben der vollstaendigen
# Anfrage aufgezeichnet, damit die Fixture zeigt, was die Grenze abschnitt.
STATS_FACET_LIMIT_084 = "15"
# Passantenfrequenzen: so viele Stunden, wie das Tool sie mit `limit` verlangt.
# Zwei reichen, damit jeder Standort mehrfach vorkommt.
PEDESTRIAN_HOURS = 2
# Ungueltige Anfragen, wie ein Modell sie stellt: Spalten- und Feldnamen in
# falscher Schreibweise (PostgreSQL unterscheidet bei Namen in
# Anfuehrungszeichen Gross und Klein) und eine unfertige WHERE-Klausel. CKAN
# antwortet darauf mit 409. Neben jeder Absage steht dieselbe Anfrage in
# korrigierter Form, die 200 liefert: Nur der Fehlschlag aufgezeichnet koennte
# nicht zeigen, dass der Fehler in der Anfrage lag. Dazu der einzige 400, der
# sich messen liess: ein unbekannter Aktionsname. Den erreicht kein Tool, weil
# die Aktionsnamen fest sind; er belegt, dass CKAN dort keinen Fehlerumschlag
# sendet.
SQL_KORRIGIERT = f'SELECT "Datum", "Wert" FROM "{SQL_RESOURCE}" LIMIT 1'
UNGUELTIG: list[tuple[str, str, dict[str, str], int]] = [
    (
        "sql_syntax",
        "datastore_search_sql",
        {"sql": f'SELECT "Datum", "Wert" FROM "{SQL_RESOURCE}" WHERE'},
        409,
    ),
    (
        "sql_spalte",
        "datastore_search_sql",
        {"sql": f'SELECT "datum", "wert" FROM "{SQL_RESOURCE}" LIMIT 1'},
        409,
    ),
    ("sql_korrigiert", "datastore_search_sql", {"sql": SQL_KORRIGIERT}, 200),
    (
        "filter_feld",
        "datastore_search",
        {
            "resource_id": STRB_RESOURCE_ID,
            "filters": json.dumps({"Beschlussnr": STRB_ZWILLING}),
            "limit": "1",
        },
        409,
    ),
    (
        "filter_feld_korrigiert",
        "datastore_search",
        {
            "resource_id": STRB_RESOURCE_ID,
            "filters": json.dumps({"Beschlussnummer": STRB_ZWILLING}),
            "limit": "1",
        },
        200,
    ),
    ("aktion_unbekannt", "datastore_serach", {}, 400),
]
# Wofuer CKAN 404 sendet: ein Datensatz, der Ressourcen im DataStore fuehrt und
# CSV-Dateien, die nur zum Herunterladen dastehen. Welche zwei Ressourcen
# abgefragt werden, entscheidet die Aufzeichnung anhand des Katalogs; eine fest
# eingetragene ID waere nach der naechsten Jahreslieferung womoeglich falsch.
NF_DATASET = "sid_dav_verkehrszaehlung_miv_od2031"
# Seitengroesse fuer den Durchgang durch den ganzen Katalog (Schritt 12).
CASE_ROWS = 1000
NF_NIL = "00000000-0000-0000-0000-000000000000"


def capture(
    c: httpx.Client, key: str, action: str, params: dict[str, str], status: int
) -> dict[str, object]:
    """Eine Anfrage mit erwartetem Status, festgehalten samt Antwortkoerper.

    Weicht der Status oder die Form des Koerpers ab, bricht die Aufzeichnung
    ab, statt eine Fixture zu schreiben, die etwas anderes belegt.
    """
    r = c.get(f"{CKAN}/{action}", params=params)
    body = r.json()
    if status == 400:
        # Gemessen: eine blosse Zeichenkette, kein Umschlag.
        shape_ok = not isinstance(body, dict)
    else:
        shape_ok = isinstance(body, dict) and body.get("success") is (status == 200)
    if r.status_code != status or not shape_ok:
        raise SystemExit(
            f"{action} ({key}): HTTP {r.status_code} statt {status}, oder die Form des "
            "Koerpers hat gewechselt — dann ckan_refusal_reason in formatters.py pruefen."
        )
    return {"aktion": action, "parameter": params, "status": r.status_code, "body": body}


def record() -> int:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    recorded_at = datetime.now(UTC).strftime("%Y-%m-%d")
    entries: list[dict] = []

    def write(name: str, payload: object, url: str, rule: str) -> None:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        (FIXTURES / name).write_text(text, encoding="utf-8")
        entries.append(
            {
                "name": name,
                "url": url,
                "rule": rule,
                "bytes": len(text.encode("utf-8")),
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            }
        )
        print(f"ok  {name:<26} {len(text.encode('utf-8')):>7} B")

    def facet_size(result: dict, field: str) -> int:
        return len((result.get("search_facets") or {}).get(field, {}).get("items", []))

    def unwrap(resp: httpx.Response) -> object:
        body = resp.json()
        if not body.get("success"):
            raise SystemExit(f"{resp.request.url}: CKAN meldet success=false")
        return body["result"]

    with httpx.Client(timeout=90.0, follow_redirects=True) as c:
        # 1) Kategorien. Die Tools lesen name/title/package_count.
        r = c.get(f"{CKAN}/group_list", params={"all_fields": "true"})
        r.raise_for_status()
        groups = unwrap(r)
        if not isinstance(groups, list) or not groups:
            raise SystemExit("group_list: keine Gruppen — Antwortform geaendert?")
        write(
            "ckan_group_list.json",
            groups,
            f"{CKAN}/group_list?all_fields=true",
            f"vollstaendig, {len(groups)} Kategorien",
        )

        # 2) Eine einzelne Kategorie samt ihrer Pakete.
        r = c.get(f"{CKAN}/group_show", params={"id": GROUP, "include_datasets": "true"})
        r.raise_for_status()
        group = unwrap(r)
        packages = group.get("packages") or []
        # Auf drei Pakete kuerzen: eine Fixture muss lesbar bleiben, und die
        # Zahl steht in PROVENANCE.md. `package_count` bleibt der echte Wert —
        # sonst wuerde die Fixture stillschweigend behaupten, die Kategorie sei
        # kleiner, als sie ist.
        group["packages"] = packages[:3]
        write(
            "ckan_group_show.json",
            group,
            f"{CKAN}/group_show?id={GROUP}&include_datasets=true",
            f"Kategorie «{GROUP}»; `packages` auf die ersten 3 von "
            f"{len(packages)} gekuerzt, `package_count` unveraendert",
        )

        # 3) Volltextsuche MIT explizitem rows.
        params = {"q": SEARCH_TERM, "rows": str(SEARCH_ROWS), "sort": "score desc"}
        r = c.get(f"{CKAN}/package_search", params=params)
        r.raise_for_status()
        search = unwrap(r)
        if len(search.get("results", [])) > SEARCH_ROWS:
            raise SystemExit(
                f"package_search: {len(search['results'])} Treffer trotz "
                f"rows={SEARCH_ROWS} — der Parameter wirkt nicht mehr"
            )
        write(
            "ckan_package_search.json",
            search,
            f"{CKAN}/package_search?q={SEARCH_TERM}&rows={SEARCH_ROWS}",
            f"Suche «{SEARCH_TERM}» mit explizitem rows={SEARCH_ROWS}; "
            f"`count` ist der echte Gesamtbestand der Suche "
            f"({search.get('count')}), `results` sind {len(search.get('results', []))}",
        )

        # 4) Dieselbe Suche OHNE rows — der Gruendungsfall von Regel 1.
        r = c.get(f"{CKAN}/package_search", params={"q": SEARCH_TERM})
        r.raise_for_status()
        unfiltered = unwrap(r)
        write(
            "ckan_package_search_no_rows.json",
            {
                "count": unfiltered.get("count"),
                "returned": len(unfiltered.get("results", [])),
            },
            f"{CKAN}/package_search?q={SEARCH_TERM} (ohne rows)",
            "nur die beiden Zahlen: wie viele es gibt und wie viele ohne "
            "`rows` kommen. Der Beleg dafuer, dass das Weglassen des Parameters "
            "eine willkuerliche Teilmenge liefert und keine Vollmenge",
        )

        # 5) Eine SQL-Abfrage auf den DataStore, unveraendert.
        sql = f'SELECT * FROM "{SQL_RESOURCE}" LIMIT {SQL_LIMIT}'
        r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": sql})
        r.raise_for_status()
        rows = unwrap(r)
        write(
            "ckan_datastore_sql.json",
            rows,
            f"{CKAN}/datastore_search_sql?sql={sql}",
            f"Luftqualitaet stuendlich, `SELECT *` mit LIMIT {SQL_LIMIT}; vollstaendig, "
            "samt der internen Spalten `_id` und `_full_text`",
        )

        # 6) Alle Schreibweisen des Feldes "Federfuhrendes Departement" mit
        #    Anzahl und Zeitraum. Daran haengt die Kuerzel-Aufloesung der
        #    STRB-Tools: Ein Kuerzel steht erst seit Februar 2025 im Feld.
        sql = (
            'SELECT "Federfuhrendes Departement" AS departement, COUNT(*) AS n, '
            'MIN("Beschlussdatum") AS von, MAX("Beschlussdatum") AS bis '
            f'FROM "{STRB_RESOURCE_ID}" GROUP BY 1 ORDER BY 1'
        )
        r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": sql})
        r.raise_for_status()
        spellings = unwrap(r)
        write(
            "ckan_strb_departemente.json",
            spellings,
            f"{CKAN}/datastore_search_sql?sql={sql}",
            "Stadtratsbeschluesse: jede Schreibweise des federfuehrenden "
            f"Departements mit Anzahl und erstem/letztem Datum; vollstaendig, "
            f"{len(spellings.get('records', []))} Schreibweisen",
        )

        # 7) Ein Beschluss mit Signiert-Dublette, abgefragt wie das Detail-Tool.
        params = {
            "resource_id": STRB_RESOURCE_ID,
            "filters": json.dumps({"Beschlussnummer": STRB_ZWILLING}),
            "limit": str(STRB_DETAIL_LIMIT),
        }
        r = c.get(f"{CKAN}/datastore_search", params=params)
        r.raise_for_status()
        detail = unwrap(r)
        titles = [rec.get("Titel", "") for rec in detail.get("records", [])]
        if len(titles) != 2 or not any(t.startswith("STRB signiert") for t in titles):
            raise SystemExit(
                f"datastore_search {STRB_ZWILLING}: {len(titles)} Zeilen statt "
                "zwei mit einer Signiert-Dublette — hat die Quelle bereinigt? "
                "Dann die Ausblendung in tools/strb.py pruefen."
            )
        write(
            "ckan_strb_detail_zwilling.json",
            detail,
            f"{CKAN}/datastore_search?resource_id={STRB_RESOURCE_ID}"
            f'&filters={{"Beschlussnummer": "{STRB_ZWILLING}"}}&limit={STRB_DETAIL_LIMIT}',
            f"Stadtratsbeschluss {STRB_ZWILLING} mit den Parametern von "
            "`zurich_strb_detail`; vollstaendig, beide Zeilen (mit und ohne "
            "«STRB signiert» im Titel)",
        )

        # 8) Die Filterabfrage von 0.8.0. Status und Koerper werden
        #    festgehalten, nicht verworfen: Der 403 ist hier der Befund.
        r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": STRB_SQL_080})
        body = r.json()
        message = str((body.get("error") or {}).get("message", ""))
        if r.status_code != 403 or "like_escape" not in message:
            raise SystemExit(
                f"datastore_search_sql mit ESCAPE: HTTP {r.status_code} statt 403 "
                "mit like_escape — nimmt CKAN die Klausel wieder an? Dann den "
                "Kommentar an _sql_escape in tools/strb.py pruefen."
            )
        write(
            "ckan_strb_filter_mit_escape.json",
            {
                "version": "0.8.0",
                "parameter": STRB_FILTER,
                "limit": STRB_FILTER_LIMIT,
                "sql": STRB_SQL_080,
                "status": r.status_code,
                "body": body,
            },
            f"{CKAN}/datastore_search_sql?sql={STRB_SQL_080}",
            f"Stadtratsbeschluesse, Filter {STRB_FILTER} in der Form von 0.8.0 "
            "(`ESCAPE '!'`); vollstaendig, Status und Antwortkoerper",
        )

        # 9) Derselbe Filter, gebaut von tools/strb.py.
        sql, _ = _strb_sql(_strb_where_clause(**STRB_FILTER), STRB_FILTER_LIMIT)
        r = c.get(f"{CKAN}/datastore_search_sql", params={"sql": sql})
        r.raise_for_status()
        body = r.json()
        unwrap(r)
        if not body["result"].get("records"):
            raise SystemExit(
                f"datastore_search_sql {STRB_FILTER}: keine Zeilen — der Filter "
                "belegt so nichts. Einen Zeitraum mit Beschluessen waehlen."
            )
        write(
            "ckan_strb_filter_ohne_escape.json",
            {
                "parameter": STRB_FILTER,
                "limit": STRB_FILTER_LIMIT,
                "sql": sql,
                "status": r.status_code,
                "body": body,
            },
            f"{CKAN}/datastore_search_sql?sql={sql}",
            f"Stadtratsbeschluesse, derselbe Filter {STRB_FILTER} mit der SQL von "
            f"`_strb_sql` (LIMIT {STRB_FILTER_LIMIT}); vollstaendig, Status und "
            "Antwortkoerper",
        )

        # 10) Ungueltige Anfragen samt ihrer Korrektur. Status und Koerper
        #     werden festgehalten; weicht der Status ab, bricht die Aufzeichnung
        #     ab, statt eine Fixture zu schreiben, die etwas anderes belegt.
        invalid = {key: capture(c, key, *case) for key, *case in UNGUELTIG}
        write(
            "ckan_ungueltige_anfragen.json",
            invalid,
            f"{CKAN}/datastore_search_sql, /datastore_search, /datastore_serach "
            "(Parameter je Fall in der Datei)",
            "ungueltige Anfragen mit falsch geschriebenem Spalten- und Feldnamen und "
            "unfertigem WHERE (je 409), dieselben korrigiert (je 200), ein "
            "unbekannter Aktionsname (400); vollstaendig, Status und Antwortkoerper",
        )

        # 11) Wofuer CKAN 404 sendet. Zuerst der Katalogeintrag, aus dem die
        #     beiden Ressourcen stammen: eine im DataStore, eine CSV nur zum
        #     Herunterladen. Er belegt, dass es die zweite gibt, obwohl
        #     datastore_search sie «not found» nennt.
        r = c.get(f"{CKAN}/package_show", params={"id": NF_DATASET})
        r.raise_for_status()
        package = unwrap(r)
        resources = [
            {
                "id": res["id"],
                "format": res.get("format"),
                "datastore_active": bool(res.get("datastore_active")),
            }
            for res in package.get("resources", [])
        ]
        in_store = [res["id"] for res in resources if res["datastore_active"]]
        outside = [res for res in resources if not res["datastore_active"]]
        indexed = in_store[0] if in_store else None
        indexed2 = in_store[1] if len(in_store) > 1 else None
        download = next((r["id"] for r in outside if str(r["format"]).upper() == "CSV"), None)
        # Eine Datei in anderem Format: Der Hinweis zu «relation … does not
        # exist» darf nicht an CSV haengen, wenn CKAN gar nicht danach fragt.
        other = next((r["id"] for r in outside if str(r["format"]).upper() != "CSV"), None)
        if not (indexed and indexed2 and download and other):
            raise SystemExit(
                f"package_show {NF_DATASET}: weniger als zwei Ressourcen im DataStore, keine "
                "CSV oder keine Datei anderen Formats ausserhalb davon — einen anderen "
                "Datensatz waehlen."
            )
        package_id = package["id"]
        not_found: dict[str, object] = {
            "katalog": {
                "aktion": "package_show",
                "parameter": {"id": NF_DATASET},
                "status": r.status_code,
                "body": {
                    "success": True,
                    "result": {"id": package_id, "name": NF_DATASET, "resources": resources},
                },
            }
        }
        # Positivkontrolle zur Paket-ID in Grossbuchstaben unten: dieselbe ID
        # klein geschrieben. Gekuerzt wie der Katalogeintrag.
        r = c.get(f"{CKAN}/package_show", params={"id": package_id})
        r.raise_for_status()
        by_id = unwrap(r)
        not_found["datensatz_per_id"] = {
            "aktion": "package_show",
            "parameter": {"id": package_id},
            "status": r.status_code,
            "body": {"success": True, "result": {"id": by_id["id"], "name": by_id["name"]}},
        }
        cases: list[tuple[str, str, dict[str, str], int]] = [
            ("datensatz_unbekannt", "package_show", {"id": f"{NF_DATASET}_gibtsnicht"}, 404),
            ("datensatz_mit_ressourcen_id", "package_show", {"id": indexed}, 404),
            ("ressource_unbekannt", "datastore_search", {"resource_id": NF_NIL, "limit": "1"}, 404),
            (
                "ressource_datensatzname",
                "datastore_search",
                {"resource_id": NF_DATASET, "limit": "1"},
                404,
            ),
            (
                "ressource_nicht_im_datastore",
                "datastore_search",
                {"resource_id": download, "limit": "1"},
                404,
            ),
            (
                "ressource_im_datastore",
                "datastore_search",
                {"resource_id": indexed, "limit": "1"},
                200,
            ),
            # CKAN unterscheidet Gross- und Kleinschreibung, bei Ressourcen-IDs
            # wie bei Datensatznamen und Paket-IDs. Die Positivkontrollen sind
            # dieselben Werte klein geschrieben: ressource_im_datastore,
            # katalog und datensatz_per_id.
            (
                "ressource_im_datastore_grossgeschrieben",
                "datastore_search",
                {"resource_id": indexed.upper(), "limit": "1"},
                404,
            ),
            ("datensatz_grossgeschrieben", "package_show", {"id": NF_DATASET.upper()}, 404),
            ("datensatz_id_grossgeschrieben", "package_show", {"id": package_id.upper()}, 404),
            (
                "sql_unbekannt",
                "datastore_search_sql",
                {"sql": f'SELECT * FROM "{NF_NIL}" LIMIT 1'},
                404,
            ),
            (
                "sql_nicht_im_datastore",
                "datastore_search_sql",
                {"sql": f'SELECT * FROM "{download}" LIMIT 1'},
                409,
            ),
            (
                "sql_im_datastore",
                "datastore_search_sql",
                {"sql": f'SELECT * FROM "{indexed}" LIMIT 1'},
                200,
            ),
            # Wann CKAN «relation … does not exist» meldet. Die Ressourcen-IDs
            # prueft CKAN vor der Abfrage, und zwar exakt: dieselbe ID gross
            # geschrieben ist ihm unbekannt (404), ebenso im JOIN neben einer
            # bekannten. Bis zur Datenbank kommt nur, was im Katalog steht —
            # ob als CSV oder in anderem Format; im JOIN nennt die Absage genau
            # die Ressource ausserhalb. Der JOIN zweier Ressourcen im DataStore
            # ist die Positivkontrolle dazu.
            (
                "sql_andere_datei_nicht_im_datastore",
                "datastore_search_sql",
                {"sql": f'SELECT * FROM "{other}" LIMIT 1'},
                409,
            ),
            (
                "sql_join_mit_ressource_ausserhalb",
                "datastore_search_sql",
                {"sql": f'SELECT a."_id" FROM "{indexed}" a JOIN "{download}" b ON true LIMIT 1'},
                409,
            ),
            (
                "sql_join_mit_unbekannter",
                "datastore_search_sql",
                {"sql": f'SELECT a."_id" FROM "{indexed}" a JOIN "{NF_NIL}" b ON true LIMIT 1'},
                404,
            ),
            (
                "sql_join_im_datastore",
                "datastore_search_sql",
                {"sql": f'SELECT a."_id" FROM "{indexed}" a JOIN "{indexed2}" b ON true LIMIT 1'},
                200,
            ),
            (
                "sql_im_datastore_grossgeschrieben",
                "datastore_search_sql",
                {"sql": f'SELECT * FROM "{indexed.upper()}" LIMIT 1'},
                404,
            ),
            # Als Ressource prueft CKAN jeden Tabellennamen, auch den eines
            # CTE: Derselbe Ausschnitt als Unterabfrage geht durch, als CTE
            # nicht. Ein Name, der keine Ressourcen-ID ist, erreicht die
            # Datenbank also nicht.
            (
                "sql_cte",
                "datastore_search_sql",
                {
                    "sql": f'WITH erste AS (SELECT "_id" FROM "{indexed}" LIMIT 1) SELECT * FROM erste'
                },
                404,
            ),
            (
                "sql_unterabfrage",
                "datastore_search_sql",
                {"sql": f'SELECT s."_id" FROM (SELECT "_id" FROM "{indexed}" LIMIT 1) s'},
                200,
            ),
            # Entscheidend ist, ob der CTE als Tabelle GELESEN wird: Ein
            # definierter, aber nicht gelesener geht durch. Gelesen scheitert
            # er an jeder Stelle — verschachtelt, im JOIN neben einer
            # Ressource, rekursiv. Die Regel des SQL-Gates in tools/datastore.py
            # steht auf genau dieser Trennung.
            (
                "sql_cte_ungelesen",
                "datastore_search_sql",
                {"sql": f'WITH x AS (SELECT 1) SELECT "_id" FROM "{indexed}" LIMIT 1'},
                200,
            ),
            (
                "sql_cte_verschachtelt",
                "datastore_search_sql",
                {
                    "sql": f'SELECT s."_id" FROM (WITH x AS (SELECT "_id" FROM "{indexed}" '
                    "LIMIT 1) SELECT * FROM x) s"
                },
                404,
            ),
            (
                "sql_cte_join",
                "datastore_search_sql",
                {
                    "sql": f'WITH x AS (SELECT "_id" FROM "{indexed}" LIMIT 1) '
                    f'SELECT a."_id" FROM "{indexed}" a JOIN x ON true LIMIT 1'
                },
                404,
            ),
            (
                "sql_cte_rekursiv",
                "datastore_search_sql",
                {
                    "sql": "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n "
                    "WHERE i < 3) SELECT * FROM n"
                },
                404,
            ),
        ]
        not_found.update({key: capture(c, key, *case) for key, *case in cases})
        write(
            "ckan_nicht_gefunden.json",
            not_found,
            f"{CKAN}/package_show, /datastore_search, /datastore_search_sql "
            "(Parameter je Fall in der Datei)",
            f"Datensatz {NF_DATASET}: der Katalogeintrag, gekuerzt auf ID, Name und je "
            "Ressource id, format, datastore_active, derselbe per Paket-ID (200, gekuerzt "
            "auf ID und Name); dazu unbekannter Datensatz, Ressourcen-ID statt "
            "Datensatzname, unbekannte Ressource, Datensatzname statt Ressourcen-ID, CSV "
            "ausserhalb des DataStore (je 404, per SQL 409), die Ressource im DataStore "
            "(200); per SQL dazu eine Datei anderen Formats ausserhalb (409), ein JOIN mit "
            "ihr (409), mit einer unbekannten ID (404) und mit einer zweiten Ressource im "
            "DataStore (200), die ID im DataStore gross geschrieben (404), dieselbe Ressource "
            "per CTE (404) und als Unterabfrage (200), ein CTE, der nicht gelesen wird "
            "(200), und einer, der verschachtelt, im JOIN und rekursiv gelesen wird (je "
            "404); Ressourcen-ID, Datensatzname und Paket-ID gross geschrieben (je 404); "
            "vollstaendig, Status und Antwortkoerper",
        )

        # 12) Die Schreibweise im ganzen Katalog. CKAN unterscheidet bei Namen
        #     und IDs Gross- und Kleinschreibung (Schritt 11), die Tools
        #     schreiben sie deshalb klein. Verlustfrei ist das nur, solange
        #     kein Name und keine ID Grossbuchstaben traegt. Festgehalten wird
        #     die Zusammenfassung, nicht der Katalog: der waere rund 11 MB.
        r = c.get(f"{CKAN}/package_list")
        r.raise_for_status()
        names = unwrap(r)
        packages: list[dict] = []
        count = 1
        while len(packages) < count:
            r = c.get(
                f"{CKAN}/package_search",
                params={"rows": str(CASE_ROWS), "start": str(len(packages))},
            )
            r.raise_for_status()
            page = unwrap(r)
            count = page["count"]
            if not page["results"]:
                raise SystemExit("package_search: leere Seite vor dem Ende — Paging geaendert?")
            packages += page["results"]
        resource_ids = [res["id"] for pkg in packages for res in pkg.get("resources", [])]

        def with_upper(values: list[str]) -> list[str]:
            return sorted(v for v in values if v != v.lower())

        write(
            "ckan_schreibweise.json",
            {
                "package_list": {"namen": len(names), "mit_grossbuchstaben": with_upper(names)},
                "package_search": {
                    "count": count,
                    "pakete": len(packages),
                    "namen_mit_grossbuchstaben": with_upper([p["name"] for p in packages]),
                    "paket_ids_mit_grossbuchstaben": with_upper([p["id"] for p in packages]),
                    "ressourcen": len(resource_ids),
                    "ressourcen_ids_mit_grossbuchstaben": with_upper(resource_ids),
                },
            },
            f"{CKAN}/package_list, /package_search?rows={CASE_ROWS}&start=…",
            "Zusammenfassung ueber den ganzen Katalog: Anzahl Namen, Pakete und Ressourcen, "
            "dazu jeder Name und jede ID mit Grossbuchstaben",
        )

        # 13) Die Katalogstatistik, mit genau der Anfrage von
        #     `zurich_catalog_stats`. Sie belegt die Form der Facette
        #     `license_id` und dass nicht alles CC0 ist.
        r = c.get(f"{CKAN}/package_search", params={**CATALOG_STATS_PARAMS})
        r.raise_for_status()
        stats = unwrap(r)
        licences = (stats.get("search_facets") or {}).get("license_id", {}).get("items", [])
        if not licences:
            raise SystemExit("package_search: keine Facette license_id — Antwortform geaendert?")
        write(
            "ckan_katalog_statistik.json",
            stats,
            f"{CKAN}/package_search?"
            + "&".join(f"{k}={v}" for k, v in CATALOG_STATS_PARAMS.items()),
            f"vollstaendig, wie `zurich_catalog_stats` fragt; {stats.get('count')} Datensaetze, "
            f"{len(licences)} Lizenzen und {facet_size(stats, 'groups')} Kategorien "
            "in der Facette",
        )

        # 14) Dieselbe Anfrage mit der Grenze von 0.8.4. Nur die vollstaendige
        #     Antwort aufgezeichnet koennte nicht zeigen, was die Grenze kostete.
        params_084 = {**CATALOG_STATS_PARAMS, "facet.limit": STATS_FACET_LIMIT_084}
        r = c.get(f"{CKAN}/package_search", params=params_084)
        r.raise_for_status()
        stats_084 = unwrap(r)
        write(
            "ckan_katalog_statistik_limit15.json",
            stats_084,
            f"{CKAN}/package_search?" + "&".join(f"{k}={v}" for k, v in params_084.items()),
            f"wie 0.8.4 fragte, facet.limit={STATS_FACET_LIMIT_084}; "
            f"{facet_size(stats_084, 'groups')} von {facet_size(stats, 'groups')} Kategorien",
        )

        # 15) Die Kategorienliste, gegen die `zurich_catalog_stats` die Facette
        #     prueft: nur die Kennungen, mit denselben Parametern. Die Facette
        #     zaehlt auch Kategorien, die hier fehlen.
        r = c.get(f"{CKAN}/group_list", params={**PUBLIC_GROUPS_PARAMS})
        r.raise_for_status()
        public = unwrap(r)
        if not isinstance(public, list) or not all(isinstance(n, str) for n in public):
            raise SystemExit("group_list: keine Liste von Kennungen — Antwortform geaendert?")
        in_facet = {
            i["name"] for i in (stats.get("search_facets") or {}).get("groups", {}).get("items", [])
        }
        not_listed = sorted(in_facet - set(public))
        write(
            "ckan_group_list_namen.json",
            public,
            f"{CKAN}/group_list?" + "&".join(f"{k}={v}" for k, v in PUBLIC_GROUPS_PARAMS.items()),
            f"vollstaendig, wie `zurich_catalog_stats` prueft; {len(public)} Kennungen. "
            f"In der Facette, aber nicht in dieser Liste: {', '.join(not_listed) or 'keine'}",
        )

        # 16) Der Datensatz der Passantenfrequenzen, wie `zurich_pedestrian_traffic`
        #     ihn nach Lizenz und Herausgeber fragt. Er steht nicht unter CC0.
        r = c.get(f"{CKAN}/package_show", params={"id": PEDESTRIAN_DATASET_SLUG})
        r.raise_for_status()
        pedestrian = unwrap(r)
        if not isinstance(pedestrian, dict) or not pedestrian.get("license_id"):
            raise SystemExit("package_show: keine license_id — Antwortform geaendert?")
        write(
            "ckan_fussgaenger_datensatz.json",
            pedestrian,
            f"{CKAN}/package_show?id={PEDESTRIAN_DATASET_SLUG}",
            f"vollstaendig; Lizenz `{pedestrian['license_id']}`, "
            f"Herausgeber «{pedestrian.get('author')}»",
        )

        # 17) Die Zeitstempel der neuesten Zeilen und danach die Messwerte genau
        #     der neuesten Stunden, mit den Parametern des Tools. `limit` zaehlt
        #     bei der Quelle Zeilen, und je Stunde gibt es eine pro Standort.
        params_ts = _pedestrian_stamp_params(PEDESTRIAN_HOURS)
        r = c.get(f"{CKAN}/datastore_search", params=params_ts)
        r.raise_for_status()
        stamp_result = unwrap(r)
        stamps = _newest_hours(stamp_result.get("records", []), PEDESTRIAN_HOURS)
        if len(stamps) != PEDESTRIAN_HOURS:
            raise SystemExit(f"datastore_search: {len(stamps)} statt {PEDESTRIAN_HOURS} Stunden")
        write(
            "ckan_fussgaenger_zeitstempel.json",
            stamp_result,
            f"{CKAN}/datastore_search?" + "&".join(f"{k}={v}" for k, v in params_ts.items()),
            f"vollstaendig, wie `zurich_pedestrian_traffic` fuer {PEDESTRIAN_HOURS} Stunden "
            f"fragt: {len(stamp_result.get('records', []))} Zeilen, nur `timestamp`; "
            f"`total` echt ({stamp_result.get('total')}); neueste Stunden: {', '.join(stamps)}",
        )

        params_fg = _pedestrian_rows_params(stamps)
        r = c.get(f"{CKAN}/datastore_search", params=params_fg)
        r.raise_for_status()
        counts = unwrap(r)
        places = sorted({rec["location_name"] for rec in counts.get("records", [])})
        write(
            "ckan_fussgaenger_messwerte.json",
            counts,
            f"{CKAN}/datastore_search?" + "&".join(f"{k}={v}" for k, v in params_fg.items()),
            f"vollstaendig: alle Zeilen der {PEDESTRIAN_HOURS} neuesten Stunden, wie "
            f"`zurich_pedestrian_traffic` fragt; {len(counts.get('records', []))} Zeilen; "
            f"Standorte: {', '.join(places)}",
        )

    _write_provenance(recorded_at, entries)
    print(f"\nPROVENANCE.md geschrieben, Aufzeichnungsdatum {recorded_at}")
    return 0


def _write_provenance(recorded_at: str, entries: list[dict]) -> None:
    lines = [
        "# Herkunft der Fixtures",
        "",
        "**Erzeugt von `scripts/record_fixtures.py`. Nicht von Hand pflegen.**",
        "",
        f"Aufgezeichnet am **{recorded_at}** von `{CKAN}`.",
        "",
        "Ohne Datum ist «aufgezeichnet» nach zwei Jahren von «ausgedacht» nicht",
        "mehr zu unterscheiden — die Datei sieht gleich aus, und niemand weiss,",
        "ob sie den Stand von gestern zeigt oder den von vor drei",
        "Schema-Wechseln.",
        "",
        "**Es sind Ausschnitte, keine Vollabzuege.** Die Auswahlregel steht je",
        "Datei dabei. Wo gekuerzt wurde, bleiben die Zaehlfelder (`count`,",
        "`package_count`) auf dem echten Wert — eine Fixture, die stillschweigend",
        "behauptet, der Bestand sei kleiner, waere genau der Fehler, gegen den",
        "diese Aufzeichnung angeht.",
        "",
    ]
    for e in entries:
        lines += [
            f"## `{e['name']}`",
            "",
            f"- **Quelle:** `{e['url']}`",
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
