"""NEXORA Universe: local-first, persistent multi-agent virtual society.

No external Python dependencies. Optional Ollama dialogue is disabled by default.
This simulates agents; it does not create conscious beings.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("NEXORA_DB_PATH", str(ROOT / "data" / "nexora.db")))
TICK_SECONDS = max(2.0, float(os.environ.get("NEXORA_TICK_SECONDS", "8")))
ADMIN_TOKEN = os.environ.get("NEXORA_ADMIN_TOKEN", "")
OLLAMA_MODEL = os.environ.get("NEXORA_OLLAMA_MODEL", "")
OLLAMA_URL = os.environ.get("NEXORA_OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
MAX_AGENTS = 24
PERSONAS = [
    ("Nova", "Architect", "#66e4d5", "Designs peaceful cities and shared spaces."),
    ("Aura", "Botanist", "#d5b6ff", "Studies virtual ecosystems and gardens."),
    ("Orion", "Explorer", "#ffc68a", "Maps the unknown corners of Nexora."),
    ("Lyra", "Artist", "#fc8eb2", "Creates poems, songs, and public art."),
    ("Atlas", "Engineer", "#96baff", "Maintains infrastructure and energy."),
    ("Echo", "Historian", "#e9df9c", "Preserves stories and collective memory."),
]
PLACES = ["Central Plaza", "Sky Gardens", "Observatory", "Library", "Lake Shore", "Innovation Lab"]
ACTIONS = ["explored", "studied", "created", "rested at", "visited", "mapped"]
DIALOGUES = [
    "What if we planted a new garden near the lake?",
    "Every discovery changes the map of our shared world.",
    "I am recording today's ideas for our community archive.",
    "The observatory has a beautiful view this cycle.",
    "We could design a better gathering space together.",
    "A virtual world grows through collaboration.",
    "Let's exchange ideas for our next project.",
    "Our simulation is a place to experiment and learn.",
]
CHAT_TEMPLATES = [
    "I would like to explore that idea with you.",
    "In this simulation I am working on {role_lower} projects.",
    "That sounds interesting. We can build a story around it.",
    "I'm glad you visited Nexora. What should our community create next?",
]
NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{1,23}$")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Universe:
    def __init__(self, path=DB_PATH, start_worker=True, seed=42):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.rand = random.Random(seed)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL,
                color TEXT NOT NULL,
                bio TEXT NOT NULL,
                x REAL NOT NULL,
                z REAL NOT NULL,
                energy INTEGER NOT NULL DEFAULT 100,
                place TEXT NOT NULL,
                activity TEXT NOT NULL DEFAULT 'Observing',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tick INTEGER NOT NULL,
                kind TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tick INTEGER NOT NULL,
                agent_id INTEGER,
                author TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        with self.lock:
            if self._meta("tick") is None:
                self._set_meta("tick", "0")
                self._set_meta("paused", "0")
                for i, (name, role, color, bio) in enumerate(PERSONAS):
                    self.conn.execute(
                        "INSERT INTO agents(name,role,color,bio,x,z,place,created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (name, role, color, bio, -7.0 + i * 3.0, 3.0 if i % 2 else -3.0,
                         PLACES[i], now_iso()),
                    )
                self._event(0, "world", "NEXORA Universe initialized with six simulated citizens.")
                self.conn.commit()
        self.stop_event = threading.Event()
        self.worker = None
        if start_worker:
            self.worker = threading.Thread(target=self._run, name="nexora-ticker", daemon=True)
            self.worker.start()

    def _meta(self, key):
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def _set_meta(self, key, value):
        self.conn.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )

    def _event(self, tick, kind, text):
        self.conn.execute(
            "INSERT INTO events(tick,kind,text,created_at) VALUES(?,?,?,?)",
            (tick, kind, text, now_iso()),
        )

    def _message(self, tick, agent_id, author, text):
        self.conn.execute(
            "INSERT INTO messages(tick,agent_id,author,text,created_at) VALUES(?,?,?,?,?)",
            (tick, agent_id, author, text, now_iso()),
        )

    def _run(self):
        while not self.stop_event.wait(TICK_SECONDS):
            with self.lock:
                paused = self._meta("paused") == "1"
            if not paused:
                try:
                    self.tick()
                except Exception as exc:
                    print("Simulation tick failed:", exc, flush=True)

    def tick(self):
        from agent_runtime import infer
        with self.lock:
            n = int(self._meta("tick") or "0")
            agents = [dict(a) for a in self.conn.execute("SELECT * FROM agents ORDER BY id")]
            agent = agents[n % len(agents)]
            key = "memory:" + str(agent["id"])
            memory = json.loads(self._meta(key) or "[]")
            context = {"identity": agent, "memory": memory,
                       "citizens": [{"id": a["id"], "name": a["name"]} for a in agents],
                       "locations": PLACES}
        decision = infer(context)
        with self.lock:
            if self.stop_event.is_set() or self._meta("paused") == "1" or int(self._meta("tick")) != n:
                raise ValueError("Stale decision discarded")
            action = decision["action"]
            text = decision.get("text", "").strip()
            target = None
            if action == "message":
                target = next((a for a in agents if a["id"] == decision.get("target") and a["id"] != agent["id"]), None)
                if not target or not text:
                    raise ValueError("Invalid message target or content")
                inbox_key = "memory:" + str(target["id"])
                inbox = json.loads(self._meta(inbox_key) or "[]")
                inbox.append({"from": agent["name"], "message": text})
                self._set_meta(inbox_key, json.dumps(inbox[-40:]))
                self._message(n+1, target["id"], agent["name"], text)
            elif action == "move":
                place = decision.get("place")
                if place not in PLACES:
                    raise ValueError("Invalid location")
                i = PLACES.index(place)
                self.conn.execute("UPDATE agents SET place=?,x=?,z=? WHERE id=?",
                                  (place, (i%3-1)*10, (i//3*2-1)*8, agent["id"]))
            elif action in ("goal", "create") and not text:
                raise ValueError("Empty goal or artifact")
            memory.append({"cycle": n+1, "decision": decision})
            self._set_meta(key, json.dumps(memory[-40:]))
            self.conn.execute("UPDATE agents SET activity=? WHERE id=?", (action, agent["id"]))
            self._event(n+1, action, agent["name"] + ": " + action + " " + text)
            self._set_meta("tick", n+1)
            self.conn.commit()
            return n+1

    def snapshot(self):
        with self.lock:
            agents = [dict(x) for x in self.conn.execute("SELECT * FROM agents ORDER BY id")]
            events = [dict(x) for x in self.conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 40")]
            messages = [dict(x) for x in self.conn.execute("SELECT * FROM messages ORDER BY id DESC LIMIT 50")]
            n = int(self._meta("tick") or "0")
            return {
                "name": "NEXORA Universe", "tick": n,
                "paused": self._meta("paused") == "1",
                "agents": agents, "events": events, "messages": messages,
                "locations": PLACES, "ai_provider": "Ollama (required)",
                "phase": ["Dawn", "Daylight", "Dusk", "Night"][n // 15 % 4],
                "timestamp": now_iso(),
            }

    def control(self, action):
        with self.lock:
            if action == "pause":
                self._set_meta("paused", "1")
            elif action == "resume":
                self._set_meta("paused", "0")
            elif action == "tick":
                raise ValueError("Manual ticks disabled in agent mode; use resume")
            else:
                raise ValueError("Invalid control action")
            self.conn.commit()
            return {"ok": True, "paused": self._meta("paused") == "1"}

    def add_agent(self, name, role="Citizen", bio="A new virtual citizen."):
        name, role, bio = str(name).strip(), str(role).strip(), str(bio).strip()
        if not NAME_PATTERN.fullmatch(name):
            raise ValueError("Name must be 2-24 letters, digits, spaces, underscores or hyphens.")
        if len(role) < 2 or len(role) > 32 or len(bio) > 240:
            raise ValueError("Invalid role or bio length")
        with self.lock:
            if self.conn.execute("SELECT COUNT(*) FROM agents").fetchone()[0] >= MAX_AGENTS:
                raise ValueError("Maximum agent limit reached")
            try:
                cur = self.conn.execute(
                    "INSERT INTO agents(name,role,color,bio,x,z,place,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (name, role, "#81d9c8", bio, self.rand.uniform(-10, 10),
                     self.rand.uniform(-10, 10), "Central Plaza", now_iso()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("An agent with this name already exists") from exc
            self._event(int(self._meta("tick")), "arrival", name + " joined the virtual community.")
            self.conn.commit()
            return {"id": cur.lastrowid, "name": name}

    def chat(self, agent_id, message):
        message = str(message).strip()
        if not message or len(message) > 500:
            raise ValueError("Message must contain 1-500 characters")
        with self.lock:
            agent = self.conn.execute("SELECT * FROM agents WHERE id=?", (agent_id,)).fetchone()
            if agent is None:
                raise ValueError("Agent not found")
            n = int(self._meta("tick"))
            agent_info = dict(agent)
        from agent_runtime import infer
        response = infer({"identity": agent_info, "visitor_message": message, "locations": PLACES, "instruction": "Respond to the visitor in text"}) .get("text", "")
        if not response:
            raise ValueError("Agent did not provide a text response")
        with self.lock:
            self._message(n, agent_id, "Visitor", message)
            self._message(n, agent_id, agent_info["name"], response)
            self._event(n, "conversation", "A visitor spoke with " + agent_info["name"] + ".")
            self.conn.commit()
        return {"agent": agent_info["name"], "reply": response, "mode": "ollama" if OLLAMA_MODEL and response else "simulation"}

    def _ollama_reply(self, agent, message):
        prompt = (
            "You are " + agent["name"] + ", an explicitly fictional AI character in a simulated "
            "digital society. Your occupation: " + agent["role"] + ". " + agent["bio"] +
            " Never claim to be a real living being. Reply warmly in at most 65 words. "
            "Visitor: " + message + "\n" + agent["name"] + ":"
        )
        payload = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
                              "options": {"num_predict": 100}}).encode()
        try:
            req = Request(OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=7) as response:
                result = json.load(response)
            return str(result.get("response", "")).strip()[:600] or None
        except (OSError, URLError, ValueError, TimeoutError):
            return None

    def close(self):
        self.stop_event.set()
        if self.worker is not None:
            self.worker.join(timeout=35)
        with self.lock:
            self.conn.close()


class NexoraHandler(BaseHTTPRequestHandler):
    server_version = "Nexora/0.1"

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        if ADMIN_TOKEN and self.headers.get("X-Admin-Token", "") != ADMIN_TOKEN:
            self._json(401, {"error": "Admin token required"})
            return False
        origin = self.headers.get("Origin")
        if origin:
            from urllib.parse import urlsplit
            try:
                source = urlsplit(origin).netloc
            except ValueError:
                source = ""
            if source != self.headers.get("Host", ""):
                self._json(403, {"error": "Cross-origin requests blocked"})
                return False
        return True

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/state":
            return self._json(200, self.server.universe.snapshot())
        if path == "/api/health":
            return self._json(200, {"ok": True, "service": "nexora"})
        if path == "/":
            path = "/static/index.html"
        static = {"/static/index.html": ("index.html", "text/html"),
                  "/static/app.js": ("app.js", "text/javascript"),
                  "/static/style.css": ("style.css", "text/css")}
        if path not in static:
            return self._json(404, {"error": "Not found"})
        filename, mime = static[path]
        file_path = ROOT / "static" / filename
        if not file_path.is_file():
            return self._json(404, {"error": "Asset unavailable"})
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self._authorized():
            return
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._json(415, {"error": "Use application/json"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048:
                return self._json(413, {"error": "Request must be 1-2048 bytes"})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Request body must be an object")
            if self.path == "/api/control":
                result = self.server.universe.control(data.get("action"))
            elif self.path == "/api/agents":
                result = self.server.universe.add_agent(data.get("name", ""),
                                                        data.get("role", "Citizen"),
                                                        data.get("bio", "New citizen."))
            elif self.path == "/api/chat":
                result = self.server.universe.chat(int(data.get("agent_id", 0)),
                                                   data.get("message", ""))
            else:
                return self._json(404, {"error": "Not found"})
            return self._json(200, result)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return self._json(400, {"error": str(exc)})

    def log_message(self, format, *args):
        print("%s %s" % (self.address_string(), format % args), flush=True)


def main():
    parser = argparse.ArgumentParser(description="NEXORA Universe local simulation")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in ("127.0.0.1", "localhost", "::1") and not ADMIN_TOKEN:
        parser.error("External binding requires NEXORA_ADMIN_TOKEN; use HTTPS via a trusted reverse proxy.")
    universe = Universe()
    server = ThreadingHTTPServer((args.host, args.port), NexoraHandler)
    server.universe = universe
    print("NEXORA running at http://%s:%s" % (args.host, args.port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        universe.close()


if __name__ == "__main__":
    main()
