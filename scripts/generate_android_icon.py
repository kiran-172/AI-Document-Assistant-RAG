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

# Remove only the near-white logo canvas, then crop to the actual KiranAI mark.
pixels = logo.load()
for y in range(logo.height):
    for x in range(logo.width):
        r, g, b, a = pixels[x, y]
        if a and r >= 242 and g >= 242 and b >= 242:
            pixels[x, y] = (r, g, b, 0)

bbox = logo.getchannel("A").getbbox()
if not bbox:
    raise SystemExit("Could not isolate the KiranAI logo from its white canvas.")
mark = logo.crop(bbox)

# Preserve the original artwork and colours. Leave enough margin for Android's
# circular/squircle mask, while making the mark visibly larger than the old icon.
canvas_size = 512
mark.thumbnail((386, 386), Image.Resampling.LANCZOS)

foreground = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
foreground.alpha_composite(
    mark,
    ((canvas_size - mark.width) // 2, (canvas_size - mark.height) // 2),
)

legacy = Image.new("RGBA", (canvas_size, canvas_size), (255, 255, 255, 255))
legacy.alpha_composite(
    mark,
    ((canvas_size - mark.width) // 2, (canvas_size - mark.height) // 2),
)

# Adaptive icon foreground and a white adaptive background.
drawable_nodpi = RES / "drawable-nodpi"
mipmap_anydpi = RES / "mipmap-anydpi-v26"
drawable_nodpi.mkdir(parents=True, exist_ok=True)
mipmap_anydpi.mkdir(parents=True, exist_ok=True)

foreground.save(drawable_nodpi / "kiranai_launcher_logo.png", optimize=True)

adaptive = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@android:color/white"/>
    <foreground android:drawable="@drawable/kiranai_launcher_logo"/>
</adaptive-icon>
"""
for filename in ("ic_launcher.xml", "ic_launcher_round.xml"):
    (mipmap_anydpi / filename).write_text(adaptive, encoding="utf-8")

# Also replace every legacy density-specific launcher icon. These files take
# precedence over mipmap-nodpi on many devices and were the source of stale icons.
density_sizes = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}
for folder, size in density_sizes.items():
    target = RES / folder
    target.mkdir(parents=True, exist_ok=True)
    icon = legacy.resize((size, size), Image.Resampling.LANCZOS)
    icon.save(target / "ic_launcher.png", optimize=True)
    icon.save(target / "ic_launcher_round.png", optimize=True)

# Keep nodpi fallbacks consistent too.
mipmap_nodpi = RES / "mipmap-nodpi"
mipmap_nodpi.mkdir(parents=True, exist_ok=True)
legacy.save(mipmap_nodpi / "ic_launcher.png", optimize=True)
legacy.save(mipmap_nodpi / "ic_launcher_round.png", optimize=True)

print(f"Generated centred KiranAI launcher icons for adaptive and all density variants from {SOURCE}")
