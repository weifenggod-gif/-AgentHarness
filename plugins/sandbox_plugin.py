import os
import sys
import threading
import time
from config import LIBS_DIR, PLUGINS_DIR, PIPCACHE, TMP_DIR, SHOTS_DIR, BASE_DIR, WORKDIR
from sandbox_registry import get_sandbox

class SandboxService:
    def __init__(self, cfg):
        self.cfg = cfg

    def execute(self, kind, body, sid=""):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONPATH"] = LIBS_DIR + os.pathsep + PLUGINS_DIR + os.pathsep + env.get("PYTHONPATH", "")
        env["PIP_TARGET"] = LIBS_DIR
        env["PIP_CACHE_DIR"] = PIPCACHE
        env["TMP"] = TMP_DIR
        env["TEMP"] = TMP_DIR
        env["DEEPSEEKER_SESSION_ID"] = sid
        
        # ⭐️ 自我进化写入的插件应落到主插件目录 BASE_DIR/plugins（主程序从这里加载）
        env["AGENT_PLUGINS_DIR"] = os.path.join(BASE_DIR, "plugins")
        env["AGENT_SHOTS_DIR"] = SHOTS_DIR
        env["AGENT_CORE_FILE"] = os.path.join(BASE_DIR, "core_agent.py")
        env["AGENT_UI_MODEL"] = os.path.join(BASE_DIR, "ui_model.pt")
        
        env["VISION_MODE"] = self.cfg.get("vision_mode", "cloud")
        env["QWEN_API_KEY"] = self.cfg.get("qwen_api_key", "")
        env["QWEN_BASE_URL"] = self.cfg.get("qwen_base_url", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        env["QWEN_MODEL"] = self.cfg.get("qwen_model", "qwen-vl-plus")

        try:
            runner = get_sandbox(self.cfg)
            return runner.execute(kind, body, cwd=WORKDIR, env=env, timeout=120)
        except Exception as e:
            return "", f"[沙箱执行层异常] {e}"

def setup(ctx):
    cfg = ctx.inject("config")
    ctx.provide("sandbox", SandboxService(cfg))
    ctx.log.info("沙箱服务已就绪")