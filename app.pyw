from itertools import permutations
import os
import sys
import tkinter as tk
from tkinter import ttk


LETTERS = list("ABCDEFGHIJ")
DIGITS = [str(i) for i in range(10)]

# 暗区突围战术配色 (Tactical Gunmetal + Amber Gold HUD)
BG_ROOT = "#090c10"
BG_CARD = "#11161d"
BG_ELEVATED = "#1a222d"
BG_HOVER = "#232e3d"
BG_SLOT = "#0a0e13"
BORDER_DIM = "#26313f"
BORDER_LIGHT = "#3a495c"
TEXT_PRIMARY = "#f1f5f9"
TEXT_MUTED = "#7d8b9d"
ACCENT_GOLD = "#f59e0b"
ACCENT_GOLD_HI = "#fbbf24"
ACCENT_GOLD_BG = "#261a06"
ACCENT_GOLD_DARK = "#140d02"
OK_GREEN = "#22c55e"
OK_BG = "#0b2617"
DANGER_RED = "#ef4444"
DANGER_HOVER = "#dc2626"


def bind_hover(widget: tk.Widget, normal_bg: str, hover_bg: str, condition=None):
    """Attach subtle hover background transition to a button or frame."""
    def on_enter(_e):
        if condition is None or condition():
            widget.configure(bg=hover_bg)

    def on_leave(_e):
        if condition is None or condition():
            widget.configure(bg=normal_bg)

    widget.bind("<Enter>", on_enter, add="+")
    widget.bind("<Leave>", on_leave, add="+")


class NumberPadPopup(tk.Toplevel):
    """Floating 0-9 tactical number pad popup for assigning a digit to a letter."""

    def __init__(self, parent_app: "AirportCrackerApp", letter: str, anchor_widget: tk.Widget):
        super().__init__(parent_app.root)
        self.parent_app = parent_app
        self.letter = letter

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=ACCENT_GOLD, padx=2, pady=2)

        container = tk.Frame(self, bg=BG_ROOT, padx=12, pady=10)
        container.pack(fill="both", expand=True)

        header = tk.Frame(container, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(
            header,
            text=f"◢ 录入信号 [{letter}]",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_ROOT,
        ).pack(side="left")

        close_btn = tk.Button(
            header,
            text="✕",
            command=self.destroy,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=BG_ROOT,
            fg=TEXT_MUTED,
            activebackground=BG_ELEVATED,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            padx=4,
            cursor="hand2",
        )
        close_btn.pack(side="right")

        grid = tk.Frame(container, bg=BG_ROOT)
        grid.pack()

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
                self._make_digit_btn(grid, d, r, c, used_by, current_digit)

        self._make_digit_btn(grid, "0", 3, 0, used_by, current_digit, colspan=2)

        clr_btn = tk.Button(
            grid,
            text="清除",
            command=self._clear,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=DANGER_RED,
            activeforeground="#ffffff",
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_DIM,
            width=6,
            height=2,
            cursor="hand2",
        )
        clr_btn.grid(row=3, column=2, padx=3, pady=3, sticky="nsew")
        bind_hover(clr_btn, BG_ELEVATED, DANGER_RED)

        self.update_idletasks()
        ax = anchor_widget.winfo_rootx()
        ay = anchor_widget.winfo_rooty() + anchor_widget.winfo_height() + 4
        pw = self.winfo_reqwidth()
        ph = self.winfo_reqheight()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        if ax + pw > sw - 10:
            ax = sw - pw - 10
        if ay + ph > sh - 10:
            ay = anchor_widget.winfo_rooty() - ph - 4
        self.geometry(f"+{max(10, ax)}+{max(10, ay)}")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<FocusOut>", self._on_focus_out)
        self.focus_force()

    def _make_digit_btn(self, parent, d: str, row: int, col: int, used_by: dict, current_digit: str, colspan: int = 1):
        owner = used_by.get(d, "")
        is_current = (d == current_digit)
        if is_current:
            bg, fg, border = ACCENT_GOLD, ACCENT_GOLD_DARK, ACCENT_GOLD_HI
            label = f"{d}\n(当前)"
        elif owner:
            bg, fg, border = BG_CARD, "#526071", BORDER_DIM
            label = f"{d}\n({owner})"
        else:
            bg, fg, border = BG_ELEVATED, TEXT_PRIMARY, BORDER_LIGHT
            label = d

        btn = tk.Button(
            parent,
            text=label,
            command=lambda digit=d: self._pick(digit),
            font=("Consolas", 10, "bold"),
            bg=bg,
            fg=fg,
            activebackground=ACCENT_GOLD,
            activeforeground=ACCENT_GOLD_DARK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=border,
            width=6,
            height=2,
            cursor="hand2",
        )
        btn.grid(row=row, column=col, columnspan=colspan, padx=3, pady=3, sticky="nsew")
        if not is_current:
            bind_hover(btn, bg, BG_HOVER)

    def _pick(self, digit: str):
        self.parent_app.assign_digit_to_letter(self.letter, digit)
        self.destroy()

    def _clear(self):
        self.parent_app.clear_letter_digit(self.letter)
        self.destroy()

    def _on_focus_out(self, _event):
        self.after(60, self._check_focus)

    def _check_focus(self):
        try:
            focused = self.focus_get()
            if focused is None or focused.winfo_toplevel() != self:
                self.destroy()
        except tk.TclError:
            pass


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


class AirportCrackerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("暗区机场密码破解 // AIRPORT CIPHER")
        self.root.geometry("760x740")
        self.root.minsize(700, 690)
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

        self._configure_ttk_styles()
        self._build_ui()
        self._refresh_all()

    def _configure_ttk_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Tactical.Vertical.TScrollbar",
            gripcount=0,
            background=BORDER_LIGHT,
            darkcolor=BG_ELEVATED,
            lightcolor=BORDER_LIGHT,
            troughcolor=BG_SLOT,
            bordercolor=BG_SLOT,
            arrowcolor=TEXT_MUTED,
            relief="flat",
        )
        style.map(
            "Tactical.Vertical.TScrollbar",
            background=[("active", ACCENT_GOLD), ("pressed", ACCENT_GOLD_HI)],
            arrowcolor=[("active", ACCENT_GOLD)],
        )

    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG_ROOT, padx=18, pady=14)
        main.pack(fill="both", expand=True)

        # Pack footer FIRST on bottom so it is never clipped when resizing
        footer = tk.Frame(main, bg=BG_CARD, highlightbackground=BORDER_DIM, highlightthickness=1, padx=12, pady=7)
        footer.pack(side="bottom", fill="x", pady=(10, 0))

        self.status_dot = tk.Label(footer, text="●", font=("Consolas", 10), fg=ACCENT_GOLD, bg=BG_CARD)
        self.status_dot.pack(side="left", padx=(0, 6))

        self.status_bar_lbl = tk.Label(
            footer,
            text="战局状态：待机中 · 等待录入字母线索",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        )
        self.status_bar_lbl.pack(side="left")

        tk.Label(
            footer,
            text="ARENA BREAKOUT // AIRPORT TERMINAL",
            font=("Consolas", 8, "bold"),
            fg="#475569",
            bg=BG_CARD,
        ).pack(side="right")

        # Top Tactical Header Banner
        header = tk.Frame(main, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 10))

        title_box = tk.Frame(header, bg=BG_ROOT)
        title_box.pack(side="left")

        title_line = tk.Frame(title_box, bg=BG_ROOT)
        title_line.pack(anchor="w")
        tk.Label(
            title_line,
            text="◢ 暗区机场密码破解",
            font=("Microsoft YaHei UI", 16, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_ROOT,
        ).pack(side="left")

        ver_badge = tk.Label(
            title_line,
            text=" V1.0 ",
            font=("Consolas", 9, "bold"),
            fg=ACCENT_GOLD,
            bg=ACCENT_GOLD_BG,
            highlightbackground=ACCENT_GOLD,
            highlightthickness=1,
            padx=4,
            pady=1,
        )
        ver_badge.pack(side="left", padx=(10, 0), pady=(2, 0))

        tk.Label(
            title_box,
            text="DARK ZONE // 0~9 与 A~J 战局唯一映射 · 实时推演机场密码",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        ).pack(anchor="w", pady=(3, 0))

        ctrl_box = tk.Frame(header, bg=BG_ROOT)
        ctrl_box.pack(side="right")

        topmost_btn = tk.Checkbutton(
            ctrl_box,
            text="战术置顶",
            variable=self.always_on_top,
            command=self._toggle_topmost,
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
            selectcolor=BG_ROOT,
            activebackground=BG_ELEVATED,
            activeforeground=ACCENT_GOLD,
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=10,
            pady=5,
            cursor="hand2",
        )
        topmost_btn.pack(side="left", padx=(0, 8))

        reset_btn = tk.Button(
            ctrl_box,
            text="↻ 重置战局",
            command=self.reset_round,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=DANGER_RED,
            fg="#ffffff",
            activebackground=DANGER_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
        )
        reset_btn.pack(side="left")
        bind_hover(reset_btn, DANGER_RED, DANGER_HOVER)

        # Decorative tactical divider bar
        tk.Frame(main, bg=ACCENT_GOLD, height=2).pack(fill="x", pady=(0, 12))

        # Card 1: Stage 01 (Clue binding + 10-segment progress + remaining digits bar)
        bind_card = tk.Frame(
            main,
            bg=BG_CARD,
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        bind_card.pack(fill="x", pady=(0, 12))

        bind_top = tk.Frame(bind_card, bg=BG_CARD)
        bind_top.pack(fill="x", pady=(0, 8))
        tk.Label(
            bind_top,
            text="▎阶段 01 · 录入字母对应数字（点击弹出数字盘，右键清除）",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        prog_wrap = tk.Frame(bind_top, bg=BG_CARD)
        prog_wrap.pack(side="right")

        self.bind_progress_lbl = tk.Label(
            prog_wrap,
            text="已破译线索 0/10",
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_CARD,
        )
        self.bind_progress_lbl.pack(side="left", padx=(0, 8))

        # 10-segment LED progress bar
        self.progress_segments: list[tk.Frame] = []
        seg_box = tk.Frame(prog_wrap, bg=BG_CARD)
        seg_box.pack(side="left")
        for _ in range(10):
            seg = tk.Frame(seg_box, width=8, height=10, bg=BORDER_DIM)
            seg.pack(side="left", padx=1)
            self.progress_segments.append(seg)

        # A-J binding row
        bind_row = tk.Frame(bind_card, bg=BG_CARD)
        bind_row.pack(fill="x", pady=(0, 10))
        self.bind_buttons: dict[str, tk.Button] = {}
        for idx, ch in enumerate(LETTERS):
            bind_row.columnconfigure(idx, weight=1)
            btn = tk.Button(
                bind_row,
                text=f"{ch}\n?",
                font=("Consolas", 12, "bold"),
                bg=BG_SLOT,
                fg=TEXT_PRIMARY,
                activebackground=ACCENT_GOLD,
                activeforeground=ACCENT_GOLD_DARK,
                relief="flat",
                highlightthickness=1,
                highlightbackground=BORDER_DIM,
                pady=8,
                cursor="hand2",
                command=lambda letter=ch: self._open_number_pad(letter),
            )
            btn.grid(row=0, column=idx, padx=3, sticky="ew")
            btn.bind("<Button-3>", lambda _e, letter=ch: self.clear_letter_digit(letter))
            bind_hover(btn, BG_SLOT, BG_HOVER, condition=lambda l=ch: not self.letter_to_digit[l])
            self.bind_buttons[ch] = btn

        # Remaining digits HUD bar
        rem_row = tk.Frame(bind_card, bg=BG_SLOT, highlightbackground=BORDER_DIM, highlightthickness=1, padx=10, pady=6)
        rem_row.pack(fill="x")
        tk.Label(
            rem_row,
            text="剩余可用数字：",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(side="left", padx=(0, 6))

        self.digit_pills: dict[str, tk.Label] = {}
        for d in DIGITS:
            pill = tk.Label(
                rem_row,
                text=d,
                font=("Consolas", 10, "bold"),
                width=3,
                bg=BG_ELEVATED,
                fg=ACCENT_GOLD,
                highlightbackground=BORDER_LIGHT,
                highlightthickness=1,
                pady=2,
            )
            pill.pack(side="left", padx=3)
            self.digit_pills[d] = pill

        # Card 2: Stage 02 (Pick 3 letters + LCD Slots + Candidate Grid)
        query_card = tk.Frame(
            main,
            bg=BG_CARD,
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        query_card.pack(fill="both", expand=True)

        q_top = tk.Frame(query_card, bg=BG_CARD)
        q_top.pack(fill="x", pady=(0, 8))
        tk.Label(
            q_top,
            text="▎阶段 02 · 点选机场终端给出的 3 个字母",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        q_actions = tk.Frame(q_top, bg=BG_CARD)
        q_actions.pack(side="right")

        bs_btn = tk.Button(
            q_actions,
            text="⌫ 退格",
            command=self._backspace_query,
            font=("Microsoft YaHei UI", 9),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=BORDER_LIGHT,
            activeforeground="#ffffff",
            relief="flat",
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=10,
            pady=3,
            cursor="hand2",
        )
        bs_btn.pack(side="left", padx=(0, 6))
        bind_hover(bs_btn, BG_ELEVATED, BG_HOVER)

        clr_q_btn = tk.Button(
            q_actions,
            text="清空目标",
            command=self._clear_query,
            font=("Microsoft YaHei UI", 9),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=BORDER_LIGHT,
            activeforeground="#ffffff",
            relief="flat",
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=10,
            pady=3,
            cursor="hand2",
        )
        clr_q_btn.pack(side="left")
        bind_hover(clr_q_btn, BG_ELEVATED, BG_HOVER)

        # A-J Picker Row
        picker_row = tk.Frame(query_card, bg=BG_CARD)
        picker_row.pack(fill="x", pady=(0, 12))
        self.picker_buttons: dict[str, tk.Button] = {}
        for idx, ch in enumerate(LETTERS):
            picker_row.columnconfigure(idx, weight=1)
            btn = tk.Button(
                picker_row,
                text=ch,
                font=("Consolas", 12, "bold"),
                bg=BG_SLOT,
                fg=TEXT_PRIMARY,
                activebackground=ACCENT_GOLD,
                activeforeground=ACCENT_GOLD_DARK,
                relief="flat",
                highlightthickness=1,
                highlightbackground=BORDER_DIM,
                pady=9,
                cursor="hand2",
                command=lambda letter=ch: self._pick_query_letter(letter),
            )
            btn.grid(row=0, column=idx, padx=3, sticky="ew")
            bind_hover(btn, BG_SLOT, BG_HOVER, condition=lambda l=ch: l not in self.selected_letters)
            self.picker_buttons[ch] = btn

        # Tactical LCD Slots Panel (3 Letter Cards -> 3 Digit Cards + Copy)
        result_box = tk.Frame(
            query_card,
            bg=BG_SLOT,
            highlightbackground=BORDER_LIGHT,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        result_box.pack(fill="x", pady=(0, 10))

        # Left: 3 Letter Slots
        left_group = tk.Frame(result_box, bg=BG_SLOT)
        left_group.pack(side="left")
        tk.Label(
            left_group,
            text="目标字母序列",
            font=("Microsoft YaHei UI", 8, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(anchor="w", pady=(0, 4))

        letter_slots_frame = tk.Frame(left_group, bg=BG_SLOT)
        letter_slots_frame.pack()
        self.letter_slot_lbls: list[tk.Label] = []
        for _ in range(3):
            lbl = tk.Label(
                letter_slots_frame,
                text="_",
                font=("Consolas", 18, "bold"),
                width=3,
                bg=BG_ELEVATED,
                fg=ACCENT_GOLD,
                highlightbackground=BORDER_DIM,
                highlightthickness=1,
                pady=4,
            )
            lbl.pack(side="left", padx=(0, 6))
            self.letter_slot_lbls.append(lbl)

        tk.Label(
            result_box,
            text="▶",
            font=("Microsoft YaHei UI", 14, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_SLOT,
            padx=14,
        ).pack(side="left", pady=(14, 0))

        # Center: 3 Output Digit Slots
        mid_group = tk.Frame(result_box, bg=BG_SLOT)
        mid_group.pack(side="left", fill="x", expand=True)
        tk.Label(
            mid_group,
            text="当前破译密码",
            font=("Microsoft YaHei UI", 8, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(anchor="w", pady=(0, 4))

        digit_slots_frame = tk.Frame(mid_group, bg=BG_SLOT)
        digit_slots_frame.pack(anchor="w")
        self.digit_slot_lbls: list[tk.Label] = []
        for _ in range(3):
            lbl = tk.Label(
                digit_slots_frame,
                text="-",
                font=("Consolas", 20, "bold"),
                width=3,
                bg=BG_CARD,
                fg=OK_GREEN,
                highlightbackground=BORDER_DIM,
                highlightthickness=1,
                pady=3,
            )
            lbl.pack(side="left", padx=(0, 6))
            self.digit_slot_lbls.append(lbl)

        self.copy_btn = tk.Button(
            result_box,
            text="⎘ 复制密码",
            command=self._copy_result,
            font=("Microsoft YaHei UI", 10, "bold"),
            bg=ACCENT_GOLD,
            fg=ACCENT_GOLD_DARK,
            activebackground=ACCENT_GOLD_HI,
            activeforeground=ACCENT_GOLD_DARK,
            relief="flat",
            padx=16,
            pady=10,
            cursor="hand2",
        )
        self.copy_btn.pack(side="right")
        bind_hover(self.copy_btn, ACCENT_GOLD, ACCENT_GOLD_HI)

        # Candidate codes section
        poss_header = tk.Frame(query_card, bg=BG_CARD)
        poss_header.pack(fill="x", pady=(0, 5))
        self.poss_count_lbl = tk.Label(
            poss_header,
            text="候选密码库：",
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_CARD,
        )
        self.poss_count_lbl.pack(side="left")

        self.poss_tip_lbl = tk.Label(
            poss_header,
            text="（点击任意 3 位数直接复制）",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        )
        self.poss_tip_lbl.pack(side="right")

        poss_frame = tk.Frame(query_card, bg=BG_SLOT, highlightbackground=BORDER_DIM, highlightthickness=1)
        poss_frame.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(poss_frame, orient="vertical", style="Tactical.Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y", padx=2, pady=2)

        self.poss_text = tk.Text(
            poss_frame,
            height=6,
            font=("Consolas", 13, "bold"),
            bg=BG_SLOT,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=12,
            pady=10,
            wrap="word",
            cursor="hand2",
            yscrollcommand=scrollbar.set,
        )
        self.poss_text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.poss_text.yview)
        self.poss_text.tag_configure("hint", foreground=TEXT_MUTED, font=("Microsoft YaHei UI", 10))
        self.poss_text.tag_configure("locked", foreground=OK_GREEN, font=("Consolas", 16, "bold"))
        self.poss_text.configure(state="disabled")
        self.poss_text.bind("<Button-1>", self._on_poss_click)

    def _toggle_topmost(self):
        self.root.attributes("-topmost", self.always_on_top.get())

    def _open_number_pad(self, letter: str):
        if self.active_popup is not None:
            try:
                self.active_popup.destroy()
            except tk.TclError:
                pass
        self.active_popup = NumberPadPopup(self, letter, self.bind_buttons[letter])

    def assign_digit_to_letter(self, letter: str, digit: str):
        for ch in LETTERS:
            if self.letter_to_digit[ch] == digit:
                self.letter_to_digit[ch] = ""

        self.letter_to_digit[letter] = digit

        # Auto-deduce the 10th pair when 9 of 10 are bound
        unbound_letters = [ch for ch in LETTERS if not self.letter_to_digit[ch]]
        used_digits = {v for v in self.letter_to_digit.values() if v}
        unbound_digits = [d for d in DIGITS if d not in used_digits]
        if len(unbound_letters) == 1 and len(unbound_digits) == 1:
            self.letter_to_digit[unbound_letters[0]] = unbound_digits[0]

        self._refresh_all()

    def clear_letter_digit(self, letter: str):
        self.letter_to_digit[letter] = ""
        self._refresh_all()

    def _pick_query_letter(self, letter: str):
        if len(self.selected_letters) >= 3:
            self.selected_letters = [letter]
        else:
            self.selected_letters.append(letter)
        self._update_result()

    def _backspace_query(self):
        if self.selected_letters:
            self.selected_letters.pop()
            self._update_result()

    def _clear_query(self):
        self.selected_letters = []
        self._update_result()

    def reset_round(self):
        self.letter_to_digit = {ch: "" for ch in LETTERS}
        self.selected_letters = []
        self._refresh_all()

    def _current_code_string(self) -> str:
        out_chars = []
        for ch in self.selected_letters:
            d = self.letter_to_digit.get(ch, "")
            out_chars.append(d if d else "?")
        while len(out_chars) < 3:
            out_chars.append("-")
        return "".join(out_chars)

    def _update_result(self):
        # Update 3 target letter LCD cards
        for i, lbl in enumerate(self.letter_slot_lbls):
            if i < len(self.selected_letters):
                lbl.configure(
                    text=self.selected_letters[i],
                    bg=ACCENT_GOLD_BG,
                    fg=ACCENT_GOLD,
                    highlightbackground=ACCENT_GOLD,
                )
            else:
                lbl.configure(
                    text="_",
                    bg=BG_ELEVATED,
                    fg=TEXT_MUTED,
                    highlightbackground=BORDER_DIM,
                )

        # Update picker row styling
        for ch, btn in self.picker_buttons.items():
            if ch in self.selected_letters:
                btn.configure(bg=ACCENT_GOLD, fg=ACCENT_GOLD_DARK, highlightbackground=ACCENT_GOLD_HI)
            else:
                btn.configure(bg=BG_SLOT, fg=TEXT_PRIMARY, highlightbackground=BORDER_DIM)

        # Update 3 output digit LCD cards
        code_str = self._current_code_string()
        for i, lbl in enumerate(self.digit_slot_lbls):
            c = code_str[i]
            if c.isdigit():
                lbl.configure(text=c, bg=OK_BG, fg=OK_GREEN, highlightbackground=OK_GREEN)
            elif c == "?":
                lbl.configure(text="?", bg=ACCENT_GOLD_BG, fg=ACCENT_GOLD, highlightbackground=ACCENT_GOLD)
            else:
                lbl.configure(text="-", bg=BG_CARD, fg=TEXT_MUTED, highlightbackground=BORDER_DIM)

        # Populate candidate combinations
        codes = compute_possible_codes(self.selected_letters, self.letter_to_digit)
        self.poss_text.configure(state="normal")
        self.poss_text.delete("1.0", "end")

        if len(self.selected_letters) < 3:
            self.poss_count_lbl.configure(text="候选密码库：请先点选 3 个目标字母")
            self.poss_text.insert(
                "1.0",
                "点选上方 A~J 中的 3 个字母后，下方会实时列出所有可能的 3 位数字密码。",
                "hint",
            )
            self.status_dot.configure(fg=ACCENT_GOLD)
            self.status_bar_lbl.configure(text="战局状态：待机中 · 请点选机场终端给出的 3 个字母", fg=TEXT_MUTED)
        else:
            self.poss_count_lbl.configure(text=f"候选密码库（共 {len(codes)} 组）：")
            if len(codes) == 1:
                self.poss_text.insert("1.0", f"唯一锁定密码：  {codes[0]}", "locked")
                self.status_dot.configure(fg=OK_GREEN)
                self.status_bar_lbl.configure(
                    text=f"战局状态：密码已锁定 [{codes[0]}] · 可直接输入或点击复制",
                    fg=OK_GREEN,
                )
            else:
                cols = 8
                lines = [
                    "   ".join(codes[i:i + cols])
                    for i in range(0, len(codes), cols)
                ]
                self.poss_text.insert("1.0", "\n".join(lines))
                self.status_dot.configure(fg=ACCENT_GOLD)
                self.status_bar_lbl.configure(
                    text=f"战局状态：推演完成 · 当前剩余 {len(codes)} 组候选密码",
                    fg=ACCENT_GOLD,
                )

        self.poss_text.configure(state="disabled")

    def _on_poss_click(self, event):
        if len(self.selected_letters) < 3:
            return
        index = self.poss_text.index(f"@{event.x},{event.y}")
        line_no, col_no = map(int, index.split("."))
        line_text = self.poss_text.get(f"{line_no}.0", f"{line_no}.end")
        start = col_no
        while start > 0 and line_text[start - 1].isdigit():
            start -= 1
        end = col_no
        while end < len(line_text) and line_text[end].isdigit():
            end += 1
        token = line_text[start:end]
        if len(token) == 3 and token.isdigit():
            self.root.clipboard_clear()
            self.root.clipboard_append(token)
            self.poss_tip_lbl.configure(text=f"✓ 已复制密码: {token}", fg=OK_GREEN)
            self.root.after(1200, lambda: self.poss_tip_lbl.configure(text="（点击任意 3 位数直接复制）", fg=TEXT_MUTED))

    def _copy_result(self):
        text = self._current_code_string()
        if len(text) == 3 and text.isdigit():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.copy_btn.configure(text="✓ 已复制!")
            self.root.after(1000, lambda: self.copy_btn.configure(text="⎘ 复制密码"))

    def _refresh_all(self):
        bound_count = sum(1 for v in self.letter_to_digit.values() if v)
        self.bind_progress_lbl.configure(text=f"已破译线索 {bound_count}/10")

        for i, seg in enumerate(self.progress_segments):
            if i < bound_count:
                seg.configure(bg=OK_GREEN if bound_count == 10 else ACCENT_GOLD)
            else:
                seg.configure(bg=BORDER_DIM)

        used_digits = {v for v in self.letter_to_digit.values() if v}
        for d, pill in self.digit_pills.items():
            if d in used_digits:
                pill.configure(bg=BG_CARD, fg="#475569", highlightbackground=BORDER_DIM)
            else:
                pill.configure(bg=BG_ELEVATED, fg=ACCENT_GOLD, highlightbackground=BORDER_LIGHT)

        for ch, btn in self.bind_buttons.items():
            d = self.letter_to_digit[ch]
            btn.configure(text=f"{ch}\n{d if d else '?'}")
            if d:
                btn.configure(bg=OK_BG, fg=OK_GREEN, highlightbackground=OK_GREEN)
            else:
                btn.configure(bg=BG_SLOT, fg=TEXT_PRIMARY, highlightbackground=BORDER_DIM)

        self._update_result()


if __name__ == "__main__":
    root = tk.Tk()
    app = AirportCrackerApp(root)
    root.mainloop()
