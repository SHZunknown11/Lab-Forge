"""Write every LabForge icon from the one drawing in logo.py (needs Chrome and Pillow)."""
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

import logo
from chrome import shoot

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/frontend/public"
RES = ROOT / "apps/android/app/src/main/res"
DENSITY = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
BIG = 1536

# name: (drawing, see-through corners)
MASTERS = {
    "foreground": (logo.foreground(BIG), True),
    "square": (logo.square(BIG), False),
    "maskable": (logo.maskable(BIG), False),
    "tile": (logo.tile(BIG), True),
}


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        def draw(name: str) -> Image.Image:
            art, clear = MASTERS[name]
            out = Path(tmp) / f"{name}.png"
            shoot(f'<body style="margin:0">{art}</body>', out, BIG, BIG, clear)
            return Image.open(out).copy()

        with ThreadPoolExecutor(len(MASTERS)) as pool:
            big = dict(zip(MASTERS, pool.map(draw, MASTERS)))

    def save(name: str, size: int, out: Path, mode: str | None = None) -> None:
        im = big[name].resize((size, size), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        (im.convert(mode) if mode else im).save(out, optimize=True)
        print(out.relative_to(ROOT).as_posix(), size)

    save("square", 512, ROOT / "store/play/icon-512.png", "RGBA")  # Play asks for a 32-bit PNG
    save("tile", 192, WEB / "icon-192.png")
    save("tile", 512, WEB / "icon-512.png")
    save("maskable", 512, WEB / "icon-maskable-512.png")
    save("square", 180, WEB / "apple-touch-icon.png")
    for name, scale in DENSITY.items():
        save("foreground", int(108 * scale), RES / f"mipmap-{name}/ic_launcher_foreground.png")
        save("tile", int(48 * scale), RES / f"mipmap-{name}/ic_launcher.png")
    save("tile", 480, RES / "drawable-xxhdpi/splash.png")  # 160dp
    (WEB / "favicon.svg").write_text(logo.tile(detail=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
