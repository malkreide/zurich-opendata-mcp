"""Unit tests for shared helpers and the CLI entry point (coverage to 100%)."""

from __future__ import annotations

import re
import sys

import httpx
import pytest
import respx
from fixture_data import fixture_json

from zurich_opendata_mcp.config import AIR_QUALITY_RESOURCE_ID, CKAN_API_URL
from zurich_opendata_mcp.formatters import (
    _NO_ANSWER,
    REASON_MAX_CHARS,
    ckan_refusal_reason,
    handle_api_error,
)
from zurich_opendata_mcp.retry import UpstreamTimeoutError

# ─── formatters.render_dataset_summary optional branches ─────────────────────


def test_format_dataset_summary_renders_all_optional_fields():
    from zurich_opendata_mcp.formatters import format_dataset_summary

    md = format_dataset_summary(
        {
            "name": "ds",
            "title": "Titel",
            "updateInterval": ["jährlich"],
            "groups": [{"title": "Bildung"}],
            "tags": [{"display_name": "schule"}],
            "notes": "Eine Beschreibung",
            "resources": [{"id": "r1", "name": "CSV", "format": "CSV", "datastore_active": True}],
        }
    )

    assert "- **Aktualisierung**: jährlich" in md
    assert "- **Kategorien**: Bildung" in md
    assert "- **Tags**: schule" in md
    assert "- **Beschreibung**: Eine Beschreibung..." in md
    assert "✔ DataStore" in md


# ─── formatters.handle_api_error branches ────────────────────────────────────


def _http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://x.test")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


@pytest.mark.parametrize(
    "exc, needle",
    [
        (_http_error(403), "HTTP 403 von x.test"),
        (_http_error(429), "Zu viele Anfragen"),
        (httpx.TimeoutException("slow"), "Keine Antwort von der Quelle (TimeoutException: slow)."),
    ],
)
def test_handle_api_error_branches(exc, needle):
    assert needle in handle_api_error(exc, "Test")


# ─── formatters.handle_api_error: keine Antwort ──────────────────────────────

_GR = "https://www.gemeinderat-zuerich.ch/api/geschaeft/searchdetails"


def test_budget_cut_names_host_budget_and_attempts():
    """Der Fall aus dem Live-Lauf vom 14.12.2026: Der Verbindungsaufbau hing,
    bis das Budget von 25 s ablief. Bis hierher kam beim Modell «Fehler bei
    Geodaten-Abfrage: TimeoutError: » an — nach dem Doppelpunkt nichts."""
    exc = UpstreamTimeoutError("www.ogd.stadt-zuerich.ch", 25.0, 1)
    assert handle_api_error(exc, "Geodaten-Abfrage") == (
        "Fehler bei Geodaten-Abfrage: Keine Antwort von www.ogd.stadt-zuerich.ch "
        f"innerhalb von 25 s (1 Versuch). {_NO_ANSWER}"
    )


def test_budget_cut_reads_as_german():
    msg = handle_api_error(UpstreamTimeoutError(None, 0.5, 2), "Test")
    assert "Keine Antwort von der Quelle innerhalb von 0,5 s (2 Versuche)." in msg


def test_connect_error_without_text_names_host_and_type():
    """Gemessen am 15.12.2026 aus einer Cloud-Umgebung: Ein einzelner Aufruf
    an www.gemeinderat-zuerich.ch endete nach 13 s mit ``ConnectError('')``.
    Daraus wurde bis hierher «…: ConnectError: »."""
    exc = httpx.ConnectError("", request=httpx.Request("GET", _GR))
    msg = handle_api_error(exc, "Geschäftssuche Gemeinderat")
    assert msg == (
        "Fehler bei Geschäftssuche Gemeinderat: Keine Antwort von "
        f"www.gemeinderat-zuerich.ch (ConnectError). {_NO_ANSWER}"
    )


@pytest.mark.parametrize(
    "exc",
    [
        UpstreamTimeoutError("x.test", 25.0, 1),
        httpx.ConnectError(""),
        httpx.ConnectTimeout(""),
        httpx.ReadTimeout(""),
        httpx.RemoteProtocolError(""),
        TimeoutError(),
        RuntimeError(),
    ],
    ids=lambda e: type(e).__name__,
)
def test_no_message_ends_in_an_empty_colon(exc):
    """``str()`` ist leer für genau die Fehler, die ein Ausfall erzeugt. Keine
    Meldung darf deshalb mit einem Doppelpunkt enden, hinter dem nichts kommt —
    und keine rät, es einfach erneut zu versuchen: Der Server hat bereits
    wiederholt, soweit das Budget reichte."""
    msg = handle_api_error(exc, "Test")
    assert not re.search(r":\s*(?:$|[).])", msg), msg
    assert "erneut versuchen" not in msg, msg


# ─── formatters.handle_api_error: HTTP 403 ───────────────────────────────────


def _forbidden(
    content: bytes = b"", json_body: object = None, url: str = "https://x.test"
) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", url)
    if json_body is not None:
        response = httpx.Response(403, json=json_body, request=request)
    else:
        response = httpx.Response(403, content=content, request=request)
    return httpx.HTTPStatusError("403", request=request, response=response)


def test_403_with_ckan_reason_names_it_and_rules_out_a_retry():
    """Gegen die aufgezeichnete Absage vom 2026-12-13
    (tests/fixtures/ckan_strb_filter_mit_escape.json).

    Bis hierher wurde daraus «Zugriff verweigert.» — für das Modell ein
    fehlender Schlüssel. Tatsächlich lehnt CKAN eine SQL-Funktion ab, und
    genau das muss in der Meldung stehen, samt dem Hinweis, dass dieselbe
    Anfrage wieder scheitert.
    """
    recorded = fixture_json("ckan_strb_filter_mit_escape")
    assert recorded["status"] == 403
    exc = _forbidden(json_body=recorded["body"], url=f"{CKAN_API_URL}/datastore_search_sql")

    result = handle_api_error(exc, "SQL-Abfrage")

    assert result.startswith("Fehler bei SQL-Abfrage: HTTP 403 von data.stadt-zuerich.ch. ")
    assert "«Zugriff verweigert: Not authorized to call function pg_catalog.like_escape»" in result
    assert "Dieselbe Anfrage erneut zu senden, ändert nichts." in result
    assert "Zugangsdaten helfen nicht" in result
    assert "ohne Begründung" not in result


@pytest.mark.parametrize(
    "kwargs",
    [
        {"content": b""},
        {"content": b"<html><body><h1>403 Forbidden</h1></body></html>"},
        {"content": b"\x80 kein UTF-8"},
        {"json_body": {"detail": "forbidden"}},
        {"json_body": ["kein", "Objekt"]},
        {"json_body": {"success": True, "error": {"message": "kein Fehlerumschlag"}}},
        {"json_body": {"success": False, "error": "kein Objekt"}},
        {"json_body": {"success": False, "error": {"message": 42}}},
        {"json_body": {"success": False, "error": {"message": "  \n  "}}},
    ],
    ids=[
        "leer",
        "html",
        "kein-utf8",
        "fremdes-json",
        "liste",
        "success-true",
        "error-kein-objekt",
        "message-keine-zeichenkette",
        "message-leer",
    ],
)
def test_403_without_ckan_reason_claims_nothing(kwargs):
    """Ohne CKANs Fehlerumschlag ist offen, wer abgewiesen hat. Die Meldung
    sagt dann weder «ändert nichts» noch «bitte erneut» — CLAUDE.md: ein 403
    ist gar keine Auskunft."""
    result = handle_api_error(_forbidden(**kwargs), "Test")

    assert result.startswith("Fehler bei Test: HTTP 403 von x.test, ohne Begründung der Quelle. ")
    assert "keine Auskunft über die Daten" in result
    assert "ändert nichts" not in result
    assert "Zugangsdaten helfen nicht" in result


def test_ckan_reason_is_flattened_and_bounded():
    def reason(message: str) -> str | None:
        body = {"success": False, "error": {"message": message}}
        return ckan_refusal_reason(httpx.Response(403, json=body))

    assert reason("Zeile  eins\t mit   Leerraum") == "Zeile eins mit Leerraum"
    # Ab der zweiten Zeile zählen nur PostgreSQLs Hinweise; der reale Fall
    # steht in test_409_with_ckan_reason_names_it (sql_spalte).
    assert reason("\n Zeile eins\nZeile zwei\nHINT:  ein   Hinweis") == (
        "Zeile eins HINT: ein Hinweis"
    )
    at_limit = "x" * REASON_MAX_CHARS
    assert reason(at_limit) == at_limit
    cut = reason("Grund " * 200)
    assert cut is not None
    assert len(cut) <= REASON_MAX_CHARS
    assert cut.endswith("Grund…")


def test_ckan_reason_names_each_parameter():
    """CKANs Fehler je Parameter: der Name vorn, mehrere Meldungen und
    mehrere Parameter getrennt. Die Form — eine Liste von Zeichenketten je
    Parameter — ist aufgezeichnet (ckan_ungueltige_anfragen.json, filter_feld);
    zwei Meldungen für `limit` gemessen am 2026-12-14 («Ungültige Ganzzahl»,
    «Bitte gib eine Ganzzahl ein»)."""
    body = {
        "success": False,
        "error": {
            "limit": ["Ungültige Ganzzahl", 7, "Bitte gib eine Ganzzahl ein"],
            "offset": ["Ungültige Ganzzahl"],
            "__type": "Validation Error",
        },
    }

    assert ckan_refusal_reason(httpx.Response(409, json=body)) == (
        "limit: Ungültige Ganzzahl / Bitte gib eine Ganzzahl ein; offset: Ungültige Ganzzahl"
    )


# ─── formatters.handle_api_error: HTTP 409 und 400 ───────────────────────────


def _recorded_error(key: str, fixture: str = "ckan_ungueltige_anfragen") -> httpx.HTTPStatusError:
    """Eine aufgezeichnete Absage, aufgezeichnet am 2026-12-14."""
    recorded = fixture_json(fixture)[key]
    request = httpx.Request("GET", f"{CKAN_API_URL}/{recorded['aktion']}")
    response = httpx.Response(recorded["status"], json=recorded["body"], request=request)
    return httpx.HTTPStatusError(str(recorded["status"]), request=request, response=response)


@pytest.mark.parametrize(
    "key, reason",
    [
        ("sql_syntax", "Invalid SQL: syntax error at end of input"),
        (
            "sql_spalte",
            'query: (psycopg2.errors.UndefinedColumn) column "datum" does not exist '
            "HINT: Perhaps you meant to reference the column "
            f'"{AIR_QUALITY_RESOURCE_ID}.Datum".',
        ),
        ("filter_feld", 'filters: invalid value "Beschlussnr"'),
    ],
)
def test_409_with_ckan_reason_names_it(key, reason):
    """Bis hierher hiess jeder dieser Fehler «HTTP-Fehler 409». Das Modell
    erfuhr nicht, dass die Spalte «Datum» heisst oder das Feld
    «Beschlussnummer», und konnte nur raten oder aufgeben."""
    result = handle_api_error(_recorded_error(key), "Test")

    assert result.startswith(
        "Fehler bei Test: HTTP 409 von data.stadt-zuerich.ch. "
        "Die Quelle weist die Anfrage als ungültig zurück: "
    )
    assert f"«{reason}»" in result
    assert "Dieselbe Anfrage erneut zu senden, ändert nichts." in result
    # Kein Zugangsproblem: Der Satz gehört zum 403.
    assert "Zugangsdaten" not in result


def test_409_reason_leaves_out_what_ckan_rebuilt():
    """Die psycopg2-Meldung trägt nach der ersten Zeile CKANs umgebautes SQL
    (`… AS blah LIMIT 32001`) und einen Link, `info` dasselbe SQL noch
    einmal. Das gehört nicht in die Begründung: Es läse sich wie eine
    Änderung an der eigenen Abfrage."""
    result = handle_api_error(_recorded_error("sql_spalte"), "Test")

    # Anker: Ohne ihn bestünde der Test auch, wenn gar keine Begründung käme.
    assert 'column "datum" does not exist' in result
    for noise in ("LINE 1", "AS blah", "32001", "sqlalche.me", "info:", "statement"):
        assert noise not in result


@pytest.mark.parametrize(
    "exc, expected",
    [
        (_http_error(409), "Fehler bei Test: HTTP-Fehler 409"),
        (_recorded_error("aktion_unbekannt"), "Fehler bei Test: HTTP-Fehler 400"),
    ],
    ids=["409-ohne-umschlag", "400-aufgezeichnet"],
)
def test_409_and_400_without_ckan_reason_stay_terse(exc, expected):
    """Ohne CKANs Umschlag bleibt es bei der Meldung von bisher. CKANs
    einziger gemessener 400 — ein unbekannter Aktionsname — ist eine blosse
    Zeichenkette; die Tools erreichen ihn nicht, ihre Aktionsnamen sind fest."""
    assert handle_api_error(exc, "Test") == expected


def test_409_advice_is_the_callers():
    """Ein Tool, das die Begründung besser lesen kann, ersetzt den allgemeinen
    Schlusssatz; die Begründung selbst bleibt."""
    exc = _recorded_error("sql_nicht_im_datastore", "ckan_nicht_gefunden")

    result = handle_api_error(exc, "Test", invalid="Rat des Tools.")

    assert "(psycopg2.errors.UndefinedTable) relation" in result
    assert result.endswith("ändert nichts. Rat des Tools.")


# ─── formatters.handle_api_error: HTTP 404 ───────────────────────────────────


@pytest.mark.parametrize(
    "key",
    [
        "datensatz_unbekannt",
        "datensatz_mit_ressourcen_id",
        "ressource_unbekannt",
        "ressource_datensatzname",
        "ressource_nicht_im_datastore",
        "sql_unbekannt",
        "sql_join_mit_unbekannter",
        "sql_im_datastore_grossgeschrieben",
        "sql_cte",
    ],
)
def test_404_with_ckan_reason_quotes_it_and_claims_nothing_else(key):
    """Jeder aufgezeichnete 404 (ckan_nicht_gefunden.json). Bis hierher hiess
    jeder «Ressource nicht gefunden. Bitte ID/Name prüfen.» — auch für eine
    Ressource, die im Katalog steht, und für fest eingestellte IDs, an denen
    das Modell nichts zu prüfen hat. Ohne Rat des Tools kommt kein Rat."""
    exc = _recorded_error(key, "ckan_nicht_gefunden")
    reason = exc.response.json()["error"]["message"]

    assert handle_api_error(exc, "Test") == (
        f"Fehler bei Test: HTTP 404 von data.stadt-zuerich.ch: «{reason}». "
        "Eine Absage an genau diese Anfrage, keine Störung: "
        "Dieselbe Anfrage erneut zu senden, ändert nichts."
    )


def test_404_advice_is_the_callers():
    exc = _recorded_error("datensatz_unbekannt", "ckan_nicht_gefunden")

    result = handle_api_error(exc, "Test", not_found="Rat des Tools.")

    assert result.endswith("ändert nichts. Rat des Tools.")


@pytest.mark.parametrize(
    "content",
    [b"", b"<!doctype html><html><body>404</body></html>"],
    ids=["leer", "html"],
)
def test_404_without_ckan_reason_claims_nothing(content):
    """Ohne CKANs Umschlag ist offen, wer geantwortet hat. Dann kein Rat, auch
    nicht der des Tools: Er setzt voraus, dass CKAN die Anfrage gelesen hat."""
    request = httpx.Request("GET", "https://x.test")
    response = httpx.Response(404, content=content, request=request)
    exc = httpx.HTTPStatusError("404", request=request, response=response)

    assert handle_api_error(exc, "Test", not_found="Rat des Tools.") == (
        "Fehler bei Test: HTTP 404 von x.test, ohne Begründung der Quelle. Ob der Eintrag "
        "fehlt oder die Adresse des Dienstes nicht mehr stimmt, lässt sich aus der "
        "Antwort nicht ablesen."
    )


# ─── http_client.ckan_request unsuccessful response ──────────────────────────


@respx.mock
async def test_ckan_request_raises_on_unsuccessful_response():
    from zurich_opendata_mcp.http_client import ckan_request

    respx.get(f"{CKAN_API_URL}/package_show").mock(
        return_value=httpx.Response(200, json={"success": False, "error": {"message": "Not found"}})
    )

    with pytest.raises(RuntimeError, match="Not found"):
        await ckan_request("package_show", {"id": "x"})


# ─── clients/paris.paris_extract_text default ────────────────────────────────


def test_paris_extract_text_defaults():
    import xml.etree.ElementTree as ET

    from zurich_opendata_mcp.clients.paris import paris_extract_text

    assert paris_extract_text(None, "fallback") == "fallback"
    # Element present but empty → default.
    assert paris_extract_text(ET.Element("x"), "fallback") == "fallback"


# ─── server.main() CLI wiring ────────────────────────────────────────────────


def test_main_runs_stdio_by_default(monkeypatch):
    import zurich_opendata_mcp.server as srv

    calls: list[tuple] = []
    monkeypatch.setattr(srv.mcp, "run", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(sys, "argv", ["zurich-opendata-mcp"])

    srv.main()

    assert calls == [((), {})]


def test_main_runs_http_with_host_port_and_security(monkeypatch):
    import zurich_opendata_mcp.server as srv

    # An inherited allow-list would change which branch the security builder
    # takes, and with it the assertion below.
    monkeypatch.delenv("MCP_ALLOWED_HOSTS", raising=False)
    calls: list[tuple] = []
    monkeypatch.setattr(srv.mcp, "run", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(sys, "argv", ["zurich-opendata-mcp", "--http", "--port", "9001"])

    srv.main()

    # mcp 2.x: MCPServer.settings carries no host/port, so the bind travels as
    # run() kwargs instead of being assigned beforehand. Asserting the whole
    # call keeps them in one place — dropping any of them fails here.
    #
    # `host` in particular: without it the server binds loopback whatever
    # --host said, and the SDK derives its Host allow-list from the default it
    # then sees. `transport_security` is asserted separately because it is an
    # object, not a literal; see tests/test_transport_security.py for what it
    # contains.
    ((args, kwargs),) = calls
    assert args == ()
    assert kwargs["transport"] == "streamable-http"
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 9001
    assert set(kwargs) == {"transport", "host", "port", "transport_security"}
    assert "127.0.0.1:9001" in kwargs["transport_security"].allowed_hosts
