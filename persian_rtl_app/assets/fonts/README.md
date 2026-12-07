# Fonts

Drop the Vazirmatn font files here:

- `Vazirmatn-Regular.ttf`
- `Vazirmatn-Bold.ttf`

Download them from the official repository:
https://github.com/rastikerdar/vazirmatn/releases

The app registers these at runtime (no admin rights needed):

- **Windows** — loaded for the process via `AddFontResourceExW` (ctypes).
- **Linux** — copied to `~/.local/share/fonts/` and `fc-cache` is refreshed.
- **macOS** — copied to `~/Library/Fonts/`.

If the files are missing, the app falls back to Tahoma, then DejaVu Sans.
