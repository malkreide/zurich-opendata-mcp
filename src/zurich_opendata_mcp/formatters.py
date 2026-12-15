"""Reusable formatting helpers for tool output."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from .config import CKAN_BASE_URL
from .models import DatasetSummary, ResourceInfo
from .retry import UpstreamTimeoutError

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
# CKANs Absagen sind kurz («Not authorized to call function
# pg_catalog.extract», «filters: invalid value "Beschlussnr"»); was darüber
# hinausgeht, ist keine Begründung mehr.
REASON_MAX_CHARS = 300

# Dieser Server sendet nirgends Zugangsdaten: Alle Quellen sind öffentlich.
# «Zugriff verweigert» las sich für das Modell wie ein fehlender Schlüssel.
_NO_CREDENTIALS = "Zugangsdaten helfen nicht — dieser Server arbeitet ohne."

_NOT_A_FAULT = (
    "Eine Absage an genau diese Anfrage, keine Störung: Dieselbe Anfrage erneut "
    "zu senden, ändert nichts."
)

# Ohne Antwort weiss niemand, warum keine kam. Der Satz sagt das, statt einen
# Grund oder einen Rat zu erfinden, und hält das Modell davon ab, die Lücke mit
# eigenen Werten zu füllen.
_NO_ANSWER = (
    "Das ist keine Auskunft über die Daten: Daraus nicht schliessen, dass es sie "
    "nicht gibt, und keine Werte an ihrer Stelle angeben. Ob die Quelle gestört "
    "ist oder von diesem Netz aus nicht erreichbar, lässt sich daraus nicht "
    "ablesen, ebenso wenig, ob eine spätere Wiederholung hilft."
)


def _reason_text(message: str) -> str:
    """Die erste Zeile einer Meldung und ihre ``HINT:``-Zeilen, auf eine Zeile.

    Mehrzeilig sind gemessen (2026-12-14) nur die psycopg2-Meldungen, die CKAN
    unter ``query`` weitergibt. Nach der ersten Zeile folgen dort ein Zeiger
    auf die Fehlerstelle, PostgreSQLs Hinweis (``HINT:  Perhaps you meant to
    reference the column "….Datum"``), das SQL, wie CKAN es umgebaut hat
    (``… AS blah LIMIT 32001``), und ein Link zur SQLAlchemy-Doku. Nur der
    Hinweis begründet etwas; das umgebaute SQL läse sich wie eine Änderung an
    der eigenen Abfrage.
    """
    lines = [" ".join(line.split()) for line in message.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return ""
    return " ".join([lines[0], *(line for line in lines[1:] if line.startswith("HINT:"))])


def ckan_refusal_reason(response: httpx.Response) -> str | None:
    """CKANs eigene Begründung einer Absage, oder ``None``.

    Gelesen wird nur ``error`` aus CKANs Fehlerumschlag
    (``{"success": false, "error": {…}}``), nie der übrige Antwortkörper. CKAN
    legt die Begründung dort auf zwei Arten ab (gemessen 2026-12-13/14): als
    ``message`` — die 403-Absagen der SQL-Allowlist, «Invalid SQL: syntax
    error at end of input» — oder je Parameter als Liste, etwa
    ``{"filters": ['invalid value "Beschlussnr"']}``. Beides zählt, ein
    Parameter mit seinem Namen davor, denn der Name ist die halbe Auskunft.
    Nicht gelesen werden Schlüssel mit ``__`` (``__type``) und Werte, die
    weder Zeichenkette noch Liste davon sind — ``info``, ein Objekt mit dem
    SQL, wie CKAN es umgebaut hat. Die Länge ist begrenzt.

    Fehlt der Umschlag — HTML einer Firewall, ein Proxy, ein leerer Körper,
    das JSON einer anderen API —, hat nicht CKAN geantwortet, und es gibt
    keine Begründung, die sich auslesen lässt.
    """
    try:
        data = response.json()
    except ValueError:  # JSONDecodeError und UnicodeDecodeError
        return None
    if not isinstance(data, dict) or data.get("success") is not False:
        return None
    error = data.get("error")
    if not isinstance(error, dict):
        return None
    parts: list[str] = []
    for key, value in error.items():
        if key.startswith("__"):
            continue
        if isinstance(value, str):
            messages = [value]
        elif isinstance(value, list):
            messages = [m for m in value if isinstance(m, str)]
        else:
            continue
        text = " / ".join(filter(None, map(_reason_text, messages)))
        if text:
            parts.append(text if key == "message" else f"{key}: {text}")
    reason = "; ".join(parts)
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
            f"{_NOT_A_FAULT} Die Anfrage so ändern, dass sie vermeidet, was die "
            f"Begründung nennt. {_NO_CREDENTIALS}"
        )
    return (
        f"{prefix}HTTP 403 von {host}, ohne Begründung der Quelle. Das ist keine Auskunft "
        "über die Daten: Daraus nicht schliessen, dass es sie nicht gibt. Ob die Quelle "
        "oder etwas auf dem Weg (Firewall, Proxy) abgewiesen hat und ob eine spätere "
        f"Wiederholung hilft, lässt sich aus der Antwort nicht ablesen. {_NO_CREDENTIALS}"
    )


def _invalid_message(prefix: str, e: httpx.HTTPStatusError, advice: str) -> str:
    """Meldung zu HTTP 409 — CKANs Code für eine ungültige Anfrage.

    CKAN meldet so jeden Validierungsfehler (gemessen 2026-12-14: SQL-Syntax,
    eine Spalte in falscher Schreibweise, ein Filter- oder Sortierfeld, das es
    nicht gibt, keine Ganzzahl bei ``limit``). Mit Begründung ist die Absage
    deterministisch wie beim 403. Ohne bleibt es bei der knappen Meldung von
    bisher: Ein 409 ohne CKANs Umschlag ist nicht gemessen, und über ihn
    lässt sich nichts sagen.

    ``advice`` ersetzt den allgemeinen Schlusssatz, wenn das Tool die
    Begründung besser lesen kann: «relation … does not exist» etwa heisst
    bei ``datastore_search_sql`` nicht, dass ein Name falsch geschrieben ist.
    """
    reason = ckan_refusal_reason(e.response)
    if not reason:
        return f"{prefix}HTTP-Fehler 409"
    return (
        f"{prefix}HTTP 409 von {e.request.url.host}. Die Quelle weist die Anfrage als "
        f"ungültig zurück: «{reason}». {_NOT_A_FAULT} "
        + (advice or "Die Anfrage so ändern, dass sie behebt, was die Begründung nennt.")
    )


def _not_found_message(prefix: str, e: httpx.HTTPStatusError, advice: str) -> str:
    """Meldung zu HTTP 404 — ohne zu behaupten, es gebe den Eintrag nicht.

    CKANs Begründung ist gemessen (2026-12-14) meist nur «Nicht gefunden»
    (``package_show``, ``group_show``, ``datastore_search_sql``). Nur
    ``datastore_search`` nennt die ID — «Resource "…" was not found.» — und
    sagt das auch für eine Ressource, die im Katalog steht und nur nicht im
    DataStore liegt. Ein 404 heisst also: Die Quelle bedient diese Anfrage so
    nicht. Ob der Aufrufer etwas zu prüfen hat, weiss nur das Tool — bei einer
    fest eingestellten ID hat er es nicht —, deshalb kommt ein Rat nur über
    ``advice``. «Bitte ID/Name prüfen» stand bis hierher in jeder Meldung.
    """
    host = e.request.url.host
    reason = ckan_refusal_reason(e.response)
    if not reason:
        return (
            f"{prefix}HTTP 404 von {host}, ohne Begründung der Quelle. Ob der Eintrag "
            "fehlt oder die Adresse des Dienstes nicht mehr stimmt, lässt sich aus der "
            "Antwort nicht ablesen."
        )
    message = f"{prefix}HTTP 404 von {host}: «{reason}». {_NOT_A_FAULT}"
    return f"{message} {advice}" if advice else message


def _describe(e: BaseException) -> str:
    """Typ und Text eines Fehlers — ohne Doppelpunkt, wenn der Text leer ist."""
    text = str(e)
    return f"{type(e).__name__}: {text}" if text else type(e).__name__


def _request_host(e: httpx.RequestError) -> str | None:
    """Host der Anfrage, falls httpx sie dem Fehler angehängt hat."""
    try:
        return e.request.url.host or None
    except RuntimeError:  # `.request` wurde nie gesetzt
        return None


def _no_answer_message(prefix: str, e: UpstreamTimeoutError | httpx.TransportError) -> str:
    """Meldung, wenn von der Quelle keine HTTP-Antwort kam.

    Bis zum 15.12.2026 kam bei einem Ausfall «Fehler bei Geodaten-Abfrage:
    TimeoutError: » an — nach dem Doppelpunkt nichts. ``str()`` ist leer für
    genau die Fehler, die ein Ausfall erzeugt; die Meldung wird deshalb aus
    Host, Typ und, beim Zeitbudget, aus Budget und Versuchen gebaut.

    Für httpx-Timeouts stand vorher «Zeitüberschreitung. Bitte erneut
    versuchen.» Der Rat ging an der Lage vorbei: Der Server hat bereits
    wiederholt, soweit das Budget reichte, und ob die Quelle gestört ist oder
    nur von hier aus nicht erreichbar, sagt der Fehler nicht. Am 14./15.12.2026
    hing es am Netz: Dieselben Adressen antworteten im Browser, aber weder einem
    GitHub-Runner noch einer Cloud-Umgebung.

    Welcher Schritt hing, nennt die Meldung nicht — der Client sieht nur den
    nächsten Hop (siehe ``UpstreamTimeoutError``).
    """
    if isinstance(e, UpstreamTimeoutError):
        versuche = "1 Versuch" if e.attempts == 1 else f"{e.attempts} Versuche"
        sekunden = f"{e.budget:g}".replace(".", ",")
        quelle = e.host or "der Quelle"
        return f"{prefix}Keine Antwort von {quelle} innerhalb von {sekunden} s ({versuche}). {_NO_ANSWER}"
    quelle = _request_host(e) or "der Quelle"
    return f"{prefix}Keine Antwort von {quelle} ({_describe(e)}). {_NO_ANSWER}"


def handle_api_error(
    e: Exception, context: str = "", *, not_found: str = "", invalid: str = ""
) -> str:
    """Consistent error formatting. Also logs the failure so stdio
    deployments leave a trail when an upstream API hiccups.

    ``not_found`` is what the caller can check after a 404 that CKAN
    explained. Only tools whose IDs come from the caller pass it: for a
    configured ID, «check the ID» would send the model after the wrong thing.

    ``invalid`` replaces the generic advice after a 409 that CKAN explained,
    for a tool that knows what this particular reason means.
    """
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
            return _not_found_message(prefix, e, not_found)
        elif status == 403:
            return _forbidden_message(prefix, e)
        elif status == 409:
            return _invalid_message(prefix, e, invalid)
        elif status == 429:
            return f"{prefix}Zu viele Anfragen. Bitte warten."
        return f"{prefix}HTTP-Fehler {status}"
    elif isinstance(e, (UpstreamTimeoutError, httpx.TransportError)):
        return _no_answer_message(prefix, e)
    return f"{prefix}{_describe(e)}"
