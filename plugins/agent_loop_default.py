import re
import json
import time
from config import DANGER_PATTERNS
from kernel.types import register_agent_loop

class DefaultAgentLoop:
    name = "default"

    def _extract_action(self, reply):
        match = re.search(r"```(?:python|py)?\s*\n(.*?)```", reply, re.S)
        if match: return match.group(1).strip(), "markdown"

        json_matches = re.findall(r'(\{.*?\})', reply, re.S)
        for j_str in json_matches:
            try:
                data = json.loads(j_str)
                if isinstance(data, dict):
                    func_name = data.get("tool") or data.get("name") or data.get("function")
                    args = data.get("arguments") or data.get("parameters") or data.get("args") or {}
                    if func_name and isinstance(args, dict):
                        args_str = ", ".join([f"{k}={repr(v)}" for k, v in args.items()])
                        return f"{func_name}({args_str})", "json"
            except: pass

        tag_match = re.search(r'(?:<function=|invoke name=|name=")([^">]+)[^>]*>(.*?)(?:</function>|</｜｜DSML｜｜ invoke>|</tool_call>)', reply, re.S)
        if tag_match:
            func_name = tag_match.group(1)
            inner_content = tag_match.group(2)
            params = re.findall(r'(?:<parameter=|parameter name=")([^">]+)[^>]*>(.*?)</parameter>', inner_content, re.S)
            if params:
                args_str = ", ".join([f"{k}={repr(v.strip())}" for k, v in params])
                return f"{func_name}({args_str})", "xml_dsml"
        return None, "none"

    def _compress_context_if_needed(self, ctx, sess, on_event):
        # delegated to the memory_compress plugin
        if not ctx.has("memory_compress"):
            return
        try:
            ctx.inject("memory_compress").compress(ctx, sess, on_event)
        except Exception as e:
            on_event("系统", "记忆压缩插件异常: %s" % e)

    def run(self, ctx, session, *, should_stop, on_event):
        # ⭐️ 外层包装：任务结束时上报一次累计用量
        self._usage_total = {"prompt": 0, "completion": 0, "total": 0, "calls": 0}
        try:
            return self._run_inner(ctx, session, should_stop=should_stop,
                                   on_event=on_event)
        finally:
            t = getattr(self, "_usage_total", None)
            if t and (t.get("total") or t.get("calls")):
                try:
                    on_event("用量合计", dict(t))
                except Exception:
                    pass

    def _run_inner(self, ctx, session, *, should_stop, on_event):
        empty_retries = 0
        loop_count = 0
        auto_loop = ctx.config.get("auto_loop", False)
        max_loops = int(ctx.config.get("max_loops", 50))
        
        GUI_KEYWORDS = ["look_and_parse(", "click(", "paste_text(", "press(", "launch_app(", "pyautogui"]

        # ⭐️ 依赖缺失时给明确提示，而不是抛 KeyError 让界面卡死
        if not ctx.has("llm"):
            return ("语言模型插件（llm）当前处于禁用状态，无法对话。\n"
                    "请到 设置 → 插件 中重新启用它，然后重启程序。")
        llm = ctx.inject("llm")
        sandbox = ctx.inject("sandbox") if ctx.has("sandbox") else None

        # ⭐️ 本次任务的 token 累计
        usage_acc = {"prompt": 0, "completion": 0, "total": 0, "calls": 0}
        self._usage_total = usage_acc
        
        while True:
            if should_stop(): return "用户手动停止。"
            if auto_loop and max_loops > 0 and loop_count >= max_loops: 
                return f"达到最大循环次数 ({max_loops})，强制停止。"
            if not auto_loop and loop_count >= int(ctx.config.get("max_steps", 20)): 
                return "达到单次最大轮数。"
            
            loop_count += 1
            self._compress_context_if_needed(ctx, session, on_event)
            
            msgs = []
            if session.get("summary"): msgs.append({"role": "user", "content": session["summary"]})
            for m in session["messages"][1:]:
                if isinstance(m["content"], list):
                    # ⭐️ 保留多模态结构（文本 + 图片），交给 provider 原样发送。
                    #    若当前模型不支持视觉，由 provider/接口返回错误，UI 层负责提示。
                    msgs.append({"role": m["role"], "content": m["content"]})
                else:
                    msgs.append(m)
            msgs.insert(0, session["messages"][0])
            
            try:
                # ⭐️ 走带用量的调用，供界面统计 token 消耗
                if hasattr(llm, "call_full"):
                    _full = llm.call_full(ctx.config, msgs)
                    reply = _full.get("content") or ""
                    _u = _full.get("usage") or {}
                    try:
                        _pt = int(_u.get("prompt_tokens") or 0)
                        _ct = int(_u.get("completion_tokens") or 0)
                        _tt = int(_u.get("total_tokens") or (_pt + _ct))
                    except Exception:
                        _pt = _ct = _tt = 0
                    if _pt or _ct or _tt:
                        usage_acc["prompt"] += _pt
                        usage_acc["completion"] += _ct
                        usage_acc["total"] += _tt
                        usage_acc["calls"] += 1
                        on_event("用量", {
                            "round": loop_count,
                            "prompt_tokens": _pt,
                            "completion_tokens": _ct,
                            "total_tokens": _tt,
                            "cumulative": dict(usage_acc),
                        })
                else:
                    reply = llm.call(ctx.config, msgs)
                if not reply or not reply.strip():
                    empty_retries += 1
                    if empty_retries > 3: return "模型多次返回空白，停止。"
                    on_event("系统", f"检测到空返回，等待一秒后重试 ({empty_retries}/3)...")
                    time.sleep(1)
                    continue
                empty_retries = 0
            except Exception as e: 
                return f"API 失败：{e}"
                
            session["messages"].append({"role": "assistant", "content": reply})
            ctx.emit_global("session.changed", session)
            on_event("AI", reply)
            
            body, source_type = self._extract_action(reply)
            if not body:
                if "TASK_DONE" in reply: return f"任务完成（第 {loop_count} 轮）。"
                if auto_loop:
                    on_event("系统", f"模型未输出代码块，自动催促继续 (第 {loop_count} 轮)...")
                    session["messages"].append({"role": "user", "content": "请继续执行任务，输出代码块，或输出 TASK_DONE 结束任务。"})
                    continue
                else: return "模型未输出代码块，已挂起等待指令。"
                    
            if source_type != "markdown":
                on_event("系统", f"⚠️ 已智能兼容并解析特殊格式({source_type})：\n{body}")
                
            if "restart_self()" in body:
                ctx.emit_global("app.restart")
                return "重启指令已下发，系统将重启生效。"

            if "TASK_DONE" in body:
                body_clean = body.replace("TASK_DONE", "").strip()
                if not body_clean or body_clean == "#": return f"任务完成（第 {loop_count} 轮）。"
                else: body = body.replace("TASK_DONE", "# TASK_DONE")
                
            if any(p in body.lower() for p in DANGER_PATTERNS): return "拦截危险命令。"
            
            needs_gui = any(k in body for k in GUI_KEYWORDS)
            if needs_gui: on_event("gui.minimize", None)
                
            on_event("执行", f"[python]\n{body}")
            if sandbox is None:
                out, err = "", "沙盒插件（sandbox）已禁用，无法执行代码。"
            else:
                out, err = sandbox.execute("python", body, session.get("id", ""))
            result = f"[执行结果]\nstdout:\n{out}\nstderr:\n{err}"
            
            session["messages"].append({"role": "user", "content": result})
            ctx.emit_global("session.changed", session)
            on_event("结果", result)
            
            if needs_gui and not auto_loop:
                time.sleep(0.5)

def setup(ctx):
    register_agent_loop(ctx, "default", lambda _: DefaultAgentLoop())
    ctx.log.info("默认 Agent Loop 已就绪")