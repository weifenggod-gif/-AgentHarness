# plugins/memory_compress_plugin.py
import os


class MemoryCompressor:
    """Long-conversation memory compression service."""

    def _opt(self, ctx, key, default):
        ns = ctx.config.get("plugin_settings") or {}
        d = ns.get("memory_compress") or {}
        if key in d and d[key] not in (None, ""):
            return d[key]
        return ctx.config.get(key, default)

    def compress(self, ctx, sess, on_event):
        max_history = int(self._opt(ctx, "max_history", 30))
        history_msgs = sess["messages"][1:]
        if len(history_msgs) <= max_history: return
        
        keep_count = max(4, int(self._opt(ctx, "keep_recent", (max_history * 2) // 3)))
        if len(history_msgs) <= keep_count + 2: return
        
        to_summarize = history_msgs[:-keep_count]
        keep_msgs = history_msgs[-keep_count:]
        
        on_event("系统", f"触发智能记忆压缩，正在总结前 {len(to_summarize)} 条历史记录...")
        _lim = int(self._opt(ctx, "summary_max_chars", 200))
        summary_prompt = ("请总结以下 AI 执行任务的对话历史。重点提取：1. 已经完成的操作。2. 已经获取的关键信息。3. 遇到的报错及解决方案。简明扼要(%d\u5b57\u4ee5\u5185)\u3002" % _lim)
        msgs_to_summarize = [{"role": "system", "content": summary_prompt}]
        
        for m in to_summarize:
            if isinstance(m["content"], list):
                # 摘要请求只送文本，图片降级为占位符，避免超长 base64 撑爆上下文
                parts = []
                for item in m["content"]:
                    if item.get("type") == "text":
                        parts.append(item.get("text", ""))
                    elif item.get("type") == "image_url":
                        parts.append("[用户附带了一张图片]")
                txt = "\n".join(p for p in parts if p) or "[图片]"
                msgs_to_summarize.append({"role": m["role"], "content": txt})
            else:
                msgs_to_summarize.append(m)
                
        if not ctx.has("llm"):
            on_event("系统", "语言模型插件已禁用，跳过记忆压缩。")
            return
        try:
            llm = ctx.inject("llm")
            summary_text = llm.call(ctx.config, msgs_to_summarize)
            sess["summary"] = f"【历史行动总结】\n{summary_text}"
            sess["messages"] = [sess["messages"][0]] + keep_msgs
            ctx.emit_global("session.changed", sess)
            on_event("系统", "记忆压缩完成。将携带总结继续执行。")
        except Exception as e:
            on_event("系统", f"记忆压缩失败: {e}")
            sess["messages"] = [sess["messages"][0]] + keep_msgs


def setup(ctx):
    svc = MemoryCompressor()
    ctx.provide("memory_compress", svc)
    ctx.log.info("memory compress plugin ready")
