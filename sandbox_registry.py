# sandbox_registry.py
import sys
import os
import subprocess
import importlib.util
from typing import Protocol, runtime_checkable
from config import RUNNER, LIBS_DIR

@runtime_checkable
class SandboxRunner(Protocol):
    name: str
    def execute(self, kind, code_or_cmd, *, cwd, env, timeout=120) -> tuple:
        ...

class LocalSubprocessRunner:
    name = "local"

    def execute(self, kind, code_or_cmd, *, cwd, env, timeout=120) -> tuple:
        # ⭐️ 最关键：剥离 PyInstaller 的环境变量
        clean_env = env.copy()
        for k in ["PYTHONHOME", "_MEIPASS", "PYTHONSTARTUP"]:
            clean_env.pop(k, None)
        
        # 强行重置 Python 路径，防止子进程去寻找打包的临时目录
        clean_env["PYTHONPATH"] = os.pathsep.join([LIBS_DIR])
        
        try:
            if kind == "python":
                path = os.path.join(cwd, "_agent_tmp.py")
                with open(path, "w", encoding="utf-8") as f: 
                    f.write(code_or_cmd)
                
                clean_env["AGENT_TARGET_SCRIPT"] = path
                cmd = [sys.executable, RUNNER]
                
                r = subprocess.run(
                    cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, 
                    encoding="utf-8", errors="replace", env=clean_env, 
                    creationflags=0x08000000
                )
            else:
                r = subprocess.run(
                    code_or_cmd, shell=True, cwd=cwd, capture_output=True, text=True, 
                    timeout=timeout, encoding="utf-8", errors="replace", env=clean_env, 
                    creationflags=0x08000000
                )
            return (r.stdout or "")[:1500], (r.stderr or "")[:1000]
            
        except subprocess.TimeoutExpired:
            return "", f"[沙箱超时] 执行超过 {timeout} 秒，已强制终止。"
        except Exception as e:
            return "", f"[沙箱异常] {e}"

def load_external_sandboxes():
    classes = {}
    sandbox_dir = os.path.join(LIBS_DIR, "sandboxes")
    if not os.path.isdir(sandbox_dir):
        return classes

    for fname in os.listdir(sandbox_dir):
        if not fname.endswith(".py") or fname.startswith("_"):
            continue
        path = os.path.join(sandbox_dir, fname)
        mod_name = f"_ext_sandbox_{fname[:-3]}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for _, obj in vars(mod).items():
                if isinstance(obj, type) and getattr(obj, "name", None) and hasattr(obj, "execute"):
                    classes[obj.name] = obj
        except Exception as e:
            print(f"[Sandbox 插件加载失败] {fname}: {e}")
    return classes

def get_sandbox(cfg):
    backend = cfg.get("sandbox", {}).get("backend", "local")
    if backend == "local":
        return LocalSubprocessRunner()
        
    external = load_external_sandboxes()
    cls = external.get(backend)
    if not cls:
        print(f"[警告] 未找到沙箱后端 '{backend}'，回退到默认本地沙箱。")
        return LocalSubprocessRunner()
        
    sb_cfg = cfg.get("sandbox", {})
    kwargs = {k: v for k, v in sb_cfg.items() if k != "backend"}
    
    try:
        return cls(**kwargs)
    except Exception as e:
        print(f"[警告] 初始化沙箱 '{backend}' 失败: {e}，回退到本地沙箱。")
        return LocalSubprocessRunner()

def get_available_sandboxes():
    classes = {"local"}
    external = load_external_sandboxes()
    classes.update(external.keys())
    return sorted(list(classes))