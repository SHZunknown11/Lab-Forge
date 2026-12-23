"""Screenshots of local HTML with headless Chrome, exact to the pixel."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PLACES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    *(shutil.which(n) or "" for n in ("google-chrome", "chromium", "chrome")),
]


def shoot(html: str, out: Path, width: int, height: int, transparent: bool = False) -> None:
    chrome = next((p for p in PLACES if p and Path(p).exists()), None)
    if not chrome:
        raise SystemExit("Chrome not found: set CHROME_PATH")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        shot = Path(tmp) / "shot.png"
        # Chrome won't make a window narrower than about 500 px: shoot wider, then crop.
        w, h = max(width, 600), max(height, 600)
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        f"--user-data-dir={tmp}/profile", f"--window-size={w},{h}", "--virtual-time-budget=4000",
                        *(["--default-background-color=00000000"] if transparent else []),
                        f"--screenshot={shot}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
        from PIL import Image

        im = Image.open(shot).crop((0, 0, width, height))
        im = im.convert("RGBA" if transparent else "RGB")
        out.parent.mkdir(parents=True, exist_ok=True)
        im.save(out, optimize=True)
