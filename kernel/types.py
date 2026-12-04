from typing import Protocol, runtime_checkable


@runtime_checkable
class AgentLoop(Protocol):
    """Agent 执行策略的接口契约。只规定形状，不规定实现。"""

    name: str

    def run(self, ctx, session, *, should_stop, on_event) -> str:
        """
        ctx:         Context（用于 inject 服务、emit 事件）
        session:     会话 dict（messages、summary 等）
        should_stop: () -> bool，返回 True 时循环应尽快退出
        on_event:    (kind, payload) 回调，用于向 UI 推送
        return:      停止原因字符串
        """
        ...


def register_agent_loop(ctx, name, factory):
    """factory(ctx) -> AgentLoop 实例。注册到服务表。"""
    ctx.provide(f"agent_loop:{name}", factory)