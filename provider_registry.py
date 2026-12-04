# provider_registry.py
import os
import json
import re
import importlib.util
import requests
from typing import Protocol, runtime_checkable
from config import LIBS_DIR

@runtime_checkable
class LLMProvider(Protocol):
    name: str
    def chat(self, messages, *, tools=None, temperature=0.2, max_tokens=2000, timeout=45, **kw) -> dict:
        ...

class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url="", api_key="", model="", **kw):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or ""

    def chat(self, messages, *, tools=None, temperature=0.2, max_tokens=2000, timeout=45, **kw) -> dict:
        if not self.base_url:
            raise ValueError("[openai_compat] base_url 为空，请检查设置。")

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data = {
            "model": self.model,
            "messages": messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
        }
        
        # 针对千问多模态/推理模型：关闭或控制思考模式（非思考模型会自动忽略）
        if "qwen" in self.model.lower():
            data["reasoning_effort"] = "none" 

        if tools:
            data["tools"] = tools
            data["tool_choice"] = "auto"

        url = f"{self.base_url}/chat/completions"
        try:
            r = requests.post(url, headers=headers, json=data, timeout=int(timeout))
            r.raise_for_status()
        except requests.exceptions.HTTPError as e:
            # 捕获具体的报错正文，方便在终端排查
            err_msg = e.response.text if e.response else str(e)
            raise RuntimeError(f"API 请求失败 (HTTP {e.response.status_code}): {err_msg}") from e
            
        j = r.json()
        choice = j["choices"][0]
        msg = choice["message"]
        
        content = msg.get("content") or ""
        
        # ⭐️ 核心修复：拦截并转换 Qwen 的 XML 格式工具调用
        # 将 <tool_call><function=xxx>... 转换为可执行的 Python 代码块
        if "<tool_call>" in content or "<function=" in content:
            # 提取函数名
            func_match = re.search(r'<function=(\w+)>', content)
            func_name = func_match.group(1) if func_match else "unknown_tool"
            
            # 提取参数
            params = {}
            param_matches = re.findall(r'<parameter=(\w+)>(.*?)</parameter>', content, re.DOTALL)
            for k, v in param_matches:
                params[k] = v.strip()
            
            # 尝试格式化为 Python 调用语句
            args_str = ", ".join([f"{k}={repr(v)}" for k, v in params.items()])
            python_code = f"{func_name}({args_str})"
            content = f"```python\n{python_code}\n```"
        
        tool_calls = None
        if msg.get("tool_calls"):
            tool_calls = []
            for tc in msg["tool_calls"]:
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except Exception:
                    args = {}
                tool_calls.append({
                    "id": tc.get("id", ""),
                    "name": tc["function"]["name"],
                    "arguments": args,
                })

        return {
            "content": content,
            "tool_calls": tool_calls,
            "finish_reason": choice.get("finish_reason", "stop"),
            "usage": j.get("usage") or {},
            "raw": msg,
        }

def load_external_providers():
    classes = {}
    provider_dir = os.path.join(LIBS_DIR, "providers")
    if not os.path.isdir(provider_dir): return classes
    for fname in os.listdir(provider_dir):
        if not fname.endswith(".py") or fname.startswith("_"): continue
        path = os.path.join(provider_dir, fname)
        mod_name = f"_ext_provider_{fname[:-3]}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for _, obj in vars(mod).items():
                if isinstance(obj, type) and getattr(obj, "name", None) and hasattr(obj, "chat"):
                    classes[obj.name] = obj
        except Exception as e:
            print(f"[Provider 插件加载失败] {fname}: {e}")
    return classes

def get_provider(cfg):
    profiles = cfg.get("api_profiles", [])
    idx = cfg.get("current_api_index", 0)
    if not profiles or idx >= len(profiles):
        raise ValueError("未配置 API 方案。")
    profile = profiles[idx]
    ptype = profile.get("provider_type") or "openai_compat"

    if ptype == "openai_compat":
        cls = OpenAICompatProvider
    else:
        external_classes = load_external_providers()
        cls = external_classes.get(ptype)
        if not cls:
            raise ValueError(f"未知 Provider 类型: {ptype}。")
            
    kwargs = {k: profile.get(k, "") for k in ("base_url", "api_key", "model")}
    return cls(**kwargs)

def get_available_providers():
    classes = {"openai_compat"}
    external = load_external_providers()
    classes.update(external.keys())
    return sorted(list(classes))