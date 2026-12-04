# -*- coding: utf-8 -*-
"""原生 Tkinter 界面插件。支持深浅主题、图片/文件上传、卡片式设置、插件可视化编辑。"""
import os
import re
import sys
import json
import time
import base64
import queue
import threading
import tkinter as tk
from tkinter import font as tkfont, filedialog, messagebox

try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    from PIL import Image, ImageTk, ImageDraw
    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    import pystray
    HAS_TRAY = HAS_PIL
except Exception:
    HAS_TRAY = False

# ⭐️ 插件以 spec_from_file_location 方式加载（非包内模块），
#    因此不能用相对导入，改为按文件路径加载同目录的 ui_widgets.py。
def _load_ui_widgets():
    import importlib.util as _ilu
    # ⭐️ 打包后 __file__ 在临时解压目录，优先从 config.BASE_DIR/plugins 找
    _cands = []
    try:
        from config import BASE_DIR as _BD
        _cands.append(os.path.join(_BD, "plugins", "ui_widgets.py"))
    except Exception:
        pass
    _cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_widgets.py"))
    _p = next((c for c in _cands if os.path.exists(c)), _cands[-1])
    _spec = _ilu.spec_from_file_location("_dsh_ui_widgets", _p)
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    return _mod.UiWidgetsMixin

UiWidgetsMixin = _load_ui_widgets()


FONT_FAMILY = "Microsoft YaHei UI"


THEMES = {
    "light": {
        "bg_main":     "#f9f9fb",
        "bg_sidebar":  "#ffffff",
        "bg_input":    "#ffffff",
        "bg_card":     "#ffffff",
        "bg_card_hover": "#f5f5f8",
        "border":      "#e5e7eb",
        "border_strong": "#d1d5db",
        "text_main":   "#1f2937",
        "text_muted":  "#6b7280",
        "primary":     "#4f46e5",
        "primary_hover": "#4338ca",
        "primary_soft": "#eef2ff",
        "user_bg":     "#eef2ff",
        "user_text":   "#4f46e5",
        "code_bg":     "#1e1e1e",
        "code_text":   "#d4d4d4",
        "hover":       "#f3f4f6",
        "switch_off":  "#d1d5db",
        "switch_on":   "#4f46e5",
        "danger":      "#ef4444",
        "overlay":     "#000000",
    },
    "dark": {
        "bg_main":     "#111827",
        "bg_sidebar":  "#1f2937",
        "bg_input":    "#1f2937",
        "bg_card":     "#1f2937",
        "bg_card_hover": "#374151",
        "border":      "#374151",
        "border_strong": "#4b5563",
        "text_main":   "#f3f4f6",
        "text_muted":  "#9ca3af",
        "primary":     "#818cf8",
        "primary_hover": "#6366f1",
        "primary_soft": "#312e81",
        "user_bg":     "#312e81",
        "user_text":   "#c7d2fe",
        "code_bg":     "#0d1117",
        "code_text":   "#d4d4d4",
        "hover":       "#374151",
        "switch_off":  "#4b5563",
        "switch_on":   "#818cf8",
        "danger":      "#f87171",
        "overlay":     "#000000",
    },
    "nord": {"bg_main":"#2e3440","bg_sidebar":"#3b4252","bg_input":"#3b4252","bg_card":"#3b4252","bg_card_hover":"#434c5e","border":"#434c5e","border_strong":"#4c566a","text_main":"#eceff4","text_muted":"#a3aebf","primary":"#88c0d0","primary_hover":"#8fbcbb","primary_soft":"#434c5e","user_bg":"#434c5e","user_text":"#8fbcbb","code_bg":"#272c36","code_text":"#d8dee9","hover":"#434c5e","switch_off":"#4c566a","switch_on":"#88c0d0","danger":"#bf616a","overlay":"#000000"},
    "sepia": {"bg_main":"#f5efe3","bg_sidebar":"#faf5ea","bg_input":"#fdfaf3","bg_card":"#faf5ea","bg_card_hover":"#f0e7d5","border":"#e0d5c0","border_strong":"#c9bba0","text_main":"#43382a","text_muted":"#8a7a63","primary":"#a15c2b","primary_hover":"#8a4a1f","primary_soft":"#f0e3cc","user_bg":"#f0e3cc","user_text":"#8a4a1f","code_bg":"#2b241c","code_text":"#e8ddc8","hover":"#efe6d3","switch_off":"#c9bba0","switch_on":"#a15c2b","danger":"#c0392b","overlay":"#000000"},
    "forest": {"bg_main":"#f4faf3","bg_sidebar":"#ffffff","bg_input":"#ffffff","bg_card":"#ffffff","bg_card_hover":"#eaf5e8","border":"#d6e8d2","border_strong":"#b8d4b2","text_main":"#1f3320","text_muted":"#5f7a5c","primary":"#2f7d43","primary_hover":"#246336","primary_soft":"#e3f2df","user_bg":"#e3f2df","user_text":"#246336","code_bg":"#1b241c","code_text":"#d6e8d2","hover":"#eef7ec","switch_off":"#b8d4b2","switch_on":"#2f7d43","danger":"#c0392b","overlay":"#000000"},
    "sky": {"bg_main":"#f2f8fd","bg_sidebar":"#ffffff","bg_input":"#ffffff","bg_card":"#ffffff","bg_card_hover":"#e6f1fb","border":"#d3e5f5","border_strong":"#b3d4ee","text_main":"#16324a","text_muted":"#5a7ea0","primary":"#1e88e5","primary_hover":"#1565c0","primary_soft":"#e3f1fd","user_bg":"#e3f1fd","user_text":"#1565c0","code_bg":"#16222e","code_text":"#cfe4f7","hover":"#ebf5fd","switch_off":"#b3d4ee","switch_on":"#1e88e5","danger":"#dc2626","overlay":"#000000"},
}

# 深色系主题集合：侧边栏开关、换色逻辑据此判断"是否深色"
DARK_THEMES = {"dark", "nord"}

# 设置页展示的主题清单：(配置值, 显示名)
THEME_CHOICES = (
    ("light", "\u6d45\u8272"),
    ("dark", "\u6df1\u8272"),
    ("nord", "Nord"),
    ("sepia", "\u6696\u7eb8"),
    ("forest", "\u9752\u7eff"),
    ("sky", "\u6d45\u84dd"),
)



class TkGui(UiWidgetsMixin):
    def __init__(self, ctx):
        self.ctx = ctx
        # ⭐️ session 被禁用时降级为 None，界面仍可打开并提示
        self.sm = ctx.inject("session") if ctx.has("session") else None

        self.root = None
        self._closing = False
        self.ui_queue = queue.Queue()

        self.busy = False
        self.stop_flag = False

        # 当前主题
        self.cfg = ctx.config
        self.theme_name = self.cfg.get("theme_mode", "light")
        if self.theme_name not in THEMES:
            self.theme_name = "light"
        self.C = dict(THEMES[self.theme_name])

        # 附件（待发送的图片/文件）
        self.attachments = []          # [{"kind":"image","path":..,"b64":..,"name":..}]
        self._attach_widgets = []

        # 主题切换时需要重新着色的控件登记表
        self._themed = []              # [(widget, {opt: color_key})]
        self._themed_other = []        # 自定义重绘回调

        self._msg_count = 0
        self._pending_row = None
        self._resize_job = None
        self._tray_icon = None
        self._tray_thread = None
        self._really_quit = False
        self._page_getters = {}    # 页名 -> [getter]
        self._settings_pages_extra = []   # 其它插件注册的设置页 [(pid, title, builder)]

        self._build_fonts()

    # ---------------- 字体 ----------------
    def _build_fonts(self):
        try:
            fam = tkfont.families()
            family = FONT_FAMILY if FONT_FAMILY in fam else "Segoe UI"
        except Exception:
            family = "Segoe UI"
        self.f_title    = (family, 13, "bold")
        self.f_body     = (family, 10)
        self.f_body_b   = (family, 10, "bold")
        self.f_small    = (family, 9)
        self.f_small_b  = (family, 9, "bold")
        self.f_tiny     = (family, 8)
        self.f_code     = ("Consolas", 10)
        self.f_welcome  = (family, 21, "bold")
        self.f_welcome2 = (family, 11)
        self.f_icon     = (family, 14)

    # ================= 主题工具 =================
    def _theme(self, w, **optmap):
        """登记控件配色：_theme(lbl, bg="bg_main", fg="text_main")"""
        self._themed.append((w, optmap))
        for opt, key in optmap.items():
            try:
                w.configure(**{opt: self.C[key]})
            except Exception:
                pass
        return w

    def _recolor_all(self):
        """主题切换后重新着色所有登记过的控件，并顺手清理已销毁的登记。"""
        alive = []
        for w, optmap in self._themed:
            try:
                if not w.winfo_exists():
                    continue
                w.configure(**{opt: self.C[key] for opt, key in optmap.items()})
                alive.append((w, optmap))
            except Exception:
                pass
        self._themed = alive

        alive_fn = []
        for fn in self._themed_other:
            try:
                fn()
                alive_fn.append(fn)
            except Exception:
                pass
        self._themed_other = alive_fn

    def _restore_theme_preview(self):
        """取消设置：把预览过的主题/强调色还原到打开前。"""
        snap = getattr(self, "_theme_snapshot", None)
        if not snap:
            return
        self._theme_snapshot = None
        try:
            self.apply_theme(snap, save=False)
        except Exception:
            pass
    def apply_theme(self, name, save=True):
        if name not in THEMES:
            name = "light"
        old_name = self.theme_name
        self.theme_name = name
        self.C = dict(THEMES[name])
        if save:
            self.cfg["theme_mode"] = name
        # 侧边栏开关跟随（若已构建）
        try:
            setter = getattr(self, "_theme_switch_set", None)
            if setter is not None:
                setter(name in DARK_THEMES)
        except Exception:
            pass
        if save:
            try:
                from config import save_config
                save_config(self.cfg)
            except Exception:
                pass
        # ⭐️ 原地递归换色：不销毁重建，消除切换闪烁
        try:
            self._recolor_tree(self._build_color_map(old_name, name))
        except Exception:
            pass
        self._recolor_all()
        try:
            self.refresh_session_list()
        except Exception:
            pass

    # ================= 原地换色 =================
    def _build_color_map(self, old_name, new_name):
        """旧颜色 -> 新颜色 的映射表。"""
        old = THEMES.get(old_name) or THEMES["light"]
        new = THEMES.get(new_name) or THEMES["light"]
        m = {}
        for key, ov in old.items():
            nv = new.get(key)
            if isinstance(ov, str) and isinstance(nv, str) and ov.lower() != nv.lower():
                m[ov.lower()] = nv
        return m

    def _recolor_tree(self, cmap, widget=None):
        """递归遍历控件树，把旧主题颜色就地替换成新主题颜色。"""
        if not cmap:
            return
        if widget is None:
            widget = self.root
        if widget is None:
            return

        BG_OPTS = ("bg", "background")
        FG_OPTS = ("fg", "foreground")
        try:
            children = widget.winfo_children()
        except Exception:
            children = []

        for w in [widget] + children:
            try:
                cfg = {}
                for opt in BG_OPTS + FG_OPTS:
                    try:
                        val = str(w.cget(opt))
                    except Exception:
                        continue
                    if val and val.lower() in cmap:
                        cfg[opt] = cmap[val.lower()]
                # Canvas 特殊处理：背景 + 已绘制图元不动（开关/按钮会自行重绘）
                if cfg:
                    w.configure(**cfg)
            except Exception:
                pass

        # 递归子控件
        for w in children:
            self._recolor_tree(cmap, w)

    # ================= 自绘控件 =================

    # ================= 滚动基础设施 =================
    def _content_fits(self, canvas):
        """内容是否完全放得下（是则不该滚动）。"""
        try:
            first, last = canvas.yview()
            return first <= 0.0001 and last >= 0.9999
        except Exception:
            return True

    def _wheel_step(self, canvas, delta):
        """统一滚轮步长：一次约 3 行，内容装得下就不滚。"""
        if self._content_fits(canvas):
            return "break"
        try:
            unit = -1 if delta > 0 else 1
            canvas.yview_scroll(unit * 3, "units")
        except Exception:
            pass
        return "break"

    def _bind_wheel_tree(self, widget, canvas):
        """递归绑定滚轮，解决鼠标停在文字上滚不动的问题。"""
        try:
            widget.bind("<MouseWheel>",
                        lambda e, cv=canvas: self._wheel_step(cv, e.delta),
                        add="+")
        except Exception:
            pass
        try:
            for ch in widget.winfo_children():
                self._bind_wheel_tree(ch, canvas)
        except Exception:
            pass

    def _autohide_scrollbar(self, canvas, vsb):
        """内容超出才显示滚动条；不足则隐藏，避免白占位置。"""
        def sync(first, last):
            try:
                vsb.set(first, last)
                fits = float(first) <= 0.0001 and float(last) >= 0.9999
                if fits:
                    if vsb.winfo_ismapped():
                        vsb.pack_forget()
                else:
                    if not vsb.winfo_ismapped():
                        vsb.pack(side="right", fill="y")
            except Exception:
                pass
        return sync

    def make_scroll_area(self, parent, bg_key="bg_main"):
        """返回 (外层容器, 内部 Frame)，自动滚动 + 滚轮。"""
        outer = tk.Frame(parent, bg=self.C[bg_key])
        canvas = tk.Canvas(outer, bg=self.C[bg_key], highlightthickness=0, bd=0)
        vsb = self.make_vscroll(outer, canvas.yview, bg_key)
        canvas.configure(yscrollcommand=self._autohide_scrollbar(canvas, vsb))
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=self.C[bg_key])
        win = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _relayout(_e=None):
            try:
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass
            self._bind_wheel_tree(inner, canvas)

        inner.bind("<Configure>", _relayout)
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(win, width=e.width))

        self._bind_wheel_tree(canvas, canvas)
        self._bind_wheel_tree(inner, canvas)

        self._themed.append((outer, {"bg": bg_key}))
        self._themed.append((canvas, {"bg": bg_key}))
        self._themed.append((inner, {"bg": bg_key}))
        # 让内层记住所属 canvas，内容重建后可重新挂滚轮
        try:
            inner._scroll_canvas = canvas
        except Exception:
            pass
        return outer, inner

    # ================= 窗口 =================
    def build(self):
        c = self.C
        root = tk.Tk()
        self.root = root
        root.title("猫猫 Agent")
        root.minsize(860, 600)
        root.configure(bg=c["bg_main"])

        # ⭐️ 初始尺寸：16:9，按屏幕大小自适应（默认占屏约 56%）
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()

        def _fit_16x9(ratio=0.56, min_w=960, min_h=540):
            w = int(sw * ratio)
            h = int(w * 9 / 16)
            # 高度受屏幕限制时反推宽度
            max_h = sh - 120
            max_w = sw - 80
            if h > max_h:
                h = max_h
                w = int(h * 16 / 9)
            if w > max_w:
                w = max_w
                h = int(w * 9 / 16)
            w = max(min_w, w)
            h = max(min_h, h)
            return w, h

        w = h = None
        geo = str(self.cfg.get("window_geometry", "") or "").strip()
        try:
            m = re.match(r"^(\d+)x(\d+)$", geo)
            if m:
                w, h = int(m.group(1)), int(m.group(2))
        except Exception:
            w = h = None

        if not w or not h or w < 600 or h < 400:
            w, h = _fit_16x9()

        # 限制不超出屏幕
        w = min(w, sw - 80)
        h = min(h, sh - 120)

        root.geometry("%dx%d+%d+%d" % (
            w, h,
            max(0, (sw - w) // 2),
            max(0, (sh - h) // 2 - 30)))

        # 上次是最大化则恢复最大化
        if self.cfg.get("window_state") == "zoomed":
            try:
                root.after(60, lambda: root.state("zoomed"))
            except Exception:
                pass

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Configure>", self._on_root_resize)
        # 首次关闭时提示"已最小化到托盘"
        if HAS_TRAY and not self.cfg.get("tray_hint_shown"):
            def _tray_hint():
                try:
                    messagebox.showinfo(
                        "猫猫 Agent",
                        "程序已最小化到系统托盘（右下角）。\n"
                        "双击托盘图标可重新打开窗口，右键可退出。")
                except Exception:
                    pass
                self.cfg["tray_hint_shown"] = True
                try:
                    from config import save_config
                    save_config(self.cfg)
                except Exception:
                    pass
            self._tray_hint_fn = _tray_hint

        body = tk.Frame(root, bg=c["bg_main"])
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)
        self._build_main_area(body)

        self._pump_ui_queue()
        return root

    def _on_root_resize(self, e):
        if e.widget is not self.root:
            return
        if getattr(self, "_resize_job", None):
            try:
                self.root.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.root.after(220, self._save_geometry)

    def _save_geometry(self):
        """记住用户手动调整后的窗口尺寸（最大化时不覆盖）。"""
        self._resize_job = None
        try:
            state = self.root.state()
            if state == "zoomed":
                self.cfg["window_state"] = "zoomed"
                return
            self.cfg["window_state"] = "normal"
            geo = self.root.geometry()          # 形如 1440x810+560+315
            size = geo.split("+")[0]
            if "x" in size:
                w, h = size.split("x")
                if int(w) > 400 and int(h) > 300:   # 过滤掉异常中间态
                    self.cfg["window_geometry"] = size
        except Exception:
            pass

    # ================= 侧边栏 =================
    def _build_sidebar(self, parent):
        c = self.C
        sb = tk.Frame(parent, bg=c["bg_sidebar"], width=250)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        self._sb = sb
        self._theme(sb, bg="bg_sidebar")

        tk.Frame(parent, bg=c["border"], width=1).pack(side="left", fill="y")

        inner = tk.Frame(sb, bg=c["bg_sidebar"])
        inner.pack(fill="both", expand=True, padx=12, pady=12)
        self._theme(inner, bg="bg_sidebar")

        # 新建对话
        nb = tk.Label(inner, text="＋   新建对话", bg=c["bg_main"],
                      fg=c["text_main"], font=self.f_body_b,
                      anchor="w", padx=12, pady=10, cursor="hand2")
        nb.pack(fill="x", pady=(0, 12))
        self._theme(nb, bg="bg_main", fg="text_main")
        self._hover_bind(nb, "border", "bg_main")
        nb.bind("<Button-1>", lambda e: self.new_session())

        # 会话列表
        wrap, holder = self.make_scroll_area(inner, "bg_sidebar")
        wrap.pack(fill="both", expand=True)
        self.sess_holder = holder

        # 底部
        tk.Frame(inner, bg=c["border"], height=1).pack(fill="x", pady=(8, 0))

        # 主题切换行
        trow = tk.Frame(inner, bg=c["bg_sidebar"])
        trow.pack(fill="x", pady=(8, 2))
        self._theme(trow, bg="bg_sidebar")
        tl = tk.Label(trow, text="深色模式", bg=c["bg_sidebar"],
                      fg=c["text_main"], font=self.f_small, anchor="w")
        tl.pack(side="left")
        self._theme(tl, bg="bg_sidebar", fg="text_main")
        sw, getter, setter = self.make_switch(
            trow, value=(self.theme_name == "dark"),
            command=self._on_theme_switch)
        sw.pack(side="right")
        self._theme_switch_set = setter

        # 局域网广播行
        brow = tk.Frame(inner, bg=c["bg_sidebar"])
        brow.pack(fill="x", pady=(2, 6))
        self._theme(brow, bg="bg_sidebar")
        bl = tk.Label(brow, text="局域网广播", bg=c["bg_sidebar"],
                      fg=c["text_main"], font=self.f_small, anchor="w")
        bl.pack(side="left")
        self._theme(bl, bg="bg_sidebar", fg="text_main")
        bsw, bget, bset = self.make_switch(
            brow, value=(self.cfg.get("http_host", "127.0.0.1") in ("0.0.0.0", "+", "*")),
            command=self._on_lan_switch)
        bsw.pack(side="right")
        self._lan_switch_set = bset

        # 设置
        st = tk.Label(inner, text="⚙   设置", bg=c["bg_sidebar"],
                      fg=c["text_main"], font=self.f_body,
                      anchor="w", padx=10, pady=9, cursor="hand2")
        st.pack(fill="x", pady=(4, 0))
        self._theme(st, bg="bg_sidebar", fg="text_main")
        self._hover_bind(st, "hover", "bg_sidebar")
        st.bind("<Button-1>", lambda e: self.open_settings())

    def _hover_bind(self, w, hover_key, base_key):
        w.bind("<Enter>", lambda e: w.configure(bg=self.C[hover_key]), add="+")
        w.bind("<Leave>", lambda e: w.configure(bg=self.C[base_key]), add="+")

    # ================= 主区 =================
    def _build_main_area(self, parent):
        c = self.C
        right = tk.Frame(parent, bg=c["bg_main"])
        right.pack(side="left", fill="both", expand=True)
        self._theme(right, bg="bg_main")
        self._right = right

        # 输入区先占位（bottom），再让聊天区填充剩余，避免缩放错乱
        self._build_input_area(right)

        wrap = tk.Frame(right, bg=c["bg_main"])
        wrap.pack(side="top", fill="both", expand=True)
        self._theme(wrap, bg="bg_main")

        canvas = tk.Canvas(wrap, bg=c["bg_main"], highlightthickness=0, bd=0)
        vsb = self.make_vscroll(wrap, canvas.yview, "bg_main")
        canvas.configure(yscrollcommand=self._autohide_scrollbar(canvas, vsb))
        canvas.pack(side="left", fill="both", expand=True)
        self.chat_canvas = canvas
        self._theme(canvas, bg="bg_main")

        inner = tk.Frame(canvas, bg=c["bg_main"])
        self.chat_inner = inner
        self._theme(inner, bg="bg_main")
        self._chat_win = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _sync_region(_e=None):
            try:
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass
            # 新增内容后重新挂滚轮，保证新区块也能滚
            self._bind_wheel_tree(inner, canvas)

        inner.bind("<Configure>", _sync_region)
        canvas.bind("<Configure>", self._on_chat_resize)
        self._bind_wheel_tree(canvas, canvas)
        self._bind_wheel_tree(inner, canvas)

    def _on_chat_resize(self, e):
        pad = max(28, int(e.width * 0.09))
        try:
            self.chat_canvas.itemconfig(self._chat_win, width=e.width)
            self.chat_inner.configure(padx=pad)
        except Exception:
            pass
        self._sync_chat_height()

    def _sync_chat_height(self):
        """欢迎态时把内容区撑满可视高度，让欢迎语居中。"""
        try:
            if getattr(self, "_welcome_mode", False):
                self.chat_canvas.itemconfig(
                    self._chat_win, height=self.chat_canvas.winfo_height())
            else:
                self.chat_canvas.itemconfig(self._chat_win, height=0)
        except Exception:
            pass

    def _on_chat_wheel(self, e):
        return self._wheel_step(self.chat_canvas, e.delta)

    # ================= 输入区 =================
    def _build_input_area(self, parent):
        c = self.C
        wrap = tk.Frame(parent, bg=c["bg_main"])
        wrap.pack(side="bottom", fill="x", pady=(0, 10))
        self._theme(wrap, bg="bg_main")
        self._input_wrap = wrap

        holder = tk.Frame(wrap, bg=c["bg_main"])
        holder.pack(fill="x", padx=48)
        self._theme(holder, bg="bg_main")
        self._input_holder = holder

        self.attach_bar = tk.Frame(holder, bg=c["bg_main"])
        self._theme(self.attach_bar, bg="bg_main")

        card = tk.Frame(holder, bg=c["bg_card"], highlightthickness=1,
                        highlightbackground=c["border"])
        card.pack(fill="x")
        self._theme(card, bg="bg_card")
        self.input_border = card

        # 按钮列先 pack（side=right），否则会被左侧可伸缩的文本框挤掉
        btn_col = tk.Frame(card, bg=c["bg_card"])
        btn_col.pack(side="right", fill="y", padx=(6, 8), pady=8)
        self._theme(btn_col, bg="bg_card")

        text_wrap = tk.Frame(card, bg=c["bg_card"])
        text_wrap.pack(side="left", fill="both", expand=True)
        self._theme(text_wrap, bg="bg_card")

        self.input_text = tk.Text(
            text_wrap, height=3, wrap="word", bg=c["bg_card"], fg=c["text_main"],
            font=self.f_body, bd=0, highlightthickness=0,
            insertbackground=c["text_main"], padx=14, pady=12,
            spacing1=3, spacing3=3)
        self.input_text.pack(fill="both", expand=True)
        self._theme(self.input_text, bg="bg_card", fg="text_main",
                    insertbackground="text_main")

        def vbtn(text, cmd, primary=False):
            lb = tk.Label(btn_col, text=text,
                          bg=c["primary"] if primary else c["bg_main"],
                          fg="#ffffff" if primary else c["text_main"],
                          font=self.f_small, cursor="hand2",
                          padx=14, pady=6, anchor="center")
            lb.pack(fill="x", pady=3)
            if primary:
                self._theme(lb, bg="primary")
            else:
                self._theme(lb, bg="bg_main", fg="text_main")
            lb.bind("<Button-1>", lambda e: cmd())
            if primary:
                lb.bind("<Enter>", lambda e: lb.configure(
                    bg=self.C["primary_hover"]), add="+")
                lb.bind("<Leave>", lambda e: lb.configure(
                    bg=self.C["primary"] if not self.busy
                    else self.C["border_strong"]), add="+")
            else:
                lb.bind("<Enter>", lambda e: lb.configure(
                    bg=self.C["bg_card_hover"]), add="+")
                lb.bind("<Leave>", lambda e: lb.configure(
                    bg=self.C["bg_main"]), add="+")
            return lb

        vbtn("📎 上传图片", self.pick_images)
        vbtn("📎 上传文件", self.pick_files)
        self.btn_send = vbtn("发送", self.send_message, primary=True)
        self.btn_send.pack_configure(fill="both", expand=True, pady=(3, 0))

        # ⭐️ 停止按钮：默认隐藏，busy 时显示，点击置 stop_flag 中断 agent loop
        self.btn_stop = tk.Label(btn_col, text="⏹ 停止",
                                 bg=c["bg_main"], fg=c["text_main"],
                                 font=self.f_small, cursor="hand2",
                                 padx=14, pady=6, anchor="center")
        self._theme(self.btn_stop, bg="bg_main", fg="text_main")
        self.btn_stop.bind("<Button-1>", lambda e: self.stop_current_task())
        self.btn_stop.bind("<Enter>", lambda e: self.btn_stop.configure(
            bg=self.C["bg_card_hover"]), add="+")
        self.btn_stop.bind("<Leave>", lambda e: self.btn_stop.configure(
            bg=self.C["bg_main"]), add="+")
        # 初始隐藏（不 pack）

        sbar = tk.Frame(wrap, bg=c["bg_main"])
        sbar.pack(fill="x", padx=50, pady=(6, 0))
        self._theme(sbar, bg="bg_main")
        self._status_bar = sbar

        def pill(name):
            lb = tk.Label(sbar, text="", bg=c["bg_main"], fg=c["text_muted"],
                          font=self.f_tiny, cursor="hand2", padx=6, pady=2)
            lb.pack(side="left", padx=(0, 4))
            self._theme(lb, bg="bg_main", fg="text_muted")
            lb.bind("<Enter>", lambda e: lb.configure(fg=c["primary"]), add="+")
            lb.bind("<Leave>", lambda e: lb.configure(fg=c["text_muted"]), add="+")
            return lb

        self.pill_mode = pill("mode")
        self.pill_model = pill("model")

        self.hint = tk.Label(sbar, text="Enter 发送 · Shift+Enter 换行",
                             bg=c["bg_main"], fg=c["text_muted"],
                             font=self.f_tiny, anchor="e")
        self.hint.pack(side="right")
        self._theme(self.hint, bg="bg_main", fg="text_muted")

        self.pill_mode.bind("<Button-1>", lambda e: self.toggle_loop_mode())
        self.pill_model.bind("<Button-1>", lambda e: self.open_settings())

        self.input_text.bind("<KeyRelease>", self._autosize_input)
        self.input_text.bind("<Return>", self._on_return)
        self.input_text.bind("<FocusIn>", lambda e: card.configure(
            highlightbackground=self.C["primary"]))
        self.input_text.bind("<FocusOut>", lambda e: card.configure(
            highlightbackground=self.C["border"]))

        self._update_status_bar()

    def _save_cfg_field(self, key, value):
        """改单个配置项后立即落盘。"""
        try:
            self.cfg[key] = value
            from config import save_config
            save_config(self.cfg)
        except Exception:
            pass

    # ================= 底部状态栏 =================
    def _current_model_label(self):
        """取当前启用模型的显示名。"""
        try:
            idx = int(self.cfg.get("current_api_index", 0))
            profs = self.cfg.get("api_profiles", []) or []
            if 0 <= idx < len(profs):
                p = profs[idx]
                name = (p.get("name") or "").strip()
                model = (p.get("model") or "").strip()
                return name or model or "未配置"
        except Exception:
            pass
        return "未配置"

    def _update_status_bar(self):
        """刷新底部三个胶囊：任务模式 / 当前模型 / 视觉类型。"""
        try:
            loop = bool(self.cfg.get("auto_loop", False))
            self.pill_mode.configure(
                text=("持续任务" if loop else "单次任务"))
            self.pill_model.configure(text=self._current_model_label())
        except Exception:
            pass

    def toggle_loop_mode(self):
        """点击切换 单次 / 持续 任务模式。"""
        try:
            self.cfg["auto_loop"] = not bool(self.cfg.get("auto_loop", False))
            self._save_cfg_field("auto_loop", self.cfg["auto_loop"])
        except Exception:
            pass
        self._update_status_bar()

    def _autosize_input(self, e=None):
        try:
            content = self.input_text.get("1.0", "end-1c")
            width_chars = max(10, self.input_text.winfo_width() // 9)
            lines = 0
            for seg in content.split("\n"):
                lines += max(1, (len(seg) + width_chars - 1) // width_chars)
            # 起底 3 行（和参考样式一致），最多 9 行
            self.input_text.configure(height=max(3, min(9, lines)))
        except Exception:
            pass

    def _on_return(self, e):
        if e.state & 0x0001:
            return None
        self.send_message()
        return "break"

    # ================= 附件 =================
    def pick_images(self):
        paths = filedialog.askopenfilenames(
            title="选择图片",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"),
                       ("所有文件", "*.*")])
        for p in paths or []:
            self._add_attachment("image", p)

    def pick_files(self):
        paths = filedialog.askopenfilenames(
            title="选择文件", filetypes=[("所有文件", "*.*")])
        for p in paths or []:
            self._add_attachment("file", p)

    def _add_attachment(self, kind, path):
        try:
            name = os.path.basename(path)
            size = os.path.getsize(path)
            if size > 20 * 1024 * 1024:
                messagebox.showwarning("文件过大", "单个文件请控制在 20MB 以内。")
                return
            item = {"kind": kind, "path": path, "name": name, "size": size}
            if kind == "image":
                with open(path, "rb") as f:
                    raw = f.read()
                ext = os.path.splitext(path)[1].lower().lstrip(".")
                mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png",
                        "webp": "webp", "bmp": "bmp", "gif": "gif"}.get(ext, "png")
                item["mime"] = mime
                item["b64"] = base64.b64encode(raw).decode("ascii")
            else:
                # 文本类文件直接读内容，二进制只记路径
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        item["text"] = f.read()[:20000]
                except Exception:
                    item["text"] = None
            self.attachments.append(item)
            self._render_attachments()
        except Exception as e:
            messagebox.showerror("添加失败", str(e))

    def _render_attachments(self):
        c = self.C
        for w in self.attach_bar.winfo_children():
            w.destroy()

        if not self.attachments:
            self.attach_bar.pack_forget()
            return

        self.attach_bar.pack(fill="x", pady=(0, 6), before=self.input_border)

        row = tk.Frame(self.attach_bar, bg=c["bg_main"])
        row.pack(anchor="w")
        self._theme(row, bg="bg_main")

        for idx, item in enumerate(self.attachments):
            chip = tk.Frame(row, bg=c["bg_card"], highlightthickness=1,
                            highlightbackground=c["border"])
            chip.pack(side="left", padx=(0, 8), pady=2)
            self._theme(chip, bg="bg_card")
            try:
                chip.configure(highlightbackground=c["border"])
            except Exception:
                pass

            if item["kind"] == "image" and HAS_PIL:
                try:
                    im = Image.open(item["path"])
                    im.thumbnail((56, 56))
                    photo = ImageTk.PhotoImage(im)
                    lbl = tk.Label(chip, image=photo, bg=c["bg_card"], bd=0)
                    lbl.image = photo
                    lbl.pack(side="left", padx=6, pady=6)
                except Exception:
                    tk.Label(chip, text="🖼", bg=c["bg_card"], fg=c["text_muted"],
                             font=self.f_body).pack(side="left", padx=8, pady=8)
            else:
                icon = "🖼" if item["kind"] == "image" else "📄"
                tk.Label(chip, text=icon, bg=c["bg_card"], fg=c["text_muted"],
                         font=self.f_icon).pack(side="left", padx=8, pady=6)

            nm = item["name"]
            if len(nm) > 18:
                nm = nm[:15] + "…"
            tk.Label(chip, text=nm, bg=c["bg_card"], fg=c["text_main"],
                     font=self.f_tiny).pack(side="left", padx=(0, 6))

            x = tk.Label(chip, text="×", bg=c["bg_card"], fg=c["text_muted"],
                         font=(FONT_FAMILY, 11), cursor="hand2", padx=4)
            x.pack(side="left")
            x.bind("<Button-1>", lambda e, i=idx: self._remove_attachment(i))

    def _remove_attachment(self, idx):
        try:
            self.attachments.pop(idx)
        except Exception:
            pass
        self._render_attachments()

    def _build_content_payload(self, text):
        """把附件拼成 OpenAI 多模态 content 结构。"""
        imgs = [a for a in self.attachments if a["kind"] == "image"]
        files = [a for a in self.attachments if a["kind"] == "file"]

        # 文件内容以文本形式附在消息里
        extra = []
        for f in files:
            if f.get("text"):
                extra.append("【附件：%s】\n%s" % (f["name"], f["text"].strip()))
            else:
                extra.append("【附件：%s】(%s，二进制文件，路径 %s)"
                             % (f["name"], f["size"], f["path"]))

        full_text = text
        if extra:
            full_text = text + "\n\n" + "\n\n".join(extra)

        if not imgs:
            return full_text

        parts = [{"type": "text", "text": full_text}]
        for a in imgs:
            mime = a.get("mime") or "png"
            parts.append({
                "type": "image_url",
                "image_url": {"url": "data:image/%s;base64,%s" % (mime, a.get("b64", ""))}
            })
        return parts

    # ================= 消息渲染 =================
    def clear_chat(self):
        for w in self.chat_inner.winfo_children():
            w.destroy()
        self._msg_count = 0

    def show_welcome(self):
        self.clear_chat()
        c = self.C
        # 欢迎态：让内容区撑满可视高度，欢迎语垂直居中
        self._welcome_mode = True

        # 用 place 把欢迎语整体放在可视区中央，窗口缩放也跟着居中
        box = tk.Frame(self.chat_inner, bg=c["bg_main"])
        self._theme(box, bg="bg_main")
        box.place(relx=0.5, rely=0.5, anchor="center")

        t = tk.Label(box, text="你好，我是猫猫 👋",
                     bg=c["bg_main"], fg=c["text_main"], font=self.f_welcome)
        t.pack(pady=(0, 12))
        self._theme(t, bg="bg_main")

        s = tk.Label(box,
                     text="我可以帮你操作电脑、写代码、查资料。\n"
                          "可以上传图片或文件，也可以直接在下面输入。",
                     bg=c["bg_main"], fg=c["text_muted"],
                     font=self.f_welcome2, justify="center")
        s.pack()
        self._theme(s, bg="bg_main", fg="text_muted")

        self._msg_count = 0
        self._sync_chat_height()


    # ================= Markdown 渲染 =================
    def _split_markdown(self, text):
        FENCE = chr(96) * 3
        NL = chr(10)
        parts = []
        lines = text.split(NL)
        buf = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.strip().startswith(FENCE):
                lang = line.strip()[3:].strip()
                j = i + 1
                code_lines = []
                while j < len(lines) and not lines[j].strip().startswith(FENCE):
                    code_lines.append(lines[j])
                    j += 1
                if buf:
                    parts.append(("text", NL.join(buf)))
                    buf = []
                parts.append(("code", lang, NL.join(code_lines)))
                i = j + 1
            else:
                buf.append(line)
                i += 1
        if buf:
            parts.append(("text", NL.join(buf)))
        return parts

    def _highlight(self, code, lang):
        import re as _re
        lang = (lang or "").lower()
        NL = chr(10)
        DQ = chr(34)
        SQ = chr(39)
        rules = []
        if lang in ("python", "py", ""):
            rules = [
                (r"#[^" + NL + r"]*", "cmt"),
                (DQ + r"[^" + DQ + NL + r"]*" + DQ, "str"),
                (SQ + r"[^" + SQ + NL + r"]*" + SQ, "str"),
                (r"\b(?:def|class|return|if|elif|else|for|while|try|except|"
                 r"finally|import|from|as|with|lambda|yield|pass|break|"
                 r"continue|and|or|not|in|is|None|True|False|async|await|self)\b",
                 "kw"),
                (r"\b\d+(?:\.\d+)?\b", "num"),
            ]
        elif lang in ("js", "javascript", "ts", "json"):
            rules = [
                (r"//[^" + NL + r"]*", "cmt"),
                (DQ + r"[^" + DQ + NL + r"]*" + DQ, "str"),
                (SQ + r"[^" + SQ + NL + r"]*" + SQ, "str"),
                (r"\b(?:function|const|let|var|return|if|else|for|while|"
                 r"class|new|this|async|await|import|export|from|true|false|"
                 r"null|undefined)\b", "kw"),
                (r"\b\d+(?:\.\d+)?\b", "num"),
            ]
        elif lang in ("html", "xml"):
            rules = [(r"</?[\w-]+", "kw"),
                     (DQ + r"[^" + DQ + NL + r"]*" + DQ, "str")]
        elif lang in ("bash", "sh", "shell", "powershell", "ps1"):
            rules = [(r"#[^" + NL + r"]*", "cmt"),
                     (DQ + r"[^" + DQ + NL + r"]*" + DQ, "str"),
                     (r"\b(?:if|then|else|fi|for|do|done|while|function|"
                      r"echo|export|cd|printf|pip|python|npm|git)\b", "kw")]
        if not rules:
            return [(code, None)]

        spans = []
        for pat, kind in rules:
            for m in _re.finditer(pat, code, _re.MULTILINE):
                spans.append((m.start(), m.end(), kind))
        spans.sort(key=lambda x: (x[0], -x[1]))
        picked = []
        last = -1
        for s, e, k in spans:
            if s >= last:
                picked.append((s, e, k))
                last = e

        out = []
        cursor = 0
        for s, e, k in picked:
            if s > cursor:
                out.append((code[cursor:s], None))
            out.append((code[s:e], k))
            cursor = e
        if cursor < len(code):
            out.append((code[cursor:], None))
        return out


    def _render_code_block(self, parent, code, lang=""):
        c = self.C
        box = tk.Frame(parent, bg=c["code_bg"], highlightthickness=1,
                       highlightbackground=c["border"])
        box.pack(fill="x", pady=6, anchor="w")
        self._theme(box, bg="code_bg")

        bar = tk.Frame(box, bg=c["code_bg"])
        bar.pack(fill="x", padx=10, pady=(6, 0))
        self._theme(bar, bg="code_bg")

        lb = tk.Label(bar, text=(lang or "code"), bg=c["code_bg"],
                      fg="#7a7a7a", font=self.f_tiny)
        lb.pack(side="left")
        self._theme(lb, bg="code_bg")

        cp = tk.Label(bar, text="复制", bg=c["code_bg"], fg="#7a7a7a",
                      font=self.f_tiny, cursor="hand2", padx=4)
        cp.pack(side="right")
        self._theme(cp, bg="code_bg")

        def do_copy(e=None):
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(code)
                cp.configure(text="已复制", fg=self.C["primary"])
                self.root.after(1200, lambda: cp.configure(
                    text="复制", fg="#7a7a7a"))
            except Exception:
                pass
        cp.bind("<Button-1>", do_copy)

        body = tk.Frame(box, bg=c["code_bg"])
        body.pack(fill="x", padx=10, pady=(2, 8))
        self._theme(body, bg="code_bg")

        nlines = max(1, code.count(chr(10)) + 1)
        t = tk.Text(body, height=min(nlines, 28), wrap="none",
                    bg=c["code_bg"], fg=c["code_text"], font=self.f_code,
                    bd=0, highlightthickness=0, padx=0, pady=0,
                    insertbackground=c["code_text"])
        t.pack(side="left", fill="x", expand=True)

        t.tag_configure("cmt", foreground="#6a9955")
        t.tag_configure("str", foreground="#ce9178")
        t.tag_configure("kw", foreground="#569cd6")
        t.tag_configure("num", foreground="#b5cea8")

        for seg, kind in self._highlight(code, lang):
            if kind:
                start = t.index("end-1c")
                t.insert("end", seg)
                t.tag_add(kind, start, "end-1c")
            else:
                t.insert("end", seg)

        t.configure(state="disabled")
        self._theme(t, bg="code_bg", fg="code_text",
                    insertbackground="code_text")

        hsb = tk.Scrollbar(body, orient="horizontal", command=t.xview,
                           width=8, relief="flat", bd=0)
        t.configure(xscrollcommand=hsb.set)
        # 仅在内容较宽时显示横向滚动条
        def _maybe_show_hsb(e=None):
            try:
                widest = max((len(ln) for ln in code.split(chr(10))), default=0)
                if widest > 78:
                    hsb.pack(fill="x", pady=(2, 0))
            except Exception:
                pass
        box.after(60, _maybe_show_hsb)

        return box

    def _render_rich_text(self, parent, text, bg_key="bg_main",
                          fg_key="text_main", wraplength=660, is_user=False):
        parts = self._split_markdown(text)
        has_code = any(p[0] == "code" for p in parts)
        if not has_code:
            lb = tk.Label(parent, text=text, bg=self.C[bg_key],
                          fg=self.C[fg_key], font=self.f_body,
                          justify="left", wraplength=wraplength,
                          padx=14 if is_user else 2, pady=10 if is_user else 2)
            lb.pack(anchor="w")
            self._theme(lb, bg=bg_key, fg=fg_key)
            return lb

        holder = tk.Frame(parent, bg=self.C[bg_key])
        holder.pack(fill="x", anchor="w")
        self._theme(holder, bg=bg_key)

        for part in parts:
            if part[0] == "text":
                if not part[1].strip():
                    continue
                lb = tk.Label(holder, text=part[1], bg=self.C[bg_key],
                              fg=self.C[fg_key], font=self.f_body,
                              justify="left", wraplength=wraplength,
                              padx=14 if is_user else 2,
                              pady=10 if is_user else 2)
                lb.pack(anchor="w")
                self._theme(lb, bg=bg_key, fg=fg_key)
            else:
                self._render_code_block(holder, part[2], part[1])
        return holder

    def add_message(self, role, content, images=None):
        c = self.C
        if getattr(self, "_msg_count", 0) == 0:
            self.clear_chat()
        if getattr(self, "_welcome_mode", False):
            self._welcome_mode = False
            try:
                self.chat_canvas.itemconfig(self._chat_win, height=0)
            except Exception:
                pass
        self._msg_count = getattr(self, "_msg_count", 0) + 1

        is_user = role in ("user", "你")
        is_ai = role in ("AI", "ai")
        name = "你" if is_user else ("猫猫" if is_ai else role)

        row = tk.Frame(self.chat_inner, bg=c["bg_main"])
        row.pack(fill="x", pady=(0, 16))
        self._theme(row, bg="bg_main")

        wrap = tk.Frame(row, bg=c["bg_main"])
        self._theme(wrap, bg="bg_main")

        # 名字
        nm = tk.Label(wrap, text=name, bg=c["bg_main"], fg=c["text_muted"],
                      font=self.f_small_b)
        nm.pack(anchor="e" if is_user else "w", padx=2, pady=(0, 3))
        self._theme(nm, bg="bg_main", fg="text_muted")

        # 气泡
        if is_user:
            wrap.pack(side="right", anchor="e")
            bubble = tk.Frame(wrap, bg=c["user_bg"])
            bubble.pack(anchor="e")
            self._theme(bubble, bg="user_bg")
            self._render_rich_text(bubble, content, bg_key="user_bg",
                                   fg_key="text_main", wraplength=560,
                                   is_user=True)
        else:
            wrap.pack(side="left", anchor="w")
            if role in ("执行", "结果"):
                bubble = tk.Frame(wrap, bg=c["code_bg"])
                bubble.pack(anchor="w")
                self._theme(bubble, bg="code_bg")
                txt = tk.Label(bubble, text=content, bg=c["code_bg"], fg=c["code_text"],
                               font=self.f_code, justify="left", wraplength=640,
                               padx=12, pady=10)
                txt.pack()
                self._theme(txt, bg="code_bg", fg="code_text")
            else:
                # AI 消息支持 Markdown：围栏代码块自动高亮 + 复制按钮
                self._render_rich_text(wrap, content, bg_key="bg_main",
                                       fg_key="text_main", wraplength=660,
                                       is_user=False)

        # 图片缩略（用户发的图）
        for path in (images or []):
            if not HAS_PIL:
                continue
            try:
                im = Image.open(path)
                im.thumbnail((240, 240))
                photo = ImageTk.PhotoImage(im)
                lb = tk.Label(wrap, image=photo, bg=c["bg_main"], bd=1,
                              relief="solid")
                lb.image = photo
                lb.pack(anchor="e" if is_user else "w", pady=(4, 0))
                self._theme(lb, bg="bg_main")
            except Exception:
                pass

        self._scroll_bottom()

    def add_pending(self):
        c = self.C
        if getattr(self, "_msg_count", 0) == 0:
            self.clear_chat()
        row = tk.Frame(self.chat_inner, bg=c["bg_main"])
        row.pack(fill="x", pady=(0, 16))
        self._theme(row, bg="bg_main")
        lb = tk.Label(row, text="猫猫  ·  正在思考…", bg=c["bg_main"],
                      fg=c["text_muted"], font=self.f_body, anchor="w")
        lb.pack(anchor="w", padx=2)
        self._theme(lb, bg="bg_main", fg="text_muted")
        self._pending_row = row
        self._scroll_bottom()

    def remove_pending(self):
        w = getattr(self, "_pending_row", None)
        try:
            if w is not None and w.winfo_exists():
                w.destroy()
        except Exception:
            pass
        self._pending_row = None

    def _scroll_bottom(self):
        def _do():
            try:
                self.chat_canvas.update_idletasks()
                self.chat_canvas.yview_moveto(1.0)
            except Exception:
                pass
        try:
            self.root.after(30, _do)
        except Exception:
            pass

    # ================= 会话 =================
    def refresh_session_list(self):
        c = self.C
        for w in self.sess_holder.winfo_children():
            w.destroy()

        # ⭐️ session 插件被禁用时，侧边栏只显示提示，不崩溃
        if self.sm is None:
            tk.Label(self.sess_holder,
                     text="会话插件已禁用",
                     bg=c["bg_sidebar"], fg=c["text_muted"],
                     font=self.f_small).pack(pady=12)
            return

        sessions = [(sid, d.get("title", "新对话") or "新对话",
                     d.get("updated", 0), bool(d.get("pinned")))
                    for sid, d in self.sm.sessions.items()]
        # 置顶优先，其次按更新时间倒序
        sessions.sort(key=lambda x: (x[3], x[2]), reverse=True)

        for sid, title, _u, pinned in sessions:
            active = (sid == self.sm.current_id)
            text = ("📌 " + title) if pinned else title
            lb = tk.Label(self.sess_holder, text=text,
                          bg=c["primary_soft"] if active else c["bg_sidebar"],
                          fg=c["primary"] if active else c["text_main"],
                          font=self.f_small_b if active else self.f_small,
                          anchor="w", padx=10, pady=7, cursor="hand2")
            lb.pack(fill="x", pady=1)
            if not active:
                self._hover_bind(lb, "hover", "bg_sidebar")
            lb.bind("<Button-1>", lambda e, s=sid: self.switch_session(s), add="+")
            lb.bind("<Button-3>", lambda e, s=sid: self._session_menu(e, s))
            # 双击重命名
            lb.bind("<Double-Button-1>", lambda e, s=sid: self._rename_session(s))

        # 列表重建后重新挂滚轮，并让滚动条按需出现
        try:
            cv = getattr(self.sess_holder, "_scroll_canvas", None)
            if cv is not None:
                cv.update_idletasks()
                cv.configure(scrollregion=cv.bbox("all"))
                self._bind_wheel_tree(self.sess_holder, cv)
        except Exception:
            pass

    def schedule_session_refresh(self, delay=150):
        """合并短时间内的多次刷新请求，避免列表反复重建导致跳动。"""
        if getattr(self, "_sess_refresh_job", None):
            try:
                self.root.after_cancel(self._sess_refresh_job)
            except Exception:
                pass
        try:
            self._sess_refresh_job = self.root.after(
                delay, self._do_session_refresh)
        except Exception:
            self._do_session_refresh()

    def _do_session_refresh(self):
        self._sess_refresh_job = None
        try:
            self.refresh_session_list()
        except Exception:
            pass

    def _session_menu(self, event, sid):
        c = self.C
        d = self.sm.sessions.get(sid, {}) if self.sm else {}
        m = tk.Menu(self.root, tearoff=0,
                    bg=c["bg_card"], fg=c["text_main"],
                    activebackground=c["primary"], activeforeground="#ffffff",
                    bd=0, relief="flat")
        pin_txt = "取消置顶" if d.get("pinned") else "置顶"
        m.add_command(label=pin_txt, command=lambda: self._pin_session(sid))
        m.add_command(label="重命名", command=lambda: self._rename_session(sid))
        m.add_command(label="导出对话", command=lambda: self._export_session(sid))
        m.add_separator()
        m.add_command(label="删除", command=lambda: self._delete_session(sid))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _pin_session(self, sid):
        if self.sm is None:
            return
        self.sm.toggle_pin(sid)
        self.refresh_session_list()

    def _rename_session(self, sid):
        if self.sm is None:
            return
        d = self.sm.sessions.get(sid, {})
        cur = d.get("title", "")
        try:
            from tkinter import simpledialog
            new = simpledialog.askstring("重命名对话", "新标题：",
                                         initialvalue=cur, parent=self.root)
        except Exception:
            return
        if new is None:
            return
        new = new.strip()
        if not new:
            return
        self.sm.update_title(sid, new)
        self.refresh_session_list()

    def _delete_session(self, sid):
        if self.sm is None:
            return
        d = self.sm.sessions.get(sid, {})
        title = d.get("title", "该对话")
        try:
            if not messagebox.askyesno("删除对话",
                                       "确定删除「%s」？此操作不可恢复。" % title,
                                       parent=self.root):
                return
        except Exception:
            return
        self.sm.delete(sid)
        self.refresh_session_list()
        self.load_history()

    def _export_session(self, sid):
        if self.sm is None:
            return
        d = self.sm.sessions.get(sid, {})
        title = (d.get("title") or "对话").replace("\\", "_").replace("/", "_")
        try:
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(
                parent=self.root, title="导出对话",
                defaultextension=".md",
                initialfile="%s.md" % title,
                filetypes=[("Markdown", "*.md"), ("文本", "*.txt"), ("全部", "*.*")])
        except Exception:
            return
        if not path:
            return
        try:
            lines = ["# %s" % (d.get("title") or "对话"), ""]
            for msg in d.get("messages", []):
                role = msg.get("role", "")
                if role == "system":
                    continue
                content = msg.get("content", "")
                if isinstance(content, list):
                    parts = []
                    for it in content:
                        if isinstance(it, dict) and it.get("type") == "text":
                            parts.append(it.get("text", ""))
                    content = "\n".join(parts)
                who = "🧑 用户" if role == "user" else "🐱 猫猫"
                lines.append("## %s" % who)
                lines.append("")
                lines.append(str(content))
                lines.append("")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            messagebox.showinfo("导出完成", "已导出到：\n%s" % path, parent=self.root)
        except Exception as e:
            messagebox.showerror("导出失败", str(e), parent=self.root)

    def switch_session(self, sid):
        if self.busy or self.sm is None:
            return
        self.sm.current_id = sid
        self.refresh_session_list()
        self.load_history()

    def new_session(self):
        if self.busy or self.sm is None:
            return
        self.sm.create_new()
        self.refresh_session_list()
        self.show_welcome()

    def load_history(self):
        if self.sm is None:
            self.clear_chat()
            self.show_welcome()
            return
        sess = self.sm.get_current()
        self.clear_chat()
        any_msg = False
        for msg in sess.get("messages", []):
            if msg.get("role") == "system":
                continue
            content = msg.get("content", "")
            imgs = []
            if isinstance(content, list):
                texts = []
                for item in content:
                    if item.get("type") == "text":
                        texts.append(item.get("text", ""))
                    # 历史里的 base64 图片不重新解码显示（体积大），仅提示
                content = "\n".join(t for t in texts if t) or "[图片]"
            role = "user" if msg.get("role") == "user" else "AI"
            self.add_message(role, content, imgs)
            any_msg = True
        if not any_msg:
            self.show_welcome()
        else:
            self._scroll_bottom()

    # ================= 发送 =================
    def send_message(self):
        if self.busy:
            return
        if self.sm is None:
            self.add_message("系统", "会话插件（session）已禁用，无法发送消息。"
                                     "请到 设置 → 插件 中重新启用并重启程序。")
            return
        text = self.input_text.get("1.0", "end-1c").strip()
        if not text and not self.attachments:
            return

        payload = self._build_content_payload(text)
        img_paths = [a["path"] for a in self.attachments if a["kind"] == "image"]
        display = text or "（仅附件）"

        self.input_text.delete("1.0", "end")
        self._autosize_input()

        sess = self.sm.get_current()
        if sess.get("title") == "新对话":
            self.sm.update_title(self.sm.current_id, display[:15])

        sess["messages"].append({"role": "user", "content": payload})
        self.sm.save(self.sm.current_id)

        self.add_message("user", display, img_paths)
        self.attachments = []
        self._render_attachments()
        self.refresh_session_list()

        self.stop_flag = False  # ⭐️ 每次发送前重置，避免上次停止影响本次
        self.set_busy(True)
        self.add_pending()
        threading.Thread(target=self._run_agent, args=(sess,), daemon=True).start()

    def set_busy(self, busy):
        self.busy = busy
        try:
            if busy:
                self.btn_send.configure(bg=self.C["border_strong"], cursor="watch")
                self.hint.configure(text="猫猫正在工作…（点右侧停止可中断）")
                # 显示停止按钮
                try:
                    self.btn_stop.pack(fill="x", pady=3, after=self.btn_send)
                except Exception:
                    self.btn_stop.pack(fill="x", pady=3)
            else:
                self.btn_send.configure(bg=self.C["primary"], cursor="hand2")
                self.hint.configure(text="Enter 发送 · Shift+Enter 换行")
                # 隐藏停止按钮
                try:
                    self.btn_stop.pack_forget()
                except Exception:
                    pass
        except Exception:
            pass

    def stop_current_task(self):
        """桌面端停止按钮：置 stop_flag，agent loop 下一步会中断。"""
        self.stop_flag = True
        try:
            self.hint.configure(text="正在停止…")
        except Exception:
            pass

    # ================= Agent =================
    def _run_agent(self, sess):
        try:
            factory = self.ctx.inject("agent_loop:default")
            loop = factory(self.ctx)

            def on_event(kind, payload):
                if kind == "gui.minimize":
                    return
                self.ui_queue.put(("event", (kind, payload)))

            reason = loop.run(self.ctx, sess,
                              should_stop=lambda: self.stop_flag,
                              on_event=on_event)
            if reason:
                self.ui_queue.put(("event", ("系统", "✅ %s" % reason)))
        except Exception as e:
            self.ui_queue.put(("event", ("系统", "❌ 运行异常: %s" % e)))
        finally:
            self.ui_queue.put(("done", None))

    def _pump_ui_queue(self):
        if self._closing:
            return
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "event":
                    ev_name, ev_payload = payload
                    self.remove_pending()
                    role = "AI" if ev_name in ("AI", "ai") else ev_name
                    if ev_payload is not None:
                        self.add_message(role, str(ev_payload))
                elif kind == "done":
                    self.remove_pending()
                    self.set_busy(False)
                    if self.sm is not None:
                        try:
                            self.sm.save(self.sm.current_id)
                        except Exception:
                            pass
                    self.refresh_session_list()
        except queue.Empty:
            pass
        try:
            self.root.after(120, self._pump_ui_queue)
        except Exception:
            pass

    # ================= 设置窗口 =================
    # ================= 插件热插拔 =================
    # 不能热重载的插件：它们持有主线程 mainloop 或 HTTP 监听，重建代价大且易崩
    HOT_UNSAFE = {"tk_gui", "gui_server"}

    def _apply_plugin_changes(self, changed):
        """把插件启用状态的变更应用到运行中的内核。

        changed: {pid: new_on} 仅包含真正发生变化的插件。
        返回 (done, need_restart) 两个列表。
        """
        done, need_restart = [], []
        kernel = getattr(self.ctx, "kernel", None)
        if kernel is None:
            return done, list(changed.keys())

        # ⭐️ 安全闸：Agent 正在执行时不允许拔插，避免执行中的线程拿到死对象
        if getattr(self, "busy", False) and changed:
            for pid, on in changed.items():
                if not on:      # 只有「拔」在忙时危险
                    need_restart.append(pid)
            changed = {p: o for p, o in changed.items() if o}

        # 关闭：按依赖倒序（先卸依赖别人的）
        offs = [p for p, o in changed.items() if not o]
        ons = [p for p, o in changed.items() if o]

        for pid in offs:
            if pid in self.HOT_UNSAFE:
                need_restart.append(pid)
                continue
            try:
                ok, msg = kernel.unload_plugin(pid, force=True)
                (done if ok else need_restart).append(pid)
                self.ctx.log.info("[热拔] %s -> %s (%s)", pid, ok, msg)
            except Exception as e:
                self.ctx.log.exception("[热拔] %s 失败: %s", pid, e)
                need_restart.append(pid)

        # 开启
        for pid in ons:
            if pid in self.HOT_UNSAFE:
                need_restart.append(pid)
                continue
            try:
                ok, msg = kernel.load_plugin(pid)
                (done if ok else need_restart).append(pid)
                self.ctx.log.info("[热插] %s -> %s (%s)", pid, ok, msg)
            except Exception as e:
                self.ctx.log.exception("[热插] %s 失败: %s", pid, e)
                need_restart.append(pid)

        # 拔掉的是 session -> 更新 GUI 持有的引用
        if "session" in offs:
            self.sm = None
            try:
                self.refresh_session_list()
            except Exception:
                pass
        elif "session" in ons:
            try:
                self.sm = self.ctx.inject("session") if self.ctx.has("session") else None
                self.refresh_session_list()
            except Exception:
                pass

        return done, need_restart

    # ================= 设置页：积木化 =================
    def _plugin_enabled_map(self):
        """读取当前 plugins.json 的启用状态（不依赖内核实例）。"""
        out = {}
        try:
            p, data = self._load_manifest()
            for item in (data.get("plugins") or []):
                pid = item.get("id")
                if pid:
                    out[pid] = bool(item.get("enabled", True))
        except Exception:
            pass
        return out

    def register_settings_page(self, plugin_id, title, builder):
        """供其它插件调用：注册一块设置页。

        builder(parent) 负责在给定 Frame 里绘制内容；
        如需被保存，请把 getter 追加到 self._getters。
        """
        try:
            self._settings_pages_extra = [
                x for x in getattr(self, "_settings_pages_extra", [])
                if x[0] != plugin_id
            ]
            self._settings_pages_extra.append((plugin_id, title, builder))
            return True
        except Exception:
            return False

    def _settings_pages(self):
        """按插件启用状态拼装设置页列表。"""
        em = self._plugin_enabled_map()

        def on(pid, default=True):
            return em.get(pid, default)

        pages = [("通用", self._page_general)]

        if on("llm"):
            pages.append(("API 模型", self._page_api))
        if on("prompt"):
            pages.append(("提示词", self._page_prompt))
        if on("sandbox"):
            pages.append(("沙盒", self._page_sandbox))

        for pid, title, builder in getattr(self, "_settings_pages_extra", []):
            if on(pid):
                pages.append((title, builder))

        pages.append(("插件", self._page_plugins))
        return pages

    def open_settings(self):
        c = self.C
        win = tk.Toplevel(self.root)
        win.title("设置")
        # ⭐️ 设置窗跟随主窗口大小，最小也能完整看到一屏内容
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        try:
            pw = self.root.winfo_width()
            ph = self.root.winfo_height()
        except Exception:
            pw, ph = 1024, 1024
        w = max(780, min(1000, int(pw * 0.86)))
        h = max(560, min(sh - 140, int(ph * 0.90)))
        px = self.root.winfo_x() + (pw - w) // 2
        py = self.root.winfo_y() + (ph - h) // 2
        win.geometry("%dx%d+%d+%d" % (w, h, max(0, px), max(0, py)))
        win.minsize(720, 480)
        win.configure(bg=c["bg_main"])
        win.transient(self.root)
        win.grab_set()
        self._set_win = win
        # 打开设置时快照主题，取消/关闭则还原预览
        self._theme_snapshot = self.theme_name

        hdr = tk.Frame(win, bg=c["bg_sidebar"], height=54)
        hdr.pack(fill="x"); hdr.pack_propagate(False)
        self._theme(hdr, bg="bg_sidebar")
        t = tk.Label(hdr, text="设置", bg=c["bg_sidebar"], fg=c["text_main"],
                     font=self.f_title)
        t.pack(side="left", padx=20)
        self._theme(t, bg="bg_sidebar", fg="text_main")
        x = tk.Label(hdr, text="×", bg=c["bg_sidebar"], fg=c["text_muted"],
                     font=(FONT_FAMILY, 17), cursor="hand2")
        x.pack(side="right", padx=18)
        self._theme(x, bg="bg_sidebar", fg="text_muted")
        x.bind("<Button-1>", lambda e: (self._restore_theme_preview(),
                                        win.destroy()))
        tk.Frame(win, bg=c["border"], height=1).pack(fill="x")

        body = tk.Frame(win, bg=c["bg_main"])
        body.pack(fill="both", expand=True)
        self._theme(body, bg="bg_main")

        nav = tk.Frame(body, bg=c["bg_sidebar"], width=170)
        nav.pack(side="left", fill="y"); nav.pack_propagate(False)
        self._theme(nav, bg="bg_sidebar")
        tk.Frame(body, bg=c["border"], width=1).pack(side="left", fill="y")

        content_wrap = tk.Frame(body, bg=c["bg_main"])
        content_wrap.pack(side="left", fill="both", expand=True)
        self._theme(content_wrap, bg="bg_main")

        cv = tk.Canvas(content_wrap, bg=c["bg_main"], highlightthickness=0, bd=0,
                       yscrollincrement=1)   # ⭐️ 让 "units" 等于像素，滚轮才能顺滑
        vsb = self.make_vscroll(content_wrap, cv.yview, "bg_main")
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self._theme(cv, bg="bg_main")

        page = tk.Frame(cv, bg=c["bg_main"])
        self._theme(page, bg="bg_main")
        pwin = cv.create_window((0, 0), window=page, anchor="nw")

        def _sync_region(e=None):
            try:
                cv.configure(scrollregion=cv.bbox("all"))
            except Exception:
                pass

        def _sync_width(e):
            try:
                cv.itemconfig(pwin, width=e.width)
            except Exception:
                pass
            _sync_region()

        page.bind("<Configure>", _sync_region)
        cv.bind("<Configure>", _sync_width)

        # ⭐️ 滚轮：窗口级统一处理。
        #    旧做法是把 <MouseWheel> 递归绑到每个控件上，API 页"新增"会重建卡片，
        #    新控件没绑上 -> 有时能滚有时不能。改成在 Toplevel 上做一次判断，
        #    只滚当前设置页画布，动态新增的控件也天然生效。
        SCROLL_PX = 60       # 每格滚轮滚动的像素数

        def _on_wheel(e):
            try:
                # 指针在可独立滚动的控件上时，交给它自己处理
                w = win.winfo_containing(e.x_root, e.y_root)
                cls = w.winfo_class() if w is not None else ""
                # 只有真正能自己滚的控件才交还给它（Text/Listbox/Spinbox）
                if cls in ("Text", "Listbox", "Spinbox"):
                    return None

                first, last = cv.yview()
                if first <= 0.0 and last >= 1.0:
                    return "break"          # 内容不足一屏，无需滚

                delta = getattr(e, "delta", 0)
                if delta == 0:
                    return "break"
                # Windows 一格 delta=±120；换算成像素步长后按像素滚动
                step = -int(delta / 120.0 * SCROLL_PX)
                if step == 0:
                    step = -1 if delta > 0 else 1
                try:
                    cv.yview_scroll(step, "units")
                except Exception:
                    pass
            except Exception:
                pass
            return "break"

        # Windows 上 <MouseWheel> 冒泡到 Toplevel 就能覆盖所有后代控件
        win.bind("<MouseWheel>", _on_wheel, add="+")
        # Linux 用 Button-4/5
        win.bind("<Button-4>", lambda e: cv.yview_scroll(-SCROLL_PX, "units"), add="+")
        win.bind("<Button-5>", lambda e: cv.yview_scroll(SCROLL_PX, "units"), add="+")

        win._wheel_binder = lambda: None      # 兼容旧调用点
        self._set_wheel_binder = win._wheel_binder

        self._set_page = page
        self._set_canvas = cv
        self._getters = []
        self._api_getters = []      # ⭐️ 先初始化，show() 里会引用
        self._api_state = {
            "index": int(self.cfg.get("current_api_index", 0)),
            "profiles": [dict(p) for p in self.cfg.get("api_profiles", [])],
        }
        self._plugin_state = {}

        # ⭐️ 设置页"积木化"：按插件启用状态动态生成左侧导航
        pages = self._settings_pages()
        nav_buttons = {}

        def show(key, builder):
            for w in page.winfo_children():
                w.destroy()
            cv.yview_moveto(0)
            # ⭐️ 只重置"当前这一页"的 getter，其它页已填过的值会保留，
            #    保存时统一从 self._page_getters 汇总。
            self._getters = []
            # ⭐️ 只有真正进入 API 页才重置它的 getter；
            #    若 API 页被插件开关隐藏，旧的 getter 也必须清掉，
            #    否则保存时会把已删除配置写回 config.json。
            self._api_getters = [] if key == "API 模型" else self._api_getters
            self._page_getters[key] = self._getters
            builder(page)
            # 滚轮由窗口级绑定统一处理，这里只需刷新滚动范围
            try:
                page.update_idletasks()
                cv.configure(scrollregion=cv.bbox("all"))
            except Exception:
                pass
            for k, b in nav_buttons.items():
                on = (k == key)
                b.configure(bg=c["primary_soft"] if on else c["bg_sidebar"],
                            fg=c["primary"] if on else c["text_main"],
                            font=self.f_body_b if on else self.f_body)

        for key, builder in pages:
            b = tk.Label(nav, text=key, bg=c["bg_sidebar"], fg=c["text_main"],
                         font=self.f_body, anchor="w", padx=16, pady=10,
                         cursor="hand2")
            b.pack(fill="x", padx=8, pady=1)
            nav_buttons[key] = b
            b.bind("<Button-1>", lambda e, k=key, fn=builder: show(k, fn))

        foot = tk.Frame(win, bg=c["bg_sidebar"], height=58)
        foot.pack(fill="x", side="bottom"); foot.pack_propagate(False)
        self._theme(foot, bg="bg_sidebar")
        tk.Frame(win, bg=c["border"], height=1).pack(fill="x", side="bottom")

        self.make_button(foot, "保存设置", self._save_settings, "primary").pack(
            side="right", padx=18, pady=11)
        def _cancel():
            self._restore_theme_preview()
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", _cancel)
        self.make_button(foot, "取消", _cancel, "ghost").pack(
            side="right", padx=(0, 10), pady=11)

        show(pages[0][0], pages[0][1])

    # ================= 卡片与表单工具 =================
    def _card(self, parent, title=None, desc=None):
        c = self.C
        card = tk.Frame(parent, bg=c["bg_card"], highlightthickness=1,
                        highlightbackground=c["border"])
        card.pack(fill="x", padx=18, pady=(14, 0))
        self._theme(card, bg="bg_card")

        inner = tk.Frame(card, bg=c["bg_card"])
        inner.pack(fill="x", padx=16, pady=14)
        self._theme(inner, bg="bg_card")

        if title:
            t = tk.Label(inner, text=title, bg=c["bg_card"], fg=c["text_main"],
                         font=self.f_body_b, anchor="w")
            t.pack(fill="x")
            self._theme(t, bg="bg_card", fg="text_main")
        if desc:
            d = tk.Label(inner, text=desc, bg=c["bg_card"], fg=c["text_muted"],
                         font=self.f_tiny, anchor="w", justify="left",
                         wraplength=520)
            d.pack(fill="x", pady=(3, 8))
            self._theme(d, bg="bg_card", fg="text_muted")
        elif title:
            tk.Frame(inner, bg=c["bg_card"], height=8).pack(fill="x")
        return inner

    def _entry(self, parent, value="", show=None, width=None):
        c = self.C
        var = tk.StringVar(value=str(value if value is not None else ""))
        e = tk.Entry(parent, textvariable=var, bg=c["bg_input"], fg=c["text_main"],
                     font=self.f_body, relief="flat", bd=0,
                     insertbackground=c["text_main"], highlightthickness=1,
                     highlightbackground=c["border"],
                     highlightcolor=c["primary"])
        if show:
            e.configure(show=show)
        if width:
            e.configure(width=width)
        self._theme(e, bg="bg_input", fg="text_main", insertbackground="text_main")
        self._themed.append((e, {"highlightbackground": "border",
                                 "highlightcolor": "primary"}))
        return e, var

    def _field(self, parent, label, value="", show=None, hint=None):
        c = self.C
        row = tk.Frame(parent, bg=c["bg_card"])
        row.pack(fill="x", pady=(0, 10))
        self._theme(row, bg="bg_card")
        lb = tk.Label(row, text=label, bg=c["bg_card"], fg=c["text_main"],
                      font=self.f_small, anchor="w")
        lb.pack(fill="x", pady=(0, 3))
        self._theme(lb, bg="bg_card", fg="text_main")
        e, var = self._entry(row, value, show)
        e.pack(fill="x", ipady=5, padx=0)
        if hint:
            h = tk.Label(row, text=hint, bg=c["bg_card"], fg=c["text_muted"],
                         font=self.f_tiny, anchor="w")
            h.pack(fill="x", pady=(2, 0))
            self._theme(h, bg="bg_card", fg="text_muted")
        return var

    def _textarea(self, parent, value="", height=5, hint=None):
        c = self.C
        row = tk.Frame(parent, bg=c["bg_card"])
        row.pack(fill="x", pady=(0, 10))
        self._theme(row, bg="bg_card")
        t = tk.Text(row, height=height, wrap="word", bg=c["bg_input"],
                    fg=c["text_main"], font=self.f_body, relief="flat", bd=0,
                    insertbackground=c["text_main"], highlightthickness=1,
                    highlightbackground=c["border"], highlightcolor=c["primary"],
                    padx=8, pady=6)
        t.insert("1.0", value or "")
        t.pack(fill="x")
        self._theme(t, bg="bg_input", fg="text_main", insertbackground="text_main")
        self._themed.append((t, {"highlightbackground": "border",
                                 "highlightcolor": "primary"}))
        if hint:
            h = tk.Label(row, text=hint, bg=c["bg_card"], fg=c["text_muted"],
                         font=self.f_tiny, anchor="w")
            h.pack(fill="x", pady=(2, 0))
            self._theme(h, bg="bg_card", fg="text_muted")
        return t

    # ================= 页面：通用 =================
    def _page_general(self, parent):
        c = self.C

        inner = self._card(parent, "外观与配色",
                            "点选即时预览；点“保存设置”才写入配置，取消则还原。")

        tk.Label(inner, text="主题色板", bg=c["bg_card"], fg=c["text_main"],
                 font=self.f_small, anchor="w").pack(fill="x", pady=(2, 4))
        grid = tk.Frame(inner, bg=c["bg_card"])
        grid.pack(fill="x")
        self._theme(grid, bg="bg_card")

        theme_var = tk.StringVar(value=self.theme_name)
        cells = {}

        def paint_cells():
            for k, (fr, lb) in cells.items():
                on = (k == theme_var.get())
                try:
                    fr.configure(bg=self.C["bg_card"],
                                 highlightbackground=(self.C["primary"] if on
                                                      else self.C["border"]))
                    lb.configure(bg=self.C["bg_card"],
                                 fg=(self.C["primary"] if on
                                     else self.C["text_muted"]))
                except Exception:
                    pass

        def pick(v):
            theme_var.set(v)
            try:
                self.apply_theme(v, save=False)
            except Exception:
                pass
            paint_cells()

        for idx, (val, label) in enumerate(THEME_CHOICES):
            th = THEMES.get(val) or THEMES["light"]
            fr = tk.Frame(grid, bg=c["bg_card"], highlightthickness=2,
                          highlightbackground=c["border"], cursor="hand2")
            fr.grid(row=idx // 3, column=idx % 3, padx=4, pady=4, sticky="nsew")

            sw = tk.Frame(fr, bg=th.get("bg_main", "#ffffff"), height=26)
            sw.pack(fill="x", padx=1, pady=(1, 0))
            sw.pack_propagate(False)
            for col in (th.get("bg_sidebar"), th.get("bg_card"),
                        th.get("primary")):
                if col:
                    tk.Frame(sw, bg=col, width=18).pack(side="left", fill="y")

            lb = tk.Label(fr, text=label, bg=c["bg_card"], fg=c["text_muted"],
                          font=self.f_tiny, cursor="hand2")
            lb.pack(fill="x", padx=6, pady=(2, 4))
            cells[val] = (fr, lb)
            for w in (fr, sw, lb):
                w.bind("<Button-1>", lambda e, v=val: pick(v))

        for col in range(3):
            grid.columnconfigure(col, weight=1, uniform="thcol")
        paint_cells()

        self._getters.append(lambda: {"theme_mode": theme_var.get()})

        inner = self._card(parent, "运行行为", "控制 Agent 的执行节奏。")

        row = tk.Frame(inner, bg=c["bg_card"])
        row.pack(fill="x", pady=(0, 10))
        self._theme(row, bg="bg_card")
        lb = tk.Label(row, text="自动循环执行", bg=c["bg_card"],
                      fg=c["text_main"], font=self.f_small)
        lb.pack(side="left")
        self._theme(lb, bg="bg_card", fg="text_main")
        sw, auto_get, _ = self.make_switch(
            row, value=bool(self.cfg.get("auto_loop", False)))
        sw.pack(side="right")
        self._getters.append(lambda: {"auto_loop": auto_get()})

        v_steps = self._field(inner, "最大步数（单轮）",
                              self.cfg.get("max_steps", 20),
                              hint="Agent 在一次任务中最多执行的工具调用轮数。")
        self._getters.append(lambda: {"max_steps": int(v_steps.get() or 20)})

        v_loops = self._field(inner, "自动循环上限",
                              self.cfg.get("max_loops", 50),
                              hint="开启自动循环后最多连续执行的轮数。")
        self._getters.append(lambda: {"max_loops": int(v_loops.get() or 50)})

        inner = self._card(parent, "本地服务", "Web UI 端口与局域网访问。")

        row = tk.Frame(inner, bg=c["bg_card"])
        row.pack(fill="x", pady=(0, 10))
        self._theme(row, bg=c["bg_card"])
        lb = tk.Label(row, text="局域网广播（0.0.0.0）", bg=c["bg_card"],
                      fg=c["text_main"], font=self.f_small)
        lb.pack(side="left")
        self._theme(lb, bg="bg_card", fg="text_main")
        lan_sw, lan_get, lan_set = self.make_switch(
            row,
            value=(self.cfg.get("http_host", "127.0.0.1") in ("0.0.0.0", "+", "*")))
        lan_sw.pack(side="right")
        self._getters.append(lambda: {
            "http_host": "0.0.0.0" if lan_get() else "127.0.0.1"})

        v_port = self._field(inner, "Web 端口", self.cfg.get("http_port", 8766),
                             hint="改完保存即刻生效，无需重启程序。")
        self._getters.append(lambda: {"http_port": int(v_port.get() or 8766)})

        # ⭐️ 本地访问地址（实时反映当前是否在广播、局域网 IP 是多少）
        ip_row = tk.Frame(inner, bg=c["bg_card"])
        ip_row.pack(fill="x", pady=(4, 0))
        self._theme(ip_row, bg="bg_card")

        ip_title = tk.Label(ip_row, text="访问地址", bg=c["bg_card"],
                            fg=c["text_main"], font=self.f_small, anchor="w")
        ip_title.pack(fill="x")
        self._theme(ip_title, bg="bg_card", fg="text_main")

        ip_val = tk.Label(ip_row, text="", bg=c["bg_card"], fg=c["primary"],
                          font=self.f_tiny, anchor="w", justify="left",
                          wraplength=520)
        ip_val.pack(fill="x")
        self._theme(ip_val, bg="bg_card", fg="primary")

        def _refresh_ips(*_a):
            try:
                port = int(v_port.get() or 8766)
            except Exception:
                port = 8766
            try:
                srv = self.ctx.inject("web_server") if self.ctx.has("web_server") else None
            except Exception:
                srv = None

            lines = []
            if lan_get():
                if srv is not None:
                    try:
                        ips = srv.get_local_ips()
                    except Exception:
                        ips = []
                    if ips:
                        for ip in ips:
                            lines.append("局域网：http://%s:%d" % (ip, port))
                    else:
                        lines.append("局域网：未检测到可用网卡地址")
                else:
                    lines.append("局域网：Web 界面插件未启用")
                lines.append("本机：http://127.0.0.1:%d" % port)
            else:
                lines.append("仅本机：http://127.0.0.1:%d" % port)
                lines.append("（开启上方开关即可让局域网访问）")

            if srv is not None:
                try:
                    live = getattr(srv, "prefix", "")
                    if live:
                        lines.append("当前监听：%s" % live)
                except Exception:
                    pass

            ip_val.configure(text="\n".join(lines))

        # 端口输入变化 / 广播开关变化 都刷新地址显示
        try:
            v_port.trace_add("write", lambda *a: _refresh_ips())
        except Exception:
            try:
                v_port.trace("w", lambda *a: _refresh_ips())
            except Exception:
                pass

        _refresh_ips()

        warn = tk.Label(
            inner,
            text="开启后保存即可，无需管理员权限；防火墙首次可能会弹窗，允许即可。",
            bg=c["bg_card"], fg=c["text_muted"], font=self.f_tiny,
            anchor="w", justify="left", wraplength=500)
        warn.pack(fill="x", pady=(6, 0))
        self._theme(warn, bg="bg_card", fg="text_muted")

    # ================= 页面：API =================
    def _page_api(self, parent):
        c = self.C
        self._api_holder = tk.Frame(parent, bg=c["bg_main"])
        self._theme(self._api_holder, bg="bg_main")
        self._api_holder.pack(fill="x")

        self._api_getters = []
        self._render_api_cards()

        bar = tk.Frame(parent, bg=c["bg_main"])
        bar.pack(fill="x", padx=18, pady=(12, 24))
        self._theme(bar, bg="bg_main")
        self.make_button(bar, "＋ 新增 API 配置", self._api_add, "ghost").pack(
            side="left")

    def _api_activate(self, idx):
        self._api_state["index"] = idx
        self._api_state["profiles"] = [dict(g) for g in self._collect_api()]
        self._render_api_cards()

    def _api_add(self):
        self._api_state["profiles"] = [dict(g) for g in self._collect_api()]
        self._api_state["profiles"].append({
            "name": "新配置", "provider_type": "openai_compat",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "", "model": "deepseek-chat"})
        self._api_state["index"] = len(self._api_state["profiles"]) - 1
        self._render_api_cards()

    def _api_delete(self, idx):
        profs = [dict(g) for g in self._collect_api()]
        if len(profs) <= 1:
            return
        profs.pop(idx)
        if self._api_state["index"] >= len(profs):
            self._api_state["index"] = len(profs) - 1
        self._api_state["profiles"] = profs
        self._render_api_cards()

    def _collect_api(self):
        if not getattr(self, "_api_getters", None):
            return list(self._api_state["profiles"])
        out = []
        for g in self._api_getters:
            try:
                out.append(g())
            except Exception:
                pass
        return out

    def _render_api_cards(self):
        c = self.C
        holder = self._api_holder
        for w in holder.winfo_children():
            w.destroy()
        self._api_getters = []

        st = self._api_state
        for i, prof in enumerate(st["profiles"]):
            active = (i == st["index"])
            card = tk.Frame(holder, bg=c["bg_card"], highlightthickness=2,
                            highlightbackground=c["primary"] if active else c["border"])
            card.pack(fill="x", padx=18, pady=(14, 0))
            self._theme(card, bg="bg_card")

            head = tk.Frame(card, bg=c["bg_card"])
            head.pack(fill="x", padx=14, pady=(12, 8))
            self._theme(head, bg=c["bg_card"])

            mark = "\u25cf " if active else "\u25cb "
            ttl = tk.Label(head, text=mark + (prof.get("name") or "未命名"),
                           bg=c["bg_card"],
                           fg=c["primary"] if active else c["text_main"],
                           font=self.f_body_b, cursor="hand2")
            ttl.pack(side="left")
            self._theme(ttl, bg="bg_card")
            ttl.bind("<Button-1>", lambda e, idx=i: self._api_activate(idx))

            if len(st["profiles"]) > 1:
                delb = tk.Label(head, text="删除", bg=c["bg_card"], fg=c["danger"],
                                font=self.f_tiny, cursor="hand2", padx=6)
                delb.pack(side="right")
                self._theme(delb, bg="bg_card", fg="danger")
                delb.bind("<Button-1>", lambda e, idx=i: self._api_delete(idx))

            body = tk.Frame(card, bg=c["bg_card"])
            body.pack(fill="x", padx=14, pady=(0, 12))
            self._theme(body, bg=c["bg_card"])

            v_name = self._field(body, "配置名称", prof.get("name", ""))
            v_base = self._field(body, "Base URL", prof.get("base_url", ""))
            v_key = self._field(body, "API Key", prof.get("api_key", ""), show="*")
            v_model = self._field(body, "模型名称", prof.get("model", ""))

            def make_getter(idx, vn, vb, vk, vm):
                def getter():
                    return {
                        "name": vn.get().strip() or "未命名",
                        "provider_type": "openai_compat",
                        "base_url": vb.get().strip(),
                        "api_key": vk.get().strip(),
                        "model": vm.get().strip(),
                    }
                return getter
            self._api_getters.append(
                make_getter(i, v_name, v_base, v_key, v_model))

    # ================= 页面：提示词 =================
    def _page_prompt(self, parent):
        c = self.C
        try:
            from config import PROMPT_FILE, PROTOCOL_FILE
        except Exception:
            PROMPT_FILE = PROTOCOL_FILE = None

        inner = self._card(parent, "系统提示词",
                           "定义猫猫的身份与行为准则。保存后立即生效，新对话直接使用。")
        cur, cur2 = "", ""
        try:
            if self.ctx.has("prompt"):
                cur, cur2 = self.ctx.inject("prompt").read_raw()
            else:
                if PROMPT_FILE and os.path.exists(PROMPT_FILE):
                    cur = open(PROMPT_FILE, encoding="utf-8").read()
                if PROTOCOL_FILE and os.path.exists(PROTOCOL_FILE):
                    cur2 = open(PROTOCOL_FILE, encoding="utf-8").read()
        except Exception:
            pass
        self._prompt_text = self._textarea(inner, cur, height=9)

        inner2 = self._card(parent, "任务规约",
                            "核心操作策略（保存后写入 kb/PROTOCOL.md）。")
        self._protocol_text = self._textarea(inner2, cur2, height=9)

        # ⭐️ 一键恢复出厂
        btn_row = tk.Frame(inner2, bg=c["bg_card"])
        btn_row.pack(fill="x", pady=(4, 0))
        self._theme(btn_row, bg="bg_card")

        def _reset_default():
            try:
                if not messagebox.askyesno("恢复默认",
                                           "将覆盖当前提示词与规约，确定吗？",
                                           parent=self.root):
                    return
            except Exception:
                pass
            try:
                from config import DEFAULT_SYSTEM_PROMPT, DEFAULT_PROTOCOL
                self._prompt_text.delete("1.0", "end")
                self._prompt_text.insert("1.0", DEFAULT_SYSTEM_PROMPT)
                self._protocol_text.delete("1.0", "end")
                self._protocol_text.insert("1.0", DEFAULT_PROTOCOL)
            except Exception:
                pass

        rb = tk.Button(btn_row, text="恢复出厂默认", command=_reset_default,
                       bg=c["bg_card"], fg=c["text_muted"], relief="flat",
                       bd=0, font=self.f_tiny, cursor="hand2",
                       activebackground=c["bg_card"])
        rb.pack(side="left")
        self._theme(rb, bg="bg_card", fg="text_muted")
        note = tk.Label(btn_row, text="（保存后当前对话的提示词会一并刷新）",
                        bg=c["bg_card"], fg=c["text_muted"], font=self.f_tiny)
        note.pack(side="left", padx=(8, 0))
        self._theme(note, bg="bg_card", fg="text_muted")

    # ================= 页面：沙盒 =================
    def _page_sandbox(self, parent):
        c = self.C
        sb = dict(self.cfg.get("sandbox", {}) or {})

        inner = self._card(parent, "执行沙盒", "Agent 运行代码时的隔离环境。")

        row = tk.Frame(inner, bg=c["bg_card"])
        row.pack(fill="x", pady=(0, 10))
        self._theme(row, bg=c["bg_card"])
        lb = tk.Label(row, text="允许访问网络", bg=c["bg_card"],
                      fg=c["text_main"], font=self.f_small)
        lb.pack(side="left")
        self._theme(lb, bg="bg_card", fg="text_main")
        net_sw, net_get, _ = self.make_switch(row, value=bool(sb.get("network", False)))
        net_sw.pack(side="right")

        v_mem = self._field(inner, "内存上限（MB）", sb.get("memory_mb", 256))
        v_img = self._field(inner, "Docker 镜像", sb.get("docker_image", "python:3.10-slim"),
                            hint="仅在 backend 为 docker 时生效。")

        row2 = tk.Frame(inner, bg=c["bg_card"])
        row2.pack(fill="x", pady=(6, 0))
        self._theme(row2, bg=c["bg_card"])
        bl = tk.Label(row2, text="沙盒后端（local / docker）", bg=c["bg_card"],
                      fg=c["text_main"], font=self.f_small)
        bl.pack(side="left")
        self._theme(bl, bg="bg_card", fg="text_main")
        # 修正：原先 winfo_children()[-1] 取到的是 Label，Entry 从未被 pack
        eb, v_backend = self._entry(row2, sb.get("backend", "local"), width=10)
        eb.pack(side="right", ipady=3)

        def getter():
            return {"sandbox": {
                "backend": v_backend.get().strip() or "local",
                "docker_image": v_img.get().strip() or "python:3.10-slim",
                "memory_mb": int(v_mem.get() or 256),
                "network": bool(net_get()),
            }}
        self._getters.append(getter)

        warn = tk.Label(inner,
                        text="isolated 沙盒依赖本机是否安装 Docker；"
                             "local 直接使用当前 Python 环境执行。",
                        bg=c["bg_card"], fg=c["text_muted"], font=self.f_tiny,
                        anchor="w", justify="left", wraplength=500)
        warn.pack(fill="x", pady=(8, 0))
        self._theme(warn, bg="bg_card", fg="text_muted")

    # ================= 页面：插件 =================
    def _load_manifest(self):
        try:
            from config import BASE_DIR
            path = os.path.join(BASE_DIR, "plugins.json")
            with open(path, encoding="utf-8") as f:
                return path, json.load(f)
        except Exception:
            return None, {"plugins": []}

    def _page_plugins(self, parent):
        c = self.C
        path, data = self._load_manifest()
        self._manifest_path = path
        self._manifest = data

        inner = self._card(parent, "已安装插件",
                           "点击卡片切换启用状态，保存后下次启动生效。")
        grid = tk.Frame(inner, bg=c["bg_card"])
        grid.pack(fill="x", pady=(6, 0))
        self._theme(grid, bg="bg_card")

        # 插件元信息（中文名 + 描述 + 图标）
        META = {
            "config":      ("配置中心", "加载 config.json 与目录初始化", "⚙"),
            "prompt":      ("系统提示词", "编辑系统提示词与任务规约", "📝"),
            "llm":         ("语言模型", "对接 OpenAI 兼容 API", "🤖"),
            "sandbox":     ("执行沙盒", "隔离运行 Agent 生成的代码", "📦"),
            "session":     ("会话管理", "保存与切换对话历史", "💬"),
            "tools":       ("工具集", "视觉、点击、输入等本地工具", "🛠"),
            "memory_compress": ("记忆压缩", "长对话自动摘要，节省上下文", "🧠"),
            "agent_loop_default": ("Agent 主循环", "默认的推理-执行策略", "🔁"),
            "data_flywheel": ("数据飞轮", "记录执行轨迹用于优化", "🌀"),
            "gui_server":  ("Web 界面", "浏览器 UI（HttpListener）", "🌐"),
            "tk_gui":      ("原生窗口", "Tkinter 桌面界面", "🪟"),
        }

        plugins = data.get("plugins", [])
        cols = 2   # ⭐️ 2 列，单卡更宽，长描述和 id/路径不被挤压
        for i, item in enumerate(plugins):
            pid = item.get("id", "?")
            enabled = bool(item.get("enabled", True))
            _meta = META.get(pid, (pid, item.get("path", ""), "🧩"))
            # ⭐️ 名称优先取 plugins.json 的 title（Web 端同一份），
            #    未填时回落到内置中文名
            name = (item.get("title") or "").strip() or _meta[0]
            desc, icon = _meta[1], _meta[2]

            cell = tk.Frame(grid, bg=c["bg_card"])
            cell.grid(row=i // cols, column=i % cols, padx=6, pady=6, sticky="nsew")

            card = tk.Frame(cell, bg=c["bg_card"],
                            highlightthickness=2,
                            highlightbackground=c["primary"] if enabled else c["border"])
            # ⭐️ 不再锁死高度：让卡片随内容自动撑开，信息完整显示
            card.pack(fill="both", expand=True)
            self._theme(card, bg="bg_card")

            head = tk.Frame(card, bg=c["bg_card"])
            head.pack(fill="x", padx=10, pady=(9, 2))
            self._theme(head, bg="bg_card")

            ic = tk.Label(head, text=icon, bg=c["bg_card"], fg=c["text_main"],
                          font=(FONT_FAMILY, 14))
            ic.pack(side="left")
            self._theme(ic, bg="bg_card", fg="text_main")

            nm = tk.Label(head, text=name, bg=c["bg_card"], fg=c["text_main"],
                          font=self.f_small_b, anchor="w", justify="left")
            nm.pack(side="left", padx=(6, 0), fill="x", expand=True)
            self._theme(nm, bg="bg_card", fg="text_main")

            ds = tk.Label(card, text=desc, bg=c["bg_card"], fg=c["text_muted"],
                          font=self.f_tiny, anchor="nw", justify="left",
                          wraplength=260)
            ds.pack(fill="x", padx=10, pady=(0, 4))
            self._theme(ds, bg="bg_card", fg="text_muted")

            # ⭐️ 补全信息：插件 id 与登记路径，避免用户不知道装的是什么
            detail_lines = ["标识：%s" % pid]
            ppath = item.get("path")
            if ppath:
                detail_lines.append("文件：%s" % ppath)
            prio = item.get("priority")
            if prio is not None:
                detail_lines.append("加载顺序：%s" % prio)
            detail = tk.Label(card, text="\n".join(detail_lines),
                              bg=c["bg_card"], fg=c["text_muted"],
                              font=self.f_tiny, anchor="nw", justify="left",
                              wraplength=260)
            detail.pack(fill="x", padx=10, pady=(0, 4))
            self._theme(detail, bg="bg_card", fg="text_muted")

            state = {"on": enabled}
            self._plugin_state[pid] = state

            badge = tk.Label(card, text="已启用" if enabled else "已停用",
                             bg=c["bg_card"],
                             fg=c["primary"] if enabled else c["text_muted"],
                             font=self.f_tiny, anchor="w")
            badge.pack(fill="x", padx=10, pady=(0, 8))
            self._theme(badge, bg="bg_card")

            # 有参数声明的插件：提供"配置"入口
            if item.get("settings"):
                cfgbtn = tk.Label(card, text="\u2699 \u914d\u7f6e\u53c2\u6570",
                                  bg=c["bg_card"], fg=c["primary"],
                                  font=self.f_tiny, anchor="w", cursor="hand2")
                cfgbtn.pack(fill="x", padx=10, pady=(0, 8))
                self._theme(cfgbtn, bg="bg_card", fg="primary")
                cfgbtn.bind("<Button-1>",
                            lambda e, p=pid: self._open_plugin_settings(p))

            def toggle(e, pid=pid, st=state, cd=card, bd=badge):
                st["on"] = not st["on"]
                on = st["on"]
                cd.configure(highlightbackground=self.C["primary"] if on
                             else self.C["border"])
                bd.configure(text="已启用" if on else "已停用",
                             fg=self.C["primary"] if on else self.C["text_muted"])

            for w in (card, head, ic, nm, ds, detail, badge):
                w.bind("<Button-1>", toggle)
                w.configure(cursor="hand2")

        for col in range(cols):
            grid.columnconfigure(col, weight=1, uniform="pcol")

        bar = tk.Frame(inner, bg=c["bg_card"])
        bar.pack(fill="x", pady=(12, 0))
        self._theme(bar, bg="bg_card")

        self.make_button(bar, "＋ 从文件安装插件",
                         self._install_plugin_dialog, "primary").pack(side="left")
        self.make_button(bar, "打开插件目录",
                         self._open_plugins_dir, "ghost").pack(side="left", padx=8)

        tip = tk.Label(inner,
                       text="安装：选择一个 .py 插件文件，自动复制到 plugins/ 并登记到 plugins.json。",
                       bg=c["bg_card"], fg=c["text_muted"], font=self.f_tiny,
                       anchor="w", justify="left", wraplength=520)
        tip.pack(fill="x", pady=(10, 0))
        self._theme(tip, bg=c["bg_card"], fg=c["text_muted"])

    # ================= 插件参数配置 =================
    def _open_plugin_settings(self, pid):
        """按 plugins.json 的 settings 声明动态渲染参数表单。"""
        c = self.C
        _path, data = self._load_manifest()
        item = next((p for p in (data.get("plugins") or [])
                     if p.get("id") == pid), None)
        if item is None:
            messagebox.showwarning("插件不存在",
                                   "找不到 %s" % pid,
                                   parent=self._set_win)
            return
        schema = item.get("settings") or []
        if not schema:
            return
        ns = dict((self.cfg.get("plugin_settings") or {}).get(pid) or {})

        win = tk.Toplevel(self._set_win or self.root)
        _zh = {"config": "配置中心", "prompt": "系统提示词", "llm": "语言模型",
               "sandbox": "执行沙盒", "session": "会话管理", "tools": "工具集",
               "memory_compress": "记忆压缩", "agent_loop_default": "Agent 主循环",
               "data_flywheel": "数据飞轮", "gui_server": "Web 界面",
               "tk_gui": "原生窗口"}.get(pid, pid)
        win.title("参数配置 · %s" % _zh)
        win.configure(bg=c["bg_main"])
        win.transient(self._set_win or self.root)
        _w = 470
        _h = min(760, 210 + 110 * len(schema))
        # 与设置窗一致：相对父窗口居中
        _parent = self._set_win or self.root
        try:
            _parent.update_idletasks()
            _px = _parent.winfo_x() + (_parent.winfo_width() - _w) // 2
            _py = _parent.winfo_y() + (_parent.winfo_height() - _h) // 2
        except Exception:
            _sw = win.winfo_screenwidth()
            _sh = win.winfo_screenheight()
            _px = (_sw - _w) // 2
            _py = (_sh - _h) // 2
        # 防止跑到屏幕外
        _px = max(0, min(_px, win.winfo_screenwidth() - _w))
        _py = max(0, min(_py, win.winfo_screenheight() - _h))
        win.geometry("%dx%d+%d+%d" % (_w, _h, _px, _py))
        win.minsize(420, 260)
        win.grab_set()

        # ⭐️ 底部按钮条必须先 pack（side=bottom），
        #    否则下面 body 的 expand=True 会把它压成 1px 看不见
        tk.Frame(win, bg=c["border"], height=1).pack(fill="x", side="bottom")
        bar = tk.Frame(win, bg=c["bg_main"])
        bar.pack(fill="x", side="bottom", padx=18, pady=12)
        self._theme(bar, bg="bg_main")

        body = tk.Frame(win, bg=c["bg_main"])
        body.pack(fill="both", expand=True, padx=18, pady=16)

        getters = []
        def cur_val(f):
            """按作用域取当前值：plugin / root / sandbox。"""
            scope = f.get("scope") or "plugin"
            key = f.get("key")
            if scope == "root":
                v = self.cfg.get(key)
            elif scope == "sandbox":
                v = (self.cfg.get("sandbox") or {}).get(key)
            else:
                v = ns.get(key)
            return f.get("default") if v is None else v

        for f in schema:
            key = f.get("key")
            if not key:
                continue
            label = f.get("label") or key
            typ = (f.get("type") or "str").lower()
            scope = f.get("scope") or "plugin"
            cur = cur_val(f)
            hint = f.get("hint")

            tk.Label(body, text=label, bg=c["bg_main"], fg=c["text_main"],
                     font=self.f_small, anchor="w").pack(fill="x")

            if typ == "bool":
                row = tk.Frame(body, bg=c["bg_card"])
                row.pack(fill="x", pady=(3, 8))
                sw, g, _st = self.make_switch(row, bool(cur))
                sw.pack(side="left")
                getters.append(lambda g=g, k=key, sc=scope:
                               {"scope": sc, "key": k, "value": bool(g())})
            elif typ == "choice" and f.get("options"):
                opts = f["options"]
                labels = [o.get("label", o.get("value")) for o in opts]
                vals = [o.get("value") for o in opts]
                try:
                    init = vals.index(cur)
                except Exception:
                    init = 0
                var = tk.StringVar(value=labels[init] if labels else "")
                om = tk.OptionMenu(body, var, *labels)
                om.configure(bg=c["bg_input"], fg=c["text_main"],
                             activebackground=c["bg_card_hover"],
                             activeforeground=c["text_main"],
                             highlightthickness=1,
                             highlightbackground=c["border"],
                             relief="flat", bd=0, font=self.f_small,
                             anchor="w")
                om["menu"].configure(bg=c["bg_input"], fg=c["text_main"],
                                     font=self.f_small)
                om.pack(fill="x", pady=(3, 8))

                def _choice(lbvar=var, lbels=labels, vlist=vals):
                    t = lbvar.get()
                    return vlist[lbels.index(t)] if t in lbels else None
                getters.append(lambda fn=_choice, k=key, sc=scope:
                               {"scope": sc, "key": k, "value": fn()})
            else:
                var = tk.StringVar(value="" if cur is None else str(cur))
                ent = tk.Entry(body, textvariable=var, bg=c["bg_input"],
                               fg=c["text_main"], relief="flat", bd=0,
                               insertbackground=c["text_main"],
                               highlightthickness=1,
                               highlightbackground=c["border"],
                               highlightcolor=c["primary"],
                               font=self.f_small)
                ent.pack(fill="x", ipady=5, pady=(3, 8))
                if typ == "int":
                    getters.append(lambda v=var, k=key, sc=scope, d=f.get("default"):
                                   {"scope": sc, "key": k,
                                    "value": int(float(str(v.get() or d or 0)))})
                elif typ == "float":
                    getters.append(lambda v=var, k=key, sc=scope, d=f.get("default"):
                                   {"scope": sc, "key": k,
                                    "value": float(str(v.get() or d or 0))})
                else:
                    getters.append(lambda v=var, k=key, sc=scope:
                                   {"scope": sc, "key": k, "value": v.get()})

            if hint:
                tk.Label(body, text=hint, bg=c["bg_main"],
                         fg=c["text_muted"], font=self.f_tiny,
                         anchor="w", justify="left",
                         wraplength=420).pack(fill="x", pady=(0, 8))

        def do_save():
            ps = dict(self.cfg.get("plugin_settings") or {})
            cur_ns = dict(ps.get(pid) or {})
            sb = dict(self.cfg.get("sandbox") or {})
            for g in getters:
                try:
                    it = g()
                except Exception:
                    continue
                sc = it.get("scope")
                k = it.get("key")
                v = it.get("value")
                if sc == "root":
                    self.cfg[k] = v
                elif sc == "sandbox":
                    sb[k] = v
                else:
                    cur_ns[k] = v
            ps[pid] = cur_ns
            self.cfg["plugin_settings"] = ps
            self.cfg["sandbox"] = sb
            try:
                from config import save_config
                save_config(self.cfg)
            except Exception as e:
                messagebox.showerror("保存失败", str(e), parent=win)
                return
            win.grab_release()
            win.destroy()
        self.make_button(bar, "保存", do_save, "primary").pack(side="right")
        self.make_button(bar, "取消",
                         lambda: (win.grab_release(), win.destroy()),
                         "ghost").pack(side="right", padx=8)

    # ================= 插件安装 =================
    def _open_plugins_dir(self):
        try:
            from config import BASE_DIR
            import subprocess
            # ⭐️ 主插件目录是 BASE_DIR/plugins（PLUGINS_DIR 是沙箱内目录）
            target = os.path.join(BASE_DIR, "plugins")
            os.makedirs(target, exist_ok=True)
            os.startfile(target)
        except Exception as e:
            messagebox.showerror("打开目录失败", str(e), parent=self._set_win)

    def _install_plugin_dialog(self):
        path = filedialog.askopenfilename(
            title="选择插件文件（.py）",
            filetypes=[("Python 插件", "*.py"), ("所有文件", "*.*")],
            parent=self._set_win)
        if not path:
            return
        self._install_plugin(path)

    def _install_plugin(self, src_path):
        try:
            from config import BASE_DIR
        except Exception:
            BASE_DIR = os.getcwd()

        try:
            name = os.path.basename(src_path)
            if not name.endswith(".py"):
                messagebox.showwarning("格式不支持",
                                       "插件必须是 .py 文件。", parent=self._set_win)
                return

            # 目标目录
            plugins_dir = os.path.join(BASE_DIR, "plugins")
            os.makedirs(plugins_dir, exist_ok=True)
            dst = os.path.join(plugins_dir, name)
            if os.path.abspath(src_path) != os.path.abspath(dst):
                if os.path.exists(dst):
                    if not messagebox.askyesno(
                            "已存在",
                            "plugins 目录下已存在同名文件 %s，是否覆盖？" % name,
                            parent=self._set_win):
                        return
                import shutil
                shutil.copy2(src_path, dst)

            # 语法检查
            import py_compile
            try:
                py_compile.compile(dst, cfile=os.path.join(BASE_DIR, "tmp", "_chk.pyc"),
                                   doraise=True)
            except Exception as e:
                messagebox.showerror("语法错误",
                                     "插件文件有语法错误，未安装：\n%s" % e,
                                     parent=self._set_win)
                try:
                    os.remove(dst)
                except Exception:
                    pass
                return

            # 推断插件 id
            pid = os.path.splitext(name)[0]
            if pid.endswith("_plugin"):
                pid = pid[:-7]

            # 写入 plugins.json
            pj = os.path.join(BASE_DIR, "plugins.json")
            data = {"plugins": []}
            if os.path.exists(pj):
                try:
                    with open(pj, encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    pass
            plist = data.setdefault("plugins", [])
            exists = next((x for x in plist if x.get("id") == pid), None)
            if exists:
                exists["path"] = "plugins/" + name
                exists["enabled"] = True
            else:
                plist.append({
                    "id": pid,
                    "path": "plugins/" + name,
                    "priority": 90,
                    "depends": [],
                    "enabled": True,
                })
            with open(pj, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            # 刷新插件页卡片
            try:
                self._plugin_state = {}
                self._set_page_refresh_plugins()
            except Exception:
                pass

            messagebox.showinfo(
                "安装成功",
                "插件 %s 已安装。\n\n重启程序后生效。" % pid,
                parent=self._set_win)
        except Exception as e:
            messagebox.showerror("安装失败", str(e), parent=self._set_win)

    def _set_page_refresh_plugins(self):
        page = getattr(self, "_set_page", None)
        if page is None:
            return
        for w in page.winfo_children():
            w.destroy()
        self._getters = []
        self._api_getters = []
        self._page_getters["插件"] = self._getters
        self._page_plugins(page)
        try:
            self._set_wheel_binder()
        except Exception:
            pass

    # ================= 保存 =================
    def _save_settings(self):
        """收集所有页面输入 -> 写 config.json / 提示词 / plugins.json。"""
        updates = {}
        # ⭐️ 从所有访问过的页汇总 getter（不只是当前页）
        # ⭐️ 已禁用插件对应的设置页不参与保存，避免把旧值写回配置
        em = self._plugin_enabled_map()
        PAGE_PLUGIN = {"API 模型": "llm", "提示词": "prompt",
                       "沙盒": "sandbox"}
        all_getters = []
        for page_name, glist in getattr(self, "_page_getters", {}).items():
            pid = PAGE_PLUGIN.get(page_name)
            if pid and not em.get(pid, True):
                continue
            all_getters.extend(glist)
        if not all_getters:
            all_getters = list(self._getters)

        for g in all_getters:
            try:
                d = g()
                if isinstance(d, dict):
                    for k, v in d.items():
                        if k == "sandbox":
                            base = dict(self.cfg.get("sandbox", {}) or {})
                            base.update(v or {})
                            updates["sandbox"] = base
                        else:
                            updates[k] = v
            except Exception:
                pass

        # API 配置：优先用 API 页的输入；llm 插件未启用时保持原样
        try:
            api_getters = ([] if not em.get("llm", True)
                           else (getattr(self, "_api_getters", None) or []))
            if api_getters:
                profs = [g() for g in api_getters]
                profs = [p for p in profs if p]
            elif em.get("llm", True):
                # 没访问过 API 页时，用状态里已有的（用户之前编辑过的）
                profs = [dict(x) for x in self._api_state.get("profiles", [])]
            else:
                profs = []
            if profs:
                updates["api_profiles"] = profs
                idx = int(self._api_state.get("index", 0))
                if idx >= len(profs):
                    idx = 0
                updates["current_api_index"] = idx
        except Exception:
            pass

        old_theme = self.theme_name
        old_host = self.cfg.get("http_host", "127.0.0.1")
        old_port = self.cfg.get("http_port", 8766)

        try:
            self.cfg.update(updates)
            from config import save_config
            save_config(self.cfg)
        except Exception as e:
            try:
                if getattr(self, "_set_win", None) is not None:
                    self._set_win.grab_release()
            except Exception:
                pass
            messagebox.showerror("保存失败", str(e), parent=self.root)
            return

        # ---- 提示词文件（保存后立即刷新当前会话）----
        prompt_msg = ""

        def _alive(w):
            """控件可能随页面切换被销毁，必须判断存活再读取。"""
            try:
                return w is not None and bool(w.winfo_exists())
            except Exception:
                return False

        try:
            _pt = getattr(self, "_prompt_text", None)
            _rt = getattr(self, "_protocol_text", None)
            sp = _pt.get("1.0", "end-1c") if _alive(_pt) else None
            pr = _rt.get("1.0", "end-1c") if _alive(_rt) else None

            wrote = False
            if self.ctx.has("prompt"):
                svc = self.ctx.inject("prompt")
                old_sp, old_pr = svc.read_raw()
                if (sp is not None and sp != old_sp) or (pr is not None and pr != old_pr):
                    ok, m = svc.write_raw(sp if sp is not None else old_sp,
                                          pr if pr is not None else old_pr)
                    wrote = bool(ok)
                    prompt_msg = "\n\n" + ("✅ " if ok else "⚠️ ") + m
            else:
                from config import PROMPT_FILE, PROTOCOL_FILE
                if sp is not None:
                    with open(PROMPT_FILE, "w", encoding="utf-8") as f:
                        f.write(sp)
                    wrote = True
                if pr is not None:
                    with open(PROTOCOL_FILE, "w", encoding="utf-8") as f:
                        f.write(pr)
                    wrote = True

            # ⭐️ 刷新当前会话的 system 消息，已开着的对话立刻用上新提示词
            if wrote and self.sm is not None:
                try:
                    if hasattr(self.sm, "refresh_system_prompt"):
                        self.sm.refresh_system_prompt()
                    elif self.ctx.has("prompt"):
                        sess = self.sm.get_current()
                        if sess and sess.get("messages"):
                            sess["messages"][0] = {
                                "role": "system",
                                "content": self.ctx.inject("prompt").build()}
                            if sess.get("id"):
                                self.sm.save(sess["id"])
                except Exception as e:
                    prompt_msg += "\n⚠️ 当前对话提示词刷新失败：%s" % e
                else:
                    if wrote:
                        prompt_msg += "\n当前对话已同步新提示词。"
        except Exception as e:
            prompt_msg = "\n\n⚠️ 提示词保存失败：%s" % e

        # ---- 插件启用状态（保存并热插拔）----
        plugin_changed = False
        hot_done, hot_restart = [], []
        changed = {}
        try:
            if getattr(self, "_manifest_path", None) and self._plugin_state:
                data = self._manifest
                for item in data.get("plugins", []):
                    pid = item.get("id")
                    if pid in self._plugin_state:
                        new_on = bool(self._plugin_state[pid]["on"])
                        if bool(item.get("enabled", True)) != new_on:
                            plugin_changed = True
                            changed[pid] = new_on
                        item["enabled"] = new_on
                with open(self._manifest_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)

                # ⭐️ 立即应用到运行中的内核，无需重启
                if changed:
                    hot_done, hot_restart = self._apply_plugin_changes(changed)
        except Exception:
            pass

        # ---- 状态栏即时刷新（模型 / 任务模式可能刚被改过）----
        try:
            self._update_status_bar()
        except Exception:
            pass

        # ---- 主题落盘生效（预览已应用，这里固化并同步开关）----
        new_theme = self.cfg.get("theme_mode", old_theme)
        self._theme_snapshot = None      # 保存后不再需要还原
        try:
            self._sync_sidebar_switches()
            self.apply_theme(new_theme, save=True)
        except Exception:
            pass

        # ---- 广播/端口：热重配，无需重启 ----
        new_host = self.cfg.get("http_host", old_host)
        new_port = self.cfg.get("http_port", old_port)
        net_changed = (new_host != old_host or new_port != old_port)
        broadcast = new_host in ("0.0.0.0", "+", "*")
        net_msg = ""
        if net_changed:
            srv = None
            try:
                if self.ctx.has("web_server"):
                    srv = self.ctx.inject("web_server")
            except Exception:
                srv = None
            if srv is None:
                net_msg = "\n\nWeb 界面插件未启用，端口设置将在启用后生效。"
            else:
                try:
                    if broadcast and int(new_port) == 0:
                        pass
                    ok, m = srv.configure(host=new_host, port=new_port)
                    net_msg = "\n\n" + ("✅ " if ok else "⚠️ ") + m
                    if ok and broadcast:
                        ips = srv.get_local_ips()
                        if ips:
                            net_msg += ("\n局域网访问地址："
                                        + "、".join("http://%s:%s" % (ip, new_port)
                                                   for ip in ips))
                except Exception as e:
                    net_msg = "\n\n⚠️ 端口切换失败：%s" % e

        # ⭐️ 先关窗、释放 grab，再弹提示，避免 Toplevel.grab_set + messagebox 死锁
        set_win = getattr(self, "_set_win", None)
        if set_win is not None:
            try:
                set_win.grab_release()
            except Exception:
                pass
            try:
                set_win.destroy()
            except Exception:
                pass
            self._set_win = None

        msg = "设置已保存。"
        if hot_done:
            msg += "\n\n已即时%s：%s" % (
                "启用" if any(changed.get(p) for p in hot_done) else "停用",
                "、".join(hot_done))
        if hot_restart:
            msg += ("\n\n以下插件需要重启程序才能生效：\n  %s"
                    % "、".join(hot_restart))
        msg += prompt_msg
        msg += net_msg
        try:
            messagebox.showinfo("设置", msg, parent=self.root)
        except Exception:
            pass

    def _sync_sidebar_switches(self):
        """保存后让侧边栏开关与配置一致。"""
        try:
            self._recolor_all()
        except Exception:
            pass

    # ================= 侧边栏开关回调 =================
    def _on_theme_switch(self, on):
        """点击深色模式开关：立即切换，不弹设置窗，不阻塞。"""
        if on:
            if self.theme_name in DARK_THEMES:
                return
            target = "dark"
        else:
            if self.theme_name not in DARK_THEMES:
                return
            target = "light"
        try:
            self.apply_theme(target)
        except Exception as e:
            self.ctx.log.exception("切换主题失败: %s" % e)

    def _on_lan_switch(self, on):
        """点击局域网广播开关：只改配置，提示需重启。"""
        host = "0.0.0.0" if on else "127.0.0.1"
        old = self.cfg.get("http_host", "127.0.0.1")
        if host == old:
            return
        self.cfg["http_host"] = host
        try:
            from config import save_config
            save_config(self.cfg)
        except Exception:
            pass

        port = int(self.cfg.get("http_port", 8766))
        ips = []
        try:
            if self.ctx.has("web_server"):
                ips = self.ctx.inject("web_server").get_local_ips()
        except Exception:
            pass
        lan_line = ""
        if ips:
            lan_line = "\n\n局域网地址：\n" + "\n".join(
                "http://%s:%d" % (ip, port) for ip in ips)
        if on:
            messagebox.showinfo(
                "局域网广播",
                "已开启广播，立即生效，无需重启。%s\n\n"
                "同一 WiFi 下的设备用上面的地址访问即可。"
                "若系统弹出防火墙提示，请允许。" % lan_line)
        else:
            messagebox.showinfo("局域网广播",
                                "已关闭广播，仅本机可访问。立即生效。")

    # ================= 关闭 / 托盘 =================
    def on_close(self):
        """点右上角 X：有托盘则最小化到托盘，否则真正退出。"""
        if HAS_TRAY and not self._really_quit:
            self._hide_to_tray()
        else:
            self._quit_app()

    def _hide_to_tray(self):
        try:
            self._save_geometry()
            from config import save_config
            save_config(self.cfg)
        except Exception:
            pass
        try:
            self.root.withdraw()
        except Exception:
            pass
        self._start_tray()
        hint = getattr(self, "_tray_hint_fn", None)
        if hint is not None:
            self._tray_hint_fn = None
            try:
                hint()
            except Exception:
                pass

    def _show_window(self):
        try:
            self.root.deiconify()
            self.root.state("normal")
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _quit_app(self):
        self._really_quit = True
        self._closing = True
        self.stop_flag = True
        try:
            self._save_geometry()
            from config import save_config
            save_config(self.cfg)
        except Exception:
            pass
        try:
            if self._tray_icon is not None:
                self._tray_icon.stop()
        except Exception:
            pass
        # ⭐️ 通知内核退出，让 entry.py 的 _stop 事件置位，主线程不会卡住
        try:
            self.ctx.emit("app.quit")
        except Exception:
            pass
        try:
            self.root.after(0, self.root.destroy)
        except Exception:
            try:
                self.root.destroy()
            except Exception:
                pass

    # ---------------- 开机自启 ----------------
    _AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    _AUTOSTART_NAME = "MaomaoAgent"

    def _autostart_cmd(self):
        """返回开机自启应执行的命令行。"""
        import sys
        exe = sys.executable
        if getattr(sys, "frozen", False):
            return f'"{exe}"'
        # 源码运行：pythonw 启动 entry.py（避免黑框）
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "entry.py")
        pyw = exe.replace("python.exe", "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = exe
        return f'"{pyw}" "{script}"'

    def _autostart_enabled(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._AUTOSTART_KEY) as k:
                winreg.QueryValueEx(k, self._AUTOSTART_NAME)
            return True
        except Exception:
            return False

    def _set_autostart(self, enable):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._AUTOSTART_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
                if enable:
                    winreg.SetValueEx(k, self._AUTOSTART_NAME, 0, winreg.REG_SZ, self._autostart_cmd())
                else:
                    try:
                        winreg.DeleteValue(k, self._AUTOSTART_NAME)
                    except FileNotFoundError:
                        pass
            self.cfg["autostart"] = bool(enable)
            try:
                from config import save_config
                save_config(self.cfg)
            except Exception:
                pass
            return True
        except Exception as _e:
            print("[tray] 设置开机自启失败:", repr(_e))
            return False

    def _toggle_autostart(self, icon=None, item=None):
        new_state = not self._autostart_enabled()
        self._set_autostart(new_state)
        # 刷新菜单勾选状态
        try:
            if self._tray_icon is not None:
                self._tray_icon.update_menu()
        except Exception:
            pass

    def _tray_stop_task(self, icon=None, item=None):
        """从托盘停止当前正在跑的任务。"""
        if self.busy:
            self.stop_flag = True
            try:
                self.root.after(0, lambda: self.hint.configure(text="正在停止…"))
            except Exception:
                pass

    def _tray_new_session(self, icon=None, item=None):
        try:
            self.root.after(0, self._show_window)
            self.root.after(50, self.new_session)
        except Exception:
            pass

    # ===== 托盘：设置 / 终端显示 / 启动模式 =====
    def _tray_open_settings(self, icon=None, item=None):
        try:
            self.root.after(0, self._show_window)
            self.root.after(80, self.open_settings)
        except Exception:
            pass

    def _console_visible(self):
        try:
            from config import load_config
            return bool(load_config().get("show_console", True))
        except Exception:
            return True

    def _toggle_console(self, icon=None, item=None):
        try:
            from config import load_config, save_config
            cfg = load_config()
            cfg["show_console"] = not bool(cfg.get("show_console", True))
            save_config(cfg)
            self._apply_console_visibility(cfg["show_console"])
        except Exception:
            pass
        try:
            if self._tray_icon is not None:
                self._tray_icon.update_menu()
        except Exception:
            pass

    def _apply_console_visibility(self, show):
        """显示/隐藏当前进程的控制台窗口（Windows）。"""
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                # 9=SW_RESTORE 可还原最小化窗口，0=SW_HIDE
                ctypes.windll.user32.ShowWindow(hwnd, 9 if show else 0)
        except Exception:
            pass

    def _launch_mode(self):
        try:
            from config import load_config
            return load_config().get("launch_mode", "both")
        except Exception:
            return "both"

    def _set_launch_mode(self, mode):
        try:
            from config import load_config, save_config
            cfg = load_config()
            cfg["launch_mode"] = mode
            save_config(cfg)
        except Exception:
            pass
        try:
            if self._tray_icon is not None:
                self._tray_icon.update_menu()
                # ⭐️ 提示用户：启动方式变更需重启生效
                try:
                    self._tray_icon.notify("启动方式已保存，重启后生效", "猫猫 Agent")
                except Exception:
                    pass
        except Exception:
            pass

    def _make_tray_image(self):
        """生成一个 64x64 的猫猫图标（无外部资源依赖）。"""
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # 圆形底
        d.ellipse((4, 4, 60, 60), fill=(79, 70, 229, 255))
        # 两只耳朵
        d.polygon([(14, 22), (22, 8), (30, 22)], fill=(79, 70, 229, 255))
        d.polygon([(34, 22), (42, 8), (50, 22)], fill=(79, 70, 229, 255))
        # 眼睛
        d.ellipse((20, 30, 28, 40), fill=(255, 255, 255, 255))
        d.ellipse((36, 30, 44, 40), fill=(255, 255, 255, 255))
        d.ellipse((23, 33, 27, 39), fill=(31, 41, 55, 255))
        d.ellipse((39, 33, 43, 39), fill=(31, 41, 55, 255))
        # 鼻子
        d.polygon([(30, 44), (34, 44), (32, 47)], fill=(255, 255, 255, 255))
        return img

    def _start_tray(self):
        if not HAS_TRAY or self._tray_icon is not None:
            return
        try:
            image = self._make_tray_image()
            menu = pystray.Menu(
                pystray.MenuItem("显示主窗口", lambda *a: self.root.after(0, self._show_window), default=True),
                pystray.MenuItem("新建会话", self._tray_new_session),
                pystray.MenuItem(
                    "停止当前任务",
                    self._tray_stop_task,
                    enabled=lambda item: bool(self.busy),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("设置", self._tray_open_settings),
                pystray.MenuItem(
                    "显示终端窗口",
                    self._toggle_console,
                    checked=lambda item: self._console_visible(),
                ),
                pystray.MenuItem("启动方式", pystray.Menu(
                    pystray.MenuItem(
                        "桌面窗口",
                        lambda *a: self._set_launch_mode("desktop"),
                        checked=lambda item: self._launch_mode() == "desktop",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "Web 界面",
                        lambda *a: self._set_launch_mode("web"),
                        checked=lambda item: self._launch_mode() == "web",
                        radio=True,
                    ),
                    pystray.MenuItem(
                        "两者都启动",
                        lambda *a: self._set_launch_mode("both"),
                        checked=lambda item: self._launch_mode() == "both",
                        radio=True,
                    ),
                )),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "开机自启",
                    self._toggle_autostart,
                    checked=lambda item: self._autostart_enabled(),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", lambda *a: self._quit_app()),
            )
            icon = pystray.Icon("maomao_agent", image, "猫猫 Agent", menu)
            self._tray_icon = icon

            def _run_icon():
                try:
                    # ⭐️ 非主线程必须用 run_detached()，run() 在子线程下
                    #    Windows 托盘图标可能不渲染（消息泵冲突）
                    icon.run_detached()
                except Exception as _e:
                    print("[tray] run_detached 失败:", repr(_e))

            t = threading.Thread(target=_run_icon, daemon=True)
            self._tray_thread = t
            t.start()
            print("[tray] 托盘图标已创建并启动线程")
            # 延迟检查 visible
            def _check_vis():
                import time as _t
                _t.sleep(2)
                try:
                    print("[tray] icon.visible =", icon.visible)
                except Exception as _e:
                    print("[tray] 检查 visible 失败:", repr(_e))
            threading.Thread(target=_check_vis, daemon=True).start()
        except Exception as _e:
            import traceback
            print("[tray] 创建托盘失败:", repr(_e))
            traceback.print_exc()
            self._tray_icon = None

    # ================= 启动 =================
    def run(self):
        root = self.build()
        self.refresh_session_list()
        self.load_history()
        # ⭐️ web 模式：仅托盘运行，隐藏主窗口（用户可从托盘"显示主窗口"唤出）
        if os.environ.get("MAOMAO_TRAY_ONLY") == "1":
            try:
                root.withdraw()
            except Exception:
                pass
        # ⭐️ 启动即创建系统托盘图标（不再等到点 X 才出现）
        try:
            self._start_tray()
        except Exception:
            pass
        try:
            root.mainloop()
        except Exception as _e:
            import traceback
            print("[run] mainloop 异常:", repr(_e))
            traceback.print_exc()
        finally:
            self._closing = True
            try:
                if self._tray_icon is not None:
                    self._tray_icon.stop()
            except Exception:
                pass
            # ⭐️ 窗口关闭后通知内核退出，避免主线程 while 循环一直等
            try:
                self.ctx.emit("app.quit")
            except Exception:
                pass


def setup(ctx):
    gui = TkGui(ctx)
    ctx.provide("tk_gui", gui)
    ctx.log.info("Tkinter 原生界面已就绪（等待事件循环启动）")
    return gui