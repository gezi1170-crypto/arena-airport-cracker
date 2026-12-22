from itertools import permutations
import os
import sys
import tkinter as tk


LETTERS = list("ABCDEFGHIJ")
DIGITS = [str(i) for i in range(10)]

# 暗区突围战术配色 (Tactical Gunmetal + Amber Gold)
BG_ROOT = "#0b0e11"
BG_CARD = "#14191f"
BG_ELEVATED = "#1c232b"
BG_SLOT = "#0d1116"
BORDER_DIM = "#2a333d"
TEXT_PRIMARY = "#f1f5f9"
TEXT_MUTED = "#8b98a8"
ACCENT_GOLD = "#f59e0b"
ACCENT_GOLD_DARK = "#1f1605"
OK_GREEN = "#22c55e"
OK_BG = "#0c2918"
DANGER_RED = "#ef4444"


class NumberPadPopup(tk.Toplevel):
    """Floating 0-9 tactical number pad popup for assigning a digit to a letter."""

    def __init__(self, parent_app: "AirportCrackerApp", letter: str, anchor_widget: tk.Widget):
        super().__init__(parent_app.root)
        self.parent_app = parent_app
        self.letter = letter

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=ACCENT_GOLD, padx=2, pady=2)

        container = tk.Frame(self, bg=BG_ROOT, padx=10, pady=10)
        container.pack(fill="both", expand=True)

        header = tk.Frame(container, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(
            header,
            text=f"录入信号 [{letter}]",
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_ROOT,
        ).pack(side="left")

        tk.Button(
            header,
            text="×",
            command=self.destroy,
            font=("Microsoft YaHei UI", 10, "bold"),
            bg=BG_ROOT,
            fg=TEXT_MUTED,
            activebackground=BG_ELEVATED,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            cursor="hand2",
        ).pack(side="right")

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

        tk.Button(
            grid,
            text="清除",
            command=self._clear,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=DANGER_RED,
            activeforeground="#ffffff",
            relief="flat",
            width=5,
            height=2,
            cursor="hand2",
        ).grid(row=3, column=2, padx=3, pady=3, sticky="nsew")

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
            bg, fg = ACCENT_GOLD, ACCENT_GOLD_DARK
            label = f"{d}\n(当前)"
        elif owner:
            bg, fg = BG_CARD, "#64748b"
            label = f"{d}\n({owner})"
        else:
            bg, fg = BG_ELEVATED, TEXT_PRIMARY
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
            width=5,
            height=2,
            cursor="hand2",
        )
        btn.grid(row=row, column=col, columnspan=colspan, padx=3, pady=3, sticky="nsew")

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
        self.root.geometry("710x640")
        self.root.minsize(650, 580)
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

        self._build_ui()
        self._refresh_all()

    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG_ROOT, padx=16, pady=14)
        main.pack(fill="both", expand=True)

        # Top Tactical Header
        header = tk.Frame(main, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 12))

        title_box = tk.Frame(header, bg=BG_ROOT)
        title_box.pack(side="left")

        title_line = tk.Frame(title_box, bg=BG_ROOT)
        title_line.pack(anchor="w")
        tk.Label(
            title_line,
            text="◢ 暗区机场密码破解",
            font=("Microsoft YaHei UI", 15, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_ROOT,
        ).pack(side="left")
        tk.Label(
            title_line,
            text="  v1.0",
            font=("Consolas", 10, "bold"),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        ).pack(side="left", pady=(3, 0))

        tk.Label(
            title_box,
            text="DARK ZONE // 0~9 与 A~J 战局唯一映射 · 实时推演机场密码",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        ).pack(anchor="w", pady=(2, 0))

        ctrl_box = tk.Frame(header, bg=BG_ROOT)
        ctrl_box.pack(side="right")

        tk.Checkbutton(
            ctrl_box,
            text="战术置顶",
            variable=self.always_on_top,
            command=self._toggle_topmost,
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_PRIMARY,
            bg=BG_ROOT,
            selectcolor=BG_CARD,
            activebackground=BG_ROOT,
            activeforeground=ACCENT_GOLD,
            cursor="hand2",
        ).pack(side="left", padx=(0, 10))

        tk.Button(
            ctrl_box,
            text="重置战局",
            command=self.reset_round,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=DANGER_RED,
            fg="#ffffff",
            activebackground="#dc2626",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="left")

        # Card 1: A-J clue binding row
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
        bind_top.pack(fill="x", pady=(0, 10))
        tk.Label(
            bind_top,
            text="▎阶段 01 · 录入字母对应数字（点击字母弹出数字盘，右键清除）",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        self.bind_progress_lbl = tk.Label(
            bind_top,
            text="已破译线索 0/10",
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_CARD,
        )
        self.bind_progress_lbl.pack(side="right")

        bind_row = tk.Frame(bind_card, bg=BG_CARD)
        bind_row.pack(fill="x")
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
            self.bind_buttons[ch] = btn

        # Card 2: Click A-J row to select 3 target letters + list possible codes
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
        q_top.pack(fill="x", pady=(0, 10))
        tk.Label(
            q_top,
            text="▎阶段 02 · 点选机场终端给出的 3 个字母",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
        ).pack(side="left")

        q_actions = tk.Frame(q_top, bg=BG_CARD)
        q_actions.pack(side="right")
        tk.Button(
            q_actions,
            text="退格",
            command=self._backspace_query,
            font=("Microsoft YaHei UI", 9),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=BORDER_DIM,
            activeforeground="#ffffff",
            relief="flat",
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="left", padx=(0, 6))
        tk.Button(
            q_actions,
            text="清空目标",
            command=self._clear_query,
            font=("Microsoft YaHei UI", 9),
            bg=BG_ELEVATED,
            fg=TEXT_PRIMARY,
            activebackground=BORDER_DIM,
            activeforeground="#ffffff",
            relief="flat",
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side="left")

        picker_row = tk.Frame(query_card, bg=BG_CARD)
        picker_row.pack(fill="x", pady=(0, 10))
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
                pady=10,
                cursor="hand2",
                command=lambda letter=ch: self._pick_query_letter(letter),
            )
            btn.grid(row=0, column=idx, padx=3, sticky="ew")
            self.picker_buttons[ch] = btn

        # Selected 3 letters + Current locked pattern
        result_box = tk.Frame(
            query_card,
            bg=BG_SLOT,
            highlightbackground=BORDER_DIM,
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        result_box.pack(fill="x", pady=(0, 10))

        slots_area = tk.Frame(result_box, bg=BG_SLOT)
        slots_area.pack(side="left")
        tk.Label(
            slots_area,
            text="目标字母序列：",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(anchor="w")
        self.selected_lbl = tk.Label(
            slots_area,
            text="_  _  _",
            font=("Consolas", 18, "bold"),
            fg=ACCENT_GOLD,
            bg=BG_SLOT,
        )
        self.selected_lbl.pack(anchor="w")

        tk.Label(
            result_box,
            text="▶",
            font=("Microsoft YaHei UI", 14, "bold"),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
            padx=16,
        ).pack(side="left")

        digits_area = tk.Frame(result_box, bg=BG_SLOT)
        digits_area.pack(side="left", fill="x", expand=True)
        tk.Label(
            digits_area,
            text="当前破译密码：",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_SLOT,
        ).pack(anchor="w")
        self.result_lbl = tk.Label(
            digits_area,
            text="---",
            font=("Consolas", 20, "bold"),
            fg=OK_GREEN,
            bg=BG_SLOT,
        )
        self.result_lbl.pack(anchor="w")

        self.copy_btn = tk.Button(
            result_box,
            text="复制密码",
            command=self._copy_result,
            font=("Microsoft YaHei UI", 9, "bold"),
            bg=ACCENT_GOLD,
            fg=ACCENT_GOLD_DARK,
            activebackground="#fbbf24",
            activeforeground=ACCENT_GOLD_DARK,
            relief="flat",
            padx=12,
            pady=7,
            cursor="hand2",
        )
        self.copy_btn.pack(side="right")

        # Candidate codes section
        poss_header = tk.Frame(query_card, bg=BG_CARD)
        poss_header.pack(fill="x", pady=(0, 4))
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

        scrollbar = tk.Scrollbar(poss_frame)
        scrollbar.pack(side="right", fill="y")

        self.poss_text = tk.Text(
            poss_frame,
            height=6,
            font=("Consolas", 13, "bold"),
            bg=BG_SLOT,
            fg=TEXT_PRIMARY,
            relief="flat",
            padx=10,
            pady=8,
            wrap="word",
            cursor="hand2",
            yscrollcommand=scrollbar.set,
        )
        self.poss_text.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.poss_text.yview)
        self.poss_text.configure(state="disabled")
        self.poss_text.bind("<Button-1>", self._on_poss_click)

        # Bottom tactical status bar
        footer = tk.Frame(main, bg=BG_ROOT)
        footer.pack(fill="x", pady=(8, 0))
        self.status_bar_lbl = tk.Label(
            footer,
            text="战局状态：待机中 · 等待录入字母线索",
            font=("Microsoft YaHei UI", 9),
            fg=TEXT_MUTED,
            bg=BG_ROOT,
        )
        self.status_bar_lbl.pack(side="left")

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

    def _update_result(self):
        padded_letters = self.selected_letters + ["_"] * (3 - len(self.selected_letters))
        self.selected_lbl.configure(text="  ".join(padded_letters))

        for ch, btn in self.picker_buttons.items():
            if ch in self.selected_letters:
                btn.configure(bg=ACCENT_GOLD, fg=ACCENT_GOLD_DARK, highlightbackground=ACCENT_GOLD)
            else:
                btn.configure(bg=BG_SLOT, fg=TEXT_PRIMARY, highlightbackground=BORDER_DIM)

        out_chars = []
        for ch in self.selected_letters:
            d = self.letter_to_digit.get(ch, "")
            out_chars.append(d if d else "?")
        while len(out_chars) < 3:
            out_chars.append("-")
        code_str = "".join(out_chars)
        self.result_lbl.configure(text=code_str)

        codes = compute_possible_codes(self.selected_letters, self.letter_to_digit)
        self.poss_text.configure(state="normal")
        self.poss_text.delete("1.0", "end")

        if len(self.selected_letters) < 3:
            self.poss_count_lbl.configure(text="候选密码库：请先点选 3 个目标字母")
            self.poss_text.insert("1.0", "点选上方 A~J 中的 3 个字母后，下方会实时列出所有可能的 3 位数字密码。")
            self.status_bar_lbl.configure(text="战局状态：破译中 · 请选择机场终端给出的 3 个字母", fg=TEXT_MUTED)
        else:
            self.poss_count_lbl.configure(text=f"候选密码库（共 {len(codes)} 组）：")
            cols = 8
            lines = [
                "   ".join(codes[i:i + cols])
                for i in range(0, len(codes), cols)
            ]
            self.poss_text.insert("1.0", "\n".join(lines))
            if len(codes) == 1:
                self.status_bar_lbl.configure(
                    text=f"战局状态：密码已锁定 [{codes[0]}] · 可直接输入或点击复制",
                    fg=OK_GREEN,
                )
            else:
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
            self.poss_tip_lbl.configure(text=f"已复制密码: {token}", fg=OK_GREEN)
            self.root.after(1200, lambda: self.poss_tip_lbl.configure(text="（点击任意 3 位数直接复制）", fg=TEXT_MUTED))

    def _copy_result(self):
        text = self.result_lbl.cget("text")
        if len(text) == 3 and text.isdigit():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.copy_btn.configure(text="已复制!")
            self.root.after(1000, lambda: self.copy_btn.configure(text="复制密码"))

    def _refresh_all(self):
        bound_count = sum(1 for v in self.letter_to_digit.values() if v)
        self.bind_progress_lbl.configure(text=f"已破译线索 {bound_count}/10")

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
