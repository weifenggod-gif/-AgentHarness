# plugins/prompt_plugin.py
import os
from config import (PROMPT_FILE, PROTOCOL_FILE,
                    DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL)


class PromptService:
    def __init__(self, ctx):
        self.ctx = ctx
        self.cfg = ctx.inject("config")
        self._ensure_files()

    def _ensure_files(self):
        try:
            d = os.path.dirname(PROMPT_FILE)
            if d:
                os.makedirs(d, exist_ok=True)
            if not os.path.exists(PROMPT_FILE):
                open(PROMPT_FILE, "w", encoding="utf-8").write(DEFAULT_SYSTEM_PROMPT)
            if not os.path.exists(PROTOCOL_FILE):
                open(PROTOCOL_FILE, "w", encoding="utf-8").write(DEFAULT_PROTOCOL)
        except Exception as e:
            self.ctx.log.warning("init fail: %s", e)

    def read_raw(self):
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

    def write_raw(self, system_prompt, protocol):
        try:
            d = os.path.dirname(PROMPT_FILE)
            if d:
                os.makedirs(d, exist_ok=True)
            open(PROMPT_FILE, "w", encoding="utf-8").write(system_prompt or "")
            open(PROTOCOL_FILE, "w", encoding="utf-8").write(protocol or "")
            self.ctx.log.info("prompt updated")
            return True, "ok"
        except Exception as e:
            self.ctx.log.exception("prompt write fail: %s", e)
            return False, str(e)

    def reset_defaults(self):
        return self.write_raw(DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL)

    def build(self):
        from config import BASE_DIR, LIBS_DIR
        cfg = self.cfg or {}
        if cfg.get("vision_mode", "cloud") == "cloud":
            v_prompt = "遇到未知界面时调用 look_and_parse 获取坐标。"
        else:
            v_prompt = "请仅使用 UIAutomation 查找元素。"
        loop_prompt = ""
        if cfg.get("auto_loop"):
            loop_prompt = "持续执行，直到任务彻底完成才输出 TASK_DONE。"
        template, _p = self.read_raw()
        try:
            return template.format(BASE_DIR=BASE_DIR, LIBS_DIR=LIBS_DIR,
                                   v_prompt=v_prompt, loop_prompt=loop_prompt)
        except Exception:
            return template


def setup(ctx):
    svc = PromptService(ctx)
    ctx.provide("prompt", svc)
    ctx.log.info("prompt plugin ready")
