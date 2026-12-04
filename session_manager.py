# session_manager.py
import os, threading, queue, json, time, uuid, datetime
import http.server
from config import SESSIONS_DIR

class SessionManager:
    def __init__(self, base_prompt):
        self.base_prompt = base_prompt
        self.sessions = {}
        self.current_id = None
        self._load_all()

    def _load_all(self):
        if not os.path.exists(SESSIONS_DIR): return
        for fname in os.listdir(SESSIONS_DIR):
            if fname.endswith(".json"):
                sid = fname[:-5]
                try:
                    with open(os.path.join(SESSIONS_DIR, fname), "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.sessions[sid] = {
                            "id": sid,
                            "title": data.get("title", "未命名"),
                            "messages": data.get("messages", []),
                            "updated": data.get("updated", time.time()),
                            "pinned": data.get("pinned", False),
                            "summary": data.get("summary", "") 
                        }
                except Exception: pass

        # ⭐️ 启动时自动选中"最近更新"的会话，避免重启后新建空会话而丢失上下文
        if self.sessions and not self.current_id:
            try:
                latest = max(self.sessions.items(), key=lambda kv: kv[1].get("updated", 0))
                self.current_id = latest[0]
            except Exception:
                self.current_id = next(iter(self.sessions))

    def create_new(self):
        sid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + str(uuid.uuid4())[:4]
        self.sessions[sid] = {
            "id": sid,
            "title": "新对话",
            "messages": [{"role": "system", "content": self.base_prompt}],
            "updated": time.time(),
            "pinned": False,
            "summary": ""
        }
        self.current_id = sid
        self.save(sid)
        return sid

    def get_current(self):
        if not self.current_id or self.current_id not in self.sessions:
            self.create_new()
        return self.sessions[self.current_id]

    def update_title(self, sid, new_title):
        if sid in self.sessions:
            self.sessions[sid]["title"] = new_title
            self.save(sid)

    def toggle_pin(self, sid):
        if sid in self.sessions:
            self.sessions[sid]["pinned"] = not self.sessions[sid].get("pinned", False)
            self.save(sid)
            return self.sessions[sid]["pinned"]
        return False

    def delete(self, sid):
        if sid not in self.sessions:
            return False
        del self.sessions[sid]
        fpath = os.path.join(SESSIONS_DIR, f"{sid}.json")
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass
        # 删掉的是当前会话 -> 切到最近的一条，没有就新建
        if self.current_id == sid:
            if self.sessions:
                self.current_id = max(
                    self.sessions.items(),
                    key=lambda kv: (bool(kv[1].get("pinned")),
                                    kv[1].get("updated", 0)),
                )[0]
            else:
                self.current_id = None
                self.create_new()
        return True

    def save(self, sid):
        if sid not in self.sessions: return
        self.sessions[sid]["updated"] = time.time()
        with open(os.path.join(SESSIONS_DIR, f"{sid}.json"), "w", encoding="utf-8") as f:
            json.dump(self.sessions[sid], f, ensure_ascii=False, indent=2)

class InboxWatcher:
    def __init__(self, path, on_message, interval=0.5):
        self.path, self.on_message, self.interval = path, on_message, interval
        self._stop = threading.Event()
        if not os.path.exists(path):
            try: open(path, "w", encoding="utf-8").close()
            except Exception: pass
    def start(self): threading.Thread(target=self._loop, daemon=True).start()
    def stop(self): self._stop.set()
    def _loop(self):
        while not self._stop.is_set():
            try:
                if os.path.exists(self.path):
                    content = open(self.path, "r", encoding="utf-8").read().strip()
                    if content:
                        open(self.path, "w", encoding="utf-8").close()
                        self.on_message(content, "file")
            except Exception: pass
            self._stop.wait(self.interval)

def make_http_handler(app):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path.rstrip("/") != "/send": return self.send_error(404)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                app.on_external_message(str(data.get("text", "")).strip(), "http")
                self.send_response(200); self.end_headers()
            except Exception: self.send_error(400)
        def log_message(self, *a): pass
    return Handler