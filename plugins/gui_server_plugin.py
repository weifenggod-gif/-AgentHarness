import os
import io
import json
import sys
import time
import threading
import subprocess
import webbrowser
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, send_from_directory, request, jsonify

# ⭐️ 改用 Werkzeug 的 WSGI 服务器直接绑定 socket。
# 好处：绑定 0.0.0.0 不需要管理员权限，也不需要 netsh urlacl 授权。
from werkzeug.serving import make_server


class WebServer:
    def __init__(self, ctx):
        self.ctx = ctx
        # ⭐️ session 被禁用时降级，不让 Web 服务整个挂掉
        self.sm = ctx.inject("session") if ctx.has("session") else None
        self.busy = False
        self.stop_flag = False

        self.event_queue = []

        # ---- 监听参数（来自 config.json，不再硬编码）----
        try:
            cfg = ctx.inject("config") or {}
        except Exception:
            cfg = {}
        self.host = str(cfg.get("http_host", "127.0.0.1") or "127.0.0.1").strip()
        self.port = int(cfg.get("http_port", 8765) or 8765)

        # 0.0.0.0 / + / * 视为“对局域网广播”，需要 http.sys URLACL 授权
        self.wildcard = self.host in ("0.0.0.0", "+", "*")
        if self.wildcard:
            self.host = "0.0.0.0"      # werkzeug 用真实地址绑定
            self.prefix = "http://0.0.0.0:%d/" % self.port
            self.browser_url = "http://127.0.0.1:%d" % self.port
        else:
            self.prefix = "http://%s:%d/" % (self.host, self.port)
            self.browser_url = "http://%s:%d" % (self.host, self.port)

        # ⭐️ 是否自动弹出浏览器。默认 False：
        #    有原生窗口时只开桌面窗口，Web 服务静默在后台提供局域网访问。
        self.auto_open_browser = bool(cfg.get("auto_open_browser", False))

        self._srv = None            # werkzeug 服务器实例
        self._srv_thread = None
        self._running = False
        self._pool = ThreadPoolExecutor(max_workers=8)

        self.app = Flask(__name__, static_folder=None)
        self._setup_routes()

        ctx.on_global("app.restart", self._on_restart)

    def _setup_routes(self):
        # ⭐️ 打包后 __file__ 在临时解压目录，必须用 config.BASE_DIR（exe 所在目录）
        try:
            from config import BASE_DIR as _BASE
            web_dir = os.path.join(_BASE, "web_ui")
        except Exception:
            _BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            web_dir = os.path.join(_BASE, "web_ui")

        @self.app.route('/')
        def index():
            resp = send_from_directory(web_dir, 'index.html')
            resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return resp

        def _no_sm():
            """session 插件被禁用时的统一响应。"""
            return jsonify({"error": "session 插件已禁用",
                            "sessions": [], "current_id": None,
                            "messages": [], "status": "error"}), 200

        @self.app.route('/<path:path>')
        def static_files(path):
            resp = send_from_directory(web_dir, path)
            resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            return resp

        @self.app.route('/api/sessions', methods=['GET'])
        def get_sessions():
            if self.sm is None:
                return _no_sm()
            sessions = []
            for sid, data in self.sm.sessions.items():
                sessions.append({
                    "id": sid,
                    "title": data.get("title", "新对话"),
                    "updated": data.get("updated", 0),
                    "pinned": bool(data.get("pinned")),
                })
            # 置顶优先，其次按更新时间倒序
            sessions.sort(key=lambda x: (x["pinned"], x["updated"]),
                          reverse=True)
            return jsonify({"sessions": sessions, "current_id": self.sm.current_id})

        @self.app.route('/api/switch', methods=['POST'])
        def switch_session():
            if self.sm is None:
                return _no_sm()
            sid = (request.json or {}).get("id")
            self.sm.current_id = sid
            return jsonify({"status": "ok"})

        @self.app.route('/api/new', methods=['POST'])
        def new_session():
            if self.sm is None:
                return _no_sm()
            self.sm.create_new()
            return jsonify({"status": "ok"})

        @self.app.route('/api/history', methods=['GET'])
        def get_history():
            if self.sm is None:
                return _no_sm()
            sess = self.sm.get_current()
            msgs = []
            for msg in sess["messages"]:
                if msg["role"] == "system":
                    continue
                role = "AI" if msg["role"] == "assistant" else "你"
                content = msg["content"]
                if isinstance(content, list):
                    content = next((i["text"] for i in content if i.get("type") == "text"), "[包含图片]")
                msgs.append({"role": role, "content": content})
            return jsonify(msgs)

        # ==================== 会话管理 ====================
        @self.app.route('/api/sessions/pin', methods=['POST'])
        def pin_session():
            if self.sm is None:
                return _no_sm()
            sid = (request.json or {}).get("id")
            if sid not in self.sm.sessions:
                return jsonify({"error": "会话不存在"}), 404
            return jsonify({"status": "ok",
                            "pinned": bool(self.sm.toggle_pin(sid))})

        @self.app.route('/api/sessions/rename', methods=['POST'])
        def rename_session():
            if self.sm is None:
                return _no_sm()
            body = request.json or {}
            sid = body.get("id")
            title = (body.get("title") or "").strip()
            if not sid or not title:
                return jsonify({"error": "缺少 id 或标题"}), 400
            if sid not in self.sm.sessions:
                return jsonify({"error": "会话不存在"}), 404
            self.sm.update_title(sid, title)
            return jsonify({"status": "ok", "title": title})

        @self.app.route('/api/sessions/delete', methods=['POST'])
        def delete_session():
            if self.sm is None:
                return _no_sm()
            sid = (request.json or {}).get("id")
            if sid not in self.sm.sessions:
                return jsonify({"error": "会话不存在"}), 404
            self.sm.delete(sid)
            return jsonify({"status": "ok", "current_id": self.sm.current_id})

        @self.app.route('/api/sessions/export', methods=['GET'])
        def export_session():
            if self.sm is None:
                return _no_sm()
            sid = request.args.get("id") or self.sm.current_id
            d = self.sm.sessions.get(sid)
            if not d:
                return jsonify({"error": "会话不存在"}), 404
            out = ["# %s" % (d.get("title") or "对话"), ""]
            for msg in d.get("messages", []):
                role = msg.get("role", "")
                if role == "system":
                    continue
                content = msg.get("content", "")
                if isinstance(content, list):
                    parts = [i.get("text", "") for i in content
                             if isinstance(i, dict) and i.get("type") == "text"]
                    content = "\n".join(parts)
                who = "🧑 用户" if role == "user" else "🐱 猫猫"
                out.append("## %s" % who)
                out.append("")
                out.append(str(content))
                out.append("")
            from flask import Response
            fname = ("%s.md" % (d.get("title") or "对话")).replace("/", "_")
            return Response("\n".join(out), mimetype="text/markdown",
                            headers={"Content-Disposition":
                                     "attachment; filename*=UTF-8''%s"
                                     % urllib.parse.quote(fname)})

        # ==================== 附件上传 ====================
        @self.app.route('/api/upload', methods=['POST'])
        def upload():
            from config import TMP_DIR
            f = request.files.get("file")
            if f is None:
                return jsonify({"error": "没有文件"}), 400
            raw = f.read()
            if len(raw) > 20 * 1024 * 1024:
                return jsonify({"error": "单个文件请控制在 20MB 以内"}), 400
            name = f.filename or "unnamed"
            ext = os.path.splitext(name)[1].lower().lstrip(".")
            safe = "upload_%d_%s" % (int(time.time() * 1000),
                                     os.path.basename(name))
            try:
                os.makedirs(TMP_DIR, exist_ok=True)
                path = os.path.join(TMP_DIR, safe)
                with open(path, "wb") as fh:
                    fh.write(raw)
            except Exception as e:
                return jsonify({"error": "保存失败: %s" % e}), 500

            if ext in ("png", "jpg", "jpeg", "webp", "bmp", "gif"):
                import base64
                mime = "jpeg" if ext in ("jpg", "jpeg") else ext
                return jsonify({"kind": "image", "name": name,
                                "size": len(raw), "mime": mime, "path": path,
                                "b64": base64.b64encode(raw).decode("ascii")})
            text = None
            try:
                text = raw.decode("utf-8")[:20000]
            except Exception:
                pass
            return jsonify({"kind": "file", "name": name, "size": len(raw),
                            "path": path, "text": text})

        # ==================== 对话（支持附件） ====================
        @self.app.route('/api/chat', methods=['POST'])
        def chat():
            if self.busy:
                return jsonify({"error": "busy"}), 400
            if self.sm is None:
                return _no_sm()
            body = request.json or {}
            text = (body.get("text") or "").strip()
            attachments = body.get("attachments") or []
            if not text and not attachments:
                return jsonify({"error": "empty"}), 400

            self.busy = True
            self.stop_flag = False

            sess = self.sm.get_current()
            display = text or "（仅附件）"
            if sess["title"] == "新对话":
                self.sm.update_title(self.sm.current_id, display[:15])

            imgs = [a for a in attachments if a.get("kind") == "image"]
            files = [a for a in attachments if a.get("kind") == "file"]
            extra = []
            for a in files:
                if a.get("text"):
                    extra.append("【附件：%s】\n%s"
                                 % (a.get("name"), a["text"].strip()))
                else:
                    extra.append("【附件：%s】(%s 字节，路径 %s)"
                                 % (a.get("name"), a.get("size"), a.get("path")))
            full = display
            if extra:
                full = display + "\n\n" + "\n\n".join(extra)

            if imgs:
                content = [{"type": "text", "text": full}]
                for a in imgs:
                    content.append({
                        "type": "image_url",
                        "image_url": {"url": "data:image/%s;base64,%s"
                                      % (a.get("mime") or "png",
                                         a.get("b64", ""))}})
            else:
                content = full

            sess["messages"].append({"role": "user", "content": content})
            self.sm.save(self.sm.current_id)

            threading.Thread(target=self._run_agent,
                             args=(sess,), daemon=True).start()
            return jsonify({"status": "ok"})

        @self.app.route('/api/stop', methods=['POST'])
        def stop_agent():
            self.stop_flag = True
            return jsonify({"status": "ok"})

        @self.app.route('/api/poll', methods=['GET'])
        def poll_events():
            events = list(self.event_queue)
            self.event_queue.clear()
            return jsonify({"events": events, "busy": self.busy})

        # ==================== 配置 / 插件管理 API ====================
        MANIFEST = os.path.join(_BASE, "plugins.json")

        def _load_manifest():
            with open(os.path.abspath(MANIFEST), encoding="utf-8") as f:
                return json.load(f)

        def _save_manifest(data):
            with open(os.path.abspath(MANIFEST), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

        def _cfg():
            return self.ctx.inject("config") or {}

        def _persist_cfg():
            from config import save_config
            save_config(_cfg())

        @self.app.route('/api/config/theme', methods=['GET', 'POST'])
        def config_theme():
            cfg = _cfg()
            if request.method == 'GET':
                return jsonify({"theme_mode": cfg.get("theme_mode", "light"),
                                "auto_loop": bool(cfg.get("auto_loop", False)),
                                "themes": ["light", "dark", "nord", "sepia",
                                           "forest", "sky"]})
            body = request.json or {}
            if "theme_mode" in body:
                t = str(body["theme_mode"])
                allowed = ["light", "dark", "nord", "sepia", "forest", "sky"]
                if t not in allowed:
                    return jsonify({"error": "非法主题"}), 400
                cfg["theme_mode"] = t
            if "auto_loop" in body:
                cfg["auto_loop"] = bool(body["auto_loop"])
            _persist_cfg()
            return jsonify({"status": "ok", "theme_mode": cfg.get("theme_mode"),
                            "auto_loop": bool(cfg.get("auto_loop", False))})

        @self.app.route('/api/plugins', methods=['GET'])
        def list_plugins():
            """返回插件清单（含启用状态与参数 schema）。"""
            data = _load_manifest()
            cfg = _cfg()
            ps = cfg.get("plugin_settings") or {}
            sb = cfg.get("sandbox") or {}
            out = []
            for it in data.get("plugins") or []:
                pid = it.get("id")
                schema = []
                for f in it.get("settings") or []:
                    key = f.get("key")
                    if not key:
                        continue
                    scope = f.get("scope") or "plugin"
                    if scope == "root":
                        cur = cfg.get(key)
                    elif scope == "sandbox":
                        cur = sb.get(key)
                    else:
                        cur = (ps.get(pid) or {}).get(key)
                    if cur is None:
                        cur = f.get("default")
                    schema.append({
                        "key": key,
                        "label": f.get("label") or key,
                        "type": (f.get("type") or "str").lower(),
                        "scope": scope,
                        "hint": f.get("hint") or "",
                        "options": f.get("options") or [],
                        "value": cur,
                    })
                out.append({
                    "id": pid,
                    "title": it.get("title") or pid,
                    "enabled": bool(it.get("enabled", True)),
                    "priority": it.get("priority", 0),
                    "depends": it.get("depends") or [],
                    "settings": schema,
                })
            return jsonify({"plugins": out})

        @self.app.route('/api/plugins/toggle', methods=['POST'])
        def toggle_plugin():
            """启用 / 停用插件；能热生效就热生效，否则提示需重启。"""
            body = request.json or {}
            pid = body.get("id")
            on = bool(body.get("enabled"))
            if not pid:
                return jsonify({"error": "缺少 id"}), 400
            data = _load_manifest()
            item = next((p for p in data.get("plugins") or []
                         if p.get("id") == pid), None)
            if item is None:
                return jsonify({"error": "插件不存在"}), 404
            item["enabled"] = on
            _save_manifest(data)

            # 尝试热插拔
            hot, restart = [], []
            kernel = getattr(self.ctx, "kernel", None)
            if kernel is not None:
                try:
                    if on:
                        ok, msg = kernel.load_plugin(pid)
                    else:
                        ok, msg = kernel.unload_plugin(pid, force=True)
                    (hot if ok else restart).append(pid)
                except Exception:
                    restart.append(pid)
            else:
                restart.append(pid)
            return jsonify({"status": "ok", "enabled": on,
                            "hot": hot, "need_restart": restart})

        @self.app.route('/api/plugins/settings', methods=['POST'])
        def save_plugin_settings():
            """保存单个插件的参数（按 scope 分流写入）。"""
            body = request.json or {}
            pid = body.get("id")
            vals = body.get("values") or {}
            if not pid:
                return jsonify({"error": "缺少 id"}), 400
            data = _load_manifest()
            item = next((p for p in data.get("plugins") or []
                         if p.get("id") == pid), None)
            if item is None:
                return jsonify({"error": "插件不存在"}), 404

            cfg = _cfg()
            ps = dict(cfg.get("plugin_settings") or {})
            ns = dict(ps.get(pid) or {})
            sb = dict(cfg.get("sandbox") or {})

            types = {f.get("key"): (f.get("type") or "str").lower()
                     for f in (item.get("settings") or []) if f.get("key")}
            scopes = {f.get("key"): (f.get("scope") or "plugin")
                      for f in (item.get("settings") or []) if f.get("key")}

            for k, v in vals.items():
                if k not in types:
                    continue          # 只接受该插件声明过的键
                t = types[k]
                try:
                    if t == "bool":
                        v = bool(v)
                    elif t == "int":
                        v = int(float(v))
                    elif t == "float":
                        v = float(v)
                    else:
                        v = str(v)
                except Exception:
                    return jsonify({"error": "参数 %s 类型不合法" % k}), 400
                sc = scopes[k]
                if sc == "root":
                    cfg[k] = v
                elif sc == "sandbox":
                    sb[k] = v
                else:
                    ns[k] = v

            ps[pid] = ns
            cfg["plugin_settings"] = ps
            cfg["sandbox"] = sb
            _persist_cfg()
            return jsonify({"status": "ok"})

        # ==================== 系统提示词 / 任务规约 ====================
        def _prompt_svc():
            """提示词服务，插件被禁用时返回 None。"""
            try:
                if self.ctx.has("prompt"):
                    return self.ctx.inject("prompt")
            except Exception:
                pass
            return None

        def _read_prompt_files():
            """直接读文件的降级路径。"""
            from config import (PROMPT_FILE, PROTOCOL_FILE,
                                DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL)
            sp, pr = DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL
            try:
                if os.path.exists(PROMPT_FILE):
                    sp = open(PROMPT_FILE, encoding="utf-8").read()
            except Exception:
                pass
            try:
                if os.path.exists(PROTOCOL_FILE):
                    pr = open(PROTOCOL_FILE, encoding="utf-8").read()
            except Exception:
                pass
            return sp, pr

        @self.app.route('/api/prompt', methods=['GET'])
        def get_prompt():
            svc = _prompt_svc()
            system = protocol = ""
            try:
                if svc is not None:
                    system, protocol = svc.read_raw()
                else:
                    system, protocol = _read_prompt_files()
            except Exception as e:
                return jsonify({"error": "读取失败: %s" % e}), 500

            from config import DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL
            return jsonify({
                "system": system or "",
                "protocol": protocol or "",
                "defaults": {
                    "system": DEFAULT_SYSTEM_PROMPT or "",
                    "protocol": DEFAULT_PROTOCOL or "",
                },
                "editable": svc is not None,
            })

        @self.app.route('/api/prompt', methods=['POST'])
        def save_prompt():
            body = request.json or {}
            system = body.get("system")
            protocol = body.get("protocol")
            if system is None and protocol is None:
                return jsonify({"error": "没有要保存的内容"}), 400

            svc = _prompt_svc()
            try:
                if svc is not None:
                    cur_s, cur_p = svc.read_raw()
                    svc.write_raw(
                        cur_s if system is None else system,
                        cur_p if protocol is None else protocol,
                    )
                else:
                    from config import PROMPT_FILE, PROTOCOL_FILE
                    cur_s, cur_p = _read_prompt_files()
                    os.makedirs(os.path.dirname(PROMPT_FILE), exist_ok=True)
                    open(PROMPT_FILE, "w", encoding="utf-8").write(
                        cur_s if system is None else system)
                    open(PROTOCOL_FILE, "w", encoding="utf-8").write(
                        cur_p if protocol is None else protocol)
            except Exception as e:
                return jsonify({"error": "保存失败: %s" % e}), 500
            return jsonify({"status": "ok"})

        # ==================== API 方案配置 ====================
        def _mask_key(k):
            """API Key 遮蔽，只留首尾便于辨认。"""
            k = k or ""
            if not k:
                return ""
            if len(k) <= 8:
                return "*" * len(k)
            return k[:4] + "*" * 8 + k[-4:]

        @self.app.route('/api/api-profiles', methods=['GET'])
        def get_api_profiles():
            cfg = _cfg()
            profiles = cfg.get("api_profiles") or []
            idx = cfg.get("current_api_index", 0)
            try:
                idx = int(idx)
            except Exception:
                idx = 0
            if profiles and not (0 <= idx < len(profiles)):
                idx = 0

            # ⭐️ 不回传明文 key，只给遮蔽值 + 是否已设置
            out = []
            for p in profiles:
                item = {
                    "name": p.get("name") or "",
                    "provider_type": p.get("provider_type") or "openai_compat",
                    "base_url": p.get("base_url") or "",
                    "model": p.get("model") or "",
                    "api_key_masked": _mask_key(p.get("api_key")),
                    "has_key": bool(p.get("api_key")),
                }
                out.append(item)

            try:
                from provider_registry import get_available_providers
                types = get_available_providers()
            except Exception:
                types = ["openai_compat"]

            return jsonify({
                "profiles": out,
                "current_index": idx,
                "provider_types": types,
            })

        @self.app.route('/api/api-profiles', methods=['POST'])
        def save_api_profiles():
            body = request.json or {}
            profiles = body.get("profiles")
            if not isinstance(profiles, list) or not profiles:
                return jsonify({"error": "至少需要保留一份 API 配置"}), 400

            cfg = _cfg()
            old = cfg.get("api_profiles") or []

            cleaned = []
            for i, p in enumerate(profiles):
                if not isinstance(p, dict):
                    return jsonify({"error": "第 %d 项格式不合法" % (i + 1)}), 400
                name = (p.get("name") or "").strip()
                base = (p.get("base_url") or "").strip()
                model = (p.get("model") or "").strip()
                ptype = (p.get("provider_type") or "openai_compat").strip()
                if not name:
                    return jsonify({"error": "第 %d 项缺少名称" % (i + 1)}), 400
                if not base:
                    return jsonify({"error": "「%s」缺少 Base URL" % name}), 400
                if not model:
                    return jsonify({"error": "「%s」缺少模型名" % name}), 400

                # ⭐️ key 处理：前端传了 masked 或空 -> 沿用旧 key
                raw_key = p.get("api_key")
                if raw_key is None or raw_key == "" or "*" * 8 in str(raw_key):
                    api_key = ""
                    if i < len(old):
                        api_key = old[i].get("api_key") or ""
                else:
                    api_key = str(raw_key).strip()

                cleaned.append({
                    "name": name,
                    "provider_type": ptype,
                    "base_url": base,
                    "api_key": api_key,
                    "model": model,
                })

            try:
                idx = int(body.get("current_index", 0))
            except Exception:
                idx = 0
            if not (0 <= idx < len(cleaned)):
                idx = 0

            cfg["api_profiles"] = cleaned
            cfg["current_api_index"] = idx
            try:
                from config import save_config
                save_config(cfg)
            except Exception as e:
                return jsonify({"error": "保存失败: %s" % e}), 500

            # 同步给内存里的 config 服务，避免界面状态不一致
            try:
                live = self.ctx.inject("config")
                if isinstance(live, dict):
                    live["api_profiles"] = cleaned
                    live["current_api_index"] = idx
            except Exception:
                pass

            return jsonify({"status": "ok", "current_index": idx})

        @self.app.route('/api/status', methods=['GET'])
        def api_status():
            """状态栏信息：当前模型、任务模式、主题。"""
            cfg = _cfg()
            name = "未配置"
            try:
                idx = int(cfg.get("current_api_index", 0))
                profs = cfg.get("api_profiles") or []
                if 0 <= idx < len(profs):
                    p = profs[idx]
                    name = (p.get("name") or p.get("model") or "未配置")
            except Exception:
                pass
            return jsonify({
                "model": name,
                "auto_loop": bool(cfg.get("auto_loop", False)),
                "theme_mode": cfg.get("theme_mode", "light"),
                "busy": self.busy,
            })

    def _run_agent(self, sess):
        try:
            loop_factory = self.ctx.inject("agent_loop:default")
            agent_loop = loop_factory(self.ctx)

            def on_event(kind, payload):
                if kind == "gui.minimize":
                    return
                # ⭐️ 用量事件保留结构化数据，其余转字符串
                if isinstance(payload, dict):
                    self.event_queue.append({"kind": kind, "payload": payload})
                else:
                    self.event_queue.append({"kind": kind, "payload": str(payload)})

            reason = agent_loop.run(self.ctx, sess,
                                    should_stop=lambda: self.stop_flag,
                                    on_event=on_event)
            if reason:
                self.event_queue.append({"kind": "系统", "payload": "✅ %s" % reason})
        except Exception as e:
            self.event_queue.append({"kind": "系统", "payload": "❌ 运行异常: %s" % e})
        finally:
            self.busy = False

    def _on_restart(self):
        def do_restart():
            time.sleep(0.5)
            self._stop_listener()
            os._exit(0)
        threading.Thread(target=do_restart, daemon=True).start()

    # ==================================================================
    # ==================================================================
    def _stop_listener(self):
        """停止 werkzeug 监听。"""
        self._running = False
        srv = self._srv
        self._srv = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
        th = self._srv_thread
        self._srv_thread = None
        if th is not None and th.is_alive():
            try:
                th.join(timeout=3)
            except Exception:
                pass

    def _build_prefix(self, port):
        # werkzeug 直接绑 socket，这里只用作展示
        host = self.host
        if host in ("+", "*"):
            host = "0.0.0.0"
        return "http://%s:%d/" % (host, port)

    def _apply_port(self, port):
        """端口变更时同步 prefix 与浏览器地址。"""
        self.port = port
        self.prefix = self._build_prefix(port)
        self.browser_url = ("http://127.0.0.1:%d" % port) if self.wildcard \
            else ("http://%s:%d" % (self.host, port))

    # ---------- 热重配 ----------
    def get_local_ips(self):
        """枚举本机可用的 IPv4 地址（过滤回环与 169.254 自配地址）。"""
        ips = []

        def _ok(ip):
            if not ip or ip.startswith("127."):
                return False
            if ip.startswith("169.254."):
                return False
            return True

        try:
            import socket
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    s.connect(("8.8.8.8", 80))
                    ip = s.getsockname()[0]
                    if _ok(ip):
                        ips.append(ip)
                finally:
                    s.close()
            except Exception:
                pass

            try:
                hostname = socket.gethostname()
                for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                    ip = info[4][0]
                    if _ok(ip) and ip not in ips:
                        ips.append(ip)
            except Exception:
                pass
        except Exception:
            pass
        return ips

    def configure(self, host=None, port=None):
        """热重配监听地址/端口。返回 (ok, msg)。

        会优雅地停掉旧监听再按新参数重开；失败时回滚到旧配置继续服务。
        """
        old_host, old_port = self.host, self.port
        new_host = old_host if host is None else str(host or "127.0.0.1").strip()
        try:
            new_port = old_port if port is None else int(port)
        except Exception:
            return False, "端口必须是数字"

        if new_host == old_host and new_port == old_port and self._running:
            return True, "监听参数未变化"

        if not (0 < new_port < 65536):
            return False, "端口必须在 1-65535 之间"

        # 先停旧的（释放端口/URLACL 占用）
        was_running = self._running
        self._stop_listener()

        # 应用新参数
        self.host = new_host
        self.wildcard = self.host in ("0.0.0.0", "+", "*")
        self.port = new_port
        self.prefix = self._build_prefix(new_port)
        self.browser_url = ("http://127.0.0.1:%d" % new_port) if self.wildcard \
            else ("http://%s:%d" % (self.host, new_port))

        if not was_running:
            # 原本就没在监听：只更新参数，不自动起
            return True, "监听参数已更新（当前未启动）"

        try:
            self.start()
            return True, "已监听 %s" % self.prefix
        except Exception as e:
            # 回滚
            self.host, self.port = old_host, old_port
            self.wildcard = self.host in ("0.0.0.0", "+", "*")
            self.prefix = self._build_prefix(old_port)
            self.browser_url = ("http://127.0.0.1:%d" % old_port) if self.wildcard \
                else ("http://%s:%d" % (self.host, old_port))
            try:
                self.start()
            except Exception:
                pass
            return False, "切换失败，已回滚原配置：%s" % e

    def stop_server(self):
        """彻底停止监听（关闭局域网广播）。"""
        self._stop_listener()
        return True, "Web 服务已停止"

    def start_server(self):
        """启动监听。返回 (ok, msg)。"""
        if self._running and self._srv is not None:
            return True, "已在监听 %s" % self.prefix
        try:
            self.start()
            return True, "已监听 %s" % self.prefix
        except Exception as e:
            return False, "启动失败：%s" % e

    def start(self):
        # werkzeug 直接绑 socket：0.0.0.0 无需管理员、无需 urlacl
        start_port = self.port
        last_err = None
        srv = None
        for offset in range(0, 20):
            port = start_port + offset
            try:
                srv = make_server(self.host, port, self.app,
                                  threaded=True, passthrough_errors=False)
            except Exception as e:
                last_err = e
                srv = None
                continue
            if port != start_port:
                self.ctx.log.warning("端口 %d 被占用，已自动改用 %d" % (start_port, port))
            self._apply_port(port)
            break

        if srv is None:
            self.ctx.log.error("Web 服务启动失败 (起始端口 %d): %s" % (start_port, last_err))
            raise last_err or RuntimeError("Web 服务启动失败")

        self._srv = srv
        self._running = True
        self._srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
        self._srv_thread.start()
        self.ctx.log.info("Web 服务已监听: %s" % self.prefix)

        def open_browser():
            time.sleep(1.2)
            url = self.browser_url
            try:
                if hasattr(os, "startfile"):
                    os.startfile(url)
                    return
            except Exception as e:
                self.ctx.log.warning("默认浏览器打开失败: %s" % e)
            try:
                webbrowser.open(url, new=2)
            except Exception as e:
                self.ctx.log.warning("浏览器打开失败，请手动访问: %s (%s)" % (url, e))

        if self.auto_open_browser:
            threading.Thread(target=open_browser, daemon=True).start()

    def dispose(self):
        self._stop_listener()


def setup(ctx):
    server = WebServer(ctx)
    # 先登记清理回调，确保 start() 失败也不残留半开监听
    ctx.effect(server.dispose)
    server.start()
    ctx.provide("web_server", server)
    ctx.log.info("Web Server UI 已启动: %s" % server.prefix)
