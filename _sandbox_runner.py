# -*- coding: utf-8 -*-
import sys, os, runpy, importlib.util
sys.dont_write_bytecode = True
BASE = os.path.normcase(os.path.abspath(r"D:\deepseeker\猫猫Agent重构"))
LIBDIR = r"D:\deepseeker\猫猫Agent重构\libs"
PLUGINSDIR = r"D:\deepseeker\猫猫Agent重构\libs\plugins"

if LIBDIR not in sys.path: sys.path.insert(0, LIBDIR)
if PLUGINSDIR not in sys.path: sys.path.insert(0, PLUGINSDIR)

DANGER_CMDS = ["format", "shutdown", "rd /s", "del /f", "reg delete", "diskpart", "bcdedit", "vssadmin", "taskkill /f /im"]

def _inside(p):
    try: p = os.path.normcase(os.path.abspath(str(p)))
    except Exception: return False
    return p == BASE or p.startswith(BASE + os.sep)

def _hook(event, args):
    # 1. 文件写入拦截（只有 BASE 目录或明确允许的目录可以写）
    if event == "open":
        path, mode, flags = args
        if path is None: return
        writing = False
        if isinstance(mode, str) and any(c in mode for c in "wax+"): writing = True
        elif mode is None and isinstance(flags, int):
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC): writing = True
        # 只有 core_agent.py 和当前目录允许写，其他外部路径严格拦截
        if writing and not _inside(path):
            if os.path.basename(str(path)) != "core_agent.py":
                # 给予 C 盘 Temp 目录特权，防止部分库写入临时文件报错
                if "C:\\Windows\\Temp" in str(path) or "AppData\\Local\\Temp" in str(path):
                    return
                raise PermissionError(f"⛔ [沙箱边界] 严禁写入系统外部路径: {path}")

    # 2. 外部命令执行拦截（核心防崩机制）
    if event in ("subprocess.Popen", "os.system", "os.popen"):
        cmd_str = str(args).lower()
        
        # 拦截致命毁灭命令
        for danger in DANGER_CMDS:
            if danger in cmd_str:
                raise PermissionError(f"⛔ [沙箱拦截] 检测到致命系统命令，已被物理阻断: {danger}")
                
        # 拦截自我套娃（非常重要！）
        if "your_agent_exe_name.exe" in cmd_str or "_mei" in cmd_str:
            raise PermissionError("⛔ [沙箱拦截] 禁止启动自身程序，会导致系统卡死！")

sys.addaudithook(_hook)

init_globals = {}
tools_path = os.path.join(LIBDIR, "deepseeker_tools.py")
if os.path.exists(tools_path):
    try:
        ns = {}
        exec(compile(open(tools_path, encoding="utf-8").read(), tools_path, "exec"), ns)
        init_globals.update({k: v for k, v in ns.items() if not k.startswith("_") and k != "TOOLS"})
    except Exception as e: print(f"[warn] 核心工具集加载失败: {e}", file=sys.stderr)

if os.path.exists(PLUGINSDIR):
    for fname in os.listdir(PLUGINSDIR):
        if fname.endswith(".py"):
            mod_name = fname[:-3]
            try:
                p_path = os.path.join(PLUGINSDIR, fname)
                spec = importlib.util.spec_from_file_location(mod_name, p_path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for k, v in vars(mod).items():
                    if callable(v) and not k.startswith("_"):
                        init_globals[k] = v
            except Exception: pass

target = os.environ.get("AGENT_TARGET_SCRIPT")
if not target:
    print("Sandbox Error: target script not provided in environment", file=sys.stderr)
    sys.exit(1)

sys.argv = [target]
runpy.run_path(target, init_globals=init_globals, run_name="__main__")
