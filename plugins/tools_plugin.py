import os
from tools import TOOLS_SOURCE, SANDBOX_RUNNER
from config import TOOLS_FILE, RUNNER, BASE_DIR, LIBS_DIR, PLUGINS_DIR

def setup(ctx):
    # 1. 写入 tools.py（⭐️ 必须渲染 {base}，否则沙箱内 BASE 为字面量导致写文件被拦截）
    tools_code = TOOLS_SOURCE.replace("{base}", BASE_DIR)
    with open(TOOLS_FILE, "w", encoding="utf-8") as f:
        f.write(tools_code)
        
    # 2. 写入 _sandbox_runner.py 并渲染路径
    runner_code = SANDBOX_RUNNER.replace("{base}", BASE_DIR).replace("{libdir}", LIBS_DIR).replace("{pluginsdir}", PLUGINS_DIR)
    with open(RUNNER, "w", encoding="utf-8") as f: 
        f.write(runner_code)
        
    ctx.log.info("工具集与沙箱运行器已就绪")