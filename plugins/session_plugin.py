# plugins/session_plugin.py
from session_manager import SessionManager


def _build_prompt(ctx):
    """优先用 prompt 插件；被禁用时回退到 config 的旧实现。"""
    if ctx.has("prompt"):
        try:
            return ctx.inject("prompt").build()
        except Exception as e:
            ctx.log.warning("prompt 插件构建失败，回退默认实现: %s", e)
    from config import build_system_prompt
    return build_system_prompt(ctx.inject("config"))


def setup(ctx):
    sm = SessionManager(_build_prompt(ctx))

    # ⭐️ 让会话能拿到"最新"提示词：改完提示词后可即时刷新当前会话
    def _refresh_prompt():
        sm.base_prompt = _build_prompt(ctx)
        sess = sm.get_current()
        if sess and sess.get("messages"):
            sess["messages"][0] = {"role": "system", "content": sm.base_prompt}
            if sess.get("id"):
                sm.save(sess["id"])
        return sm.base_prompt

    sm.refresh_system_prompt = _refresh_prompt

    ctx.provide("session", sm)
    ctx.log.info("会话管理器已就绪")
