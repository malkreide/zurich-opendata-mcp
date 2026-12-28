# promptfoo: deterministische Suite

Ruft die Tools und Ressourcen dieses Servers im selben Prozess auf. Die
Antworten der Quellen kommen aus `fixtures/`, es gibt keinen Netzzugriff und es
braucht keinen API-Key.

```bash
uv sync --extra dev
(cd promptfoo && npm ci)          # Node ^20.20 oder >=22.22
PROMPTFOO_PYTHON="$PWD/.venv/bin/python" \
  promptfoo/node_modules/.bin/promptfoo eval -c promptfoo/promptfooconfig.determ.yaml
```

**`PROMPTFOO_PYTHON` ist nicht optional.** Ohne die Variable nimmt promptfoo das
`python3` aus dem `PATH`, findet dieses Paket dort nicht und meldet jeden Test
rot. Das ist dann kein Befund über den Server.

## Herkunft

Übernommen aus
[mcp-continuous-auditor](https://github.com/malkreide/mcp-continuous-auditor)
(`promptfoo/`, `schemas/geojson_featurecollection.json`), Stand `ae14c2b`,
28.12.2026. Ab hier ist diese Fassung massgebend für diesen Server. Kommentare
in den Dateien, die `promptfooconfig.yaml`, `scripts/` oder `docs/probes/`
nennen, meinen das Auditor-Repo. Das bewertete Profil (`llm-rubric`, Red-Team)
braucht einen API-Key und liegt nur dort.

Der wöchentliche Improve-Loop des Auditors schlägt neue Tests für diese Suite
als Draft-PR vor. Er ändert nur Dateien unter `promptfoo/`.
