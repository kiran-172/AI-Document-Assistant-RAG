from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "frontend" / "assets" / "kiranai-logo.png"
RES = ROOT / "android" / "app" / "src" / "main" / "res"

if not SOURCE.is_file():
    raise SystemExit(f"Missing KiranAI logo: {SOURCE}")

logo = Image.open(SOURCE).convert("RGBA")
# Android adaptive-icon foreground uses a 108dp canvas with a 66dp safe zone.
for density, px in {"mdpi":48,"hdpi":72,"xhdpi":96,"xxhdpi":144,"xxxhdpi":192}.items():
    folder = RES / f"mipmap-{density}"
    folder.mkdir(parents=True, exist_ok=True)

    # Legacy launcher icon: preserve transparency and fit inside a square.
    legacy = Image.new("RGBA", (px, px), (0,0,0,0))
    fitted = logo.copy()
    fitted.thumbnail((round(px*.82), round(px*.82)), Image.Resampling.LANCZOS)
    legacy.alpha_composite(fitted, ((px-fitted.width)//2, (px-fitted.height)//2))
    legacy.save(folder / "ic_launcher.png")
    legacy.save(folder / "ic_launcher_round.png")

    # Adaptive foreground canvas is 108dp at each density.
    canvas_px = round(px * 2.25)
    safe_px = round(px * 1.375)
    foreground = Image.new("RGBA", (canvas_px, canvas_px), (0,0,0,0))
    mark = logo.copy()
    mark.thumbnail((safe_px, safe_px), Image.Resampling.LANCZOS)
    foreground.alpha_composite(mark, ((canvas_px-mark.width)//2, (canvas_px-mark.height)//2))
    foreground.save(folder / "ic_launcher_foreground.png")

print("Generated Android launcher icons from frontend/assets/kiranai-logo.png")
