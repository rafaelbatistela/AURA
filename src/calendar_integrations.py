"""OAuth and calendar API helpers for the local AURA application."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer


GOOGLE_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
MICROSOFT_SCOPE = "offline_access https://graph.microsoft.com/Calendars.ReadWrite"
FLOWS: dict[str, dict] = {}
FLOW_LOCK = threading.RLock()


class CalendarError(ValueError):
    pass


def provider_configured(provider: str) -> bool:
    if provider == "google":
        return bool(os.environ.get("AURA_GOOGLE_CLIENT_ID", "").strip() and os.environ.get("AURA_GOOGLE_CLIENT_SECRET", "").strip())
    if provider == "microsoft":
        return bool(os.environ.get("AURA_MICROSOFT_CLIENT_ID", "").strip())
    return False


def _token_request(provider: str, fields: dict) -> dict:
    if provider == "google":
        url = "https://oauth2.googleapis.com/token"
    else:
        url = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode("ascii"), headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            details = json.loads(exc.read().decode("utf-8", "replace"))
            message = details.get("error_description") or details.get("error") or ""
        except Exception:
            message = ""
        raise CalendarError(f"O serviço de agenda recusou a autorização ({exc.code}). {message}".strip()) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise CalendarError("Não consegui acessar o serviço de autenticação da agenda.") from exc
    if not result.get("access_token"):
        raise CalendarError("O serviço não retornou um token de acesso.")
    return result


def _make_token(provider: str, response: dict, previous: dict | None = None) -> dict:
    previous = previous or {}
    return {
        "access_token": response["access_token"],
        "refresh_token": response.get("refresh_token") or previous.get("refresh_token", ""),
        "expires_at": int(time.time()) + int(response.get("expires_in", 3600)),
        "scope": response.get("scope", previous.get("scope", "")),
    }


def refresh_token(provider: str, token: dict) -> dict:
    refresh = token.get("refresh_token")
    if not refresh:
        raise CalendarError("A autorização expirou. Desconecte e conecte a agenda novamente.")
    fields = {"client_id": os.environ.get("AURA_GOOGLE_CLIENT_ID", "")} if provider == "google" else {"client_id": os.environ.get("AURA_MICROSOFT_CLIENT_ID", "")}
    fields.update({"grant_type": "refresh_token", "refresh_token": refresh})
    if provider == "google":
        fields["client_secret"] = os.environ.get("AURA_GOOGLE_CLIENT_SECRET", "")
    else:
        fields["scope"] = MICROSOFT_SCOPE
    return _make_token(provider, _token_request(provider, fields), token)


def _exchange_code(provider: str, flow: dict, code: str) -> dict:
    fields = {
        "client_id": flow["client_id"],
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": flow["redirect_uri"],
        "code_verifier": flow["verifier"],
    }
    if provider == "google":
        fields["client_secret"] = os.environ.get("AURA_GOOGLE_CLIENT_SECRET", "")
    else:
        fields["scope"] = MICROSOFT_SCOPE
    token = _make_token(provider, _token_request(provider, fields))
    if not token.get("refresh_token"):
        raise CalendarError("O serviço não concedeu acesso renovável. Remova a autorização da AURA na conta e tente conectar novamente.")
    return token


def _callback_html(message: str) -> bytes:
    return ("<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>AURA</title>"
            "<body style='font:16px system-ui;max-width:600px;margin:12vh auto;padding:24px'>"
            "<h1>" + message + "</h1><p>Você pode fechar esta página e voltar para a AURA.</p></body></html>").encode("utf-8")


class _CallbackServer(HTTPServer):
    allow_reuse_address = True


class _CallbackHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        state = query.get("state", [""])[0]
        with FLOW_LOCK:
            flow = FLOWS.get(state)
            if not flow or flow.get("status") != "pending" or flow.get("expires", 0) < time.time():
                flow = None
        if not flow:
            self._respond("Link de autorização inválido ou expirado.", 400)
            return
        if not hmac.compare_digest(state, flow["state"]):
            self._respond("A validação de segurança falhou.", 400)
            return
        error = query.get("error", [""])[0]
        if error:
            with FLOW_LOCK:
                flow["status"] = "error"
                flow["error"] = "A autorização foi cancelada ou recusada."
            self._respond("Autorização não concluída.", 400)
            return
        code = query.get("code", [""])[0]
        if not code:
            self._respond("O serviço não retornou um código de autorização.", 400)
            return
        try:
            token = _exchange_code(flow["provider"], flow, code)
            flow["save_token"](token)
            with FLOW_LOCK:
                flow["status"] = "connected"
                flow["error"] = ""
                flow["save_token"] = None
                flow["verifier"] = ""
            self._respond("Agenda conectada à AURA.")
        except Exception as exc:
            with FLOW_LOCK:
                flow["status"] = "error"
                flow["error"] = str(exc)[:500]
                flow["save_token"] = None
                flow["verifier"] = ""
            self._respond("Não foi possível conectar a agenda.", 500)

    def _respond(self, message: str, status=200):
        body = _callback_html(message)
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def begin_oauth(provider: str, session_token: str, client_id: str, save_token) -> dict:
    if provider not in ("google", "microsoft") or not client_id:
        raise CalendarError("A configuração OAuth desta agenda está incompleta.")
    if provider == "google" and not os.environ.get("AURA_GOOGLE_CLIENT_SECRET", "").strip():
        raise CalendarError("Configure AURA_GOOGLE_CLIENT_SECRET no arquivo .env.")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    server = _CallbackServer(("localhost", 0), _CallbackHandler)
    server.timeout = 600
    port = server.server_address[1]
    redirect_uri = f"http://localhost:{port}"
    now = int(time.time())
    with FLOW_LOCK:
        for old_state, old_flow in list(FLOWS.items()):
            if old_flow.get("expires", 0) < time.time() - 3600:
                FLOWS.pop(old_state, None)
        FLOWS[state] = {"state": state, "provider": provider, "verifier": verifier, "redirect_uri": redirect_uri,
                        "client_id": client_id, "session_token": session_token, "save_token": save_token,
                        "status": "pending", "error": "", "expires": now + 600}
    if provider == "google":
        url = "https://accounts.google.com/o/oauth2/v2/auth"
        params = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": GOOGLE_SCOPE,
                  "access_type": "offline", "prompt": "consent", "state": state, "code_challenge": challenge,
                  "code_challenge_method": "S256"}
    else:
        url = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
        params = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "response_mode": "query",
                  "scope": MICROSOFT_SCOPE, "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}

    def wait_for_callback():
        try:
            server.handle_request()
        finally:
            server.server_close()
            with FLOW_LOCK:
                flow = FLOWS.get(state)
                if flow and flow.get("status") == "pending":
                    flow["status"] = "error"
                    flow["error"] = "O tempo para conectar expirou. Tente novamente."
                if flow:
                    flow["save_token"] = None
                    flow["verifier"] = ""

    threading.Thread(target=wait_for_callback, name=f"AURA-{provider}-oauth", daemon=True).start()
    return {"state": state, "authorization_url": url + "?" + urllib.parse.urlencode(params)}


def oauth_status(state: str) -> dict:
    with FLOW_LOCK:
        for old_state, old_flow in list(FLOWS.items()):
            if old_flow.get("expires", 0) < time.time() - 600:
                FLOWS.pop(old_state, None)
        flow = FLOWS.get(state)
        if not flow:
            return {"status": "idle", "error": ""}
        if flow.get("status") == "pending" and flow.get("expires", 0) < time.time():
            flow["status"] = "error"
            flow["error"] = "O tempo para conectar expirou. Tente novamente."
        return {"status": flow.get("status", "idle"), "error": flow.get("error", "")}


def _request(provider: str, token: dict, url: str, method="GET", payload=None) -> tuple[dict, dict]:
    current = refresh_token(provider, token) if token.get("expires_at", 0) <= time.time() + 60 else token

    def perform(access_token):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Authorization": "Bearer " + access_token, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if provider == "microsoft":
            headers["Prefer"] = 'outlook.timezone="UTC", outlook.body-content-type="text"'
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise PermissionError("TOKEN_EXPIRED") from exc
            try:
                info = json.loads(exc.read().decode("utf-8", "replace"))
                message = info.get("error", {}).get("message", "") if isinstance(info.get("error"), dict) else ""
            except Exception:
                message = ""
            raise CalendarError(f"A API da agenda retornou erro {exc.code}. {message}".strip()) from exc
        except urllib.error.URLError as exc:
            raise CalendarError("Não consegui acessar o serviço de agenda.") from exc

    try:
        result = perform(current["access_token"])
    except PermissionError:
        current = refresh_token(provider, current)
        result = perform(current["access_token"])
    return result, current


def _iso(value: str) -> str:
    if not value:
        return ""
    if "T" not in value:
        return value
    return value if value.endswith("Z") or "+" in value[10:] or "-" in value[10:] else value + "Z"


def list_events(provider: str, token: dict, date_from: str, date_to: str) -> tuple[list[dict], dict]:
    start = datetime.fromisoformat(date_from + "T00:00:00").astimezone(timezone.utc).isoformat()
    end = datetime.fromisoformat(date_to + "T23:59:59").astimezone(timezone.utc).isoformat()
    if provider == "google":
        query = urllib.parse.urlencode({"timeMin": start, "timeMax": end, "singleEvents": "true", "orderBy": "startTime", "maxResults": "100"})
        url = "https://www.googleapis.com/calendar/v3/calendars/primary/events?" + query
    else:
        query = urllib.parse.urlencode({"startDateTime": start, "endDateTime": end, "$orderby": "start/dateTime", "$top": "100", "$select": "id,subject,body,location,start,end,isAllDay,webLink"})
        url = "https://graph.microsoft.com/v1.0/me/calendarView?" + query
    result, current = _request(provider, token, url)
    raw_events = result.get("items", []) if provider == "google" else result.get("value", [])
    events = []
    for item in raw_events:
        if provider == "google":
            start_obj, end_obj = item.get("start", {}), item.get("end", {})
            events.append({"id": item.get("id", ""), "title": item.get("summary", "(Sem título)"),
                           "description": item.get("description", ""), "location": item.get("location", ""),
                           "start": _iso(start_obj.get("dateTime") or start_obj.get("date", "")),
                           "end": _iso(end_obj.get("dateTime") or end_obj.get("date", "")),
                           "all_day": "date" in start_obj, "url": item.get("htmlLink", "")})
        else:
            start_obj, end_obj = item.get("start", {}), item.get("end", {})
            events.append({"id": item.get("id", ""), "title": item.get("subject", "(Sem título)"),
                           "description": item.get("body", {}).get("content", ""), "location": item.get("location", {}).get("displayName", ""),
                           "start": _iso(start_obj.get("dateTime", "")), "end": _iso(end_obj.get("dateTime", "")),
                           "all_day": bool(item.get("isAllDay")), "url": item.get("webLink", "")})
    return events, current


def _as_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt.astimezone(timezone.utc)


def save_event(provider: str, token: dict, event: dict, event_id="") -> tuple[dict, dict]:
    title = str(event.get("title", "")).strip()[:300]
    description = str(event.get("description", "")).strip()[:20000]
    start = _as_utc(str(event.get("start", "")))
    end = _as_utc(str(event.get("end", "")))
    if not title:
        raise CalendarError("Informe um título para o compromisso.")
    if end <= start:
        raise CalendarError("O horário de término precisa ser depois do início.")
    if provider == "google":
        payload = {"summary": title, "description": description,
                   "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()}}
        action = "PATCH" if event_id else "POST"
        suffix = "/" + urllib.parse.quote(event_id, safe="") if event_id else ""
        url = "https://www.googleapis.com/calendar/v3/calendars/primary/events" + suffix
    else:
        payload = {"subject": title, "body": {"contentType": "text", "content": description},
                   "start": {"dateTime": start.replace(tzinfo=None).isoformat(timespec="seconds"), "timeZone": "UTC"},
                   "end": {"dateTime": end.replace(tzinfo=None).isoformat(timespec="seconds"), "timeZone": "UTC"}}
        action = "PATCH" if event_id else "POST"
        suffix = "/" + urllib.parse.quote(event_id, safe="") if event_id else ""
        url = "https://graph.microsoft.com/v1.0/me/events" + suffix
    result, current = _request(provider, token, url, method=action, payload=payload)
    return result, current
