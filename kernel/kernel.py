import json
import logging
import importlib.util
import os

from .context import Context


class Kernel:
    """启动器 + 进程管理者：读清单 → 拓扑排序 → 加载 → 倒序卸载。"""

    def __init__(self, config, manifest_path):
        self.config = config
        self.log = logging.getLogger("kernel")
        self.services = {}
        self.plugins = {}
        self.contexts = {}
        self._manifest = {}
        self._global_listeners = {}
        self._load_manifest(manifest_path)

    # ---------- 全局事件总线 ----------
    def on(self, event, handler):
        self._global_listeners.setdefault(event, []).append(handler)

    def off(self, event, handler):
        lst = self._global_listeners.get(event, [])
        if handler in lst:
            lst.remove(handler)

    def emit(self, event, *args, **kwargs):
        for h in list(self._global_listeners.get(event, [])):
            try:
                h(*args, **kwargs)
            except Exception as e:
                self.log.exception(f"全局事件 '{event}' 处理失败: {e}")

    # ---------- 清单解析 ----------
    def _load_manifest(self, path):
        real_path = os.path.abspath(path)
        self.log.info(f"📖 [内核] 正在读取清单文件: {real_path}")
        with open(real_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        for item in data.get("plugins", []):
            enabled = item.get("enabled", True)
            self._manifest[item["id"]] = {
                "id": item["id"],
                "path": item["path"],
                "enabled": enabled,
                "depends": item.get("depends", []),
                "priority": item.get("priority", 100),
            }
            self.log.info(f"   -> 发现插件: {item['id']} (启用: {enabled})")

    def _resolve_order(self):
        # ⭐️ 软依赖：依赖项被**用户显式禁用**时视为已满足。
        #    理由：用户禁用某插件是主动决策，不应让依赖它的插件连带崩掉；
        #    真正缺失（清单里根本没有这个 id）才报错。
        all_ids = set(self._manifest.keys())
        disabled = {pid for pid, p in self._manifest.items() if not p["enabled"]}
        pending = {k: v for k, v in self._manifest.items() if v["enabled"]}
        loaded, order = set(), []
        while pending:
            def _dep_ok(pid, p):
                for d in p["depends"]:
                    if d in loaded:
                        continue
                    if d in disabled:
                        continue          # 被禁用 -> 视为满足
                    if d not in all_ids:
                        raise RuntimeError(
                            "插件 [%s] 依赖的 [%s] 在清单中不存在" % (pid, d))
                    return False
                return True

            ready = [(pid, p) for pid, p in pending.items() if _dep_ok(pid, p)]
            if not ready:
                unresolved = ", ".join(pending.keys())
                raise RuntimeError(f"插件依赖循环: {unresolved}")
            ready.sort(key=lambda x: x[1]["priority"])
            for pid, _ in ready:
                order.append(pid)
                loaded.add(pid)
                pending.pop(pid)
        return order

    # ---------- 加载 / 卸载 ----------
    def _import_plugin(self, pid, path):
        mod_name = f"_dsh_plugin_{pid}"
        real_path = os.path.abspath(path)
        self.log.info(f"🔍 [内核追踪] 准备加载模块: {pid}，物理路径: {real_path}")
        
        spec = importlib.util.spec_from_file_location(mod_name, real_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"无法加载插件文件: {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def bootstrap(self):
        order = self._resolve_order()
        self.log.info(f"🚀 [内核追踪] 计算出的最终加载顺序: {' -> '.join(order)}")
        
        for pid in order:
            spec = self._manifest[pid]
            self.log.info(f"==================================================")
            self.log.info(f"▶️ [内核追踪] 正在实例化并执行 setup(): {pid}")
            ctx = Context(self, pid)
            self.contexts[pid] = ctx
            try:
                mod = self._import_plugin(pid, spec["path"])
                if not hasattr(mod, "setup"):
                    raise TypeError(f"插件 {pid} 必须导出 setup(ctx)")
                
                # 这里的 mod.setup 如果是 GUI，可能会直接进入 mainloop 阻塞
                mod.setup(ctx) 
                
                self.plugins[pid] = mod
                self.log.info(f"✅ [内核追踪] 插件 setup 执行完毕: {pid}")
            except Exception as e:
                self.log.exception(f"❌ [内核追踪] 插件 {pid} 加载失败: {e}")
                ctx.dispose()
                self.contexts.pop(pid, None)

    # ---------- 热插拔 ----------
    def _dependents_of(self, pid):
        """返回依赖 pid 的所有已启用插件（用于卸载前的反向检查）。"""
        out = []
        for other, spec in self._manifest.items():
            if other == pid or not spec.get("enabled", True):
                continue
            if pid in spec.get("depends", []):
                out.append(other)
        return out

    def load_plugin(self, pid):
        """按需加载单个插件（含依赖已满足性校验）。

        返回 (ok: bool, msg: str)。
        """
        if pid in self.plugins:
            return True, f"{pid} 已在运行"

        spec = self._manifest.get(pid)
        if spec is None:
            return False, f"清单中没有插件 {pid}"
        if not spec.get("enabled", True):
            spec["enabled"] = True     # 允许热启用

        # 检查依赖是否可用：依赖项必须「已运行」或「被禁用」
        for d in spec.get("depends", []):
            if d in self.plugins:
                continue
            dspec = self._manifest.get(d)
            if dspec is None:
                return False, f"{pid} 依赖的 {d} 在清单中不存在"
            if dspec.get("enabled", True):
                return False, f"{pid} 依赖的 {d} 尚未加载"

        ctx = Context(self, pid)
        self.contexts[pid] = ctx
        try:
            mod = self._import_plugin(pid, spec["path"])
            if not hasattr(mod, "setup"):
                raise TypeError(f"插件 {pid} 必须导出 setup(ctx)")
            mod.setup(ctx)
            self.plugins[pid] = mod
            self.log.info(f"✅ [热插] 插件已加载: {pid}")
            return True, f"{pid} 已启动"
        except Exception as e:
            self.log.exception(f"❌ [热插] 插件 {pid} 加载失败: {e}")
            try:
                ctx.dispose()
            except Exception:
                pass
            self.contexts.pop(pid, None)
            return False, f"{pid} 启动失败: {e}"

    def unload_plugin(self, pid, force=False):
        """卸载单个插件并清理其服务注册。

        force=False 时，若有其它已启用插件仍依赖它，则拒绝卸载。
        返回 (ok: bool, msg: str)。
        """
        if pid not in self.plugins:
            return True, f"{pid} 未在运行"

        if not force:
            deps = self._dependents_of(pid)
            if deps:
                return False, ("%s 仍被以下插件依赖：%s。"
                               "请先停用它们。" % (pid, ", ".join(deps)))

        ctx = self.contexts.get(pid)
        try:
            if ctx is not None:
                ctx.dispose()
        except Exception as e:
            self.log.exception(f"⚠️ [热拔] {pid} 清理时出错: {e}")
        finally:
            self.contexts.pop(pid, None)
            self.plugins.pop(pid, None)

        spec = self._manifest.get(pid)
        if spec is not None:
            spec["enabled"] = False
        self.log.info(f"🛑 [热拔] 插件已卸载: {pid}")
        return True, f"{pid} 已停止"

    def reload_plugin(self, pid):
        """先卸后装。"""
        ok, msg = self.unload_plugin(pid, force=True)
        if not ok:
            return False, msg
        return self.load_plugin(pid)

    def shutdown(self):
        self.log.info("🛑 [内核追踪] 开始关闭内核服务...")
        for pid in reversed(list(self.contexts.keys())):
            try:
                self.contexts[pid].dispose()
            except Exception:
                pass
        self.contexts.clear()
        self.plugins.clear()