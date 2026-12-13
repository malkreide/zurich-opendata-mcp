"""Reusable formatting helpers for tool output."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from .config import CKAN_BASE_URL
from .models import DatasetSummary, ResourceInfo

logger = logging.getLogger(__name__)

FORMAT_FIELD_DESC = "Ausgabeformat: 'markdown' (Standard, lesbar) oder 'json' (maschinenlesbar)."


def json_out(payload: Any) -> str:
    """Serialise a tool payload for ``format='json'`` output."""
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


def to_resource_info(resource: dict[str, Any]) -> ResourceInfo:
    """Map a CKAN resource dict onto the structured ``ResourceInfo`` model."""
    return ResourceInfo(
        id=resource.get("id", ""),
        name=resource.get("name") or "Unbenannt",
        format=resource.get("format") or "?",
        datastore_active=bool(resource.get("datastore_active")),
        url=resource.get("url") or None,
    )


def to_dataset_summary(dataset: dict[str, Any]) -> DatasetSummary:
    """Map a CKAN dataset dict onto the structured ``DatasetSummary`` model."""
    name = dataset.get("name", "")
    return DatasetSummary(
        id=name,
        title=dataset.get("title") or "Unbekannt",
        author=dataset.get("author") or None,
        license=dataset.get("license_title") or None,
        num_resources=dataset.get("num_resources", 0),
        modified=(dataset.get("metadata_modified") or "")[:10] or None,
        update_interval=list(dataset.get("updateInterval") or []),
        groups=[g.get("title", g.get("name", "")) for g in dataset.get("groups", [])],
        tags=[t.get("display_name", t.get("name", "")) for t in dataset.get("tags", [])],
        resources=[to_resource_info(r) for r in dataset.get("resources", [])],
        notes=((dataset.get("notes") or "")[:300]) or None,
        url=f"{CKAN_BASE_URL}/dataset/{name}",
    )


def render_dataset_summary(ds: DatasetSummary) -> str:
    """Render a ``DatasetSummary`` model as a readable Markdown summary."""
    lines = [
        f"### {ds.title}",
        f"- **ID**: `{ds.id}`",
        f"- **Autor**: {ds.author or 'Unbekannt'}",
        f"- **Lizenz**: {ds.license or 'Unbekannt'}",
        f"- **Ressourcen**: {ds.num_resources}",
        f"- **Letzte Änderung**: {ds.modified or ''}",
    ]
    if ds.update_interval:
        lines.append(f"- **Aktualisierung**: {', '.join(ds.update_interval)}")
    if ds.groups:
        lines.append(f"- **Kategorien**: {', '.join(ds.groups)}")
    if ds.tags:
        lines.append(f"- **Tags**: {', '.join(ds.tags[:10])}")
    for res in ds.resources:
        ds_active = " ✔ DataStore" if res.datastore_active else ""
        lines.append(f"  - `{res.id}` — {res.name} ({res.format}){ds_active}")
    if ds.notes:
        lines.append(f"- **Beschreibung**: {ds.notes}...")
    lines.append(f"- **URL**: {ds.url}")

    return "\n".join(lines)


def format_dataset_summary(dataset: dict[str, Any]) -> str:
    """Format a CKAN dataset into a readable Markdown summary."""
    return render_dataset_summary(to_dataset_summary(dataset))


def format_resource_info(resource: dict[str, Any]) -> str:
    """Format a CKAN resource into a readable summary."""
    res_id = resource.get("id", "")
    ds_active = " ✔ DataStore" if resource.get("datastore_active") else ""
    return (
        f"  - `{res_id}` **{resource.get('name', 'Unbenannt')}** "
        f"({resource.get('format', '?')}){ds_active} – "
        f"{resource.get('url', 'Keine URL')}"
    )


def md_cell(value: object) -> str:
    # Markdown table cells break on '|' and on line breaks. Upstream APIs
    # (ParkenDD lot names, hystreet weather labels) occasionally return both,
    # so escape pipes and collapse whitespace before interpolating.
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\r\n", " ")
        .replace("\n", " ")
        .replace("\r", " ")
    )


# Längste Begründung der Quelle, die in eine Fehlermeldung übernommen wird.
# CKANs Absagen sind eine Zeile («Not authorized to call function
# pg_catalog.extract»); was darüber hinausgeht, ist keine Begründung mehr.
REASON_MAX_CHARS = 300

# Dieser Server sendet nirgends Zugangsdaten: Alle Quellen sind öffentlich.
# «Zugriff verweigert» las sich für das Modell wie ein fehlender Schlüssel.
_NO_CREDENTIALS = "Zugangsdaten helfen nicht — dieser Server arbeitet ohne."


def ckan_refusal_reason(response: httpx.Response) -> str | None:
    """CKANs eigene Begründung einer Absage, oder ``None``.

    Gelesen wird nur ``error.message`` aus CKANs Fehlerumschlag
    (``{"success": false, "error": {"message": …}}``), nie der übrige
    Antwortkörper; Leerraum wird zusammengezogen, die Länge begrenzt. Fehlt
    der Umschlag — HTML einer Firewall, ein Proxy, ein leerer Körper, das
    JSON einer anderen API —, hat nicht CKAN geantwortet, und es gibt keine
    Begründung, die sich auslesen lässt.
    """
    try:
        data = response.json()
    except ValueError:  # JSONDecodeError und UnicodeDecodeError
        return None
    if not isinstance(data, dict) or data.get("success") is not False:
        return None
    error = data.get("error")
    message = error.get("message") if isinstance(error, dict) else None
    if not isinstance(message, str):
        return None
    reason = " ".join(message.split())
    if len(reason) > REASON_MAX_CHARS:
        reason = reason[: REASON_MAX_CHARS - 1].rstrip() + "…"
    return reason or None


def _forbidden_message(prefix: str, e: httpx.HTTPStatusError) -> str:
    """Meldung zu HTTP 403 — getrennt danach, ob die Quelle begründet hat.

    Mit Begründung hat CKAN selbst geantwortet und lehnt genau diese Anfrage
    ab, etwa eine SQL-Funktion ausserhalb seiner Allowlist (gemessen
    2026-12-13: `like_escape`, `extract`, `substring`). Das ist deterministisch:
    Dieselbe Anfrage scheitert wieder, eine geänderte nicht. Ohne Begründung
    ist offen, wer abgewiesen hat; dann ist der 403 gar keine Auskunft, und
    die Meldung behauptet weder das eine noch das andere.
    """
    host = e.request.url.host
    reason = ckan_refusal_reason(e.response)
    if reason:
        return (
            f"{prefix}HTTP 403 von {host}. Die Quelle lehnt diese Anfrage ab: «{reason}». "
            "Eine Absage an genau diese Anfrage, keine Störung: Dieselbe Anfrage erneut "
            "zu senden, ändert nichts. Die Anfrage so ändern, dass sie vermeidet, was die "
            f"Begründung nennt. {_NO_CREDENTIALS}"
        )
    return (
        f"{prefix}HTTP 403 von {host}, ohne Begründung der Quelle. Das ist keine Auskunft "
        "über die Daten: Daraus nicht schliessen, dass es sie nicht gibt. Ob die Quelle "
        "oder etwas auf dem Weg (Firewall, Proxy) abgewiesen hat und ob eine spätere "
        f"Wiederholung hilft, lässt sich aus der Antwort nicht ablesen. {_NO_CREDENTIALS}"
    )


def handle_api_error(e: Exception, context: str = "") -> str:
    """Consistent error formatting. Also logs the failure so stdio
    deployments leave a trail when an upstream API hiccups."""
    logger.warning(
        "API error in %s: %s: %s",
        context or "tool",
        type(e).__name__,
        e,
        exc_info=True,
    )
    prefix = f"Fehler bei {context}: " if context else "Fehler: "
    if isinstance(e, httpx.HTTPStatusError):
        status = e.response.status_code
        if status == 404:
            return f"{prefix}Ressource nicht gefunden. Bitte ID/Name prüfen."
        elif status == 403:
            return _forbidden_message(prefix, e)
        elif status == 429:
            return f"{prefix}Zu viele Anfragen. Bitte warten."
        return f"{prefix}HTTP-Fehler {status}"
    elif isinstance(e, httpx.TimeoutException):
        return f"{prefix}Zeitüberschreitung. Bitte erneut versuchen."
    return f"{prefix}{type(e).__name__}: {e}"
