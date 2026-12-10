from pathlib import Path
import subprocess
import sys

try:
    from PIL import Image
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow"])
    from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "frontend" / "assets" / "kiranai-logo.png"
RES = ROOT / "android" / "app" / "src" / "main" / "res"

if not SOURCE.is_file():
    raise SystemExit(f"KiranAI source logo not found: {SOURCE}")

logo = Image.open(SOURCE).convert("RGBA")
pixels = logo.load()

# The supplied frontend logo has a white rounded-square canvas. Make that
# canvas transparent so Android can display the actual KiranAI mark larger.
for y in range(logo.height):
    for x in range(logo.width):
        r, g, b, a = pixels[x, y]
        if r >= 242 and g >= 242 and b >= 242:
            pixels[x, y] = (r, g, b, 0)

alpha = logo.getchannel("A")
bbox = alpha.getbbox()
if not bbox:
    raise SystemExit("Could not isolate the KiranAI logo from its background.")
mark = logo.crop(bbox)

# Adaptive icons use a centred safe area. Keep the enlarged mark inside it
# to avoid clipping under circular, squircle, and rounded-square launchers.
canvas_size = 512
mark.thumbnail((374, 340), Image.Resampling.LANCZOS)
foreground = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
foreground.alpha_composite(
    mark,
    ((canvas_size - mark.width) // 2, (canvas_size - mark.height) // 2),
)

# Legacy launcher resources: white background, larger centred logo.
legacy = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 255))
legacy.alpha_composite(
    mark,
    ((canvas_size - mark.width) // 2, (canvas_size - mark.height) // 2),
)

(RES / "drawable-nodpi").mkdir(parents=True, exist_ok=True)
(RES / "mipmap-nodpi").mkdir(parents=True, exist_ok=True)
(RES / "mipmap-anydpi-v26").mkdir(parents=True, exist_ok=True)

foreground.save(RES / "drawable-nodpi" / "kiranai_launcher_logo.png", optimize=True)
legacy.save(RES / "mipmap-nodpi" / "ic_launcher.png", optimize=True)
legacy.save(RES / "mipmap-nodpi" / "ic_launcher_round.png", optimize=True)

adaptive = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@android:color/white"/>
    <foreground android:drawable="@drawable/kiranai_launcher_logo"/>
</adaptive-icon>
"""
for filename in ("ic_launcher.xml", "ic_launcher_round.xml"):
    (RES / "mipmap-anydpi-v26" / filename).write_text(adaptive, encoding="utf-8")

print(f"Generated enlarged adaptive and legacy KiranAI launcher icons from {SOURCE}")
