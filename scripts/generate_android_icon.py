from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
source = root / "frontend" / "assets" / "kiranai-logo.png"
if not source.is_file():
    raise SystemExit(f"KiranAI logo not found: {source}")

res = root / "android" / "app" / "src" / "main" / "res"
for folder, name in [
    ("drawable-nodpi", "kiranai_launcher_logo.png"),
    ("mipmap-nodpi", "ic_launcher.png"),
    ("mipmap-nodpi", "ic_launcher_round.png"),
]:
    target_dir = res / folder
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target_dir / name)

adaptive = '''<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background_solid"/>
    <foreground android:drawable="@drawable/kiranai_launcher_logo"/>
</adaptive-icon>
'''
for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
    target = res / "mipmap-anydpi-v26" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(adaptive, encoding="utf-8")

print("Android launcher icons generated from frontend/assets/kiranai-logo.png")
