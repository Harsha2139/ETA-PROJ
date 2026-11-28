"""Groundwater app server (Python standard library only, no pip install needed).
Storage: Supabase (online Postgres) when SUPABASE_URL + SUPABASE_SERVICE_KEY are set, otherwise a local SQLite file.
Run:  py server.py        ->  http://localhost:8000
Serves the website and stores each visitor's dataset, thresholds and prediction history on the server."""
import json, os, re, sqlite3, threading, time, urllib.request, urllib.error, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.abspath(__file__))
STORE = os.environ.get("DATA_DIR", os.path.join(ROOT, "storage"))
PORT = int(os.environ.get("PORT", "8000"))
MAX_BYTES = int(os.environ.get("MAX_MB", "40")) * 1024 * 1024
KEYS = ("dataset", "th", "hist")
SID = re.compile(r"^[a-f0-9]{32}$")
LOCK = threading.Lock()
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript", ".json": "application/json", ".txt": "text/plain"}
SB_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SB_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()

class SQLiteStore:
    name = "sqlite"
    def __init__(self):
        os.makedirs(STORE, exist_ok=True)
        self.path = os.environ.get("DB_PATH", os.path.join(STORE, "groundwater.db"))
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS state(sid TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY(sid, key))")
        self.db.commit()
        self.migrate_old_json()
    def where(self): return self.path
    def migrate_old_json(self):
        """One-time import of the older per-session .json files into the database."""
        for fn in os.listdir(STORE):
            if not re.match(r"^[a-f0-9]{32}\.json$", fn): continue
            full = os.path.join(STORE, fn)
            try:
                with open(full, encoding="utf-8") as f: st = json.load(f)
                for k in KEYS:
                    if k in st: self.db.execute("INSERT OR IGNORE INTO state VALUES(?,?,?,?)", (fn[:-5], k, json.dumps(st[k]), time.time()))
                self.db.commit(); os.replace(full, full + ".migrated")
            except (OSError, ValueError): pass
    def read_state(self, sid):
        with LOCK: rows = self.db.execute("SELECT key, value FROM state WHERE sid=?", (sid,)).fetchall()
        return {k: json.loads(v) for k, v in rows}
    def put_key(self, sid, key, val):
        with LOCK:
            self.db.execute("INSERT INTO state(sid,key,value,updated) VALUES(?,?,?,?) ON CONFLICT(sid,key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                            (sid, key, json.dumps(val), time.time()))
            self.db.commit()
    def del_key(self, sid, key):
        with LOCK: self.db.execute("DELETE FROM state WHERE sid=? AND key=?", (sid, key)); self.db.commit()
    def health(self):
        with LOCK: return {"db": "sqlite", "rows": self.db.execute("SELECT COUNT(*) FROM state").fetchone()[0]}

class SupabaseStore:
    """Supabase (hosted Postgres) through its REST API, using only the standard library.
    The secret key stays on the server (environment variable) and is never sent to the browser."""
    name = "supabase"
    def __init__(self, url, key):
        self.base = url + "/rest/v1/state"
        self.h = {"apikey": key, "Content-Type": "application/json"}
        if key.startswith("eyJ"): self.h["Authorization"] = "Bearer " + key   # legacy JWT keys; new sb_secret_ keys use apikey only
    def where(self): return urllib.parse.urlparse(SB_URL).netloc
    def call(self, method, query="", body=None, extra=None):
        h = dict(self.h); h.update(extra or {})
        req = urllib.request.Request(self.base + query, data=None if body is None else json.dumps(body).encode(), method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=30) as r: raw = r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError("Supabase error %s: %s" % (e.code, e.read()[:200].decode("utf-8", "replace")))
        except urllib.error.URLError as e:
            raise RuntimeError("Cannot reach Supabase: %s" % e.reason)
        return json.loads(raw) if raw else None
    def read_state(self, sid):
        rows = self.call("GET", "?select=key,value&sid=eq." + sid) or []
        return {r["key"]: r["value"] for r in rows}
    def put_key(self, sid, key, val):
        self.call("POST", "?on_conflict=sid,key", [{"sid": sid, "key": key, "value": val, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}],
                  {"Prefer": "resolution=merge-duplicates,return=minimal"})
    def del_key(self, sid, key):
        self.call("DELETE", "?sid=eq.%s&key=eq.%s" % (sid, key), extra={"Prefer": "return=minimal"})
    def health(self):
        self.call("GET", "?select=sid&limit=1")
        return {"db": "supabase", "connected": True}

STORE_DB = SupabaseStore(SB_URL, SB_KEY) if SB_URL and SB_KEY else SQLiteStore()

def valid(key, v):
    if key == "dataset":
        return isinstance(v, dict) and isinstance(v.get("districts"), list) and isinstance(v.get("data"), list) and len(v["data"]) <= 500000
    if key == "th":
        return isinstance(v, dict) and all(isinstance(v.get(k), (int, float)) for k in ("w", "c"))
    return isinstance(v, list) and len(v) <= 2000

class Handler(BaseHTTPRequestHandler):
    server_version = "GroundwaterServer/1.0"

    def send(self, code, body=b"", ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def sid(self):
        s = self.headers.get("X-Session", "")
        return s if SID.match(s) else None

    def key(self):
        k = self.path[len("/api/"):]
        return k if k in KEYS else None

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/ping": return self.send(200, {"ok": True})
        if p == "/api/health":
            try: return self.send(200, dict(ok=True, **STORE_DB.health()))
            except Exception as e: return self.send(502, {"ok": False, "db": STORE_DB.name, "error": str(e)})
        if p == "/api/state":
            sid = self.sid()
            if not sid: return self.send(400, {"error": "bad session"})
            try: return self.send(200, STORE_DB.read_state(sid))
            except Exception as e: return self.send(502, {"error": str(e)})
        name = "index.html" if p == "/" else p.lstrip("/")
        if not (name == "index.html" or name.startswith(("css/", "js/"))): return self.send(404, b"Not found", "text/plain")
        full = os.path.realpath(os.path.join(ROOT, name))
        okdirs = (os.path.join(ROOT, "css") + os.sep, os.path.join(ROOT, "js") + os.sep)
        if not (full == os.path.join(ROOT, "index.html") or full.startswith(okdirs)) or not os.path.isfile(full): return self.send(404, b"Not found", "text/plain")
        with open(full, "rb") as f: self.send(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def do_PUT(self):
        sid, key = self.sid(), self.key()
        if not sid or not key: return self.send(400, {"error": "bad request"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BYTES: return self.send(413, {"error": "too large"})
        try: val = json.loads(self.rfile.read(n))
        except ValueError: return self.send(400, {"error": "bad json"})
        if not valid(key, val): return self.send(422, {"error": "invalid data"})
        try: STORE_DB.put_key(sid, key, val)
        except Exception as e: return self.send(502, {"error": str(e)})
        self.send(200, {"ok": True})

    def do_DELETE(self):
        sid, key = self.sid(), self.key()
        if not sid or not key: return self.send(400, {"error": "bad request"})
        try: STORE_DB.del_key(sid, key)
        except Exception as e: return self.send(502, {"error": str(e)})
        self.send(200, {"ok": True})

    def log_message(self, fmt, *a): pass

if __name__ == "__main__":
    print(f"Groundwater app running at http://localhost:{PORT}  (database: {STORE_DB.name} @ {STORE_DB.where()})  Ctrl+C to stop")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
