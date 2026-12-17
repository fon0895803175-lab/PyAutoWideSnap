import math
import os
import sys
import tkinter as tk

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

        # Pure transparent key color for see-through overlay
        self.transparent_color = "#010203"
        self.root.configure(bg=self.transparent_color)
        try:
            self.root.wm_attributes("-transparentcolor", self.transparent_color)
        except tk.TclError:
            pass

        # State
        self.angle_deg = 0.0
        self.compass_size = 470
        self.center_offset_x = 0.0
        self.center_offset_y = 0.0
        self.is_locked = False
        self.is_collapsed = False
        self.numpad_open = False
        self.numpad_buffer = ""
        self.fresh_input = True
        self._snapping = False

        # Drag state
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._win_start_x = 0
        self._win_start_y = 0

        # Initial position near right-side wind dial
        self.root.geometry("+900+200")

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

        # Crosshair & Protractor Canvas (see-through inside)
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

    def _hide_overlay_for_capture(self) -> None:
        try:
            self.root.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.root.withdraw()
        self.root.update()

    def _show_overlay_after_capture(self) -> None:
        self.root.deiconify()
        try:
            self.root.attributes("-alpha", 1.0)
        except tk.TclError:
            pass
        self.root.attributes("-topmost", True)
        self.root.update()

    def _score_circle_candidate(self, x_c: float, y_c: float, radius: float, circularity: float, w: int, h: int) -> float:
        """Score a detected circle across the screen to lock onto the wind gauge ring cleanly."""
        ref_dim = max(1.0, float(min(w, h)))
        rel_r = radius / ref_dim
        size_score = 1.0 - min(1.0, abs(rel_r - 0.115) / 0.12)
        area_bonus = min(18.0, (radius / 7.0))
        return (circularity * 115.0) + (size_score * 35.0) + area_bonus

    def _detect_circle_full_screen(self, bgr: np.ndarray, offset_x: int, offset_y: int):
        """Scan screen for circular wind gauge rings and average tightly clustered centers."""
        h, w = bgr.shape[:2]
        min_r = max(32, int(min(w, h) * 0.055))
        max_r = max(min_r + 24, int(min(w, h) * 0.24))

        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (7, 7), 1.5)
        edges = cv2.Canny(blurred, 50, 140)
        edges = cv2.dilate(edges, np.ones((2, 2), np.uint8), iterations=1)

        candidates = []

        contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 850:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 1e-3:
                continue
            circularity = 4.0 * math.pi * area / (peri * peri)
            if circularity < 0.62:
                continue
            (x_c, y_c), radius = cv2.minEnclosingCircle(cnt)
            if not (min_r <= radius <= max_r):
                continue
            score = self._score_circle_candidate(float(x_c), float(y_c), float(radius), circularity, w, h)
            candidates.append((score, offset_x + float(x_c), offset_y + float(y_c), float(radius)))

        circles = cv2.HoughCircles(
            blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=45,
            param1=100,
            param2=28,
            minRadius=min_r,
            maxRadius=max_r,
        )
        if circles is not None and len(circles[0]) > 0:
            for c in circles[0]:
                cx_l, cy_l, r_d = float(c[0]), float(c[1]), float(c[2])
                score = self._score_circle_candidate(cx_l, cy_l, r_d, 0.74, w, h)
                candidates.append((score, offset_x + cx_l, offset_y + cy_l, r_d))

        if not candidates:
            return None

        candidates.sort(key=lambda item: item[0], reverse=True)
        _, best_x, best_y, best_r = candidates[0]

        cluster = [
            item for item in candidates
            if math.hypot(item[1] - best_x, item[2] - best_y) <= 18.0
        ]
        if len(cluster) > 1:
            total_w = sum(max(1.0, item[0]) for item in cluster)
            avg_x = sum(item[1] * max(1.0, item[0]) for item in cluster) / total_w
            avg_y = sum(item[2] * max(1.0, item[0]) for item in cluster) / total_w
            avg_r = sum(item[3] * max(1.0, item[0]) for item in cluster) / total_w
            return avg_x, avg_y, avg_r

        return best_x, best_y, best_r

    def auto_snap_wind_circle(self) -> None:
        """Hide overlay cleanly, capture screen, detect circle, and snap onto it."""
        if self._snapping:
            return
        self._snapping = True
        self.snap_btn.config(text="⏳ กำลังสแกน...", bg="#d97706")
        self._hide_overlay_for_capture()
        self.root.after(250, self._perform_capture_and_snap)

    def _perform_capture_and_snap(self) -> None:
        found = None
        mon_left, mon_top, mon_w, mon_h = 0, 0, 1280, 720

        try:
            with mss.mss() as sct:
                mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                mon_left = mon["left"]
                mon_top = mon["top"]
                mon_w = mon["width"]
                mon_h = mon["height"]

                region = {
                    "left": mon_left,
                    "top": mon_top,
                    "width": mon_w,
                    "height": mon_h,
                }
                raw = np.array(sct.grab(region))
                bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
                found = self._detect_circle_full_screen(bgr, mon_left, mon_top)
        except Exception:
            found = None

        if found is None:
            target_cx = mon_left + int(mon_w * 0.855)
            target_cy = mon_top + int(mon_h * 0.50)
            target_r = max(65.0, min(mon_w, mon_h) * 0.115)
        else:
            target_cx, target_cy, target_r = found

        margin = 54.0
        desired_size = int(round((target_r + margin) * 2.3))
        desired_size = max(440, min(820, desired_size))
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
        self._show_overlay_after_capture()
        self.snap_btn.config(text="🎯 จับวงลม", bg="#059669")
        self._snapping = False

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
        self.compass_size = max(350, min(860, self.compass_size + delta))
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
        margin = 54.0
        r = max(65.0, min(cx, cy, w - cx, h - cy) - margin)
        return cx, cy, r

    def _draw_crisp_label(self, x: float, y: float, text: str, fg: str, font_spec) -> None:
        # No background badge behind number; crisp black halo around bold text for clear contrast
        outline_col = "#000000"
        for ox, oy in (
            (-1.5, 0), (1.5, 0), (0, -1.5), (0, 1.5),
            (-1, -1), (1, -1), (-1, 1), (1, 1),
        ):
            self.canvas.create_text(x + ox, y + oy, text=text, fill=outline_col, font=font_spec)
        self.canvas.create_text(x, y, text=text, fill=fg, font=font_spec)

    def draw_compass(self) -> None:
        self.canvas.delete("all")
        cx, cy, r = self._geometry()

        # Compass circle outline (#00ff88)
        self.canvas.create_oval(
            cx - r,
            cy - r,
            cx + r,
            cy + r,
            fill="",
            outline="#00ff88",
            width=2,
        )

        # Standard palette & staggered radii:
        # - 90 deg: yellow (#ffe600) tick & label, longest tick, far outer ring
        # - 10 deg: bright green (#00ff88) tick, pure white (#ffffff) label, outer ring (farther from circle)
        # - 5 deg: bright ice-cyan (#7df9ff) tick & label, inner ring (closer to circle)
        # - 1 deg: vivid orange (#ff8c00) fine tick
        for deg in range(360):
            rad = math.radians(deg - 90.0)
            cos_a = math.cos(rad)
            sin_a = math.sin(rad)

            if deg % 90 == 0:
                tick_len = 18
                tick_color = "#ffe600"
                tick_w = 3
            elif deg % 10 == 0:
                tick_len = 14
                tick_color = "#00ff88"
                tick_w = 2
            elif deg % 5 == 0:
                tick_len = 8
                tick_color = "#7df9ff"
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
                if is_cardinal:
                    label_r = r + 33
                    lbl_color = "#ffe600"
                    font_spec = ("Segoe UI", 11, "bold")
                elif is_ten:
                    # Principal 10-degree numbers farther out from the circle
                    label_r = r + 31
                    lbl_color = "#ffffff"
                    font_spec = ("Segoe UI", 11, "bold")
                else:
                    # 5-degree numbers closer to the circle
                    label_r = r + 15
                    lbl_color = "#7df9ff"
                    font_spec = ("Segoe UI", 10, "bold")
                lx = cx + cos_a * label_r
                ly = cy + sin_a * label_r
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
