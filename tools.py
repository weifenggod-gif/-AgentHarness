# tools.py
TOOLS_SOURCE = r'''# -*- coding: utf-8 -*-
import os, sys, time, io, base64, subprocess, shutil, ctypes, requests
from ctypes import wintypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception: pass

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception: pass

import pyautogui
from PIL import Image, ImageGrab, ImageDraw, ImageFont
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05

SHOTS_DIR = os.environ.get("AGENT_SHOTS_DIR", "")
PLUGINS_DIR = os.environ.get("AGENT_PLUGINS_DIR", "")
CORE_FILE = os.environ.get("AGENT_CORE_FILE", "")
UI_MODEL_PATH = os.environ.get("AGENT_UI_MODEL", "")

if SHOTS_DIR: os.makedirs(SHOTS_DIR, exist_ok=True)
if PLUGINS_DIR: os.makedirs(PLUGINS_DIR, exist_ok=True)

_YOLO_MODEL = None

def _qwen_vision(prompt, b64_image, timeout=60):
    api_key = os.environ.get("QWEN_API_KEY", "")
    if not api_key:
        return "[云端视觉] 未配置 QWEN_API_KEY。"
    base_url = os.environ.get("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    model = os.environ.get("QWEN_MODEL", "qwen-vl-plus")
    
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}},
            ],
        }],
        "max_tokens": 1024,
    }
    try:
        r = requests.post(f"{base_url}/chat/completions", headers=headers, json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"[云端视觉] 调用失败: {e}"

def fast_ui_detect():
    global _YOLO_MODEL
    if not UI_MODEL_PATH or not os.path.exists(UI_MODEL_PATH):
        return "[本地视觉] 未找到 ui_model.pt"
    
    try:
        from ultralytics import YOLO
    except ImportError:
        return "[本地视觉] 未安装 ultralytics"
    
    try:
        if _YOLO_MODEL is None:
            _YOLO_MODEL = YOLO(UI_MODEL_PATH)
            
        img = ImageGrab.grab()
        results = _YOLO_MODEL(img)
        
        detections = []
        class_names = _YOLO_MODEL.names
        
        for r in results:
            for box in r.boxes:
                cls_id = int(box.cls[0].item())
                conf = box.conf[0].item()
                if conf < 0.4: continue
                    
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                cx, cy = int((x1+x2)/2), int((y1+y2)/2)
                label = class_names.get(cls_id, f"class_{cls_id}")
                
                detections.append(f"{label}: 中心点({cx}, {cy}), 置信度:{conf:.2f}")
                
        if not detections:
            return "[本地视觉] 未检测到任何 UI 元素。"
            
        return "[本地视觉] 识别结果:\n" + "\n".join(detections)
        
    except Exception as e:
        return f"[本地视觉] 推理失败: {e}"

def look_and_parse(target=None, prompt="请详细扫描并列出屏幕上所有可见的交互控件..."):
    if target:
        try:
            import uiautomation as auto
            ctrl = auto.Control(Name=target)
            if ctrl.Exists(1):
                r = ctrl.BoundingRectangle
                cx, cy = r.left + r.width() // 2, r.top + r.height() // 2
                return f"[UIA神眼] 找到 '{target}'，坐标: ({cx}, {cy})"
        except Exception:
            pass

    local_res = fast_ui_detect()
    if "[本地视觉] 识别结果" in local_res:
        return local_res

    v_mode = os.environ.get("VISION_MODE", "cloud")
    if v_mode == "none":
        return f"[视觉工具跳过] 当前为纯 UIA 模式。"

    img = ImageGrab.grab()
    if img.width > 1920:
        img = img.resize((1920, int(img.height * (1920 / img.width))), getattr(Image, "LANCZOS", Image.BILINEAR))
    
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()
    
    if v_mode == "cloud":
        result_text = _qwen_vision(prompt, b64)
        result_text = result_text.replace("```json", "").replace("```", "")
        print(f"[云端视觉解析结果]\n{result_text}")
        return result_text

def click(x, y, button="left", clicks=1):
    pyautogui.click(int(x), int(y), button=button, clicks=int(clicks))
    print(f"[click] ({int(x)},{int(y)})")

def launch_app(path_or_name=None, app_name=None, args=None):
    app = path_or_name or app_name
    if not app: return False
    p = str(app).lower()
    if p in ("chrome", "google chrome", "谷歌浏览器"):
        p = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if not os.path.exists(p): p = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    
    cmd = [p] + (args or []) if os.path.exists(p) else [str(app)] + (args or [])
    try:
        subprocess.Popen(
            cmd, shell=not os.path.exists(p),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
        print(f"[launch_app] 已成功启动: {app}")
        time.sleep(2)
        return True
    except Exception as e:
        print(f"[launch_app] 失败: {e}")
        return False

def press(*keys): 
    pyautogui.hotkey(*keys)
    time.sleep(0.5)

def wait(seconds=1.0): 
    time.sleep(float(seconds))
    print(f"[wait] {seconds}s")

def paste_text(text):
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_bool
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_bool

    user32.OpenClipboard(0)
    try:
        user32.EmptyClipboard()
        data = str(text).encode("utf-16-le") + b"\x00\x00"
        h = kernel32.GlobalAlloc(0x0002, len(data))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(13, h)
    finally: user32.CloseClipboard()
    pyautogui.hotkey("ctrl", "v")
    print(f"[paste_text] {text!r}")
    time.sleep(0.5)

def read_file(filepath=None, path=None):
    target = filepath or path
    if not target: return "[error] 缺少参数 filepath 或 path"
    try:
        if not os.path.isabs(target):
            return f"[提示] 相对路径 '{target}' 可能无法找到。请使用绝对路径。"
        with open(target, "r", encoding="utf-8") as f: return f.read()
    except Exception as e: return f"[error] {e}"

def delete_file(filepath=None, path=None):
    target = filepath or path
    if not target: return False
    try:
        if os.path.isdir(target): shutil.rmtree(target)
        else: os.remove(target)
        return True
    except Exception: return False

def write_plugin(plugin_name, code):
    if not plugin_name.endswith(".py"): plugin_name += ".py"
    if not PLUGINS_DIR: return "[error] 插件目录未配置"
    path = os.path.join(PLUGINS_DIR, plugin_name)
    try:
        with open(path, "w", encoding="utf-8") as f: f.write(code)
        print(f"[自我进化] 插件 {plugin_name} 已成功写入！将在下一轮对话中生效。")
        return True
    except Exception as e:
        print(f"[自我进化] 写入失败: {e}")
        return False

def read_self():
    if not CORE_FILE or not os.path.exists(CORE_FILE):
        return "[error] 无法读取核心源码文件。"
    try:
        with open(CORE_FILE, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"[error] 读取源码失败: {e}"

def write_self(new_code):
    if not CORE_FILE:
        return "[error] 核心源码路径未配置。"
    try:
        with open(CORE_FILE, "w", encoding="utf-8") as f:
            f.write(new_code)
        print("[自我进化] ⚠️ 核心源码已被修改！请立刻调用 restart_self() 重启系统生效。")
        return True
    except Exception as e:
        print(f"[自我进化] 写入源码失败: {e}")
        return False
'''

# ⭐️ 沙箱执行器：智能审计系统
SANDBOX_RUNNER = r'''# -*- coding: utf-8 -*-
import sys, os, runpy, importlib.util
sys.dont_write_bytecode = True
BASE = os.path.normcase(os.path.abspath(r"{base}"))
LIBDIR = r"{libdir}"
PLUGINSDIR = r"{pluginsdir}"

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
'''