# Persian RTL Tkinter App (`persian_rtl_app`)

A complete cross-platform desktop app with full Persian (Farsi) right-to-left
layout: RTL form, RTL treeview table, Persian dialogs, and Vazirmatn font
loading with Tahoma / DejaVu Sans fallbacks.

## Setup

```bash
cd persian_rtl_app
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

> Linux only: make sure Tk is installed (`sudo apt install python3-tk`).

## Fonts (optional but recommended)

Download **Vazirmatn** from
https://github.com/rastikerdar/vazirmatn/releases and drop these two files
into `assets/fonts/`:

- `Vazirmatn-Regular.ttf`
- `Vazirmatn-Bold.ttf`

The app registers them at runtime (no admin needed). If missing, it falls
back to Tahoma, then DejaVu Sans.

## Run

```bash
python main.py
```

If `arabic_reshaper` / `python-bidi` are not installed, the app still runs —
Persian text renders unshaped and a warning is printed to stderr.

## How the RTL support works

| Concern | Approach |
|---|---|
| Static text (labels, buttons, headings, dialogs) | `fa(text)` = `arabic_reshaper.reshape` + `bidi.get_display` |
| Live text input (`ttk.Entry`, `tk.Text`) | Raw text + `justify="right"` — **never** shaped, so cursor/editing stay correct |
| Form layout | Labels in the right grid column (`sticky="e"`), inputs left (`sticky="ew"`) |
| Buttons | Primary ("ثبت") bottom-left, secondary to its right |
| Table | Columns declared `[notes, category, name, id]` so ID/Name sit on the far right; scrollbar on the left |
| Styling | Global `ttk.Style` ("clam" theme) with the Persian font on `TButton`, `TLabel`, `TEntry`, `Treeview`, headings |
