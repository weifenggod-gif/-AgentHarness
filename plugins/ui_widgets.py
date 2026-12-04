# -*- coding: utf-8 -*-
"""Tk 界面控件工厂（mixin）。

从 tk_gui_plugin.py 剥离出来的自绘控件：iOS 风格开关、圆角按钮、主题滚动条。
依赖宿主类提供：self.C（配色字典）、self.f_body_b（字体元组）、
self._themed（[(widget, {opt: color_key})]）、self._themed_other（重绘回调列表）。
"""
import tkinter as tk
from tkinter import font as tkfont


class UiWidgetsMixin:
    def make_switch(self, parent, value=False, command=None):
        """iOS 风格开关，返回 (容器, getter)。"""
        cv = tk.Canvas(parent, width=42, height=22, bd=0,
                       highlightthickness=0, bg=self.C["bg_card"])
        state = {"on": bool(value)}

        def draw():
            c = self.C                      # ⭐️ 每次重绘都取最新配色
            cv.delete("all")
            try:
                cv.configure(bg=c["bg_card"])
            except Exception:
                pass
            on = state["on"]
            track = c["switch_on"] if on else c["switch_off"]
            # 轨道（圆角用两个圆 + 矩形模拟）
            cv.create_oval(1, 3, 17, 19, fill=track, outline=track)
            cv.create_oval(25, 3, 41, 19, fill=track, outline=track)
            cv.create_rectangle(9, 3, 33, 19, fill=track, outline=track)
            # 滑块
            x0 = 24 if on else 4
            cv.create_oval(x0, 4, x0 + 14, 18, fill="#ffffff", outline="#ffffff")

        def toggle(e=None):
            state["on"] = not state["on"]
            draw()
            if command:
                command(state["on"])

        cv.bind("<Button-1>", toggle)
        cv.configure(cursor="hand2")
        draw()
        self._themed_other.append(draw)
        return cv, (lambda: state["on"]), (lambda v: (state.__setitem__("on", bool(v)), draw()))

    def make_button(self, parent, text, command, kind="primary"):
        """圆角按钮（用 Canvas 绘制，可随主题重绘）。"""
        cv = tk.Canvas(parent, height=34, bd=0, highlightthickness=0,
                       bg=self.C["bg_card"], cursor="hand2")
        state = {"hover": False}
        try:
            f = tkfont.Font(family=self.f_body_b[0], size=10, weight="bold")
            cv.configure(width=f.measure(text) + 34)
        except Exception:
            cv.configure(width=110)

        _last = {"w": -1, "hover": None, "kind": None}

        def draw(force=False):
            c = self.C                      # ⭐️ 每次重绘都取最新配色
            w = cv.winfo_width() or int(cv["width"])
            # 宽度没变且悬停状态没变，就不重绘（Configure 会频繁触发）
            if (not force and w == _last["w"]
                    and state["hover"] == _last["hover"]
                    and _last["kind"] == c["primary"]):
                return
            _last["w"] = w
            _last["hover"] = state["hover"]
            _last["kind"] = c["primary"]

            cv.delete("all")
            try:
                cv.configure(bg=c["bg_card"])
            except Exception:
                pass
            w = cv.winfo_width() or int(cv["width"])
            h = 34
            if kind == "primary":
                fill = c["primary_hover"] if state["hover"] else c["primary"]
                fg = "#ffffff"
                border = fill
            elif kind == "ghost":
                fill = c["bg_card_hover"] if state["hover"] else c["bg_card"]
                fg = c["text_main"]
                border = c["border_strong"]
            else:  # danger
                fill = c["danger"] if not state["hover"] else "#dc2626"
                fg = "#ffffff"
                border = fill
            r = 8
            cv.create_oval(0, 0, r * 2, h, fill=fill, outline=fill)
            cv.create_oval(w - r * 2, 0, w, h, fill=fill, outline=fill)
            cv.create_rectangle(r, 0, w - r, h, fill=fill, outline=fill)
            if kind == "ghost":
                cv.create_line(r, 0, w - r, 0, fill=border)
                cv.create_line(r, h - 1, w - r, h - 1, fill=border)
                cv.create_line(0, r, 0, h - r, fill=border)
                cv.create_line(w - 1, r, w - 1, h - r, fill=border)
            cv.create_text(w // 2, h // 2, text=text, fill=fg,
                           font=(self.f_body_b[0], 10, "bold"))

        cv.bind("<Button-1>", lambda e: command())
        cv.bind("<Enter>", lambda e: (state.__setitem__("hover", True), draw(True)))
        cv.bind("<Leave>", lambda e: (state.__setitem__("hover", False), draw(True)))
        # ⭐️ 关键修复：用 <Configure> 驱动绘制。
        #    原来用 after(40) 时控件还没被布局，winfo_width() 返回 1，
        #    导致画不出正常按钮，必须鼠标移过去触发重绘才显示 —— 这就是"卡顿"。
        cv.bind("<Configure>", lambda e: draw())
        self._themed_other.append(draw)
        return cv

    def make_vscroll(self, parent, command, bg_key="bg_main"):
        c = self.C
        sb = tk.Scrollbar(parent, orient="vertical", command=command,
                          width=12, relief="flat", bd=0,
                          troughcolor=c[bg_key], bg=c["border_strong"],
                          activebackground=c["text_muted"],
                          highlightthickness=0, takefocus=0)
        self._themed.append((sb, {
            "troughcolor": bg_key,
            "bg": "border_strong",
            "activebackground": "text_muted",
        }))
        return sb
