"""The LabForge logo: a lab flask ruled like a notebook page, its liquid the highlighted output.

Drawn once, on Android's 108-unit adaptive-icon grid (everything that matters is inside the
66-unit safe circle), and used for every icon the website, the app and the Play Store need.
`python store/source/icons.py` writes them all.
"""

INK, PAPER, MARGIN, HIGHLIGHT = "#1d3fc4", "#ffffff", "#c32f38", "#ffe45c"

BODY = "M48 32.5V45.6L34.4 70.1C31.9 74.6 35.1 79.5 40 79.5H68C72.9 79.5 76.1 74.6 73.6 70.1L60 45.6V32.5Z"


def flask(detail: bool = True, uid: str = "f") -> str:
    """The flask itself. Without `detail` (tiny sizes) the written lines are left out."""
    lines = (f'<path d="M51.4 66.6H64.4M51.4 72.8H60" stroke="{INK}" stroke-width="2.9" stroke-linecap="round"/>'
             if detail else "")
    margin = (f'<path d="M46.2 40V82" stroke="{MARGIN}" stroke-width="{2.5 if detail else 3.4}" clip-path="url(#{uid})"/>')
    return (f'<defs><clipPath id="{uid}"><path d="{BODY}"/></clipPath></defs>'
            f'<path d="{BODY}" fill="{PAPER}"/>'
            f'<rect x="43.6" y="27.5" width="20.8" height="6.6" rx="3.3" fill="{PAPER}"/>'
            f'<rect x="20" y="60.5" width="70" height="30" fill="{HIGHLIGHT}" clip-path="url(#{uid})"/>'
            f'{margin}{lines}')


def svg(inner: str, box: str, size: int | None = None) -> str:
    wh = f' width="{size}" height="{size}"' if size else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}"{wh}>{inner}</svg>'


def foreground(size: int | None = None) -> str:
    return svg(flask(), "0 0 108 108", size)


def square(size: int | None = None) -> str:
    """Full-bleed square: the Play Store, iOS and launchers round the corners themselves."""
    return svg(f'<rect x="18" y="18" width="72" height="72" fill="{INK}"/>{flask()}', "18 18 72 72", size)


def maskable(size: int | None = None) -> str:
    """Web maskable icon: the flask stays inside the middle 80% whatever shape is cut."""
    return svg(f'<rect x="14" y="14" width="80" height="80" fill="{INK}"/>{flask()}', "14 14 80 80", size)


def tile(size: int | None = None, detail: bool = True, uid: str = "f") -> str:
    """Rounded tile with clear corners, for where nothing rounds it for us. Small ones are cropped closer."""
    x, w = (18, 72) if detail else (23, 62)
    return svg(f'<rect x="{x}" y="{x}" width="{w}" height="{w}" rx="{w * 0.22:.1f}" fill="{INK}"/>{flask(detail, uid)}',
               f"{x} {x} {w} {w}", size)
