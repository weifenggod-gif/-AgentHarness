import os
import time
import json
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext
from PIL import ImageGrab, Image
from config import WORKDIR

class DataToolboxDialog(tk.Toplevel):
    def __init__(self, parent, cfg, theme):
        super().__init__(parent)
        self.title("CatAgent - 数据飞轮")
        self.geometry("750x550")
        self.transient(parent); self.grab_set()
        self.cfg = cfg; self.theme = theme
        
        self.is_recording = False
        self.records = []
        _ps = (cfg.get("plugin_settings") or {}).get("data_flywheel") or {}
        _rel = str(_ps.get("dataset_dir") or "workspace/dataset").strip()
        _root = os.path.dirname(WORKDIR.rstrip("\\/")) or WORKDIR
        _dir = _rel if os.path.isabs(_rel) else os.path.join(_root, _rel)
        self.dataset_dir = _dir
        self.actions_file = os.path.join(self.dataset_dir, "actions.json")
        self.yolo_dir = os.path.join(self.dataset_dir, "yolo")
        self.listener_mouse = None
        self.listener_kb = None

        self.configure(bg=theme.BG)
        self._setup_ui()

    def _setup_ui(self):
        main_frame = ttk.Frame(self, padding=15)
        main_frame.pack(fill="both", expand=True)
        
        op_frame = ttk.LabelFrame(main_frame, text="数据操作", padding=10)
        op_frame.pack(fill="x", pady=(0, 10))
        
        self.btn_record = ttk.Button(op_frame, text="🔴 开始录制 (按ESC结束)", command=self.toggle_record)
        self.btn_record.pack(side="left", padx=5)
        
        self.btn_label = ttk.Button(op_frame, text="🚀 自动打标 & 生成数据集", command=self.start_labeling)
        self.btn_label.pack(side="left", padx=5)
        
        self.btn_train = ttk.Button(op_frame, text="🏋️ 一键训练 YOLO", command=self.start_training)
        self.btn_train.pack(side="left", padx=5)

        log_frame = ttk.LabelFrame(main_frame, text="运行日志", padding=5)
        log_frame.pack(fill="both", expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, bg="#1e1e1e", fg="#d4d4d4", font=("Consolas", 9), relief="flat")
        self.log_text.pack(fill="both", expand=True)
        
        self.log("请点击【开始录制】收集数据，录制完成后进行【自动打标】。")
        self.log("打标完成后再点击【一键训练 YOLO】。训练窗口会自动弹出。")

    def log(self, msg):
        self.after(0, lambda: (self.log_text.insert("end", msg + "\n"), self.log_text.see("end")))

    def toggle_record(self):
        if not self.is_recording: self.start_recording()
        else: self.stop_recording()

    def start_recording(self):
        try:
            from pynput import mouse, keyboard
        except ImportError:
            self.log("❌ 请先安装依赖: pip install pynput pillow")
            return
            
        self.is_recording = True
        self.records = []
        os.makedirs(self.dataset_dir, exist_ok=True)
        self.btn_record.config(text="⏹️ 停止录制")
        self.log("🎬 开始录制！请操作屏幕，按 ESC 结束。")
        
        self.listener_mouse = mouse.Listener(on_click=self._on_click)
        self.listener_kb = keyboard.Listener(on_press=self._on_press)
        self.listener_mouse.start()
        self.listener_kb.start()

    def stop_recording(self):
        self.is_recording = False
        if self.listener_mouse: self.listener_mouse.stop()
        if self.listener_kb: self.listener_kb.stop()
        self.btn_record.config(text="🔴 开始录制 (按ESC结束)")
        
        with open(self.actions_file, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)
        self.log(f"🎉 录制完成！共记录 {len(self.records)} 个动作。")

    def _on_click(self, x, y, button, pressed):
        if pressed and self.is_recording:
            img = ImageGrab.grab()
            img_name = f"img_{int(time.time()*1000)}.jpg"
            img.save(os.path.join(self.dataset_dir, img_name))
            self.records.append({"type": "click", "x": x, "y": y, "img": img_name})
            self.log(f"🎯 记录点击: ({x}, {y})")

    def _on_press(self, key):
        try:
            from pynput import keyboard
            if key == keyboard.Key.esc:
                self.after(0, self.stop_recording)
                return False
        except: pass

    def start_labeling(self):
        if not os.path.exists(self.actions_file):
            self.log("❌ 找不到 actions.json，请先录制！")
            return
        self.btn_label.config(state="disabled")
        threading.Thread(target=self._label_thread, daemon=True).start()

    def _label_thread(self):
        os.makedirs(os.path.join(self.yolo_dir, "images"), exist_ok=True)
        os.makedirs(os.path.join(self.yolo_dir, "labels"), exist_ok=True)
        
        with open(self.actions_file, "r", encoding="utf-8") as f:
            records = json.load(f)
            
        click_records = [r for r in records if r["type"] == "click"]
        total = len(click_records)
        self.log(f"📦 开始打标 {total} 张图...")
        
        for idx, rec in enumerate(click_records):
            img_path = os.path.join(self.dataset_dir, rec["img"])
            if not os.path.exists(img_path): continue
            with Image.open(img_path) as img: w, h = img.size
                
            xmin = max(0, rec["x"] - 40); ymin = max(0, rec["y"] - 40)
            xmax = min(w, rec["x"] + 40); ymax = min(h, rec["y"] + 40)
            
            x_center = (xmin + xmax) / 2.0 / w; y_center = (ymin + ymax) / 2.0 / h
            width = (xmax - xmin) / w; height = (ymax - ymin) / h
            
            txt_name = os.path.splitext(rec["img"])[0] + ".txt"
            with open(os.path.join(self.yolo_dir, "labels", txt_name), "w") as f:
                f.write(f"0 {x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}\n")
                
            shutil.copy(img_path, os.path.join(self.yolo_dir, "images", rec["img"]))
            if idx % 10 == 0: self.log(f"  处理中 {idx}/{total}...")
                
        self.log(f"✅ 打标完成！数据集已保存至 workspace/dataset/yolo")
        self.after(0, lambda: self.btn_label.config(state="normal"))

    def start_training(self):
        yaml_path = os.path.join(self.dataset_dir, "data.yaml")
        if not os.path.exists(yaml_path):
            with open(yaml_path, "w", encoding="utf-8") as f:
                f.write(f"path: {self.yolo_dir.replace(chr(92), '/')}\n")
                f.write("train: images\nval: images\n\nnc: 1\nnames:\n  0: ui_element\n")
                
        self.log("🏋️ 正在启动 YOLO 训练控制台...")
        _ps2 = (self.cfg.get("plugin_settings") or {}).get("data_flywheel") or {}
        _ep = int(_ps2.get("epochs") or 100)
        _sz = int(_ps2.get("imgsz") or 640)
        cmd = (f'yolo task=detect mode=train model=yolov8n.pt data="{yaml_path}" '
               f'epochs={_ep} imgsz={_sz}')
        subprocess.Popen(cmd, shell=True, creationflags=subprocess.CREATE_NEW_CONSOLE)
        self.log("✅ 训练指令已发送，请在弹出的黑框终端中查看进度！")


class DataFlywheelService:
    def __init__(self, ctx):
        self.ctx = ctx

    def open_dialog(self, parent, theme):
        return DataToolboxDialog(parent, self.ctx.config, theme)

def setup(ctx):
    ctx.provide("data_flywheel", DataFlywheelService(ctx))
    ctx.log.info("数据飞轮服务已就绪")