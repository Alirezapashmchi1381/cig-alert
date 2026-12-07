# -*- coding: utf-8 -*-
"""
PersianApp — a fully right-to-left (RTL) Persian desktop application
built with tkinter / ttk.

Features
--------
* Persian text shaping + BiDi ordering for all *static* UI strings
  (labels, buttons, headings, dialogs, window title) via `arabic_reshaper`
  and `python-bidi`.
* Cross-platform Vazirmatn font loading (bundled .ttf in assets/fonts/),
  with graceful fallbacks to Tahoma / DejaVu Sans.
* True RTL layout: labels on the right, inputs on the left, primary
  actions bottom-left — mirroring standard Persian UI conventions.
* A working record manager: add / delete / clear with Persian dialogs.

Run:  python main.py
"""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk

# ---------------------------------------------------------------------------
# 1. Persian text shaping (arabic_reshaper + python-bidi)
# ---------------------------------------------------------------------------

try:
    import arabic_reshaper
    from bidi.algorithm import get_display

    _SHAPER_OK = True
except ImportError:  # graceful fallback: app still runs, text unshaped
    _SHAPER_OK = False
    print(
        "[persian-app] WARNING: 'arabic_reshaper' / 'python-bidi' not found.\n"
        "              Install them with:  pip install arabic-reshaper python-bidi\n"
        "              Persian text will render unshaped (letters disconnected).",
        file=sys.stderr,
    )


def fa(text: str) -> str:
    """Reshape + bidi-reorder a Persian string for *static* display.

    Use for: labels, buttons, treeview headers/cells, menus, window titles,
    messagebox text.

    DO NOT use on live keystrokes inside tk.Entry / tk.Text — the
    presentation-form glyphs produced by reshaping break cursor navigation
    and editing. Inputs stay raw with justify="right"; reshape only when
    copying their content to a static widget.
    """
    if not text:
        return text
    if not _SHAPER_OK:
        return text
    return get_display(arabic_reshaper.reshape(text))


# ---------------------------------------------------------------------------
# 2. Cross-platform font loading (Vazirmatn)
# ---------------------------------------------------------------------------

APP_DIR = Path(__file__).resolve().parent
FONTS_DIR = APP_DIR / "assets" / "fonts"
BUNDLED_FONTS = ("Vazirmatn-Regular.ttf", "Vazirmatn-Bold.ttf")

# Preference order: bundled/system Vazirmatn → common Persian-capable fonts.
FONT_FAMILY_CANDIDATES = ("Vazirmatn", "Tahoma", "DejaVu Sans")


def _register_fonts_windows(font_paths: list[Path]) -> None:
    """Register .ttf files for this process via GDI (Windows only)."""
    FR_PRIVATE = 0x10
    gdi32 = ctypes.windll.gdi32  # type: ignore[attr-defined]
    for path in font_paths:
        if path.exists():
            added = gdi32.AddFontResourceExW(str(path), FR_PRIVATE, 0)
            if added == 0:
                print(f"[persian-app] could not register font: {path}", file=sys.stderr)


def _user_font_dir() -> Path:
    """Per-user font directory for Linux / macOS."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Fonts"
    return Path.home() / ".local" / "share" / "fonts"


def _register_fonts_posix(font_paths: list[Path]) -> None:
    """Make bundled fonts visible to the OS font stack on Linux/macOS.

    Tk picks fonts up through fontconfig (Linux) / Core Text (macOS), so we
    copy the .ttf files into the user font directory and refresh the cache.
    """
    dest_dir = _user_font_dir()
    copied = False
    for path in font_paths:
        if not path.exists():
            continue
        dest = dest_dir / path.name
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            if not dest.exists() or dest.stat().st_size != path.stat().st_size:
                shutil.copy2(path, dest)
                copied = True
        except OSError as exc:
            print(f"[persian-app] could not install font {path}: {exc}", file=sys.stderr)

    if copied:
        # Linux: refresh fontconfig cache (best-effort, time-boxed).
        fc_cache = shutil.which("fc-cache")
        if fc_cache:
            try:
                subprocess.run(
                    [fc_cache, "-f", str(dest_dir)],
                    timeout=30,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        # pyglet-based fallback: some apps load fonts directly through pyglet.
        try:
            import pyglet  # type: ignore

            for path in font_paths:
                if path.exists():
                    pyglet.font.add_file(str(path))
        except ImportError:
            pass


def register_bundled_fonts() -> list[Path]:
    """Load any bundled Vazirmatn .ttf files; returns the ones found."""
    font_paths = [FONTS_DIR / name for name in BUNDLED_FONTS]
    existing = [p for p in font_paths if p.exists()]
    if not existing:
        return []
    try:
        if sys.platform.startswith("win"):
            _register_fonts_windows(existing)
        else:
            _register_fonts_posix(existing)
    except Exception as exc:  # font registration must never crash the app
        print(f"[persian-app] font registration failed: {exc}", file=sys.stderr)
    return existing


def pick_font_family(root: tk.Tk) -> str:
    """Choose the first available Persian-capable family known to Tk."""
    available = {f.lower() for f in tkfont.families(root)}
    for family in FONT_FAMILY_CANDIDATES:
        if family.lower() in available:
            return family
    return "TkDefaultFont"


# ---------------------------------------------------------------------------
# 3. Global ttk styling (Persian font + right-aligned everything)
# ---------------------------------------------------------------------------


def apply_global_style(root: tk.Tk, family: str, size: int = 11) -> tkfont.Font:
    """Configure ttk.Style so every widget inherits the Persian font."""
    base = tkfont.Font(family=family, size=size)
    bold = tkfont.Font(family=family, size=size, weight="bold")
    title = tkfont.Font(family=family, size=size + 6, weight="bold")

    # tk (non-ttk) widgets — Text, messagebox, menus — read this option.
    root.option_add("*Font", base)

    style = ttk.Style(root)
    # 'clam' honours custom fonts/padding consistently across platforms.
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure("TButton", font=base, padding=(12, 6), anchor="e")
    style.configure("TLabel", font=base, anchor="e")
    style.configure("TEntry", font=base)
    style.configure("TCombobox", font=base, padding=(6, 4))
    style.configure("Header.TLabel", font=title, anchor="e")
    style.configure("Treeview", font=base, rowheight=28)
    style.configure(
        "Treeview.Heading",
        font=bold,
        anchor="e",
        padding=(6, 4),
    )
    # Used for the combobox dropdown list (a tk.Listbox under the hood).
    root.option_add("*TCombobox*Listbox.font", base)
    root.option_add("*TCombobox*Listbox.justify", "right")
    return base


# ---------------------------------------------------------------------------
# 4. The application
# ---------------------------------------------------------------------------

CATEGORIES = ["مدیریت", "توسعه", "طراحی", "پشتیبانی", "بازاریابی"]  # management/dev/design/support/marketing


class PersianApp:
    """A small RTL record manager (name / category / notes → table)."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(fa("مدیریت کاربران و وظایف"))  # "User & Task Manager"
        self.root.geometry("820x560")
        self.root.minsize(680, 480)

        register_bundled_fonts()
        family = pick_font_family(root)
        self.base_font = apply_global_style(root, family)

        self._next_id = 1

        self._build_header()
        self._build_form()
        self._build_table()
        self._build_statusbar()

    # -- UI construction ----------------------------------------------------

    def _build_header(self) -> None:
        header = ttk.Frame(self.root, padding=(16, 12))
        header.pack(fill="x")
        ttk.Label(
            header,
            text=fa("سامانه مدیریت کاربران و وظایف"),
            style="Header.TLabel",
        ).pack(fill="x", anchor="e")  # right-aligned banner
        ttk.Separator(header, orient="horizontal").pack(fill="x", pady=(8, 0))

    def _build_form(self) -> None:
        """RTL form: labels pinned to the right column, inputs to their left."""
        form = ttk.LabelFrame(self.root, text=fa("ثبت رکورد جدید"), padding=14)
        form.pack(fill="x", padx=16, pady=(10, 6))
        form.columnconfigure(0, weight=1)  # inputs stretch
        form.columnconfigure(1, weight=0)  # labels hug the right edge

        # Row 0 — Full name.  Label on the RIGHT (column 1), entry on the LEFT.
        self.name_var = tk.StringVar()
        name_entry = ttk.Entry(form, textvariable=self.name_var, justify="right")
        name_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=4)
        ttk.Label(form, text=fa("نام و نام خانوادگی")).grid(
            row=0, column=1, sticky="e", pady=4
        )

        # Row 1 — Role / category combobox (read-only list, right-justified).
        self.category_var = tk.StringVar()
        category_box = ttk.Combobox(
            form,
            textvariable=self.category_var,
            values=[fa(c) for c in CATEGORIES],
            state="readonly",
            justify="right",
        )
        category_box.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=4)
        ttk.Label(form, text=fa("نقش / دسته‌بندی")).grid(row=1, column=1, sticky="e", pady=4)

        # Row 2 — Notes.  A tk.Text with justify="right"; text is stored RAW
        # (never reshaped in the widget) so editing/cursor behaviour is intact.
        self.notes_text = tk.Text(form, height=3, wrap="word", font=self.base_font)
        self.notes_text.tag_configure("rtl", justify="right")
        self.notes_text.grid(row=2, column=0, sticky="ew", padx=(0, 10), pady=4)
        ttk.Label(form, text=fa("یادداشت")).grid(row=2, column=1, sticky="ne", pady=4)
        self.notes_text.bind("<KeyRelease>", self._retag_notes)

        # Button bar — primary action ("ثبت") sits bottom-LEFT (sticky="w"),
        # secondary/cancel buttons to its right, per Persian UI conventions.
        buttons = ttk.Frame(form)
        buttons.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        ttk.Button(buttons, text=fa("ثبت"), command=self.add_record).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(buttons, text=fa("پاک کردن فرم"), command=self.clear_form).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(
            buttons, text=fa("حذف رکورد انتخاب‌شده"), command=self.delete_selected
        ).pack(side="left")

    def _retag_notes(self, _event: tk.Event | None = None) -> None:
        """Keep the whole notes buffer right-justified as the user types."""
        self.notes_text.tag_add("rtl", "1.0", "end-1c")

    def _build_table(self) -> None:
        """RTL treeview.

        Columns are declared left-to-right as [notes, category, name, id] so
        that the ID and Name sit on the FAR RIGHT — the visual start of the
        row for a Persian reader.
        """
        container = ttk.Frame(self.root, padding=(16, 6))
        container.pack(fill="both", expand=True)

        columns = ("notes", "category", "name", "id")
        self.tree = ttk.Treeview(container, columns=columns, show="headings")

        headings = {
            "id": fa("شناسه"),
            "name": fa("نام و نام خانوادگی"),
            "category": fa("دسته‌بندی"),
            "notes": fa("یادداشت"),
        }
        widths = {"id": 60, "name": 180, "category": 120, "notes": 300}
        for col in columns:
            self.tree.heading(col, text=headings[col], anchor="e")
            self.tree.column(col, width=widths[col], anchor="e", stretch=col != "id")

        scroll = ttk.Scrollbar(container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        # Scrollbar on the LEFT side of the table — mirrors LTR convention.
        scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

        self.tree.bind("<Delete>", lambda _e: self.delete_selected())

    def _build_statusbar(self) -> None:
        self.status_var = tk.StringVar(value=fa("آماده"))
        ttk.Label(self.root, textvariable=self.status_var, padding=(16, 6)).pack(
            fill="x", anchor="e"
        )

    # -- Actions ------------------------------------------------------------

    def add_record(self) -> None:
        name = self.name_var.get().strip()
        # The combobox holds shaped display text; map it back to the raw value.
        category_display = self.category_var.get().strip()
        if not category_display:
            category_raw = ""
        else:
            shaped = {fa(c): c for c in CATEGORIES}
            category_raw = shaped.get(category_display, category_display)
        notes_raw = self.notes_text.get("1.0", "end-1c").strip()

        if not name:
            messagebox.showerror(
                fa("خطا"),
                fa("لطفاً نام و نام خانوادگی را وارد کنید."),
                parent=self.root,
            )
            return
        if not category_raw:
            messagebox.showerror(
                fa("خطا"),
                fa("لطفاً یک نقش / دسته‌بندی انتخاب کنید."),
                parent=self.root,
            )
            return

        record_id = self._next_id
        self._next_id += 1

        # Raw text → shaped ONLY now, at the moment it becomes static display.
        self.tree.insert(
            "",
            "end",
            values=(fa(notes_raw), fa(category_raw), fa(name), record_id),
        )
        self.status_var.set(fa(f"رکورد شماره {record_id} ثبت شد."))
        self.clear_form(confirm=False)

    def delete_selected(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning(
                fa("هشدار"),
                fa("هیچ رکوردی انتخاب نشده است."),
                parent=self.root,
            )
            return
        if not messagebox.askyesno(
            fa("تأیید حذف"),
            fa(f"آیا از حذف {len(selected)} رکورد انتخاب‌شده مطمئن هستید؟"),
            parent=self.root,
        ):
            return
        for item in selected:
            self.tree.delete(item)
        self.status_var.set(fa("رکوردهای انتخاب‌شده حذف شدند."))

    def clear_form(self, confirm: bool = True) -> None:
        has_content = (
            self.name_var.get().strip()
            or self.category_var.get().strip()
            or self.notes_text.get("1.0", "end-1c").strip()
        )
        if confirm and has_content:
            if not messagebox.askyesno(
                fa("تأیید"),
                fa("فرم پاک شود؟ اطلاعات واردشده از بین می‌رود."),
                parent=self.root,
            ):
                return
        self.name_var.set("")
        self.category_var.set("")
        self.notes_text.delete("1.0", "end")
        self.status_var.set(fa("فرم پاک شد."))


# ---------------------------------------------------------------------------
# 5. Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    root = tk.Tk()
    PersianApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
