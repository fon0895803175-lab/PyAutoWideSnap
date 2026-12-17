import math
import os
import sys
import tkinter as tk
from tkinter import messagebox

import cv2
import mss
import numpy as np
from PIL import Image, ImageDraw


def get_base_dir() -> str:
    """Return directory where script or compiled .exe resides."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(relative_path: str) -> str:
    """Resolve path for both dev scripts and PyInstaller one-file bundles."""
    base_path = getattr(sys, "_MEIPASS", get_base_dir())
    return os.path.join(base_path, relative_path)


def ensure_icon_file(ico_path: str) -> str:
    """Create a multi-resolution compass icon if it does not exist yet."""
    if os.path.exists(ico_path):
        return ico_path

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = 12
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=48,
        fill=(15, 23, 42, 255),
        outline=(0, 255, 136, 255),
        width=8,
    )

    cx, cy = size // 2, size // 2
    r = 88
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(71, 85, 105, 255), width=4)
    draw.line([cx - r + 4, cy, cx + r - 4, cy], fill=(255, 42, 85, 255), width=6)
    draw.line([cx, cy - r + 4, cx, cy + r - 4], fill=(255, 42, 85, 255), width=6)

    angle_rad = math.radians(35 - 90)
    end_x = cx + math.cos(angle_rad) * (r - 6)
    end_y = cy + math.sin(angle_rad) * (r - 6)
    draw.line([cx, cy, end_x, end_y], fill=(255, 230, 0, 255), width=6)

    dot_r = 10
    draw.ellipse(
        [cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r],
        fill=(255, 255, 255, 255),
        outline=(255, 42, 85, 255),
        width=4,
    )

    try:
        img.save(
            ico_path,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )
    except Exception:
        pass
    return ico_path


class PangYaPCCompass:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PangYaXlab Wind Compass")
        self.root.attributes("-topmost", True)
        self.root.overrideredirect(True)

        # Load or generate window icon
        try:
            ico_file = resource_path("pangya_compass.ico")
            if not os.path.exists(ico_file) and not getattr(sys, "frozen", False):
                ico_file = ensure_icon_file(os.path.join(get_base_dir(), "pangya_compass.ico"))
            if os.path.exists(ico_file):
                self.root.iconbitmap(ico_file)
        except tk.TclError:
            pass

        # Transparent key color for Windows overlay
        self.transparent_color = "#010203"
        self.root.configure(bg=self.transparent_color)
        try:
            self.root.wm_attributes("-transparentcolor", self.transparent_color)
        except tk.TclError:
            pass

        # State
        self.angle_deg = 0.0
        self.compass_size = 560
        self.center_offset_x = 0.0
        self.center_offset_y = 0.0
        self.is_locked = False
        self.is_collapsed = False
        self.numpad_open = False
        self.numpad_buffer = ""
        self.fresh_input = True

        # Drag state
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._win_start_x = 0
        self._win_start_y = 0

        # Position near top-right initially
        self.root.geometry("+760+30")

        # Main container
        self.container = tk.Frame(self.root, bg=self.transparent_color)
        self.container.pack(fill="both", expand=True)

        # --- Top Bar ---
        self.top_bar = tk.Frame(self.container, bg="#0f172a")
        self.top_bar.pack(anchor="center", pady=(0, 2))

        self.drag_lbl = tk.Label(
            self.top_bar,
            text=" ⠿ ลาก ",
            bg="#0f172a",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            cursor="fleur",
        )
        self.drag_lbl.pack(side="left", padx=1, pady=2)
        self.drag_lbl.bind("<ButtonPress-1>", self._start_drag)
        self.drag_lbl.bind("<B1-Motion>", self._do_drag)

        self.snap_btn = tk.Button(
            self.top_bar,
            text="🎯 จับวงลม",
            bg="#059669",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=self.auto_snap_wind_circle,
            padx=6,
            pady=1,
        )
        self.snap_btn.pack(side="left", padx=1, pady=2)

        self.lock_btn = tk.Button(
            self.top_bar,
            text="🔒 ล็อก",
            bg="#475569",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=self.toggle_lock,
            padx=5,
            pady=1,
        )
        self.lock_btn.pack(side="left", padx=1, pady=2)

        tk.Button(
            self.top_bar,
            text=" - ",
            bg="#334155",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=lambda: self.resize_compass(-20),
            padx=3,
            pady=1,
        ).pack(side="left", padx=1, pady=2)

        tk.Button(
            self.top_bar,
            text=" + ",
            bg="#334155",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=lambda: self.resize_compass(20),
            padx=3,
            pady=1,
        ).pack(side="left", padx=1, pady=2)

        self.collapse_btn = tk.Button(
            self.top_bar,
            text="ย่อ",
            bg="#2563eb",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=self.toggle_collapse,
            padx=5,
            pady=1,
        )
        self.collapse_btn.pack(side="left", padx=1, pady=2)

        tk.Button(
            self.top_bar,
            text=" ✕ ",
            bg="#dc2626",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            command=self.root.destroy,
            padx=3,
            pady=1,
        ).pack(side="left", padx=1, pady=2)

        # --- Body Container ---
        self.body = tk.Frame(self.container, bg=self.transparent_color)
        self.body.pack()

        # Crosshair & Protractor Canvas
        self.canvas = tk.Canvas(
            self.body,
            width=self.compass_size,
            height=self.compass_size,
            bg=self.transparent_color,
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_canvas_pointer)
        self.canvas.bind("<B1-Motion>", self._on_canvas_pointer)

        # Center Nudge Row
        nudge_row = tk.Frame(self.body, bg=self.transparent_color)
        nudge_row.pack(pady=(2, 2))
        for label, dx, dy in [("←", -1, 0), ("↑", 0, -1), ("↓", 0, 1), ("→", 1, 0)]:
            tk.Button(
                nudge_row,
                text=label,
                bg="#1e293b",
                fg="#e2e8f0",
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                width=3,
                command=lambda ox=dx, oy=dy: self.nudge_center(ox, oy),
            ).pack(side="left", padx=1)

        # Angle Button (opens Numpad)
        self.angle_btn = tk.Button(
            self.body,
            text="0.00° ✎",
            bg="#0f172a",
            fg="#ffffff",
            font=("Consolas", 11, "bold"),
            relief="solid",
            bd=1,
            highlightbackground="#38bdf8",
            padx=12,
            pady=2,
            command=self.toggle_numpad,
        )
        self.angle_btn.pack(pady=(2, 2))

        # Numpad Panel (hidden by default)
        self.numpad_frame = tk.Frame(self.body, bg="#0f172a", padx=6, pady=6)
        self.numpad_display = tk.Label(
            self.numpad_frame,
            text="",
            bg="#1e293b",
            fg="#facc15",
            font=("Consolas", 12, "bold"),
            anchor="e",
            padx=6,
            pady=3,
            width=12,
        )
        self.numpad_display.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))

        keys = [
            ("7", 1, 0), ("8", 1, 1), ("9", 1, 2),
            ("4", 2, 0), ("5", 2, 1), ("6", 2, 2),
            ("1", 3, 0), ("2", 3, 1), ("3", 3, 2),
            (".", 4, 0), ("0", 4, 1), ("⌫", 4, 2),
            ("ล้าง", 5, 0), ("ยกเลิก", 5, 1), ("ตกลง", 5, 2),
        ]
        for k, r, c in keys:
            bg_col = "#1e293b"
            if k == "ตกลง":
                bg_col = "#16a34a"
            elif k == "ยกเลิก":
                bg_col = "#b91c1c"
            elif k in ("ล้าง", "⌫"):
                bg_col = "#475569"
            tk.Button(
                self.numpad_frame,
                text=k,
                bg=bg_col,
                fg="#ffffff",
                font=("Segoe UI", 9, "bold"),
                relief="flat",
                width=5,
                command=lambda val=k: self.handle_numpad(val),
            ).grid(row=r, column=c, padx=1, pady=1, sticky="ew")

        # Flip 180 Button
        tk.Button(
            self.body,
            text="⇄ 180°",
            bg="#1e293b",
            fg="#facc15",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            width=10,
            command=lambda: self.set_angle(self.angle_deg + 180.0),
        ).pack(pady=(2, 2))

        # Fine-step buttons
        step_row = tk.Frame(self.body, bg=self.transparent_color)
        step_row.pack(pady=(1, 0))
        for step in (-1.0, -0.5, -0.1, 0.1, 0.5, 1.0):
            lbl = f"+{step}°" if step > 0 else f"{step}°"
            tk.Button(
                step_row,
                text=lbl,
                bg="#1e293b",
                fg="#ffffff",
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                command=lambda s=step: self.set_angle(self.angle_deg + s),
                padx=4,
                pady=1,
            ).pack(side="left", padx=1)

        # Keyboard bindings
        self.root.bind("<Return>", self._on_enter_key)
        self.root.bind("<Escape>", lambda e: self.close_numpad())

        self.draw_compass()

    def auto_snap_wind_circle(self) -> None:
        """Hide overlay briefly, capture bottom-right wind gauge region, detect circle, and snap onto it."""
        self.snap_btn.config(text="⏳ กำลังจับ...", bg="#d97706")
        self.root.withdraw()
        self.root.update_idletasks()
        self.root.after(120, self._perform_capture_and_snap)

    def _perform_capture_and_snap(self) -> None:
        found = None
        try:
            with mss.mss() as sct:
                mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                mon_left = mon["left"]
                mon_top = mon["top"]
                mon_w = mon["width"]
                mon_h = mon["height"]

                roi_w = int(mon_w * 0.35)
                roi_h = int(mon_h * 0.40)
                roi_left = mon_left + (mon_w - roi_w)
                roi_top = mon_top + (mon_h - roi_h)

                region = {
                    "left": roi_left,
                    "top": roi_top,
                    "width": roi_w,
                    "height": roi_h,
                }
                raw = np.array(sct.grab(region))
                bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                blurred = cv2.GaussianBlur(gray, (9, 9), 2)

                min_r = max(25, int(min(roi_w, roi_h) * 0.08))
                max_r = max(min_r + 20, int(min(roi_w, roi_h) * 0.35))

                circles = cv2.HoughCircles(
                    blurred,
                    cv2.HOUGH_GRADIENT,
                    dp=1.2,
                    minDist=40,
                    param1=100,
                    param2=32,
                    minRadius=min_r,
                    maxRadius=max_r,
                )

                if circles is not None and len(circles[0]) > 0:
                    best_score = -1e18
                    best_circle = None
                    for c in circles[0]:
                        cx_local, cy_local, r_det = float(c[0]), float(c[1]), float(c[2])
                        score = (cx_local * 1.2 + cy_local * 1.4) + (r_det * 0.5)
                        if score > best_score:
                            best_score = score
                            best_circle = (cx_local + roi_left, cy_local + roi_top, r_det)
                    found = best_circle
        except Exception as exc:
            self.root.deiconify()
            self.snap_btn.config(text="🎯 จับวงลม", bg="#059669")
            messagebox.showwarning("จับวงลมไม่สำเร็จ", f"เกิดข้อผิดพลาดในการจับภาพ:\n{exc}")
            return

        self.root.deiconify()
        self.snap_btn.config(text="🎯 จับวงลม", bg="#059669")

        if found is None:
            messagebox.showinfo(
                "ไม่พบวงกลมลม",
                "ไม่พบวงกลมลมมุมขวาล่างอัตโนมัติ\nสามารถลากหน้าต่างและใช้ปุ่ม - / + กับ ← ↑ ↓ → ปรับเองได้เลยครับ",
            )
            return

        target_cx, target_cy, target_r = found

        margin = 34.0
        desired_size = int(round((target_r + margin) * 2.2))
        desired_size = max(320, min(820, desired_size))
        self.compass_size = desired_size
        self.canvas.config(width=self.compass_size, height=self.compass_size)

        self.center_offset_x = 0.0
        self.center_offset_y = 0.0
        self.root.update_idletasks()

        canvas_x_in_root = self.canvas.winfo_rootx() - self.root.winfo_rootx()
        canvas_y_in_root = self.canvas.winfo_rooty() - self.root.winfo_rooty()

        win_x = int(round(target_cx - canvas_x_in_root - (self.compass_size / 2.0)))
        win_y = int(round(target_cy - canvas_y_in_root - (self.compass_size / 2.0)))

        self.root.geometry(f"+{win_x}+{win_y}")
        self.draw_compass()

    def _start_drag(self, event: tk.Event) -> None:
        if self.is_locked:
            return
        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._win_start_x = self.root.winfo_x()
        self._win_start_y = self.root.winfo_y()

    def _do_drag(self, event: tk.Event) -> None:
        if self.is_locked:
            return
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y
        self.root.geometry(f"+{self._win_start_x + dx}+{self._win_start_y + dy}")

    def toggle_lock(self) -> None:
        self.is_locked = not self.is_locked
        if self.is_locked:
            self.lock_btn.config(text="🔓 ปลด", bg="#ca8a04", fg="#0f172a")
            self.drag_lbl.config(text=" 📌 ล็อก ", fg="#facc15", cursor="arrow")
        else:
            self.lock_btn.config(text="🔒 ล็อก", bg="#475569", fg="#ffffff")
            self.drag_lbl.config(text=" ⠿ ลาก ", fg="#ffffff", cursor="fleur")

    def toggle_collapse(self) -> None:
        self.is_collapsed = not self.is_collapsed
        if self.is_collapsed:
            self.body.pack_forget()
            self.collapse_btn.config(text="ขยาย")
        else:
            self.body.pack()
            self.collapse_btn.config(text="ย่อ")

    def resize_compass(self, delta: int) -> None:
        self.compass_size = max(280, min(860, self.compass_size + delta))
        self.canvas.config(width=self.compass_size, height=self.compass_size)
        self.draw_compass()

    def nudge_center(self, ox: float, oy: float) -> None:
        self.center_offset_x += ox
        self.center_offset_y += oy
        self.draw_compass()

    def _geometry(self):
        w = float(self.compass_size)
        h = float(self.compass_size)
        cx = (w / 2.0) + self.center_offset_x
        cy = (h / 2.0) + self.center_offset_y
        margin = 34.0
        r = max(60.0, min(cx, cy, w - cx, h - cy) - margin)
        return cx, cy, r

    def _draw_crisp_label(self, x: float, y: float, text: str, fg: str, font_spec) -> None:
        outline_col = "#000000"
        for ox, oy in (
            (-2, 0), (2, 0), (0, -2), (0, 2),
            (-1.5, -1.5), (1.5, -1.5), (-1.5, 1.5), (1.5, 1.5),
            (-1, 0), (1, 0), (0, -1), (0, 1),
        ):
            self.canvas.create_text(x + ox, y + oy, text=text, fill=outline_col, font=font_spec)
        for ox, oy in ((0, 0), (0.6, 0), (-0.6, 0), (0, 0.4)):
            self.canvas.create_text(x + ox, y + oy, text=text, fill=fg, font=font_spec)

    def draw_compass(self) -> None:
        self.canvas.delete("all")
        cx, cy, r = self._geometry()

        self.canvas.create_oval(
            cx - r,
            cy - r,
            cx + r,
            cy + r,
            fill="#020304",
            stipple="gray12",
            outline="#00ff88",
            width=2,
        )

        for deg in range(360):
            rad = math.radians(deg - 90.0)
            cos_a = math.cos(rad)
            sin_a = math.sin(rad)

            if deg % 90 == 0:
                tick_len = 16
                tick_color = "#ffe600"
                tick_w = 2
            elif deg % 10 == 0:
                tick_len = 12
                tick_color = "#00ff88"
                tick_w = 2
            elif deg % 5 == 0:
                tick_len = 7
                tick_color = "#ffffff"
                tick_w = 2
            else:
                tick_len = 4
                tick_color = "#ff8c00"
                tick_w = 1

            x1 = cx + cos_a * (r - tick_len)
            y1 = cy + sin_a * (r - tick_len)
            x2 = cx + cos_a * r
            y2 = cy + sin_a * r
            self.canvas.create_line(x1, y1, x2, y2, fill=tick_color, width=tick_w)

            if deg % 5 == 0:
                is_cardinal = (deg % 90 == 0)
                is_ten = (deg % 10 == 0)
                label_r = r + 20 if is_ten else r + 18
                lx = cx + cos_a * label_r
                ly = cy + sin_a * label_r
                if is_cardinal:
                    lbl_color = "#ffe600"
                    font_spec = ("Segoe UI Black", 10, "bold")
                elif is_ten:
                    lbl_color = "#ffffff"
                    font_spec = ("Segoe UI Black", 9, "bold")
                else:
                    lbl_color = "#7df9ff"
                    font_spec = ("Segoe UI Black", 8, "bold")
                self._draw_crisp_label(lx, ly, str(deg), lbl_color, font_spec)

        self.canvas.create_line(cx - r, cy, cx + r, cy, fill="#ff2a55", width=1.5)
        self.canvas.create_line(cx, cy - r, cx, cy + r, fill="#ff2a55", width=1.5)

        rad = math.radians(self.angle_deg - 90.0)
        end_x = cx + math.cos(rad) * r
        end_y = cy + math.sin(rad) * r
        self.canvas.create_line(cx, cy, end_x, end_y, fill="#ffe600", width=0.5)

        self.canvas.create_oval(
            cx - 3, cy - 3, cx + 3, cy + 3, fill="#ffffff", outline="#ff2a55", width=1.5
        )

    def _on_canvas_pointer(self, event: tk.Event) -> None:
        cx, cy, _ = self._geometry()
        dx = event.x - cx
        dy = event.y - cy
        if abs(dx) < 1e-4 and abs(dy) < 1e-4:
            return
        deg = math.degrees(math.atan2(dy, dx)) + 90.0
        self.set_angle(deg)

    def set_angle(self, raw_deg: float) -> None:
        self.angle_deg = raw_deg % 360.0
        self.angle_btn.config(text=f"{self.angle_deg:.2f}° ✎")
        self.draw_compass()

    def toggle_numpad(self) -> None:
        if self.numpad_open:
            self.close_numpad()
        else:
            self.numpad_open = True
            self.numpad_buffer = ""
            self.fresh_input = True
            self.numpad_display.config(text="")
            self.numpad_frame.pack(after=self.angle_btn, pady=(2, 2))

    def close_numpad(self) -> None:
        self.numpad_open = False
        self.numpad_buffer = ""
        self.fresh_input = True
        self.numpad_frame.pack_forget()

    def _on_enter_key(self, event: tk.Event) -> None:
        if self.numpad_open:
            self.handle_numpad("ตกลง")

    def handle_numpad(self, key: str) -> None:
        if key == "ยกเลิก":
            self.close_numpad()
        elif key == "ตกลง":
            if self.numpad_buffer and self.numpad_buffer != ".":
                try:
                    self.set_angle(float(self.numpad_buffer))
                except ValueError:
                    pass
            self.close_numpad()
        elif key == "ล้าง":
            self.numpad_buffer = ""
            self.fresh_input = True
            self.numpad_display.config(text="")
        elif key == "⌫":
            self.numpad_buffer = self.numpad_buffer[:-1]
            self.numpad_display.config(text=self.numpad_buffer)
        elif key == ".":
            if self.fresh_input or not self.numpad_buffer:
                self.numpad_buffer = "0."
                self.fresh_input = False
            elif "." not in self.numpad_buffer:
                self.numpad_buffer += "."
            self.numpad_display.config(text=self.numpad_buffer)
        else:
            if self.fresh_input:
                self.numpad_buffer = key
                self.fresh_input = False
            elif len(self.numpad_buffer) < 7:
                self.numpad_buffer += key
            self.numpad_display.config(text=self.numpad_buffer)


if __name__ == "__main__":
    root = tk.Tk()
    app = PangYaPCCompass(root)
    root.mainloop()
