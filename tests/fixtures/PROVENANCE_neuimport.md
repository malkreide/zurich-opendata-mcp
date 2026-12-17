# Herkunft der Neuimport-Fixture

**Erzeugt von `scripts/record_reload_window.py`. Nicht von Hand pflegen.**

Getrennt von `PROVENANCE.md`, weil diese Aufnahme auf einen Import
der Quelle wartet und `scripts/record_fixtures.py` alles in einem
Zug holt.

## `ckan_wasser_neuimport.json`

- **Quelle:** `https://data.stadt-zuerich.ch/api/3/action/datastore_search?resource_id=…&sort=timestamp_utc desc&limit=6`
- **Aufgezeichnet:** 2026-12-16
- **Auswahl:** je Station die letzte volle Antwort vor dem Leerfenster (falls
  gesehen), die erste leere und die erste volle danach; unveraendert
- **Groesse:** 40871 B
- **SHA-256:** `05d7a77c3d53335636f20398bc1ee26befae224bb20bf4a136700255d580aaac`

### tiefenbrunnen

- Upload (`last_modified`): 2026-12-16T11:04:47.080735
- letzte volle Probe davor: 2026-12-16T11:11:37.641+00:00
- leer von 2026-12-16T11:11:38.788+00:00 bis 2026-12-16T11:11:57.420+00:00 (17 Proben, eine je Runde: 1 s Pause plus Antwortzeit)
- wieder voll ab: 2026-12-16T11:11:58.813+00:00

### mythenquai

- Upload (`last_modified`): 2026-12-16T11:04:34.248947
- letzte volle Probe davor: 2026-12-16T11:09:59.215+00:00
- leer von 2026-12-16T11:10:00.774+00:00 bis 2026-12-16T11:10:27.314+00:00 (17 Proben, eine je Runde: 1 s Pause plus Antwortzeit)
- wieder voll ab: 2026-12-16T11:10:29.151+00:00
