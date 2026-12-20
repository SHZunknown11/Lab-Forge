"""The Play Store carousel (phone and tablet) and the feature graphic.

Every screen in it is a real capture of LabForge (store/source/screens), taken with a made-up
student, the plain report format and the sheet in sheet.txt. Nothing on them is retouched.
`python store/source/carousel.py` writes store/play/.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import logo
from chrome import shoot

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "play"
FONTS = HERE.parents[1] / "apps/frontend/node_modules/@fontsource/atkinson-hyperlegible-next/files"


def pic(name: str) -> str:
    return (HERE / "screens" / f"{name}.png").as_uri()


def css(u: float) -> str:
    """`u` is the width of the slide in hundredths, so phone and tablet share one design."""
    face = "".join(
        f"@font-face{{font-family:A;font-weight:{w};src:url({(FONTS / f'atkinson-hyperlegible-next-latin-{w}-normal.woff2').as_uri()})}}"
        for w in (400, 700))
    return face + f"""
*{{box-sizing:border-box;margin:0}}
body{{position:relative;overflow:hidden;width:{100 * u}px;font-family:A;color:#252a31;background:#f3f5f8;-webkit-font-smoothing:antialiased}}
/* a notebook page: ruled lines, and the red margin running through every slide */
.ruled{{position:absolute;inset:0;background:repeating-linear-gradient(#0000 0 {5.2 * u}px,#c9d3ea {5.2 * u}px {5.4 * u}px)}}
.margin{{position:absolute;top:0;bottom:0;left:{6 * u}px;width:{.45 * u}px;background:#c32f38}}
.blue{{background:#1d3fc4;color:#fff}}
.blue .ruled{{background:repeating-linear-gradient(#0000 0 {5.2 * u}px,#ffffff1c {5.2 * u}px {5.4 * u}px)}}
.blue .margin{{background:#f0616a}}
.head{{position:absolute;left:{10.5 * u}px;right:{6 * u}px;top:{8 * u}px}}
h1{{font-size:{9.4 * u}px;line-height:1.1;letter-spacing:-.02em;font-weight:700;text-wrap:balance}}
h1 mark{{color:#252a31;background:linear-gradient(#0000 8%,#ffe45c 8% 94%,#0000 94%);padding:0 .14em;margin:0 -.1em;box-decoration-break:clone;-webkit-box-decoration-break:clone}}
.head p{{margin-top:{2.6 * u}px;font-size:{4.3 * u}px;line-height:1.35;color:#4b545f}}
.blue .head p{{color:#dfe6ff}}
.brand{{display:flex;align-items:center;gap:{2.4 * u}px;font-size:{5.4 * u}px;font-weight:700;margin-bottom:{4.4 * u}px}}
.brand svg{{width:{9.5 * u}px;height:{9.5 * u}px;border-radius:22%;box-shadow:0 0 0 {.3 * u}px #ffffff55}}
.device{{position:absolute;left:50%;transform:translateX(-50%);padding:{1.5 * u}px;border-radius:{8 * u}px;background:#14181e;box-shadow:0 {2 * u}px {6 * u}px #0f1a4040}}
.device img{{display:block;width:100%;border-radius:{6.6 * u}px}}
.tab{{border-radius:{4 * u}px}}
.tab img{{border-radius:{2.6 * u}px}}
.sheet{{position:absolute;background:#fff;box-shadow:0 {1.4 * u}px {4.5 * u}px #0b153a59}}
.sheet img{{display:block;width:100%}}
"""


def device(img: str, top: float, width: float, u: float, kind: str = "") -> str:
    return f'<div class="device {kind}" style="top:{top * u}px;width:{width * u}px"><img src="{pic(img)}"></div>'


def sheet(img: str, u: float, x: float, y: float, w: float, turn: float = 0, radius: float = 0) -> str:
    return (f'<div class="sheet" style="left:{x * u}px;top:{y * u}px;width:{w * u}px;transform:rotate({turn}deg);'
            f'border-radius:{radius * u}px;overflow:hidden"><img src="{pic(img)}"></div>')


def slide(title: str, sub: str, art: str, u: float, height: int, blue: bool = False, brand: bool = False) -> str:
    mark = f'<div class="brand">{logo.square()}LabForge</div>' if brand else ""
    return (f'<!doctype html><meta charset="utf-8"><style>{css(u)}</style><body class="{"blue" if blue else ""}" style="height:{height}px">'
            f'<div class="ruled"></div><div class="margin"></div>{art}<div class="head">{mark}<h1>{title}</h1><p>{sub}</p></div></body>')


def first(u: float, height: int) -> str:
    pages = sheet("page-5", u, 37, 73, 66, 5) + sheet("page-1", u, 9, 67, 73, -4)
    return slide('<span style="font-size:.9em">Experiment sheet in.<br><mark>Lab report out.</mark></span>',
                 "Aim, objectives, code, output and learning outcomes.", pages, u, height, True, True)


def phone() -> dict[str, str]:
    u, h = 10.8, 1920
    d = lambda img, top=47, w=80: device(img, top, w, u)  # noqa: E731
    return {
        "01-report": first(u, h),
        "02-sheet": slide("Add the sheet <mark>from your LMS</mark>", "PDF, Word, PowerPoint, text or a .zip of your project.", d("sheet"), u, h),
        "03-output": slide("Every program <mark>really runs</mark>", "The report shows what each program printed, plots included.",
                           sheet("out-2", u, 10.5, 50, 84, 0, 2) + sheet("out-3", u, 10.5, 101, 84, 0, 2), u, h),
        "04-explain": slide("Understand it <mark>before your viva</mark>", "Each program explained, with questions to practise.", d("explain"), u, h),
        "05-edit": slide("Change the code, <mark>run it again</mark>", "The new output replaces the old one.", d("review-run"), u, h),
        "06-download": slide("Download it as <mark>Word or PDF</mark>", "See every page before you hand it in.", d("download"), u, h),
        "07-saved": slide("Old reports stay <mark>on your phone</mark>", "Locked to your account, not kept on our server.",
                          d("history"), u, h, True),
    }


def tablet() -> dict[str, str]:
    u, h = 14.4, 2560
    d = lambda img: device(img, 47, 88, u, "tab")  # noqa: E731
    return {
        "01-report": first(u, h),
        "02-sheet": slide("Add the sheet <mark>from your LMS</mark>", "PDF, Word, PowerPoint, text or a .zip of your project.", d("tab-sheet"), u, h),
        "03-explain": slide("Understand it <mark>before your viva</mark>", "Each program explained, with questions to practise.", d("tab-explain"), u, h),
        "04-download": slide("Download it as <mark>Word or PDF</mark>", "Every program has run, and the plots are in the report.", d("tab-download"), u, h),
    }


def feature() -> str:
    u = 10.24
    return (f'<!doctype html><meta charset="utf-8"><style>{css(u)}</style><body class="blue" style="height:500px">'
            f'<div class="ruled"></div><div class="margin"></div>'
            + sheet("page-5", u, 76, 4, 30, 7) + sheet("page-1", u, 61, 6, 31, -5) +
            f'<div style="position:absolute;left:{10 * u}px;top:0;bottom:0;width:{50 * u}px;display:flex;flex-direction:column;justify-content:center">'
            f'<div class="brand" style="font-size:54px;gap:20px;margin-bottom:26px"><span style="width:86px;height:86px">'
            f'{logo.square().replace("<svg ", "<svg style=width:86px;height:86px ")}</span>LabForge</div>'
            f'<h1 style="font-size:46px;line-height:1.2">Experiment sheet in.<br><mark>Lab report out.</mark></h1></div></body>')


def main() -> None:
    jobs = [(html, OUT / "phone" / f"{n}.png", 1080, 1920) for n, html in phone().items()]
    jobs += [(html, OUT / "tablet" / f"{n}.png", 1440, 2560) for n, html in tablet().items()]
    jobs.append((feature(), OUT / "feature-graphic.png", 1024, 500))
    if len(sys.argv) > 1:
        jobs = [j for j in jobs if any(a in j[1].as_posix() for a in sys.argv[1:])]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda j: shoot(*j), jobs))
    print(len(jobs), "pictures written to", OUT)


if __name__ == "__main__":
    main()
