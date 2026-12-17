#!/usr/bin/env python3
"""Zeichnet auf, was die Wasserwetter-Tabellen waehrend ihres Neuimports liefern.

    python scripts/record_reload_window.py [MINUTEN]

WARUM EIN EIGENES SKRIPT. Die Stadt laedt die Messreihen der beiden
Wetterstationen der Wasserschutzpolizei in Schueben neu. Waehrend des Imports
antwortet `datastore_search` mit HTTP 200, `success: true` und einer leeren
Tabelle. Gemessen am 15.12.2026: 14 bis 16 s bei Tiefenbrunnen, mindestens 12 s
bei Mythenquai, in 411 Proben im Sekundentakt kein halb geladener Zustand,
ebenso am 16.12.2026 bei 18,6 s und 26,5 s, 5,5 bis 7 Minuten nach dem Upload —
die Tabelle springt von alt ueber leer auf neu. `zurich_water_weather` meldete
daraus «Keine Daten fuer Station … gefunden.»

Diese Antwort laesst sich nur im Fenster aufzeichnen. Das Skript wartet
deshalb auf den naechsten Upload und gehoert nicht in `record_fixtures.py`,
das alles in einem Zug holt. Einen festen Takt hat die Quelle nicht: Am
15.12.2026 kamen Uploads um 09:03, 10:07 und 11:03 UTC, danach bis 12:29 UTC
keiner. Wie lange das Skript wartet, ist deshalb ein Argument in Minuten
(Vorgabe 110); laeuft die Zeit ab, schreibt es nichts. Es fragt genau so wie
das Tool: `sort=timestamp_utc desc`, `limit=6`.

Festgehalten werden je Station drei Antworten: die letzte volle vor dem
Fenster (falls das Skript sie noch sieht), die erste leere und die erste volle
danach. Nur die leere aufgezeichnet koennte nicht zeigen, dass sie vergeht.
Herkunft, Fenstergrenzen und SHA-256 stehen in
`tests/fixtures/PROVENANCE_neuimport.md`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from zurich_opendata_mcp.config import WATER_MYTHENQUAI_ID, WATER_TIEFENBRUNNEN_ID

logging.getLogger("httpx").setLevel(logging.WARNING)

CKAN = "https://data.stadt-zuerich.ch/api/3/action"
FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
NAME = "ckan_wasser_neuimport.json"
STATIONS = {"tiefenbrunnen": WATER_TIEFENBRUNNEN_ID, "mythenquai": WATER_MYTHENQUAI_ID}
# Wie zurich_water_weather mit seinem Standard-Limit fragt.
PARAMS = {"sort": "timestamp_utc desc", "limit": "6"}
WAIT_POLL = 5.0  # resource_show, bis last_modified wechselt
PROBE_POLL = 1.0  # datastore_search, sobald der Upload da ist
DEFAULT_WAIT_MIN = 110.0  # ein Takt ist nicht belegt, siehe oben
MAX_PROBE = 8 * 60  # gemessen: Fenster 1,5 bis 2 min nach dem Upload


def stamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def record(max_wait: float, sofort: bool = False) -> int:
    state = {
        name: {"phase": "warten", "lm": None, "proben": 0, "leer_proben": 0, "abbrueche": []}
        for name in STATIONS
    }
    captured: dict[str, dict] = {name: {} for name in STATIONS}
    started = time.monotonic()
    tick = 0
    with httpx.Client(timeout=30.0, follow_redirects=True) as c:
        while any(s["phase"] != "fertig" for s in state.values()):
            for name, rid in STATIONS.items():
                s = state[name]
                if s["phase"] == "warten" and tick % int(WAIT_POLL) == 0:
                    r = c.get(f"{CKAN}/resource_show", params={"id": rid})
                    lm = r.json()["result"]["last_modified"]
                    if s["lm"] is None and sofort:
                        # Der Upload ist schon da, das Fenster vermutlich noch nicht.
                        s.update(lm=lm, phase="proben", upload=lm, seit=time.monotonic())
                        print(f"{stamp()}  {name}: Upload {lm} (schon da), Proben", flush=True)
                    elif s["lm"] is None:
                        s["lm"] = lm
                    elif lm != s["lm"]:
                        s.update(phase="proben", upload=lm, seit=time.monotonic())
                        print(f"{stamp()}  {name}: Upload {lm}, Proben beginnen", flush=True)
                elif s["phase"] == "proben":
                    if time.monotonic() - s["seit"] > MAX_PROBE:
                        raise SystemExit(
                            f"{name}: {MAX_PROBE} s nach dem Upload kein Leerfenster gesehen "
                            "— der Import verhaelt sich anders als gemessen. Nichts geschrieben."
                        )
                    params = {"resource_id": rid, **PARAMS}
                    try:
                        r = c.get(f"{CKAN}/datastore_search", params=params)
                    except httpx.TransportError as exc:
                        # Am 15.12.2026 um 13:0x im Fenster gesehen: die Verbindung
                        # bricht ohne Antwort ab. Festhalten, weiterfragen.
                        s["abbrueche"].append(f"{stamp()} {type(exc).__name__}")
                        print(f"{stamp()}  {name}: {type(exc).__name__}", flush=True)
                        continue
                    body = r.json()
                    if r.status_code != 200 or not body.get("success"):
                        raise SystemExit(
                            f"{name}: HTTP {r.status_code}, success={body.get('success')} "
                            "im Importfenster — nicht die gemessene Form. Nichts geschrieben."
                        )
                    s["proben"] += 1
                    entry = {"zeit": stamp(), "status": r.status_code, "body": body}
                    empty = not body["result"]["records"]
                    cap = captured[name]
                    if empty:
                        s["leer_proben"] += 1
                        cap.setdefault("leer", entry)
                        cap["letzte_leere"] = entry["zeit"]
                    elif "leer" in cap:
                        cap["nachher"] = entry
                        s["phase"] = "fertig"
                        print(
                            f"{stamp()}  {name}: Fenster {cap['leer']['zeit']} – "
                            f"{cap['letzte_leere']}, {s['leer_proben']} leere Proben",
                            flush=True,
                        )
                    else:
                        cap["vorher"] = entry
            if time.monotonic() - started > max_wait and any(
                s["phase"] == "warten" for s in state.values()
            ):
                raise SystemExit(f"Kein Upload innerhalb von {max_wait:.0f} s. Nichts geschrieben.")
            tick += 1
            time.sleep(PROBE_POLL)

    recorded_at = datetime.now(UTC).strftime("%Y-%m-%d")
    payload = {
        "parameter": PARAMS,
        "stationen": {
            name: {
                "resource_id": STATIONS[name],
                "upload_last_modified": state[name]["upload"],
                "proben": state[name]["proben"],
                "leere_proben": state[name]["leer_proben"],
                "letzte_leere_probe": captured[name]["letzte_leere"],
                "vorher": captured[name].get("vorher"),
                "leer": captured[name]["leer"],
                "nachher": captured[name]["nachher"],
            }
            for name in STATIONS
        },
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    (FIXTURES / NAME).write_text(text, encoding="utf-8")
    size = len(text.encode("utf-8"))
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()

    lines = [
        "# Herkunft der Neuimport-Fixture",
        "",
        "**Erzeugt von `scripts/record_reload_window.py`. Nicht von Hand pflegen.**",
        "",
        "Getrennt von `PROVENANCE.md`, weil diese Aufnahme auf einen Import",
        "der Quelle wartet und `scripts/record_fixtures.py` alles in einem",
        "Zug holt.",
        "",
        f"## `{NAME}`",
        "",
        f"- **Quelle:** `{CKAN}/datastore_search?resource_id=…&sort=timestamp_utc desc&limit=6`",
        f"- **Aufgezeichnet:** {recorded_at}",
        "- **Auswahl:** je Station die letzte volle Antwort vor dem Leerfenster (falls",
        "  gesehen), die erste leere und die erste volle danach; unveraendert",
        f"- **Groesse:** {size} B",
        f"- **SHA-256:** `{sha}`",
        "",
    ]
    for name in STATIONS:
        p = payload["stationen"][name]
        vorher = p["vorher"]["zeit"] if p["vorher"] else "nicht gesehen"
        lines += [
            f"### {name}",
            "",
            f"- Upload (`last_modified`): {p['upload_last_modified']}",
            f"- letzte volle Probe davor: {vorher}",
            f"- leer von {p['leer']['zeit']} bis {p['letzte_leere_probe']} "
            f"({p['leere_proben']} Proben, eine je Runde: 1 s Pause plus Antwortzeit)",
            f"- wieder voll ab: {p['nachher']['zeit']}",
            "",
        ]
    (FIXTURES / "PROVENANCE_neuimport.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"ok  {NAME} {size} B, PROVENANCE_neuimport.md geschrieben ({recorded_at})")
    return 0


if __name__ == "__main__":
    try:
        args = [a for a in sys.argv[1:] if a != "--sofort"]
        minutes = float(args[0]) if args else DEFAULT_WAIT_MIN
        raise SystemExit(record(minutes * 60, sofort="--sofort" in sys.argv[1:]))
    except httpx.HTTPError as exc:
        print(f"FEHLER: Quelle nicht erreichbar: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
