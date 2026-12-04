import logging


class Context:
    """插件运行时上下文：服务注册表 + 局部事件总线 + 生命周期清理。"""

    def __init__(self, kernel, plugin_id):
        self.kernel = kernel
        self.plugin_id = plugin_id
        self.config = kernel.config
        self.log = logging.getLogger(f"plugin.{plugin_id}")
        self._listeners = {}
        self._disposers = []
        self._provided = []      # ⭐️ 本插件 provide 过的服务名，卸载时摘掉

    # ---------- 服务 ----------
    def provide(self, name, obj):
        self.kernel.services[name] = obj
        # ⭐️ 记录 (服务名, 对象引用)，卸载时只摘掉"仍属于自己"的那份，
        #    避免误删后来覆盖注册的同名服务（如热重载场景）。
        self._provided = [(n, o) for (n, o) in self._provided if n != name]
        self._provided.append((name, obj))
        return self

    def unprovide(self, name):
        """主动注销一个服务（卸载时自动调用）。"""
        mine = None
        for (n, o) in self._provided:
            if n == name:
                mine = o
                break
        self._provided = [(n, o) for (n, o) in self._provided if n != name]
        # ⭐️ 只有当前注册的仍是自己那份时才摘掉，避免误删别人覆盖的
        if mine is not None and self.kernel.services.get(name) is mine:
            self.kernel.services.pop(name, None)
        return self

    def inject(self, name):
        if name not in self.kernel.services:
            raise KeyError(f"[{self.plugin_id}] 依赖服务 '{name}' 未注册")
        return self.kernel.services[name]

    def has(self, name):
        return name in self.kernel.services

    # ---------- 局部事件（只在本插件内） ----------
    def on(self, event, handler):
        self._listeners.setdefault(event, []).append(handler)

        def _off():
            lst = self._listeners.get(event, [])
            if handler in lst:
                lst.remove(handler)

        self._disposers.append(_off)
        return _off

    def emit(self, event, *args, **kwargs):
        for h in list(self._listeners.get(event, [])):
            try:
                h(*args, **kwargs)
            except Exception as e:
                self.log.exception(f"事件 '{event}' 处理失败: {e}")

    # ---------- 全局事件（跨插件） ----------
    def emit_global(self, event, *args, **kwargs):
        self.kernel.emit(event, *args, **kwargs)

    def on_global(self, event, handler):
        self.kernel.on(event, handler)
        self._disposers.append(lambda: self.kernel.off(event, handler))

    # ---------- 生命周期 ----------
    def effect(self, disposer):
        """注册插件卸载时执行的清理函数。"""
        self._disposers.append(disposer)

    def dispose(self):
        # ⭐️ 先停掉清理钩子（线程、监听器等），再摘服务
        for d in reversed(self._disposers):
            try:
                d()
            except Exception:
                pass
        self._disposers.clear()

        # ⭐️ 关键修复：把本插件注册的服务从注册表摘掉。
        #    否则卸载后 ctx.has("llm") 仍返回 True，插件拿到的是死实例。
        for (name, obj) in list(self._provided):
            # ⭐️ 只摘掉仍属于自己注册的服务，避免误删后来覆盖的同名服务
            if self.kernel.services.get(name) is obj:
                self.kernel.services.pop(name, None)
        self._provided.clear()
        self._listeners.clear()