"""Mini AURA: offline, USB-friendly chat backed by llama.cpp."""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAYLOAD = ROOT / "payload"
DATA = ROOT / "data"
MODEL = PAYLOAD / "qwen2.5-1.5b.gguf"
SERVER_EXE = PAYLOAD / "engine" / "llama-server.exe"
UI_PORT = 8770
ENGINE_PORT = 8771
ENGINE_URL = f"http://127.0.0.1:{ENGINE_PORT}"
SETTINGS_FILE = DATA / "settings.json"
HISTORY_FILE = DATA / "history.json"
DEFAULT_PROMPT = "Você é a Mini AURA, assistente pessoal em português. Responda com clareza, educação e objetividade. Admita quando não souber. Você está offline e não pode pesquisar na internet."
LOCK = threading.Lock()
ENGINE: subprocess.Popen | None = None


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, value):
    DATA.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def settings():
    return read_json(SETTINGS_FILE, {"system_prompt": DEFAULT_PROMPT})


def engine_request(path: str, payload=None, timeout=240):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(ENGINE_URL + path, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[Mini AURA] " + fmt % args)

    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = min(int(self.headers.get("Content-Length", "0")), 1_000_000)
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        if self.path == "/api/state":
            self.send_json({"settings": settings(), "history": read_json(HISTORY_FILE, [])})
            return
        if self.path == "/":
            try:
                page = (ROOT / "index.html").read_bytes()
            except OSError:
                self.send_error(500, "Não encontrei index.html")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return
        self.send_error(404)

    def do_POST(self):
        try:
            data = self.body()
            if self.path == "/api/settings":
                prompt = str(data.get("system_prompt", DEFAULT_PROMPT)).strip()[:8000] or DEFAULT_PROMPT
                write_json(SETTINGS_FILE, {"system_prompt": prompt})
                self.send_json({"ok": True})
                return
            if self.path == "/api/clear":
                with LOCK:
                    write_json(HISTORY_FILE, [])
                self.send_json({"ok": True})
                return
            if self.path != "/api/chat":
                self.send_error(404)
                return
            message = str(data.get("message", "")).strip()[:8000]
            if not message:
                self.send_json({"error": "Digite uma mensagem."}, 400)
                return
            with LOCK:
                history = read_json(HISTORY_FILE, [])
                prior = history[-16:]
                messages = [{"role": "system", "content": settings().get("system_prompt", DEFAULT_PROMPT)}]
                messages.extend(prior)
                messages.append({"role": "user", "content": message})
                result = engine_request("/v1/chat/completions", {
                    "model": "qwen2.5-1.5b",
                    "messages": messages,
                    "temperature": 0.7,
                    "max_tokens": 400,
                    "stream": False,
                })
                answer = result["choices"][0]["message"]["content"].strip()
                history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": answer}])
                write_json(HISTORY_FILE, history[-200:])
            self.send_json({"answer": answer})
        except urllib.error.URLError as exc:
            self.send_json({"error": f"O modelo local não respondeu: {exc}"}, 502)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)


def start_engine():
    global ENGINE
    if not SERVER_EXE.is_file() or not MODEL.is_file():
        raise FileNotFoundError("Faltam os arquivos em mini-aura\\payload. Execute Preparar Mini AURA.bat primeiro.")
    DATA.mkdir(parents=True, exist_ok=True)
    log = (DATA / "motor.log").open("ab")
    command = [str(SERVER_EXE), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(ENGINE_PORT), "--ctx-size", "4096", "--threads", str(max(2, min(os.cpu_count() or 4, 8))), "--n-gpu-layers", "0"]
    ENGINE = subprocess.Popen(command, cwd=str(SERVER_EXE.parent), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(240):
        if ENGINE.poll() is not None:
            log.close()
            raise RuntimeError("O motor local parou ao abrir. Confira mini-aura\\data\\motor.log.")
        try:
            with urllib.request.urlopen(ENGINE_URL + "/health", timeout=2):
                log.close()
                return
        except Exception:
            time.sleep(1)
    ENGINE.terminate()
    log.close()
    raise TimeoutError("O modelo demorou demais para iniciar. Confira mini-aura\\data\\motor.log.")


def stop_engine():
    if ENGINE and ENGINE.poll() is None:
        ENGINE.terminate()
        try:
            ENGINE.wait(timeout=10)
        except subprocess.TimeoutExpired:
            ENGINE.kill()


if __name__ == "__main__":
    try:
        print("Iniciando o modelo offline. A primeira carga pode levar alguns minutos.", flush=True)
        start_engine()
        server = ThreadingHTTPServer(("127.0.0.1", UI_PORT), Handler)
        print(f"Mini AURA pronta em http://127.0.0.1:{UI_PORT} (Ctrl+C para encerrar).", flush=True)
        webbrowser.open(f"http://127.0.0.1:{UI_PORT}")
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_engine()
