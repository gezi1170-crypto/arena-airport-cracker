from itertools import permutations
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont


APP_TITLE = "暗区机场密码破解 // AIRPORT CIPHER"
APP_VERSION = "v2.0"

LETTERS = list("ABCDEFGHIJ")
DIGITS = [str(i) for i in range(10)]

# =============================================================================
# 暗区精密战术配色系统 (Tactical Obsidian · 3-Tier Depth + Restrained Amber)
# =============================================================================
# 3-tier dark surfaces
BG_ROOT = "#090B0E"          # Level 0: 底层画布（深曜石黑）
BG_CARD = "#11151B"          # Level 1: 卡片容器（战术炭灰）
BG_SLOT = "#0B0E13"          # Level 2: 凹陷槽位 / 密码井
BG_SURFACE = "#161C24"       # Level 2+: 交互按钮默认面
BG_HOVER = "#1E2632"         # Level 3: 悬停提亮面
BG_PRESSED = "#131921"       # 按下微沉面

# Hairline borders
BORDER_SUBTLE = "#1B222C"    # 卡片/分割线细边框
BORDER_DEFAULT = "#26303E"   # 控件常规边框
BORDER_HOVER = "#3D4C61"     # 控件悬停边框

# Typography colors
TEXT_PRIMARY = "#EEF2F7"     # 主文字 / 高亮数值
TEXT_SECONDARY = "#9CA8B9"   # 次级说明文字
TEXT_MUTED = "#5D6B7E"       # 弱提示 / 空态占位
TEXT_DIM = "#384455"         # 槽位占位符

# Accent: Restrained Tactical Amber Gold (点缀与主操作)
GOLD = "#E5A93C"
GOLD_BRIGHT = "#F3BE59"
GOLD_PRESSED = "#C68B24"
GOLD_INK = "#161005"         # 琥珀主按钮文字
GOLD_WASH = "#211A0E"        # 柔和琥珀底晕
GOLD_WASH_HOVER = "#2B2111"
GOLD_BORDER = "#8C6520"

# Status: Tactical Phosphor Emerald (已绑定 / 密码锁定)
EMERALD = "#34D399"
EMERALD_SOFT = "#7CE8BE"
EMERALD_WASH = "#0C2119"
EMERALD_WASH_HOVER = "#112E23"
EMERALD_BORDER = "#1F644C"

# Danger: Restrained Crimson (仅用于重置/清除等高危操作)
DANGER_BG = "#1A1114"
DANGER_BG_HOVER = "#2B151A"
DANGER_BG_PRESSED = "#3A1820"
DANGER_TEXT = "#E87171"
DANGER_TEXT_HOVER = "#FCA5A5"
DANGER_BORDER = "#4D232A"
DANGER_BORDER_HOVER = "#92323D"


def _enable_windows_dpi_awareness() -> None:
    """Enable crisp HiDPI rendering on Windows without breaking other platforms."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _resolve_fonts(root: tk.Misc) -> dict[str, str]:
    """Select crisp Windows-native fonts with graceful cross-platform fallbacks."""
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()

    ui_candidates = [
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "Segoe UI",
        "PingFang SC",
        "Noto Sans CJK SC",
        "WenQuanYi Micro Hei",
    ]
    mono_candidates = [
        "Cascadia Mono",
        "Consolas",
        "JetBrains Mono",
        "SF Mono",
        "DejaVu Sans Mono",
        "Courier New",
    ]

    ui_font = next((f for f in ui_candidates if f in available), "TkDefaultFont")
    mono_font = next((f for f in mono_candidates if f in available), "TkFixedFont")
    return {"ui": ui_font, "mono": mono_font}


def _pointer_inside(widget: tk.Widget) -> bool:
    """Return True if the mouse cursor is currently inside widget bounds."""
    try:
        px, py = widget.winfo_pointerxy()
        rx = widget.winfo_rootx()
        ry = widget.winfo_rooty()
        return rx <= px < rx + widget.winfo_width() and ry <= py < ry + widget.winfo_height()
    except tk.TclError:
        return False


def _chamfer_points(x1: float, y1: float, x2: float, y2: float, c: float = 4.0) -> list[float]:
    """Return 8-point polygon coordinates for a crisp 45-degree chamfered tactical rectangle."""
    return [
        x1 + c, y1,
        x2 - c, y1,
        x2, y1 + c,
        x2, y2 - c,
        x2 - c, y2,
        x1 + c, y2,
        x1, y2 - c,
        x1, y1 + c,
    ]


def compute_possible_codes(selected_letters: list[str], letter_to_digit: dict[str, str]) -> list[str]:
    """Return all valid 3-digit combinations respecting 1-to-1 letter-digit mapping."""
    if len(selected_letters) != 3:
        return []

    used_digits = {v for v in letter_to_digit.values() if v}
    unbound_digits = [d for d in DIGITS if d not in used_digits]

    unknown_unique: list[str] = []
    for ch in selected_letters:
        if not letter_to_digit.get(ch) and ch not in unknown_unique:
            unknown_unique.append(ch)

    if not unknown_unique:
        return ["".join(letter_to_digit[ch] for ch in selected_letters)]

    results: list[str] = []
    for perm in permutations(unbound_digits, len(unknown_unique)):
        temp_map = dict(zip(unknown_unique, perm))
        code = "".join(letter_to_digit[ch] or temp_map[ch] for ch in selected_letters)
        results.append(code)
    return results


# ---------------------------------------------------------------------------
# 自动输入：按键模拟层（可注入 mock 便于测试）+ 输入引擎
# 只模拟数字键逐组输入（终端输错自动清空），不读游戏内存、不注入进程。
# ---------------------------------------------------------------------------
VK_CODES = {str(i): 0x30 + i for i in range(10)}
STOP_VK = 0xA5  # VK_RMENU 右 Alt


class WindowsKeySender:
    """ctypes 调 user32 SendInput，以扫描码方式发键，兼容 DirectInput 游戏。"""

    available = True

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ctypes = ctypes
        self._user32 = ctypes.windll.user32

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                        ("mouseData", wintypes.DWORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [("uMsg", wintypes.DWORD),
                        ("wParamL", wintypes.WORD),
                        ("wParamH", wintypes.WORD)]

        class INPUT_UNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT),
                        ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", INPUT_UNION)]

        self._INPUT = INPUT
        self._user32.SendInput.argtypes = [wintypes.UINT,
                                           ctypes.POINTER(INPUT),
                                           ctypes.c_int]
        self._user32.SendInput.restype = wintypes.UINT
        self._user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
        self._user32.MapVirtualKeyW.restype = wintypes.UINT
        self._scan_cache = {}

    def _scan_code(self, vk):
        if vk not in self._scan_cache:
            # MAPVK_VK_TO_VSC = 0
            self._scan_cache[vk] = self._user32.MapVirtualKeyW(vk, 0)
        return self._scan_cache[vk]

    def press(self, key_name):
        vk = VK_CODES[key_name]
        scan = self._scan_code(vk)
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_SCANCODE = 0x0008
        inputs = (self._INPUT * 2)()
        for i, up in enumerate((False, True)):
            inp = inputs[i]
            inp.type = 1  # INPUT_KEYBOARD
            if scan:
                inp.u.ki.wVk = 0
                inp.u.ki.wScan = scan
                inp.u.ki.dwFlags = KEYEVENTF_SCANCODE | (
                    KEYEVENTF_KEYUP if up else 0)
            else:  # 扫描码取不到时退回虚拟键码
                inp.u.ki.wVk = vk
                inp.u.ki.wScan = 0
                inp.u.ki.dwFlags = KEYEVENTF_KEYUP if up else 0
            inp.u.ki.time = 0
            inp.u.ki.dwExtraInfo = 0
        sent = self._user32.SendInput(1, ctypes.byref(inputs[0]),
                                      ctypes.sizeof(self._INPUT))
        if sent != 1:
            raise OSError(f"SendInput 发送 {key_name} 按下失败")
        time.sleep(0.03)  # 按住一小会儿，避免游戏漏检
        sent = self._user32.SendInput(1, ctypes.byref(inputs[1]),
                                      ctypes.sizeof(self._INPUT))
        if sent != 1:
            raise OSError(f"SendInput 发送 {key_name} 抬起失败")


class WindowsHotkeyWatcher:
    """轮询 GetAsyncKeyState 检测 右Alt（焦点在游戏里也有效）。"""

    def __init__(self, vk=STOP_VK):
        import ctypes
        self._user32 = ctypes.windll.user32
        self._vk = vk
        self._was_down = self._is_down()

    def _is_down(self):
        return bool(self._user32.GetAsyncKeyState(self._vk) & 0x8000)

    def pressed(self):
        """右Alt 刚被按下（上升沿）时返回 True。"""
        down = self._is_down()
        edge = down and not self._was_down
        self._was_down = down
        return edge


def make_key_sender():
    """Windows 返回真实发送器；其他平台返回 None（功能禁用）。"""
    if sys.platform != "win32":
        return None
    try:
        return WindowsKeySender()
    except Exception:
        return None


def make_hotkey_watcher():
    if sys.platform != "win32":
        return None
    try:
        return WindowsHotkeyWatcher()
    except Exception:
        return None


class _AutoStopped(Exception):
    pass


class AutoInputEngine:
    """逐组输入候选密码的引擎。发送在工作线程，事件经回调抛出。

    on_event(kind, payload):
      ("countdown", 剩余秒数 int)
      ("progress", (第几组从1起, 总组数, 当前密码))
      ("done", 总组数)
      ("stopped", 已完成组数)
      ("error", 异常信息 str)
    每组只逐位输数字，组与组之间不按任何键（终端输错自动清空）。
    """

    def __init__(self, sender, on_event,
                 group_interval=0.35, digit_interval=0.075,
                 countdown=3.0, hotkey_watcher=None):
        self.sender = sender
        self.on_event = on_event
        self.group_interval = group_interval
        self.digit_interval = digit_interval
        self.countdown = countdown
        self.hotkey_watcher = hotkey_watcher
        self._stop = threading.Event()
        self._thread = None
        self.completed = 0

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, codes):
        self._stop.clear()
        self.completed = 0
        self._thread = threading.Thread(target=self.run, args=(list(codes),),
                                        daemon=True, name="auto-input")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _check_stop(self):
        if self._stop.is_set():
            raise _AutoStopped
        if self.hotkey_watcher is not None and self.hotkey_watcher.pressed():
            self._stop.set()
            raise _AutoStopped

    def _wait(self, seconds):
        """可中断等待：期间轮询停止标志与 右Alt。"""
        deadline = time.monotonic() + seconds
        while True:
            self._check_stop()
            remain = deadline - time.monotonic()
            if remain <= 0:
                return
            time.sleep(min(0.02, remain))

    def run(self, codes):
        """同步执行（测试可直接调用）；start() 在工作线程里调它。"""
        codes = list(codes)
        self.completed = 0
        try:
            remain = int(round(self.countdown))
            while remain > 0:
                self.on_event("countdown", remain)
                self._wait(min(1.0, self.countdown - (remain - 1)
                               if self.countdown >= remain else 1.0))
                remain -= 1
            self._check_stop()
            for idx, code in enumerate(codes):
                self._check_stop()
                self.on_event("progress", (idx + 1, len(codes), code))
                for ch in code:
                    self._check_stop()
                    self.sender.press(ch)
                    if self.digit_interval:
                        self._wait(self.digit_interval)
                self.completed = idx + 1
                if idx < len(codes) - 1 and self.group_interval:
                    self._wait(self.group_interval)
            self.on_event("done", len(codes))
        except _AutoStopped:
            self.on_event("stopped", self.completed)
        except Exception as exc:  # 发送失败等，报给 UI 不崩溃
            self.on_event("error", str(exc))


def estimate_auto_seconds(count, group_interval, digit_interval=0.075,
                          countdown=3.0):
    if count <= 0:
        return 0
    per_group = 3 * (digit_interval + 0.03)
    return countdown + count * per_group + (count - 1) * group_interval


def format_duration(seconds):
    seconds = int(round(seconds))
    if seconds < 60:
        return f"约 {seconds} 秒"
    return f"约 {seconds // 60} 分 {seconds % 60:02d} 秒"


# =============================================================================
# Reusable Tactical UI Primitives
# =============================================================================
class TacticalCard(tk.Frame):
    """Dark elevated tactical panel with 1px hairline border and subtle amber top-left accent."""

    def __init__(self, parent: tk.Misc):
        super().__init__(
            parent,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            bd=0,
        )
        accent_row = tk.Frame(self, height=2, bg=BG_CARD, bd=0)
        accent_row.pack(fill="x", side="top")
        tk.Frame(accent_row, width=48, height=2, bg=GOLD, bd=0).pack(side="left")

        self.body = tk.Frame(self, bg=BG_CARD, padx=16, pady=12)
        self.body.pack(fill="both", expand=True)


class TacticalButton(tk.Frame):
    """Flat hairline-bordered button with crisp hover, press, and variant states."""

    VARIANTS = {
        "primary": {
            "bg": GOLD,
            "fg": GOLD_INK,
            "border": GOLD,
            "hover_bg": GOLD_BRIGHT,
            "hover_fg": GOLD_INK,
            "hover_border": GOLD_BRIGHT,
            "press_bg": GOLD_PRESSED,
            "press_fg": GOLD_INK,
            "press_border": GOLD_PRESSED,
            "disabled_bg": BG_SURFACE,
            "disabled_fg": TEXT_MUTED,
            "disabled_border": BORDER_SUBTLE,
        },
        "secondary": {
            "bg": BG_SURFACE,
            "fg": TEXT_SECONDARY,
            "border": BORDER_DEFAULT,
            "hover_bg": BG_HOVER,
            "hover_fg": TEXT_PRIMARY,
            "hover_border": BORDER_HOVER,
            "press_bg": BG_PRESSED,
            "press_fg": TEXT_PRIMARY,
            "press_border": BORDER_HOVER,
            "disabled_bg": BG_SLOT,
            "disabled_fg": TEXT_DIM,
            "disabled_border": BORDER_SUBTLE,
        },
        "danger": {
            "bg": DANGER_BG,
            "fg": DANGER_TEXT,
            "border": DANGER_BORDER,
            "hover_bg": DANGER_BG_HOVER,
            "hover_fg": DANGER_TEXT_HOVER,
            "hover_border": DANGER_BORDER_HOVER,
            "press_bg": DANGER_BG_PRESSED,
            "press_fg": DANGER_TEXT_HOVER,
            "press_border": DANGER_BORDER_HOVER,
            "disabled_bg": BG_SLOT,
            "disabled_fg": TEXT_DIM,
            "disabled_border": BORDER_SUBTLE,
        },
        "success": {
            "bg": EMERALD_WASH,
            "fg": EMERALD,
            "border": EMERALD,
            "hover_bg": EMERALD_WASH_HOVER,
            "hover_fg": EMERALD,
            "hover_border": EMERALD,
            "press_bg": EMERALD_WASH,
            "press_fg": EMERALD,
            "press_border": EMERALD,
            "disabled_bg": BG_SLOT,
            "disabled_fg": TEXT_DIM,
            "disabled_border": BORDER_SUBTLE,
        },
    }

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command,
        font,
        variant: str = "secondary",
        padx: int = 12,
        pady: int = 6,
        min_width: int = 0,
    ):
        super().__init__(parent, highlightthickness=1, bd=0, cursor="hand2")
        self._command = command
        self._variant = variant
        self._hovered = False
        self._pressed = False
        self._enabled = True

        self._label = tk.Label(
            self,
            text=text,
            font=font,
            padx=padx,
            pady=pady,
            width=min_width if min_width > 0 else 0,
            bd=0,
            cursor="hand2",
        )
        self._label.pack(fill="both", expand=True)

        for w in (self, self._label):
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<ButtonRelease-1>", self._on_release)

        self._apply_style()

    def set_text(self, text: str) -> None:
        self._label.configure(text=text)

    def set_variant(self, variant: str) -> None:
        if variant in self.VARIANTS:
            self._variant = variant
            self._apply_style()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        cursor = "hand2" if enabled else "arrow"
        self.configure(cursor=cursor)
        self._label.configure(cursor=cursor)
        if not enabled:
            self._hovered = False
            self._pressed = False
        self._apply_style()

    def _on_enter(self, _event) -> None:
        if not self._enabled:
            return
        self._hovered = True
        self._apply_style()

    def _on_leave(self, _event) -> None:
        if not _pointer_inside(self):
            self._hovered = False
            self._pressed = False
            self._apply_style()

    def _on_press(self, _event) -> None:
        if not self._enabled:
            return
        self._pressed = True
        self._apply_style()

    def _on_release(self, _event) -> None:
        if not self._enabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._hovered = _pointer_inside(self)
        self._apply_style()
        if was_pressed and self._hovered and self._command:
            self._command()

    def _apply_style(self) -> None:
        p = self.VARIANTS[self._variant]
        if not self._enabled:
            bg, fg, border = p["disabled_bg"], p["disabled_fg"], p["disabled_border"]
        elif self._pressed:
            bg, fg, border = p["press_bg"], p["press_fg"], p["press_border"]
        elif self._hovered:
            bg, fg, border = p["hover_bg"], p["hover_fg"], p["hover_border"]
        else:
            bg, fg, border = p["bg"], p["fg"], p["border"]

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._label.configure(bg=bg, fg=fg)



class TacticalSegmented(tk.Frame):
    """直角分段选择器：选中段琥珀填充，与 v2.0 战术按钮同语言。"""

    def __init__(self, parent, fonts, options, default_index, command):
        super().__init__(parent, bg=BG_SLOT, highlightthickness=1,
                         highlightbackground=BORDER_DEFAULT, bd=0)
        self._opts = options  # [(label, value), ...]
        self._index = default_index
        self._command = command
        self._enabled = True
        self._labels = []
        for i, (label, _v) in enumerate(options):
            lbl = tk.Label(self, text=label, font=(fonts["ui"], 8, "bold"),
                           padx=8, pady=4, bd=0, cursor="hand2")
            lbl.pack(side="left", padx=(1 if i else 0, 0), pady=0)
            lbl.bind("<Button-1>", lambda _e, i=i: self._click(i))
            self._labels.append(lbl)
        self._apply()

    @property
    def value(self):
        return self._opts[self._index][1]

    def set_enabled(self, enabled):
        self._enabled = enabled
        self._apply()

    def _click(self, i):
        if not self._enabled or i == self._index:
            return
        self._index = i
        self._apply()
        if self._command:
            self._command(self.value)

    def _apply(self):
        for i, lbl in enumerate(self._labels):
            if i == self._index:
                bg, fg = (GOLD, GOLD_INK) if self._enabled else (GOLD_WASH, GOLD)
            else:
                bg, fg = BG_SLOT, (TEXT_SECONDARY if self._enabled else TEXT_DIM)
            lbl.configure(bg=bg, fg=fg,
                          cursor="hand2" if self._enabled else "arrow")


class TacticalToggle(tk.Frame):
    """Sleek pill-switch toggle for Always-on-Top."""

    def __init__(self, parent: tk.Misc, text: str, variable: tk.BooleanVar, command, font):
        super().__init__(parent, bg=BG_ROOT, cursor="hand2")
        self._var = variable
        self._command = command
        self._hovered = False

        self._canvas = tk.Canvas(
            self,
            width=34,
            height=18,
            bg=BG_ROOT,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._canvas.pack(side="left", padx=(0, 7))

        self._label = tk.Label(
            self,
            text=text,
            font=font,
            bg=BG_ROOT,
            fg=TEXT_SECONDARY,
            cursor="hand2",
        )
        self._label.pack(side="left")

        for w in (self, self._canvas, self._label):
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._toggle)

        self._redraw()

    def _on_enter(self, _event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _event) -> None:
        if not _pointer_inside(self):
            self._hovered = False
            self._redraw()

    def _toggle(self, _event) -> None:
        self._var.set(not self._var.get())
        self._redraw()
        if self._command:
            self._command()

    def _redraw(self) -> None:
        on = bool(self._var.get())
        c = self._canvas
        c.delete("all")

        track_bg = GOLD_WASH if on else BG_SURFACE
        track_border = GOLD if on else (BORDER_HOVER if self._hovered else BORDER_DEFAULT)
        knob_fill = GOLD_BRIGHT if (on and self._hovered) else (GOLD if on else (TEXT_SECONDARY if self._hovered else TEXT_MUTED))

        # Chamfered tactical switch track
        c.create_polygon(
            _chamfer_points(1, 2, 33, 16, c=4),
            fill=track_bg,
            outline=track_border,
            width=1,
        )
        # Knob square/chamfered pip
        kx1 = 19 if on else 4
        kx2 = kx1 + 10
        c.create_polygon(
            _chamfer_points(kx1, 5, kx2, 13, c=2),
            fill=knob_fill,
            outline="",
        )

        self._label.configure(
            fg=TEXT_PRIMARY if (on or self._hovered) else TEXT_SECONDARY
        )


class ProgressSegments(tk.Canvas):
    """10-segment tactical LED bar indicating bound clue progress."""

    def __init__(self, parent: tk.Misc, total: int = 10):
        self._total = total
        self._seg_w = 10
        self._seg_h = 6
        self._gap = 3
        width = total * self._seg_w + (total - 1) * self._gap
        super().__init__(
            parent,
            width=width,
            height=self._seg_h + 2,
            bg=BG_CARD,
            highlightthickness=0,
            bd=0,
        )
        self.set_progress(0)

    def set_progress(self, count: int) -> None:
        self.delete("all")
        all_done = count >= self._total
        for i in range(self._total):
            x1 = i * (self._seg_w + self._gap)
            x2 = x1 + self._seg_w
            if i < count:
                fill = EMERALD if all_done else GOLD
                outline = fill
            else:
                fill = BG_SLOT
                outline = BORDER_DEFAULT
            self.create_rectangle(x1, 1, x2, self._seg_h + 1, fill=fill, outline=outline, width=1)


class ClueSlot(tk.Frame):
    """Stage 01 letter-to-digit binding slot with unbound, bound, and hover states."""

    def __init__(self, parent: tk.Misc, letter: str, fonts: dict[str, str], on_click, on_clear):
        super().__init__(parent, bg=BG_SLOT, highlightthickness=1, highlightbackground=BORDER_SUBTLE, bd=0, cursor="hand2")
        self.letter = letter
        self._digit = ""
        self._hovered = False
        self._on_click = on_click
        self._on_clear = on_clear

        # Top 2px status accent strip
        self._bar = tk.Frame(self, height=2, bg=BORDER_SUBTLE, bd=0)
        self._bar.pack(fill="x", side="top")

        self._body = tk.Frame(self, bg=BG_SLOT, padx=4, pady=6)
        self._body.pack(fill="both", expand=True)

        self._letter_lbl = tk.Label(
            self._body,
            text=letter,
            font=(fonts["mono"], 9, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
            cursor="hand2",
        )
        self._letter_lbl.pack(anchor="center")

        self._digit_lbl = tk.Label(
            self._body,
            text="?",
            font=(fonts["mono"], 15, "bold"),
            fg=TEXT_DIM,
            bg=BG_SLOT,
            cursor="hand2",
            pady=1,
        )
        self._digit_lbl.pack(anchor="center")

        for w in (self, self._bar, self._body, self._letter_lbl, self._digit_lbl):
            w.bind("<Enter>", self._handle_enter)
            w.bind("<Leave>", self._handle_leave)
            w.bind("<Button-1>", self._handle_left_click)
            w.bind("<Button-3>", self._handle_right_click)

    def set_digit(self, digit: str) -> None:
        self._digit = digit
        self._digit_lbl.configure(text=digit if digit else "?")
        self._apply_style()

    def _handle_enter(self, _event) -> None:
        self._hovered = True
        self._apply_style()

    def _handle_leave(self, _event) -> None:
        if not _pointer_inside(self):
            self._hovered = False
            self._apply_style()

    def _handle_left_click(self, _event) -> None:
        self._on_click(self.letter)

    def _handle_right_click(self, _event) -> None:
        self._on_clear(self.letter)

    def _apply_style(self) -> None:
        bound = bool(self._digit)
        if bound:
            bg = EMERALD_WASH_HOVER if self._hovered else EMERALD_WASH
            border = EMERALD if self._hovered else EMERALD_BORDER
            bar = EMERALD
            l_fg = EMERALD_SOFT
            d_fg = TEXT_PRIMARY if self._hovered else EMERALD
        else:
            bg = BG_HOVER if self._hovered else BG_SLOT
            border = GOLD_BORDER if self._hovered else BORDER_DEFAULT
            bar = GOLD if self._hovered else BORDER_SUBTLE
            l_fg = TEXT_SECONDARY if self._hovered else TEXT_MUTED
            d_fg = GOLD if self._hovered else TEXT_DIM

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._bar.configure(bg=bar)
        self._body.configure(bg=bg)
        self._letter_lbl.configure(bg=bg, fg=l_fg)
        self._digit_lbl.configure(bg=bg, fg=d_fg)


class PickerKey(tk.Frame):
    """Stage 02 target letter selector key with selection order indicator and clue hint."""

    def __init__(self, parent: tk.Misc, letter: str, fonts: dict[str, str], on_pick):
        super().__init__(parent, bg=BG_SLOT, highlightthickness=1, highlightbackground=BORDER_DEFAULT, bd=0, cursor="hand2")
        self.letter = letter
        self._selected_positions: list[int] = []
        self._bound_digit = ""
        self._hovered = False
        self._on_pick = on_pick

        self._body = tk.Frame(self, bg=BG_SLOT, padx=2, pady=5)
        self._body.pack(fill="both", expand=True)

        self._letter_lbl = tk.Label(
            self._body,
            text=letter,
            font=(fonts["mono"], 12, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_SLOT,
            cursor="hand2",
        )
        self._letter_lbl.pack(anchor="center")

        self._meta_lbl = tk.Label(
            self._body,
            text="·",
            font=(fonts["mono"], 7, "bold"),
            fg=TEXT_DIM,
            bg=BG_SLOT,
            cursor="hand2",
        )
        self._meta_lbl.pack(anchor="center")

        self._bar = tk.Frame(self, height=2, bg=BORDER_SUBTLE, bd=0)
        self._bar.pack(fill="x", side="bottom")

        for w in (self, self._body, self._letter_lbl, self._meta_lbl, self._bar):
            w.bind("<Enter>", self._handle_enter)
            w.bind("<Leave>", self._handle_leave)
            w.bind("<Button-1>", self._handle_click)

        self._apply_style()

    def set_state(self, positions: list[int], bound_digit: str) -> None:
        self._selected_positions = positions
        self._bound_digit = bound_digit
        self._apply_style()

    def _handle_enter(self, _event) -> None:
        self._hovered = True
        self._apply_style()

    def _handle_leave(self, _event) -> None:
        if not _pointer_inside(self):
            self._hovered = False
            self._apply_style()

    def _handle_click(self, _event) -> None:
        self._on_pick(self.letter)

    def _apply_style(self) -> None:
        selected = bool(self._selected_positions)
        if selected:
            bg = GOLD_WASH_HOVER if self._hovered else GOLD_WASH
            border = GOLD_BRIGHT if self._hovered else GOLD
            bar = GOLD
            l_fg = GOLD_BRIGHT
            pos_str = "·".join(str(p) for p in self._selected_positions)
            meta_text = f"#{pos_str}"
            m_fg = GOLD
        else:
            bg = BG_HOVER if self._hovered else BG_SLOT
            border = BORDER_HOVER if self._hovered else BORDER_DEFAULT
            bar = BORDER_HOVER if self._hovered else BORDER_SUBTLE
            l_fg = TEXT_PRIMARY if self._hovered else TEXT_SECONDARY
            if self._bound_digit:
                meta_text = self._bound_digit
                m_fg = EMERALD_BORDER if not self._hovered else EMERALD
            else:
                meta_text = "·"
                m_fg = TEXT_DIM

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._body.configure(bg=bg)
        self._letter_lbl.configure(bg=bg, fg=l_fg)
        self._meta_lbl.configure(bg=bg, fg=m_fg, text=meta_text)
        self._bar.configure(bg=bar)


class LockCell(tk.Frame):
    """Individual cipher-lock tumbler display cell for target letters or decoded digits."""

    def __init__(self, parent: tk.Misc, fonts: dict[str, str], width: int = 46, height: int = 48, font_size: int = 18):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=BG_ROOT,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            bd=0,
        )
        self.pack_propagate(False)
        self._lbl = tk.Label(
            self,
            text="—",
            font=(fonts["mono"], font_size, "bold"),
            bg=BG_ROOT,
            fg=TEXT_DIM,
        )
        self._lbl.pack(fill="both", expand=True)

    def set_visual(self, text: str, bg: str, fg: str, border: str) -> None:
        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._lbl.configure(text=text, bg=bg, fg=fg)


class DarkScrollbar(tk.Canvas):
    """Minimal dark-themed vertical scrollbar matching the tactical obsidian palette."""

    def __init__(self, parent: tk.Misc, command):
        super().__init__(
            parent,
            width=10,
            bg=BG_SLOT,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._command = command
        self._first = 0.0
        self._last = 1.0
        self._hovered = False
        self._dragging = False
        self._drag_offset = 0.0

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set(self, first, last) -> None:
        self._first = max(0.0, min(1.0, float(first)))
        self._last = max(self._first, min(1.0, float(last)))
        self._redraw()

    def _thumb_coords(self) -> tuple[float, float, float]:
        h = max(1, self.winfo_height())
        pad = 3
        usable = max(1, h - 2 * pad)
        frac = self._last - self._first
        thumb_h = max(24.0, usable * frac)
        if thumb_h >= usable:
            return pad, pad + usable, usable
        max_top = usable - thumb_h
        denom = max(1e-6, 1.0 - frac)
        top = pad + (self._first / denom) * max_top
        return top, top + thumb_h, usable

    def _redraw(self) -> None:
        self.delete("all")
        if self._first <= 0.001 and self._last >= 0.999:
            return
        y1, y2, _ = self._thumb_coords()
        fill = BORDER_HOVER if (self._hovered or self._dragging) else BORDER_DEFAULT
        self.create_rectangle(2, y1, 8, y2, fill=fill, outline="")

    def _on_enter(self, _event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _event) -> None:
        self._hovered = False
        self._redraw()

    def _on_press(self, event) -> None:
        if self._first <= 0.001 and self._last >= 0.999:
            return
        y1, y2, usable = self._thumb_coords()
        if y1 <= event.y <= y2:
            self._dragging = True
            self._drag_offset = event.y - y1
            self._redraw()
        else:
            # Click on track jumps smoothly
            frac = self._last - self._first
            target = (event.y / max(1, self.winfo_height())) - frac / 2.0
            target = max(0.0, min(1.0 - frac, target))
            self._command("moveto", target)

    def _on_drag(self, event) -> None:
        if not self._dragging:
            return
        y1, y2, usable = self._thumb_coords()
        thumb_h = y2 - y1
        max_top = max(1.0, usable - thumb_h)
        pad = 3.0
        new_top = max(0.0, min(max_top, event.y - self._drag_offset - pad))
        frac = self._last - self._first
        pos = (new_top / max_top) * max(0.0, 1.0 - frac)
        self._command("moveto", pos)

    def _on_release(self, _event) -> None:
        self._dragging = False
        self._redraw()


class CandidateGrid(tk.Frame):
    """High-performance virtualized tactical chip grid for candidate 3-digit codes."""

    CHIP_W = 76
    CHIP_H = 34
    GAP_X = 8
    GAP_Y = 8
    PAD_X = 14
    PAD_Y = 12

    def __init__(self, parent: tk.Misc, fonts: dict[str, str]):
        super().__init__(
            parent,
            bg=BG_SLOT,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            bd=0,
        )
        self._fonts = fonts
        self._codes: list[str] = []
        self._has_target = False

        self._cols = 8
        self._left_margin = self.PAD_X
        self._visible_range: tuple[int, int] = (-1, -1)
        self._chip_items: dict[int, tuple[int, int]] = {}  # idx -> (poly_id, text_id)
        self._hover_idx: int | None = None
        self._active_idx: int = -1  # 自动输入当前组高亮

        self._canvas = tk.Canvas(
            self,
            height=160,
            bg=BG_SLOT,
            highlightthickness=0,
            bd=0,
            yscrollincrement=24,
        )
        self._scrollbar = DarkScrollbar(self, command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._on_yscroll)

        self._scrollbar.pack(side="right", fill="y", pady=2, padx=(0, 2))
        self._canvas.pack(side="left", fill="both", expand=True)

        self._canvas.bind("<Configure>", self._on_configure)
        self._canvas.bind("<Motion>", self._on_motion)
        self._canvas.bind("<Leave>", self._on_leave)
        self._canvas.bind("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind("<Button-4>", self._on_mousewheel_linux)
        self._canvas.bind("<Button-5>", self._on_mousewheel_linux)

    def set_codes(self, codes: list[str], has_target: bool) -> None:
        self._codes = codes
        self._has_target = has_target
        self._hover_idx = None
        self._active_idx = -1
        self._canvas.yview_moveto(0.0)
        self._rebuild_layout(force=True)

    def set_active(self, idx: int) -> None:
        """高亮自动输入当前组并滚动跟随；idx=-1 清除。"""
        prev = self._active_idx
        self._active_idx = idx
        if idx >= 0 and self._codes:
            row = idx // max(1, self._cols)
            rows = (len(self._codes) + self._cols - 1) // self._cols
            total_h = self.PAD_Y * 2 + rows * self.CHIP_H + max(0, rows - 1) * self.GAP_Y
            view_h = max(120, self._canvas.winfo_height())
            if total_h > view_h:
                y = self.PAD_Y + row * (self.CHIP_H + self.GAP_Y)
                top = self._canvas.canvasy(0)
                if y < top or y + self.CHIP_H > top + view_h:
                    self._canvas.yview_moveto(max(0.0, (y - self.PAD_Y) / total_h))
                    self._render_visible(force=True)
                    return
        self._update_single_chip(prev if prev >= 0 else None)
        self._update_single_chip(idx if idx >= 0 else None)

    def _on_configure(self, _event) -> None:
        self._rebuild_layout(force=True)

    def _on_yscroll(self, first, last) -> None:
        self._scrollbar.set(first, last)
        if self._has_target and self._codes:
            self._render_visible(force=False)

    def _on_mousewheel(self, event) -> None:
        if not self._codes:
            return
        step = -2 if event.delta > 0 else 2
        self._canvas.yview_scroll(step, "units")

    def _on_mousewheel_linux(self, event) -> None:
        if not self._codes:
            return
        step = -2 if event.num == 4 else 2
        self._canvas.yview_scroll(step, "units")

    def _rebuild_layout(self, force: bool = False) -> None:
        cw = max(200, self._canvas.winfo_width())
        ch = max(120, self._canvas.winfo_height())

        if not self._has_target or not self._codes:
            self._canvas.delete("all")
            self._chip_items.clear()
            self._visible_range = (-1, -1)
            self._canvas.configure(scrollregion=(0, 0, cw, ch), cursor="arrow")
            self._scrollbar.set(0.0, 1.0)
            self._draw_empty_state(cw, ch)
            return

        avail = max(self.CHIP_W, cw - 2 * self.PAD_X)
        self._cols = max(1, (avail + self.GAP_X) // (self.CHIP_W + self.GAP_X))
        grid_w = self._cols * self.CHIP_W + (self._cols - 1) * self.GAP_X
        self._left_margin = max(self.PAD_X, (cw - grid_w) // 2)

        rows = (len(self._codes) + self._cols - 1) // self._cols
        total_h = self.PAD_Y * 2 + rows * self.CHIP_H + max(0, rows - 1) * self.GAP_Y
        self._canvas.configure(scrollregion=(0, 0, cw, max(ch, total_h)))
        self._render_visible(force=force)

    def _draw_empty_state(self, cw: int, ch: int) -> None:
        cx = cw // 2
        cy = ch // 2
        # Subtle tactical target reticle
        r = 16
        self._canvas.create_oval(cx - r, cy - 28 - r, cx + r, cy - 28 + r, outline=BORDER_DEFAULT, width=1)
        self._canvas.create_line(cx - r - 6, cy - 28, cx - r + 4, cy - 28, fill=GOLD_BORDER, width=1)
        self._canvas.create_line(cx + r - 4, cy - 28, cx + r + 6, cy - 28, fill=GOLD_BORDER, width=1)
        self._canvas.create_line(cx, cy - 28 - r - 6, cx, cy - 28 - r + 4, fill=GOLD_BORDER, width=1)
        self._canvas.create_line(cx, cy - 28 + r - 4, cx, cy - 28 + r + 6, fill=GOLD_BORDER, width=1)
        self._canvas.create_oval(cx - 2, cy - 30, cx + 2, cy - 26, fill=GOLD, outline="")

        if not self._has_target:
            title = "等待输入目标字母序列"
            sub = "请在上方点选机场终端显示的 3 个字母，候选密码将实时排列于此"
        else:
            title = "无匹配候选密码"
            sub = "当前映射条件无有效组合，请检查已录入的数字线索"

        self._canvas.create_text(
            cx,
            cy + 4,
            text=title,
            font=(self._fonts["ui"], 10, "bold"),
            fill=TEXT_SECONDARY,
        )
        self._canvas.create_text(
            cx,
            cy + 26,
            text=sub,
            font=(self._fonts["ui"], 8),
            fill=TEXT_MUTED,
        )

    def _chip_style(self, idx: int) -> tuple[str, str, str]:
        """Return (fill, outline, text_fg) for chip at idx."""
        is_unique = len(self._codes) == 1
        if idx == self._active_idx:
            return GOLD, GOLD_BRIGHT, GOLD_INK
        if idx == self._hover_idx:
            if is_unique:
                return EMERALD_WASH_HOVER, EMERALD, TEXT_PRIMARY
            return GOLD_WASH, GOLD, GOLD_BRIGHT
        if is_unique:
            return EMERALD_WASH, EMERALD_BORDER, EMERALD
        return BG_SURFACE, BORDER_DEFAULT, TEXT_PRIMARY

    def _render_visible(self, force: bool = False) -> None:
        if not self._codes:
            return
        ch = max(120, self._canvas.winfo_height())
        y0 = self._canvas.canvasy(0)
        y1 = self._canvas.canvasy(ch)

        row_step = self.CHIP_H + self.GAP_Y
        total_rows = (len(self._codes) + self._cols - 1) // self._cols
        first_row = max(0, int((y0 - self.PAD_Y) // row_step) - 1)
        last_row = min(total_rows - 1, int((y1 - self.PAD_Y) // row_step) + 1)

        if not force and (first_row, last_row) == self._visible_range:
            return

        self._visible_range = (first_row, last_row)
        self._canvas.delete("all")
        self._chip_items.clear()

        start_idx = first_row * self._cols
        end_idx = min(len(self._codes), (last_row + 1) * self._cols)
        chip_font = (self._fonts["mono"], 11, "bold")

        for idx in range(start_idx, end_idx):
            r = idx // self._cols
            c = idx % self._cols
            x1 = self._left_margin + c * (self.CHIP_W + self.GAP_X)
            y1_chip = self.PAD_Y + r * row_step
            x2 = x1 + self.CHIP_W
            y2_chip = y1_chip + self.CHIP_H

            fill, outline, fg = self._chip_style(idx)
            poly_id = self._canvas.create_polygon(
                _chamfer_points(x1, y1_chip, x2, y2_chip, c=4),
                fill=fill,
                outline=outline,
                width=1,
            )
            label_text = "▶ " + self._codes[idx] if idx == self._active_idx else self._codes[idx]
            text_id = self._canvas.create_text(
                (x1 + x2) / 2,
                (y1_chip + y2_chip) / 2,
                text=label_text,
                font=chip_font,
                fill=fg,
            )
            self._chip_items[idx] = (poly_id, text_id)

    def _update_single_chip(self, idx: int | None) -> None:
        if idx is None or idx not in self._chip_items:
            return
        poly_id, text_id = self._chip_items[idx]
        fill, outline, fg = self._chip_style(idx)
        label_text = "▶ " + self._codes[idx] if idx == self._active_idx else self._codes[idx]
        self._canvas.itemconfigure(poly_id, fill=fill, outline=outline)
        self._canvas.itemconfigure(text_id, fill=fg, text=label_text)

    def _hit_test(self, event_x: int, event_y: int) -> int | None:
        if not self._has_target or not self._codes:
            return None
        cx = self._canvas.canvasx(event_x)
        cy = self._canvas.canvasy(event_y)

        rel_x = cx - self._left_margin
        rel_y = cy - self.PAD_Y
        if rel_x < 0 or rel_y < 0:
            return None

        col_step = self.CHIP_W + self.GAP_X
        row_step = self.CHIP_H + self.GAP_Y
        col = int(rel_x // col_step)
        row = int(rel_y // row_step)

        if col >= self._cols:
            return None
        if (rel_x % col_step) > self.CHIP_W or (rel_y % row_step) > self.CHIP_H:
            return None

        idx = row * self._cols + col
        if 0 <= idx < len(self._codes):
            return idx
        return None

    def _on_motion(self, event) -> None:
        idx = self._hit_test(event.x, event.y)
        if idx == self._hover_idx:
            return
        prev = self._hover_idx
        self._hover_idx = idx
        self._update_single_chip(prev)
        self._update_single_chip(idx)
        self._canvas.configure(cursor="arrow")

    def _on_leave(self, _event) -> None:
        if self._hover_idx is not None:
            prev = self._hover_idx
            self._hover_idx = None
            self._update_single_chip(prev)
        self._canvas.configure(cursor="arrow")



# =+
# Floating Tactical Number Pad Popup
# =============================================================================
class _PadTile(tk.Frame):
    """Single tactile digit tile inside NumberPadPopup."""

    def __init__(
        self,
        parent: tk.Misc,
        digit: str,
        sub_text: str,
        state: str,  # "free" | "current" | "occupied"
        fonts: dict[str, str],
        on_pick,
    ):
        super().__init__(parent, highlightthickness=1, bd=0, cursor="hand2")
        self._digit = digit
        self._state = state
        self._hovered = False
        self._on_pick = on_pick

        self._body = tk.Frame(self, padx=6, pady=6)
        self._body.pack(fill="both", expand=True)

        self._digit_lbl = tk.Label(
            self._body,
            text=digit,
            font=(fonts["mono"], 13, "bold"),
            cursor="hand2",
        )
        self._sub_lbl: tk.Label | None = None

        if sub_text:
            self._digit_lbl.pack(anchor="center", pady=(1, 0))
            self._sub_lbl = tk.Label(
                self._body,
                text=sub_text,
                font=(fonts["ui"], 7),
                cursor="hand2",
            )
            self._sub_lbl.pack(anchor="center")
        else:
            self._digit_lbl.pack(expand=True)

        bind_widgets = [self, self._body, self._digit_lbl]
        if self._sub_lbl is not None:
            bind_widgets.append(self._sub_lbl)
        for w in bind_widgets:
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)

        self._apply_style()

    def _on_enter(self, _event) -> None:
        self._hovered = True
        self._apply_style()

    def _on_leave(self, _event) -> None:
        if not _pointer_inside(self):
            self._hovered = False
            self._apply_style()

    def _on_click(self, _event) -> None:
        self._on_pick(self._digit)

    def _apply_style(self) -> None:
        if self._state == "current":
            bg = GOLD_WASH_HOVER if self._hovered else GOLD_WASH
            border = GOLD_BRIGHT if self._hovered else GOLD
            d_fg = GOLD_BRIGHT
            s_fg = GOLD
        elif self._state == "occupied":
            bg = BG_HOVER if self._hovered else BG_SLOT
            border = GOLD_BORDER if self._hovered else BORDER_SUBTLE
            d_fg = TEXT_SECONDARY if self._hovered else TEXT_MUTED
            s_fg = GOLD if self._hovered else TEXT_MUTED
        else:
            bg = BG_HOVER if self._hovered else BG_SURFACE
            border = GOLD if self._hovered else BORDER_DEFAULT
            d_fg = GOLD_BRIGHT if self._hovered else TEXT_PRIMARY
            s_fg = TEXT_MUTED

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._body.configure(bg=bg)
        self._digit_lbl.configure(bg=bg, fg=d_fg)
        if self._sub_lbl is not None:
            self._sub_lbl.configure(bg=bg, fg=s_fg)


class NumberPadPopup(tk.Toplevel):
    """Floating 0-9 tactical number pad popup for assigning a digit to a letter."""

    def __init__(self, parent_app: "AirportCrackerApp", letter: str, anchor_widget: tk.Widget):
        super().__init__(parent_app.root)
        self.parent_app = parent_app
        self.letter = letter
        fonts = parent_app.fonts

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=GOLD_BORDER, padx=1, pady=1)

        container = tk.Frame(self, bg=BG_CARD, padx=12, pady=10)
        container.pack(fill="both", expand=True)

        # Header
        header = tk.Frame(container, bg=BG_CARD)
        header.pack(fill="x", pady=(0, 4))

        badge = tk.Label(
            header,
            text=f" {letter} ",
            font=(fonts["mono"], 9, "bold"),
            fg=GOLD_INK,
            bg=GOLD,
            padx=3,
            pady=1,
        )
        badge.pack(side="left", padx=(0, 6))

        tk.Label(
            header,
            text="选择对应数字",
            font=(fonts["ui"], 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        close_lbl = tk.Label(
            header,
            text="×",
            font=(fonts["ui"], 11, "bold"),
            fg=TEXT_MUTED,
            bg=BG_CARD,
            padx=4,
            cursor="hand2",
        )
        close_lbl.pack(side="right")
        close_lbl.bind("<Enter>", lambda _e: close_lbl.configure(fg=TEXT_PRIMARY))
        close_lbl.bind("<Leave>", lambda _e: close_lbl.configure(fg=TEXT_MUTED))
        close_lbl.bind("<Button-1>", lambda _e: self.destroy())

        tk.Label(
            container,
            text="按键盘 0-9 可快录 · 已占数字可改绑",
            font=(fonts["ui"], 7),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack(anchor="w", pady=(0, 8))

        grid = tk.Frame(container, bg=BG_CARD)
        grid.pack()
        for col in range(3):
            grid.columnconfigure(col, minsize=64, uniform="pad_col")
        for row in range(4):
            grid.rowconfigure(row, minsize=52, uniform="pad_row")

        layout = [
            ["1", "2", "3"],
            ["4", "5", "6"],
            ["7", "8", "9"],
        ]
        used_by = {
            digit: l for l, digit in parent_app.letter_to_digit.items() if digit
        }
        current_digit = parent_app.letter_to_digit.get(letter, "")

        for r, row_digits in enumerate(layout):
            for c, d in enumerate(row_digits):
                self._make_digit_tile(grid, d, r, c, used_by, current_digit)

        self._make_digit_tile(grid, "0", 3, 0, used_by, current_digit, colspan=2)

        clear_btn = TacticalButton(
            grid,
            text="清除",
            command=self._clear,
            font=(fonts["ui"], 9, "bold"),
            variant="danger",
            padx=6,
            pady=10,
        )
        clear_btn.grid(row=3, column=2, padx=3, pady=3, sticky="nsew")

        # Smart screen-clamped placement below anchor slot
        self.update_idletasks()
        ax = anchor_widget.winfo_rootx()
        ay = anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 6
        pw = self.winfo_reqwidth()
        ph = self.winfo_reqheight()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        if ax + pw > sw - 12:
            ax = sw - pw - 12
        if ay + ph > sh - 12:
            ay = anchor_widget.winfo_rooty() - ph - 6
        self.geometry(f"+{max(12, ax)}+{max(12, ay)}")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<BackSpace>", lambda _e: self._clear())
        self.bind("<Delete>", lambda _e: self._clear())
        self.bind("<Key>", self._on_key)
        self.bind("<FocusOut>", self._on_focus_out)
        self.focus_force()

    def _make_digit_tile(
        self,
        parent: tk.Frame,
        d: str,
        row: int,
        col: int,
        used_by: dict[str, str],
        current_digit: str,
        colspan: int = 1,
    ) -> None:
        owner = used_by.get(d, "")
        if d == current_digit:
            state = "current"
            sub = "当前"
        elif owner:
            state = "occupied"
            sub = f"已绑 {owner}"
        else:
            state = "free"
            sub = ""

        tile = _PadTile(
            parent,
            digit=d,
            sub_text=sub,
            state=state,
            fonts=self.parent_app.fonts,
            on_pick=self._pick,
        )
        tile.grid(row=row, column=col, columnspan=colspan, padx=3, pady=3, sticky="nsew")

    def _on_key(self, event) -> None:
        if event.char in DIGITS:
            self._pick(event.char)

    def _pick(self, digit: str) -> None:
        self.parent_app.assign_digit_to_letter(self.letter, digit)
        self.destroy()

    def _clear(self) -> None:
        self.parent_app.clear_letter_digit(self.letter)
        self.destroy()

    def _on_focus_out(self, _event) -> None:
        self.after(60, self._check_focus)

    def _check_focus(self) -> None:
        try:
            focused = self.focus_get()
            if focused is None or focused.winfo_toplevel() != self:
                self.destroy()
        except (tk.TclError, KeyError):
            pass


# =============================================================================
# Main Application
# =============================================================================
class AirportCrackerApp:
    def __init__(self, root: tk.Tk, key_sender=None, hotkey_watcher=None,
                 auto_countdown: float = 3.0):
        self.root = root
        self.fonts = _resolve_fonts(root)

        self.root.title(APP_TITLE)
        self._configure_window_geometry()
        self.root.configure(bg=BG_ROOT)

        # Load app icon (works both from source and PyInstaller bundle)
        base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_path, "icon.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except tk.TclError:
                pass

        self.letter_to_digit: dict[str, str] = {ch: "" for ch in LETTERS}
        self.selected_letters: list[str] = []
        self.active_popup: NumberPadPopup | None = None
        self.always_on_top = tk.BooleanVar(value=True)
        self.root.attributes("-topmost", True)

        self._status_after_id: str | None = None
        self.current_codes: list[str] = []
        # 自动输入（key_sender 可注入 mock 做无头测试/截图）
        self.key_sender = key_sender if key_sender is not None else make_key_sender()
        self.hotkey_watcher = (hotkey_watcher if hotkey_watcher is not None
                               else make_hotkey_watcher())
        self.auto_countdown = auto_countdown
        self.auto_engine: AutoInputEngine | None = None
        self.auto_active = False
        self.auto_snapshot: list[str] = []
        self.auto_events: queue.Queue = queue.Queue()
        self._auto_polling = False
        self._overlay: tk.Frame | None = None
        self._default_status: tuple[str, str] = ("待机中 · 等待录入字母线索", TEXT_MUTED)

        self._build_ui()
        self._refresh_all()

    def _configure_window_geometry(self) -> None:
        try:
            dpi = self.root.winfo_fpixels("1i")
            scale = max(1.0, min(1.5, dpi / 96.0)) if sys.platform == "win32" else 1.0
        except tk.TclError:
            scale = 1.0

        w = int(780 * scale)
        h = int(752 * scale)
        min_w = int(680 * scale)
        min_h = int(662 * scale)
        self.root.geometry(f"{w}x{h}")
        self.root.minsize(min_w, min_h)

    def _build_ui(self) -> None:
        ui = self.fonts["ui"]
        mono = self.fonts["mono"]

        main = tk.Frame(self.root, bg=BG_ROOT, padx=20, pady=16)
        main.pack(fill="both", expand=True)

        # ------------------------------------------------------------------
        # 1. Top Tactical Header
        # ------------------------------------------------------------------
        header = tk.Frame(main, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 14))

        title_box = tk.Frame(header, bg=BG_ROOT)
        title_box.pack(side="left", anchor="w")

        title_line = tk.Frame(title_box, bg=BG_ROOT)
        title_line.pack(anchor="w")

        tk.Label(
            title_line,
            text="◢",
            font=(ui, 13, "bold"),
            fg=GOLD,
            bg=BG_ROOT,
        ).pack(side="left", padx=(0, 6))

        tk.Label(
            title_line,
            text="暗区机场密码破解",
            font=(ui, 15, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_ROOT,
        ).pack(side="left")

        ver_badge = tk.Label(
            title_line,
            text=f" {APP_VERSION} ",
            font=(mono, 8, "bold"),
            fg=GOLD,
            bg=GOLD_WASH,
            highlightthickness=1,
            highlightbackground=GOLD_BORDER,
            padx=4,
            pady=1,
        )
        ver_badge.pack(side="left", padx=(10, 0), pady=(2, 0))

        tk.Label(
            title_box,
            text="AIRPORT CIPHER  //  A~J 与 0~9 战局唯一映射 · 实时密码推演终端",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        ).pack(anchor="w", pady=(3, 0))

        ctrl_box = tk.Frame(header, bg=BG_ROOT)
        ctrl_box.pack(side="right", anchor="center")

        self.topmost_toggle = TacticalToggle(
            ctrl_box,
            text="战术置顶",
            variable=self.always_on_top,
            command=self._toggle_topmost,
            font=(ui, 9),
        )
        self.topmost_toggle.pack(side="left", padx=(0, 14))

        self.reset_btn = TacticalButton(
            ctrl_box,
            text="重置战局",
            command=self.reset_round,
            font=(ui, 9, "bold"),
            variant="danger",
            padx=12,
            pady=5,
        )
        self.reset_btn.pack(side="left")

        # ------------------------------------------------------------------
        # 2. Card 01: A-J Clue Binding Section
        # ------------------------------------------------------------------
        bind_card = TacticalCard(main)
        bind_card.pack(fill="x", pady=(0, 14))

        bind_top = tk.Frame(bind_card.body, bg=BG_CARD)
        bind_top.pack(fill="x", pady=(0, 12))

        self._make_stage_heading(
            bind_top,
            num="01",
            title="录入字母对应数字",
            hint="左键打开数字盘 · 右键清除单格 · 录满 9 项自动补全第 10 项",
        )

        prog_box = tk.Frame(bind_top, bg=BG_CARD)
        prog_box.pack(side="right", anchor="center")

        self.progress_segments = ProgressSegments(prog_box, total=10)
        self.progress_segments.pack(side="left", padx=(0, 8))

        self.bind_progress_lbl = tk.Label(
            prog_box,
            text="0/10",
            font=(mono, 9, "bold"),
            fg=GOLD,
            bg=BG_CARD,
        )
        self.bind_progress_lbl.pack(side="left")

        bind_row = tk.Frame(bind_card.body, bg=BG_CARD)
        bind_row.pack(fill="x")
        self.clue_slots: dict[str, ClueSlot] = {}
        for idx, ch in enumerate(LETTERS):
            bind_row.columnconfigure(idx, weight=1, uniform="clues")
            slot = ClueSlot(
                bind_row,
                letter=ch,
                fonts=self.fonts,
                on_click=self._open_number_pad,
                on_clear=self.clear_letter_digit,
            )
            pad_l = 0 if idx == 0 else 3
            pad_r = 0 if idx == len(LETTERS) - 1 else 3
            slot.grid(row=0, column=idx, padx=(pad_l, pad_r), sticky="ew")
            self.clue_slots[ch] = slot

        # ------------------------------------------------------------------
        # 4. Bottom Tactical Status Bar (packed side="bottom" first so it never clips)
        # ------------------------------------------------------------------
        footer = tk.Frame(main, bg=BG_ROOT)
        footer.pack(side="bottom", fill="x")

        divider = tk.Frame(main, height=1, bg=BORDER_SUBTLE)
        divider.pack(side="bottom", fill="x", pady=(10, 8))

        self.status_dot = tk.Label(
            footer,
            text="●",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        )
        self.status_dot.pack(side="left", padx=(0, 6))

        self.status_bar_lbl = tk.Label(
            footer,
            text="待机中 · 等待录入字母线索",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        )
        self.status_bar_lbl.pack(side="left")

        tk.Label(
            footer,
            text="右键槽位清除绑定 · 自动输入按 右Alt 停止",
            font=(ui, 8),
            fg=TEXT_DIM,
            bg=BG_ROOT,
        ).pack(side="right")

        # ------------------------------------------------------------------
        # 3. Card 02: Target Letter Picker + Lock Readout + Candidate Grid
        # ------------------------------------------------------------------
        query_card = TacticalCard(main)
        query_card.pack(fill="both", expand=True)

        q_top = tk.Frame(query_card.body, bg=BG_CARD)
        q_top.pack(fill="x", pady=(0, 12))

        self._make_stage_heading(
            q_top,
            num="02",
            title="点选机场终端 3 个目标字母",
            hint="连续点选 3 位目标 · 再次点击将开启新一轮输入",
        )

        q_actions = tk.Frame(q_top, bg=BG_CARD)
        q_actions.pack(side="right", anchor="center")

        self.backspace_btn = TacticalButton(
            q_actions,
            text="退格",
            command=self._backspace_query,
            font=(ui, 8),
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.backspace_btn.pack(side="left", padx=(0, 6))

        self.clear_query_btn = TacticalButton(
            q_actions,
            text="清空目标",
            command=self._clear_query,
            font=(ui, 8),
            variant="secondary",
            padx=10,
            pady=4,
        )
        self.clear_query_btn.pack(side="left")

        # 10-key target letter picker row
        picker_row = tk.Frame(query_card.body, bg=BG_CARD)
        picker_row.pack(fill="x", pady=(0, 12))
        self.picker_keys: dict[str, PickerKey] = {}
        for idx, ch in enumerate(LETTERS):
            picker_row.columnconfigure(idx, weight=1, uniform="picker")
            key = PickerKey(
                picker_row,
                letter=ch,
                fonts=self.fonts,
                on_pick=self._pick_query_letter,
            )
            pad_l = 0 if idx == 0 else 3
            pad_r = 0 if idx == len(LETTERS) - 1 else 3
            key.grid(row=0, column=idx, padx=(pad_l, pad_r), sticky="ew")
            self.picker_keys[ch] = key

        # Cipher Lock Readout Well (Target Cells -> Decoded Password Cells + Primary Copy CTA)
        lock_well = tk.Frame(
            query_card.body,
            bg=BG_SLOT,
            highlightthickness=1,
            highlightbackground=BORDER_SUBTLE,
            padx=16,
            pady=12,
        )
        lock_well.pack(fill="x", pady=(0, 12))

        # Left: Target 3-letter lock cells
        seq_group = tk.Frame(lock_well, bg=BG_SLOT)
        seq_group.pack(side="left")
        tk.Label(
            seq_group,
            text="目标字母序列",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(anchor="w", pady=(0, 5))

        seq_cells_row = tk.Frame(seq_group, bg=BG_SLOT)
        seq_cells_row.pack(anchor="w")
        self.target_cells: list[LockCell] = []
        for i in range(3):
            cell = LockCell(seq_cells_row, self.fonts, width=48, height=48, font_size=17)
            cell.pack(side="left", padx=(0, 6 if i < 2 else 0))
            self.target_cells.append(cell)

        # Center tactical connector
        arrow_box = tk.Frame(lock_well, bg=BG_SLOT, padx=16)
        arrow_box.pack(side="left", fill="y")
        tk.Label(
            arrow_box,
            text="▸",
            font=(ui, 14, "bold"),
            fg=TEXT_DIM,
            bg=BG_SLOT,
        ).pack(expand=True, pady=(16, 0))

        # Middle: Decoded 3-digit lock cells
        code_group = tk.Frame(lock_well, bg=BG_SLOT)
        code_group.pack(side="left")

        code_head = tk.Frame(code_group, bg=BG_SLOT)
        code_head.pack(fill="x", pady=(0, 5))
        tk.Label(
            code_head,
            text="当前破译密码",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(side="left")

        self.lock_state_badge = tk.Label(
            code_head,
            text="待输入",
            font=(ui, 7, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
            padx=5,
            pady=0,
        )
        self.lock_state_badge.pack(side="left", padx=(8, 0))

        code_cells_row = tk.Frame(code_group, bg=BG_SLOT)
        code_cells_row.pack(anchor="w")
        self.digit_cells: list[LockCell] = []
        for i in range(3):
            cell = LockCell(code_cells_row, self.fonts, width=56, height=48, font_size=21)
            cell.pack(side="left", padx=(0, 6 if i < 2 else 0))
            self.digit_cells.append(cell)

        # Right: 输入方式读数牌（手输 / 自动输入候选）
        mode_box = tk.Frame(
            lock_well, bg=BG_CARD, highlightthickness=1,
            highlightbackground=GOLD_BORDER, padx=14, pady=8,
        )
        mode_box.pack(side="right", fill="y")
        tk.Label(mode_box, text="◆ 输入方式", font=(ui, 8, "bold"),
                 fg=GOLD, bg=BG_CARD).pack(anchor="w")
        tk.Label(mode_box, text="锁定码游戏内手输\n或下方自动输入候选",
                 font=(ui, 8), fg=TEXT_SECONDARY, bg=BG_CARD,
                 justify="left").pack(anchor="w", pady=(3, 0))

        # Candidate codes header
        poss_header = tk.Frame(query_card.body, bg=BG_CARD)
        poss_header.pack(fill="x", pady=(0, 6))

        tk.Label(
            poss_header,
            text="候选密码库",
            font=(ui, 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        self.poss_count_badge = tk.Label(
            poss_header,
            text="等待选择",
            font=(mono, 8, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SURFACE,
            padx=6,
            pady=1,
        )
        self.poss_count_badge.pack(side="left", padx=(8, 0))

        self.auto_btn = TacticalButton(
            poss_header,
            text="▶ 自动输入",
            command=self._toggle_auto_input,
            font=(ui, 9, "bold"),
            variant="primary",
            padx=14,
            pady=5,
        )
        self.auto_btn.pack(side="right")

        self.poss_tip_lbl = tk.Label(
            poss_header,
            text="点选 3 个目标字母后生成候选",
            font=(ui, 8),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        )
        self.poss_tip_lbl.pack(side="right", padx=(0, 10))

        # Candidate chip grid (scrollable, responsive)
        self.candidate_grid = CandidateGrid(
            query_card.body,
            fonts=self.fonts,
        )
        # 自动输入控制行：节奏 + 组数/预计耗时/进度
        ctrl = tk.Frame(query_card.body, bg=BG_CARD)
        ctrl.pack(fill="x", pady=(10, 0))
        tk.Label(ctrl, text="◆ 节奏", font=(ui, 8, "bold"),
                 fg=GOLD, bg=BG_CARD).pack(side="left", padx=(0, 6))
        # 间隔：每组周期≈3位按键0.315s+间隔 → 慢1组/秒 / 标准2秒3组 / 快2组/秒
        self.pace_seg = TacticalSegmented(
            ctrl, self.fonts,
            [("慢·1组/秒", 0.685), ("标准·2秒3组", 0.35), ("快·2组/秒", 0.185)],
            1, lambda _v: self._update_auto_controls(),
        )
        self.pace_seg.pack(side="left")
        # 中段细刻线填充留白，与卡片边框语言呼应
        tk.Frame(ctrl, bg=BORDER_SUBTLE, height=1).pack(
            side="left", fill="x", expand=True, padx=14)
        self.auto_info_lbl = tk.Label(
            ctrl, text="", font=(ui, 8), fg=TEXT_MUTED, bg=BG_CARD,
        )
        self.auto_info_lbl.pack(side="right")

        # 控制行先占位，候选网格再填充剩余空间（否则 expand 会挤掉控制行）
        ctrl.pack_configure(side="bottom")
        self.candidate_grid.pack(fill="both", expand=True, pady=(0, 10))

    def _make_stage_heading(self, parent: tk.Misc, num: str, title: str, hint: str) -> None:
        left = tk.Frame(parent, bg=BG_CARD)
        left.pack(side="left", anchor="center")

        tk.Label(
            left,
            text=f" {num} ",
            font=(self.fonts["mono"], 8, "bold"),
            fg=GOLD,
            bg=GOLD_WASH,
            highlightthickness=1,
            highlightbackground=GOLD_BORDER,
            padx=3,
            pady=0,
        ).pack(side="left", padx=(0, 8))

        tk.Label(
            left,
            text=title,
            font=(self.fonts["ui"], 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        tk.Label(
            left,
            text=f"  ·  {hint}",
            font=(self.fonts["ui"], 8),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack(side="left", pady=(1, 0))

    # ------------------------------------------------------------------
    # State Actions (Exact preserved semantics)
    # ------------------------------------------------------------------
    def _toggle_topmost(self) -> None:
        is_top = self.always_on_top.get()
        self.root.attributes("-topmost", is_top)
        self._flash_status(
            "战术置顶已开启 · 窗口将始终浮于最前" if is_top else "战术置顶已关闭",
            GOLD if is_top else TEXT_SECONDARY,
        )

    def _open_number_pad(self, letter: str) -> None:
        if self.active_popup is not None:
            try:
                self.active_popup.destroy()
            except tk.TclError:
                pass
            self.active_popup = None
        self.active_popup = NumberPadPopup(self, letter, self.clue_slots[letter])

    def assign_digit_to_letter(self, letter: str, digit: str) -> None:
        reassigned_from = ""
        for ch in LETTERS:
            if self.letter_to_digit[ch] == digit and ch != letter:
                self.letter_to_digit[ch] = ""
                reassigned_from = ch

        self.letter_to_digit[letter] = digit

        # Auto-deduce the 10th pair when 9 of 10 are bound
        auto_pair: tuple[str, str] | None = None
        unbound_letters = [ch for ch in LETTERS if not self.letter_to_digit[ch]]
        used_digits = {v for v in self.letter_to_digit.values() if v}
        unbound_digits = [d for d in DIGITS if d not in used_digits]
        if len(unbound_letters) == 1 and len(unbound_digits) == 1:
            self.letter_to_digit[unbound_letters[0]] = unbound_digits[0]
            auto_pair = (unbound_letters[0], unbound_digits[0])

        self._refresh_all()

        if auto_pair:
            self._flash_status(
                f"已录入 {letter} → {digit} · 自动推演最后线索 {auto_pair[0]} → {auto_pair[1]}",
                EMERALD,
                duration_ms=2600,
            )
        elif reassigned_from:
            self._flash_status(
                f"已将数字 {digit} 从 [{reassigned_from}] 改绑至 [{letter}]",
                GOLD,
                duration_ms=1800,
            )
        else:
            self._flash_status(f"已录入线索 {letter} → {digit}", EMERALD, duration_ms=1500)

    def clear_letter_digit(self, letter: str) -> None:
        old = self.letter_to_digit[letter]
        if not old:
            return
        self.letter_to_digit[letter] = ""
        self._refresh_all()
        self._flash_status(f"已清除线索 [{letter}]（原值 {old}）", TEXT_SECONDARY, duration_ms=1500)

    def _pick_query_letter(self, letter: str) -> None:
        if len(self.selected_letters) >= 3:
            self.selected_letters = [letter]
        else:
            self.selected_letters.append(letter)
        self._update_result()

    def _backspace_query(self) -> None:
        if self.selected_letters:
            self.selected_letters.pop()
            self._update_result()

    def _clear_query(self) -> None:
        if not self.selected_letters:
            return
        self.selected_letters = []
        self._update_result()
        self._flash_status("已清空目标字母序列", TEXT_SECONDARY, duration_ms=1400)

    def reset_round(self) -> None:
        if self.active_popup is not None:
            try:
                self.active_popup.destroy()
            except tk.TclError:
                pass
            self.active_popup = None
        if self.auto_active:
            self._stop_auto_input()
        self.letter_to_digit = {ch: "" for ch in LETTERS}
        self.selected_letters = []
        self._refresh_all()
        self._flash_status("战局已重置 · 所有线索与目标已清空", GOLD, duration_ms=1800)

    # ------------------------------------------------------------------
    # 自动输入候选密码
    # ------------------------------------------------------------------
    def _toggle_auto_input(self) -> None:
        if self.auto_active:
            self._stop_auto_input()
        else:
            self.start_auto_input()

    def start_auto_input(self) -> None:
        if self.auto_active or not self.current_codes:
            return
        if self.key_sender is None:
            self._flash_status("自动输入仅 Windows 可用", GOLD, duration_ms=2200)
            return
        self.auto_snapshot = list(self.current_codes)
        self.auto_active = True
        self.auto_engine = AutoInputEngine(
            self.key_sender,
            lambda kind, payload: self.auto_events.put((kind, payload)),
            group_interval=self.pace_seg.value,
            countdown=self.auto_countdown,
            hotkey_watcher=self.hotkey_watcher,
        )
        self.auto_engine.start(self.auto_snapshot)
        self._refresh_all()
        if not self._auto_polling:
            self._auto_polling = True
            self.root.after(50, self._poll_auto_events)

    def _stop_auto_input(self) -> None:
        if self.auto_engine is not None:
            self.auto_engine.stop()

    def _poll_auto_events(self) -> None:
        try:
            while True:
                kind, payload = self.auto_events.get_nowait()
                self._handle_auto_event(kind, payload)
        except queue.Empty:
            pass
        if self.auto_active:
            self.root.after(50, self._poll_auto_events)
        else:
            self._auto_polling = False

    def _handle_auto_event(self, kind, payload) -> None:
        total = len(self.auto_snapshot)
        if kind == "countdown":
            self._show_overlay(payload, total)
            self.auto_info_lbl.configure(
                text=f"倒计时 {payload} · 切回游戏聚焦终端 · 右Alt 停止", fg=GOLD)
            self._set_default_status(
                f"自动输入倒计时 {payload} · 切回游戏并聚焦密码终端 · 右Alt 停止", GOLD)
        elif kind == "progress":
            idx, tot, code = payload
            self._hide_overlay()
            self.candidate_grid.set_active(idx - 1)
            self.auto_info_lbl.configure(
                text=f"第 {idx} / {tot} 组 · 正在输入 {code} · 右Alt 停止", fg=GOLD)
            self._set_default_status(
                f"自动输入中 · 第 {idx} / {tot} 组 · {code} · 右Alt 停止", GOLD)
        elif kind in ("done", "stopped", "error"):
            self._hide_overlay()
            self.auto_active = False
            self.auto_engine = None
            self.candidate_grid.set_active(-1)
            self._refresh_all()
            if kind == "done":
                self._flash_status(
                    f"自动输入完成 · 共 {payload} 组已全部输入", EMERALD,
                    duration_ms=3000)
            elif kind == "stopped":
                self._flash_status(
                    f"已停止自动输入 · 已完成 {payload} / {total} 组", GOLD,
                    duration_ms=3000)
            else:
                self._flash_status(
                    f"自动输入出错已停止：{payload}", DANGER_TEXT,
                    duration_ms=3500)

    def _update_auto_controls(self) -> None:
        if not hasattr(self, "auto_btn"):
            return
        self.pace_seg.set_enabled(not self.auto_active)
        if self.auto_active:
            self.auto_btn.set_enabled(True)
            self.auto_btn.set_text("■ 停止 (右Alt)")
            self.auto_btn.set_variant("danger")
            return
        self.auto_btn.set_text("▶ 自动输入")
        self.auto_btn.set_variant("primary")
        if self.key_sender is None:
            self.auto_btn.set_enabled(False)
            self.auto_info_lbl.configure(text="自动输入仅 Windows 可用",
                                         fg=TEXT_MUTED)
        elif not self.current_codes:
            self.auto_btn.set_enabled(False)
            self.auto_info_lbl.configure(text="选满 3 个目标字母后可用",
                                         fg=TEXT_MUTED)
        else:
            self.auto_btn.set_enabled(True)
            secs = estimate_auto_seconds(len(self.current_codes),
                                         self.pace_seg.value,
                                         countdown=self.auto_countdown)
            self.auto_info_lbl.configure(
                text=f"共 {len(self.current_codes)} 组 · 预计{format_duration(secs)}"
                     f"（含倒计时）· 右Alt 停止",
                fg=TEXT_SECONDARY)

    # -- 倒计时浮层 ---------------------------------------------------------
    def _show_overlay(self, remain: int, total: int) -> None:
        if self._overlay is None:
            ui = self.fonts["ui"]
            mono = self.fonts["mono"]
            ov = tk.Frame(self.root, bg=BG_CARD, highlightthickness=1,
                          highlightbackground=GOLD, padx=36, pady=22)
            tk.Frame(ov, height=2, bg=GOLD, bd=0).pack(fill="x", pady=(0, 14))
            self._overlay_title = tk.Label(
                ov, text="", font=(ui, 11, "bold"), fg=TEXT_PRIMARY, bg=BG_CARD)
            self._overlay_title.pack()
            self._overlay_num = tk.Label(
                ov, text="", font=(mono, 44, "bold"), fg=GOLD_BRIGHT, bg=BG_CARD)
            self._overlay_num.pack(pady=(2, 2))
            tk.Label(ov, text="切回游戏并聚焦密码终端 · 按 右Alt 随时停止",
                     font=(ui, 9), fg=TEXT_SECONDARY, bg=BG_CARD).pack()
            TacticalButton(ov, text="取消", command=self._stop_auto_input,
                           font=(ui, 9, "bold"), variant="danger",
                           padx=18, pady=5).pack(pady=(14, 0))
            self._overlay = ov
        self._overlay_title.configure(text=f"◆ 即将自动输入 {total} 组候选密码 ◆")
        self._overlay_num.configure(text=str(remain))
        self._overlay.place(relx=0.5, rely=0.5, anchor="center")
        self._overlay.lift()

    def _hide_overlay(self) -> None:
        if self._overlay is not None:
            self._overlay.place_forget()

    def _set_default_status(self, text: str, color: str) -> None:
        self._default_status = (text, color)
        if self._status_after_id is None:
            self.status_dot.configure(fg=color)
            self.status_bar_lbl.configure(text=text, fg=color)

    def _flash_status(self, text: str, color: str, duration_ms: int = 1600) -> None:
        if self._status_after_id is not None:
            try:
                self.root.after_cancel(self._status_after_id)
            except tk.TclError:
                pass
        self.status_dot.configure(fg=color)
        self.status_bar_lbl.configure(text=text, fg=color)
        self._status_after_id = self.root.after(duration_ms, self._restore_default_status)

    def _restore_default_status(self) -> None:
        self._status_after_id = None
        text, color = self._default_status
        self.status_dot.configure(fg=color)
        self.status_bar_lbl.configure(text=text, fg=color)

    # ------------------------------------------------------------------
    # View Refresh
    # ------------------------------------------------------------------
    def _update_result(self) -> None:
        # Update Stage 02 picker keys
        pos_map: dict[str, list[int]] = {ch: [] for ch in LETTERS}
        for idx, ch in enumerate(self.selected_letters, start=1):
            pos_map[ch].append(idx)

        for ch, key in self.picker_keys.items():
            key.set_state(pos_map[ch], self.letter_to_digit[ch])

        # Update action button states
        has_any = bool(self.selected_letters)
        self.backspace_btn.set_enabled(has_any)
        self.clear_query_btn.set_enabled(has_any)

        # Update Target Letter Lock Cells
        for i, cell in enumerate(self.target_cells):
            if i < len(self.selected_letters):
                cell.set_visual(
                    text=self.selected_letters[i],
                    bg=GOLD_WASH,
                    fg=GOLD_BRIGHT,
                    border=GOLD_BORDER,
                )
            else:
                cell.set_visual(
                    text="—",
                    bg=BG_ROOT,
                    fg=TEXT_DIM,
                    border=BORDER_SUBTLE,
                )

        # Update Decoded Digit Lock Cells
        codes = compute_possible_codes(self.selected_letters, self.letter_to_digit)
        all_locked = len(self.selected_letters) == 3 and len(codes) == 1

        for i, cell in enumerate(self.digit_cells):
            if i < len(self.selected_letters):
                ch = self.selected_letters[i]
                d = self.letter_to_digit.get(ch, "")
                if d:
                    cell.set_visual(
                        text=d,
                        bg=EMERALD_WASH,
                        fg=EMERALD,
                        border=EMERALD if all_locked else EMERALD_BORDER,
                    )
                else:
                    cell.set_visual(
                        text="?",
                        bg=GOLD_WASH,
                        fg=GOLD,
                        border=GOLD_BORDER,
                    )
            else:
                cell.set_visual(
                    text="·",
                    bg=BG_ROOT,
                    fg=TEXT_DIM,
                    border=BORDER_SUBTLE,
                )

        # Update Lock State Badge
        if len(self.selected_letters) < 3:
            self.lock_state_badge.configure(text="待输入", fg=TEXT_MUTED, bg=BG_SURFACE)
        elif all_locked:
            self.lock_state_badge.configure(text="已锁定", fg=EMERALD, bg=EMERALD_WASH)
        else:
            self.lock_state_badge.configure(text="推演中", fg=GOLD, bg=GOLD_WASH)

        self.current_codes = codes if len(self.selected_letters) == 3 else []
        display_codes = self.auto_snapshot if self.auto_active else codes

        # Update Candidate Grid & Count Badge & Default Status
        bound_count = sum(1 for v in self.letter_to_digit.values() if v)
        if len(self.selected_letters) < 3:
            self.poss_count_badge.configure(
                text=f"已选 {len(self.selected_letters)}/3",
                fg=TEXT_MUTED,
                bg=BG_SURFACE,
            )
            if not self.auto_active:
                self.candidate_grid.set_codes([], has_target=False)
            self.poss_tip_lbl.configure(text="点选 3 个目标字母后生成候选",
                                        fg=TEXT_MUTED)
            if bound_count == 0 and not self.selected_letters:
                self._set_default_status("待机中 · 请先录入字母线索或直接点选 3 个目标字母", TEXT_MUTED)
            else:
                self._set_default_status(
                    f"已掌握 {bound_count}/10 条线索 · 请点选机场终端的 3 个目标字母",
                    TEXT_SECONDARY,
                )
        else:
            if not self.auto_active:
                self.candidate_grid.set_codes(display_codes, has_target=True)
            if self.auto_active:
                self.poss_count_badge.configure(
                    text=f"共 {len(display_codes)} 组", fg=GOLD, bg=GOLD_WASH)
                self.poss_tip_lbl.configure(
                    text="自动输入中 · 列表为本次快照", fg=GOLD)
            elif len(codes) == 1:
                self.poss_count_badge.configure(
                    text="唯一解 · 1 组",
                    fg=EMERALD,
                    bg=EMERALD_WASH,
                )
                self.poss_tip_lbl.configure(
                    text="唯一解 · 游戏内手输或自动输入", fg=EMERALD)
                self._set_default_status(
                    f"密码已锁定 [{codes[0]}] · 可在游戏内手输，或点自动输入",
                    EMERALD,
                )
            else:
                self.poss_count_badge.configure(
                    text=f"共 {len(codes)} 组",
                    fg=GOLD,
                    bg=GOLD_WASH,
                )
                self.poss_tip_lbl.configure(
                    text="补充未知字母线索可进一步收窄", fg=TEXT_MUTED)
                self._set_default_status(
                    f"推演完成 · 当前剩余 {len(codes)} 组候选密码，继续补充线索可收窄范围",
                    GOLD,
                )

        # 目标字母增减只走 _update_result，必须同步刷新自动输入按钮可用状态
        self._update_auto_controls()

    def _refresh_all(self) -> None:
        bound_count = sum(1 for v in self.letter_to_digit.values() if v)
        self.progress_segments.set_progress(bound_count)
        self.bind_progress_lbl.configure(
            text=f"{bound_count}/10",
            fg=EMERALD if bound_count == 10 else (GOLD if bound_count > 0 else TEXT_MUTED),
        )

        for ch, slot in self.clue_slots.items():
            slot.set_digit(self.letter_to_digit[ch])

        self._update_result()
        self._update_auto_controls()


if __name__ == "__main__":
    _enable_windows_dpi_awareness()
    root = tk.Tk()
    app = AirportCrackerApp(root)
    root.mainloop()
