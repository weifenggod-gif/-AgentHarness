# config.py
import os
import sys

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

WORKDIR       = os.path.join(BASE_DIR, "workspace")
LIBS_DIR      = os.path.join(BASE_DIR, "libs")
PLUGINS_DIR   = os.path.join(LIBS_DIR, "plugins")
PROVIDERS_DIR = os.path.join(LIBS_DIR, "providers")
SANDBOXES_DIR = os.path.join(LIBS_DIR, "sandboxes")
TMP_DIR       = os.path.join(BASE_DIR, "tmp")
SHOTS_DIR     = os.path.join(BASE_DIR, "shots")
LOGS_DIR      = os.path.join(BASE_DIR, "logs")
SESSIONS_DIR  = os.path.join(LOGS_DIR, "sessions")
ASSETS_DIR    = os.path.join(BASE_DIR, "assets")
PIPCACHE      = os.path.join(BASE_DIR, "pip-cache")
KB_DIR        = os.path.join(BASE_DIR, "kb")
KB_TASKS_DIR  = os.path.join(KB_DIR, "tasks")
RUNNER        = os.path.join(BASE_DIR, "_sandbox_runner.py")
TOOLS_FILE    = os.path.join(LIBS_DIR, "deepseeker_tools.py")
CONFIG_PATH   = os.path.join(BASE_DIR, "config.json")
INBOX_FILE    = os.path.join(TMP_DIR, "inbox.txt")

# ⭐️ 核心改变：独立为物理文件
PROMPT_FILE   = os.path.join(KB_DIR, "SYSTEM_PROMPT.md")
PROTOCOL_FILE = os.path.join(KB_DIR, "PROTOCOL.md")

DEFAULT_PROTOCOL = """# 核心行为规约 (PROTOCOL)

## 1. 任务执行策略
- **视觉优先**：遇到未知界面或报错，优先调用 `look_and_parse(target="目标")`。
- **固化脚本**：如果任务需要长期重复，请将跑通的逻辑写成 Python 脚本，存入 `workspace/` 目录。

## 2. 工具使用规范
- 找按钮：优先用 `look_and_parse`。
- 点坐标：用 `click(x, y)`。
- 输入文字：用 `paste_text('中文')`。
- 启动应用：用 `launch_app('应用名')`。如果失败，尝试用 `click` 点击图标。

## 3. ⚠️ 绝对输出规范 (最重要)
- 闲聊或汇报工作时直接回答，**绝不输出 XML 格式（如 <tool_call> 等）！**
- 执行任务时，必须且只能使用 Markdown 的 ```python 代码块返回你的执行代码。
- 任务完成后，可以输出长篇总结报告，但在最后必须单独输出纯文本 `TASK_DONE`。

## 4. ⭐️ 自我进化机制 (Self-Modifying)
- 你拥有修改自身核心代码的能力！
- 读取源码：`read_self()`。
- 修改源码：`write_self(new_code)`。警告：将覆盖核心大脑，请传入完整代码。
- 重生：修改完后，必须单独输出 `restart_self()`。系统会关闭并加载新代码。
"""

DEFAULT_SYSTEM_PROMPT = """你是一个强大的 Windows 自动化助手。
【文件系统约束】只能写入 `{BASE_DIR}` 内。安装库用 `pip install --target {LIBS_DIR} 包名`。
{v_prompt}
{loop_prompt}

请严格遵守 `kb/PROTOCOL.md` 中的行为规约。严禁使用 XML 标签！
【内置工具】
- look_and_parse(target="目标"), click(x, y), paste_text('中文'), launch_app('chrome'), read_file('路径')
- write_plugin('名字', '代码')
- read_self(), write_self('新代码'), restart_self()
"""

DEFAULT_CONFIG = {
    "api_profiles": [
        {"name": "DeepSeek-V3", "provider_type": "openai_compat", 
         "base_url": "https://api.deepseek.com/v1", "api_key": "", "model": "deepseek-chat"},
        {"name": "千问-文本", "provider_type": "openai_compat", 
         "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "api_key": "", "model": "qwen-max"},
    ],
    "current_api_index": 0, 
    
    "vision_mode": "cloud",
    "qwen_api_key": "",      
    "qwen_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "qwen_model": "qwen-vl-plus",

    "max_steps": 20, "screen_max_width": 1280, "temperature": 0.2,
    "max_tokens": 2000, "timeout": 45, 
    "max_history": 30,       
    "enable_http": True, "http_host": "127.0.0.1", "http_port": 8766,
    "auto_open_browser": False, "enable_inbox": True, "inbox_file": INBOX_FILE,
    "auto_loop": False, "max_loops": 50,         
    "window_geometry": "1100x750", "window_state": "normal",
    "theme_mode": "light",
    "show_console": True,
    "autostart": False, "launch_mode": "both",

    "sandbox": {
        "backend": "local",
        "docker_image": "python:3.10-slim",
        "memory_mb": 256,
        "network": False
    }
}

DANGER_PATTERNS = ["format ", "del /", "rd /s", "shutdown", "rm -rf", "reg delete", "diskpart", "bcdedit"]

def ensure_dirs():
    for d in (BASE_DIR, WORKDIR, LIBS_DIR, PLUGINS_DIR, PROVIDERS_DIR, SANDBOXES_DIR,
              TMP_DIR, SHOTS_DIR, LOGS_DIR, SESSIONS_DIR, ASSETS_DIR, PIPCACHE, KB_DIR, KB_TASKS_DIR):
        os.makedirs(d, exist_ok=True)
            
    index_file = os.path.join(KB_TASKS_DIR, "_index.json")
    if not os.path.exists(index_file):
        with open(index_file, "w", encoding="utf-8") as f:
            f.write("{}")

    # ⭐️ 首次启动自动生成外部物理文件
    if not os.path.exists(PROMPT_FILE):
        with open(PROMPT_FILE, "w", encoding="utf-8") as f:
            f.write(DEFAULT_SYSTEM_PROMPT)
    if not os.path.exists(PROTOCOL_FILE):
        with open(PROTOCOL_FILE, "w", encoding="utf-8") as f:
            f.write(DEFAULT_PROTOCOL)

def load_config():
    import json
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f: 
                cfg.update(json.load(f))
        except Exception: pass
    
    for p in cfg.get("api_profiles", []):
        if "provider_type" not in p:
            p["provider_type"] = "openai_compat"

    # ⭐️ 路径类配置强制基于当前 BASE_DIR 重算，忽略 json 里可能残留的旧绝对路径
    cfg["inbox_file"] = INBOX_FILE

    return cfg

def save_config(cfg):
    import json
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

def build_system_prompt(cfg):
    v_mode = cfg.get("vision_mode", "cloud")
    v_prompt = "遇到未知界面，请调用 look_and_parse 获取坐标。" if v_mode == "cloud" else "请仅使用 UIAutomation 查找元素。"

    loop_prompt = ""
    if cfg.get("auto_loop"):
        loop_prompt = "【⭐️ 持续执行模式】不断执行，直到任务彻底完成才输出 TASK_DONE。"

    # ⭐️ 动态读取物理文件的内容
    template = DEFAULT_SYSTEM_PROMPT
    if os.path.exists(PROMPT_FILE):
        try:
            with open(PROMPT_FILE, "r", encoding="utf-8") as f:
                template = f.read()
        except Exception: pass
    
    try:
        return template.format(
            BASE_DIR=BASE_DIR,
            LIBS_DIR=LIBS_DIR,
            v_prompt=v_prompt,
            loop_prompt=loop_prompt
        )
    except KeyError:
        return template + f"\n\n{v_prompt}\n{loop_prompt}"