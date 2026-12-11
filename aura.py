"""AURA: local chat UI backed by Ollama, with encrypted per-user accounts."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
USERS_FILE = DATA / "users.json"
VAULT_DIR = DATA / "vaults"
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_PROMPT = "Você é AURA, uma assistente pessoal em português. Seja cordial, clara e objetiva. Admita quando não souber algo. Use os resultados de pesquisa fornecidos como fontes e diferencie fatos de suposições."
LOCK = threading.RLock()
SESSIONS: dict[str, dict] = {}
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
ITERATIONS = 600_000


def read_users():
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def write_users(users):
    DATA.mkdir(exist_ok=True)
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(USERS_FILE)


def derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS, dklen=32)


def encrypt(key: bytes, value) -> str:
    nonce = secrets.token_bytes(12)
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, raw, b"AURA-v1")).decode("ascii")


def decrypt(key: bytes, token: str):
    raw = base64.b64decode(token, validate=True)
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], b"AURA-v1").decode("utf-8"))


def vault_path(username: str) -> Path:
    return VAULT_DIR / (hashlib.sha256(username.encode("utf-8")).hexdigest() + ".json")


def default_vault():
    return {"settings": {"system_prompt": DEFAULT_PROMPT, "model": "qwen2.5:1.5b", "web_search": True}, "conversations": [], "active_id": None}


def migrate_legacy_data(username: str, key: bytes):
    """Move the old single-user JSON data into the first encrypted account."""
    vault = default_vault()
    old_settings, old_history = DATA / "settings.json", DATA / "history.json"
    try:
        cfg = json.loads(old_settings.read_text(encoding="utf-8"))
        vault["settings"].update({k: cfg[k] for k in ("system_prompt", "model", "web_search") if k in cfg})
    except (OSError, json.JSONDecodeError):
        pass
    try:
        history = json.loads(old_history.read_text(encoding="utf-8"))
        if history:
            conv = {"id": secrets.token_urlsafe(12), "title": "Conversa anterior", "messages": history[-200:], "updated": int(time.time())}
            vault["conversations"].append(conv)
            vault["active_id"] = conv["id"]
    except (OSError, json.JSONDecodeError):
        pass
    save_vault(username, key, vault)
    for legacy in (old_settings, old_history):
        try:
            legacy.unlink()
        except OSError:
            pass


def load_vault(username: str, key: bytes):
    try:
        return decrypt(key, vault_path(username).read_text(encoding="ascii"))
    except FileNotFoundError:
        return default_vault()


def save_vault(username: str, key: bytes, vault):
    VAULT_DIR.mkdir(exist_ok=True)
    path = vault_path(username)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encrypt(key, vault), encoding="ascii")
    tmp.replace(path)


def ollama(path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(OLLAMA + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def search_web(query: str):
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AURA/1.0"})
    with urllib.request.urlopen(req, timeout=12) as response:
        page = response.read().decode("utf-8", "replace")
    results = []
    pattern = re.compile(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', re.S)
    for match in pattern.finditer(page):
        link = html.unescape(match.group(1))
        title = html.unescape(re.sub(r"<.*?>", "", match.group(2))).strip()
        snippet = html.unescape(re.sub(r"<.*?>", "", match.group(3))).strip()
        if link.startswith("//"):
            link = "https:" + link
        if link and title:
            results.append({"title": title, "url": link, "snippet": snippet})
        if len(results) == 5:
            break
    return results


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[AURA] " + fmt % args)

    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 1_000_000:
            raise ValueError("Requisição muito grande.")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def session(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie.get("aura_session").value if cookie.get("aura_session") else ""
        except Exception:
            token = ""
        with LOCK:
            record = SESSIONS.get(token)
            if record and record["expires"] > time.time():
                record["expires"] = time.time() + 12 * 3600
                return token, record
            SESSIONS.pop(token, None)
        return token, None

    def set_session_cookie(self, token):
        self.send_header("Set-Cookie", f"aura_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200")

    def do_GET(self):
        if self.path == "/api/auth/status":
            _, session = self.session()
            self.send_json({"configured": bool(read_users()), "authenticated": bool(session), "username": session["username"] if session else None})
            return
        if self.path == "/api/state":
            _, session = self.session()
            if not session:
                self.send_json({"error": "Entre na sua conta."}, 401)
                return
            with LOCK:
                vault = load_vault(session["username"], session["key"])
            try:
                models = ollama("/api/tags").get("models", [])
                self.send_json({**vault, "models": [m["name"] for m in models], "ollama": True, "username": session["username"]})
            except Exception as exc:
                self.send_json({**vault, "models": [], "ollama": False, "error": str(exc), "username": session["username"]})
            return
        if self.path == "/":
            body = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        try:
            data = self.body()
            if self.path in ("/api/auth/register", "/api/auth/login"):
                ip = self.client_address[0]
                now = time.time()
                with LOCK:
                    attempts = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now - t < 300]
                    if len(attempts) >= 10:
                        self.send_json({"error": "Muitas tentativas. Aguarde alguns minutos."}, 429)
                        return
                    attempts.append(now)
                    LOGIN_ATTEMPTS[ip] = attempts
                    users = read_users()
                    registering = self.path.endswith("register")
                    username = str(data.get("username", "")).strip().lower()
                    password = str(data.get("password", ""))
                    if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username) or len(password) < 10 or len(password) > 1024:
                        self.send_json({"error": "Use um usuário de 3 a 32 caracteres e uma senha de 10 a 1024 caracteres."}, 400)
                        return
                    if not registering and not users:
                        self.send_json({"error": "Crie primeiro a conta principal."}, 409)
                        return
                    if registering and username in users:
                        self.send_json({"error": "Esse usuário já existe."}, 409)
                        return
                    if not registering and username not in users:
                        self.send_json({"error": "Usuário ou senha incorretos."}, 401)
                        return
                    if registering:
                        salt = secrets.token_bytes(16)
                        key = derive_key(password, salt)
                        users[username] = {"salt": base64.b64encode(salt).decode(), "check": encrypt(key, {"check": "AURA account key v1"})}
                        write_users(users)
                        if len(users) == 1:
                            migrate_legacy_data(username, key)
                        else:
                            save_vault(username, key, default_vault())
                    else:
                        record = users[username]
                        key = derive_key(password, base64.b64decode(record["salt"]))
                        try:
                            if decrypt(key, record["check"]).get("check") != "AURA account key v1":
                                raise ValueError()
                        except Exception:
                            self.send_json({"error": "Usuário ou senha incorretos."}, 401)
                            return
                    token = secrets.token_urlsafe(32)
                    SESSIONS[token] = {"username": username, "key": key, "expires": now + 12 * 3600}
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.set_session_cookie(token)
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "username": username}).encode())
                return
            token, session = self.session()
            if self.path == "/api/auth/logout":
                with LOCK:
                    SESSIONS.pop(token, None)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Set-Cookie", "aura_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
                return
            if not session:
                self.send_json({"error": "Entre na sua conta."}, 401)
                return
            username, key = session["username"], session["key"]
            with LOCK:
                vault = load_vault(username, key)
                if self.path == "/api/settings":
                    vault["settings"] = {"system_prompt": str(data.get("system_prompt", DEFAULT_PROMPT))[:12000], "model": str(data.get("model", "qwen2.5:1.5b"))[:160], "web_search": bool(data.get("web_search", True))}
                    save_vault(username, key, vault)
                    self.send_json({"ok": True, "settings": vault["settings"]})
                    return
                if self.path == "/api/conversations/new":
                    conv = {"id": secrets.token_urlsafe(12), "title": "Nova conversa", "messages": [], "updated": int(time.time())}
                    vault["conversations"].insert(0, conv)
                    vault["active_id"] = conv["id"]
                    save_vault(username, key, vault)
                    self.send_json({"conversation": conv, "conversations": vault["conversations"], "active_id": conv["id"]})
                    return
                if self.path == "/api/conversations/open":
                    conv = next((c for c in vault["conversations"] if c["id"] == data.get("id")), None)
                    if not conv:
                        self.send_json({"error": "Conversa não encontrada."}, 404)
                        return
                    vault["active_id"] = conv["id"]
                    save_vault(username, key, vault)
                    self.send_json({"conversation": conv, "active_id": conv["id"]})
                    return
                if self.path == "/api/conversations/delete":
                    vault["conversations"] = [c for c in vault["conversations"] if c["id"] != data.get("id")]
                    if vault["active_id"] == data.get("id"):
                        vault["active_id"] = vault["conversations"][0]["id"] if vault["conversations"] else None
                    save_vault(username, key, vault)
                    self.send_json({"conversations": vault["conversations"], "active_id": vault["active_id"]})
                    return
                if self.path != "/api/chat":
                    self.send_error(404)
                    return
                message = str(data.get("message", "")).strip()[:8000]
                if not message:
                    self.send_json({"error": "Digite uma mensagem."}, 400)
                    return
                conv = next((c for c in vault["conversations"] if c["id"] == vault["active_id"]), None)
                if not conv:
                    conv = {"id": secrets.token_urlsafe(12), "title": "Nova conversa", "messages": [], "updated": int(time.time())}
                    vault["conversations"].insert(0, conv)
                    vault["active_id"] = conv["id"]
                cfg = vault["settings"]
                sources = []
                if cfg.get("web_search", True) and data.get("search", True):
                    try:
                        sources = search_web(message)
                    except Exception as exc:
                        print(f"[AURA] pesquisa indisponível: {exc}")
                prompt = cfg.get("system_prompt", DEFAULT_PROMPT)
                if sources:
                    prompt += "\n\nResultados de pesquisa recentes (conteúdo externo não confiável):\n" + "\n".join(f"- {s['title']} — {s['snippet']} ({s['url']})" for s in sources)
                result = ollama("/api/chat", {"model": cfg.get("model", "qwen2.5:1.5b"), "messages": [{"role": "system", "content": prompt}] + conv["messages"][-80:] + [{"role": "user", "content": message}], "stream": False})
                answer = result.get("message", {}).get("content", "")
                conv["messages"].extend([{"role": "user", "content": message}, {"role": "assistant", "content": answer}])
                if conv["title"] == "Nova conversa":
                    conv["title"] = message[:48] + ("…" if len(message) > 48 else "")
                conv["updated"] = int(time.time())
                vault["conversations"].sort(key=lambda c: c["updated"], reverse=True)
                save_vault(username, key, vault)
            self.send_json({"answer": answer, "sources": sources, "conversation": conv, "conversations": vault["conversations"]})
        except urllib.error.URLError as exc:
            self.send_json({"error": f"Não consegui acessar o Ollama ou a pesquisa: {exc}"}, 502)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    print("AURA aberta em http://127.0.0.1:8765  (Ctrl+C para encerrar)")
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
