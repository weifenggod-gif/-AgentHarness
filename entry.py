# entry.py
import os
import sys
import time
import traceback

# ⭐️ 强制 stdout/stderr 用 UTF-8，避免 Windows GBK 控制台打不出 emoji 崩溃
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        try:
            import io
            if _stream is sys.stdout:
                sys.stdout = io.TextIOWrapper(_stream.buffer, encoding="utf-8", errors="replace")
            elif _stream is sys.stderr:
                sys.stderr = io.TextIOWrapper(_stream.buffer, encoding="utf-8", errors="replace")
        except Exception:
            pass

# ============================================================
# 1. 路径解析
# ============================================================
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, BASE_DIR)
# 本地依赖目录（pip install --target D:\deepseeker\libs 安装的包）
_LIBS_DIR = os.path.join(BASE_DIR, "libs")
if os.path.isdir(_LIBS_DIR) and _LIBS_DIR not in sys.path:
    sys.path.insert(0, _LIBS_DIR)
os.chdir(BASE_DIR)

# ============================================================
# ⭐️ 核心拦截：如果发现是作为沙盒子进程被调用的，直接执行沙盒并退出
# ============================================================
if len(sys.argv) >= 2 and sys.argv[1].endswith("_sandbox_runner.py"):
    import runpy
    runner_path = sys.argv[1]
    try:
        runpy.run_path(runner_path, run_name="__main__")
    except Exception as e:
        if sys.stderr: sys.stderr.write(f"Sandbox execution error: {e}")
    sys.exit(0)

# ============================================================
# 2. 启动微内核
# ============================================================
import logging
from config import load_config
from kernel.kernel import Kernel

logging.basicConfig(level=logging.INFO, format="%(name)s | %(message)s")

if __name__ == "__main__":
    # ⭐️ 单例锁：防止手残双击多次
    lock_file = os.path.join(BASE_DIR, ".running.lock")

    def _pid_alive(pid):
        """Windows 下判断进程是否存活，不依赖第三方库。"""
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        except Exception:
            return False  # 无法判断时按"死锁残留"处理，避免误伤用户

    if os.path.exists(lock_file):
        old_pid = None
        try:
            old_pid = int(open(lock_file, encoding="utf-8").read().strip() or 0)
        except Exception:
            old_pid = None

        if old_pid and old_pid != os.getpid() and _pid_alive(old_pid):
            print(f"程序似乎已经在运行中（PID={old_pid}），请检查任务栏！")
            time.sleep(2)
            sys.exit(1)
        else:
            # 上次异常退出留下的僵尸锁，安全清理
            try:
                os.remove(lock_file)
            except Exception:
                pass
            
    with open(lock_file, "w") as f:
        f.write(str(os.getpid()))

    print("正在启动猫猫Agent微内核...")
    _cfg = load_config()
    kernel = Kernel(_cfg, "plugins.json")

    # ⭐️ 按 launch_mode 决定是否启用桌面窗口 / Web 服务
    _mode = _cfg.get("launch_mode", "both")
    try:
        if _mode == "desktop":
            if "gui_server" in kernel._manifest:
                kernel._manifest["gui_server"]["enabled"] = False
        elif _mode == "web":
            # ⭐️ web 模式：保留 tk_gui 仅用于系统托盘（不显示主窗口），
            #    否则托盘消失后用户无法再切回桌面模式。
            os.environ["MAOMAO_TRAY_ONLY"] = "1"
    except Exception:
        pass

    # ⭐️ 按 show_console 决定是否隐藏控制台窗口
    if not _cfg.get("show_console", True):
        try:
            import ctypes
            _hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if _hwnd:
                ctypes.windll.user32.ShowWindow(_hwnd, 0)
        except Exception:
            pass

    # ⭐️ 退出信号：Ctrl+C 或任意插件 emit_global("app.quit")
    import threading
    _stop = threading.Event()
    kernel.on("app.quit", lambda *a, **k: _stop.set())

    try:
        kernel.bootstrap()
        print("✅ 猫猫Agent 已就绪（按 Ctrl+C 退出）")

        # ⭐️ 如果加载了原生 GUI 插件，就把主线程交给它的 mainloop()，
        #    Tkinter 必须在主线程运行。
        tk_gui = kernel.services.get("tk_gui")
        if tk_gui is not None:
            print("🪟 正在启动原生窗口界面...")
            try:
                tk_gui.run()
            finally:
                _stop.set()
        else:
            # 主线程必须保持存活，否则 daemon 线程（Flask/GUI）会随进程一起结束
            while not _stop.wait(1.0):
                pass
    except KeyboardInterrupt:
        print("\n收到退出信号...")
    finally:
        print("正在关闭服务...")
        kernel.shutdown()
        try: os.remove(lock_file)
        except Exception: pass