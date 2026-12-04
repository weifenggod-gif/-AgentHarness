# llm_client.py
from provider_registry import get_provider

def call_api(cfg, messages):
    """
    保持原有签名，内部改为走 Provider 适配器。
    当前正则代码块模式下，我们只关心返回的纯文本 content。
    后续做 Function Calling 时再取出 tool_calls。
    """
    provider = get_provider(cfg)
    result = provider.chat(
        messages,
        temperature=float(cfg.get("temperature", 0.2)),
        max_tokens=int(cfg.get("max_tokens", 2000)),
        timeout=int(cfg.get("timeout", 45)),
    )
    return result.get("content") or ""

def call_api_full(cfg, messages):
    """返回完整结果（含 content / usage / tool_calls）。"""
    provider = get_provider(cfg)
    result = provider.chat(
        messages,
        temperature=float(cfg.get("temperature", 0.2)),
        max_tokens=int(cfg.get("max_tokens", 2000)),
        timeout=int(cfg.get("timeout", 45)),
    )
    if not isinstance(result, dict):
        result = {"content": str(result or ""), "usage": {}}
    result.setdefault("content", "")
    result.setdefault("usage", {})
    return result
