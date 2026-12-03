"""Generate every brand asset from one geometry so they never drift apart.

Run from frontend/:  python scripts/make_brand_assets.py
Writes SVGs to public/brand/, plus public/favicon.svg and PNG app icons (needs Pillow).

The mark ("the gateway"): a heritage arch — the institution, made welcoming — with a road
leading through it to a four-point gold star (the benefit you are entitled to). Fine line art on a
rounded maroon tile, drawn on a 64 grid. Same geometry as src/components/Logo.tsx (MARK).
Change NAME / colours here and in src/brand.ts together.
"""
from __future__ import annotations

import math
from pathlib import Path

NAME = "Sahaj"
MAROON = "#7A1F2E"
CREAM = "#F6ECDC"
GOLD = "#D4A24C"       # star on maroon
GOLD_DEEP = "#B8862F"  # star on white
INK = "#18181B"
WHITE = "#FFFFFF"

ROOT = Path(__file__).resolve().parent.parent / "public"
BRAND = ROOT / "brand"

MARK = {
    "outer": "M16 52V30A16 16 0 0 1 48 30V52",
    "inner": "M22 52V30A10 10 0 0 1 42 30V52",
    "voussoirs": "M23.34 25L18.14 22M27 21.34L24 16.14M32 20V14M37 21.34L40 16.14M40.66 25L45.86 22",
    "ground": "M10 52H54",
    "path": "M24.5 52L30.8 35.5M39.5 52L33.2 35.5",
    "steps": "M32 49.5V46M32 42.6V40.2M32 37.8V36.8",
    "star": "M32 21.8L32.92 26.08L37.2 27L32.92 27.92L32 32.2L31.08 27.92L26.8 27L31.08 26.08Z",
}
TILE_RX = 15


def glyph(line: str, star: str, small: bool = False) -> str:
    w, fine = (3.6, 3.6) if small else (2.6, 1.7)
    parts = [("outer", w), ("ground", w), ("path", fine)]
    if not small:
        parts += [("inner", fine), ("voussoirs", fine), ("steps", fine)]
    body = "".join(f'<path d="{MARK[k]}" stroke-width="{sw}"/>' for k, sw in parts)
    star_tf = ' transform="translate(32 27) scale(1.5) translate(-32 -27)"' if small else ""
    return (
        f'<g fill="none" stroke="{line}" stroke-linecap="round" stroke-linejoin="round">{body}</g>'
        f'<path d="{MARK["star"]}" fill="{star}"{star_tf}/>'
    )


def tile(fill: str = MAROON) -> str:
    return f'<rect width="64" height="64" rx="{TILE_RX}" fill="{fill}"/>'


def svg(w: float, h: float, body: str, title: str, vb: str | None = None) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{vb or f"0 0 {w} {h}"}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def mark(variant: str = "tile", small: bool = False) -> str:
    return {
        "tile": tile() + glyph(CREAM, GOLD, small),
        "light": tile(WHITE) + glyph(MAROON, GOLD_DEEP, small),
        "knockout": glyph(MAROON, GOLD_DEEP, small),
        "mono-dark": glyph(INK, INK, small),
        "mono-light": glyph(WHITE, WHITE, small),
    }[variant]


WORD_STYLE = "font-family:Inter,'Segoe UI',system-ui,sans-serif;font-weight:700;letter-spacing:-0.02em"


def horizontal(text_fill: str, variant: str = "tile") -> str:
    # 64-unit mark + 20 gap + wordmark (rendered at 64 units high, displayed at 32px).
    w = 64 + 20 + len(NAME) * 26.4
    body = mark(variant) + f'<text x="84" y="45" font-size="42" fill="{text_fill}" style="{WORD_STYLE}">{NAME}</text>'
    return svg(round(w / 2, 1), 32, body, NAME, vb=f"0 0 {round(w, 1)} 64")


def stacked(text_fill: str) -> str:
    w = 120
    body = (
        f'<g transform="translate({(w - 64) / 2} 0)">' + mark() + "</g>"
        + f'<text x="{w / 2}" y="98" font-size="26" text-anchor="middle" fill="{text_fill}" style="{WORD_STYLE}">{NAME}</text>'
    )
    return svg(w, 108, body, NAME)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT.parent))


def main() -> None:
    m = lambda v, small=False: svg(64, 64, mark(v, small), NAME)  # noqa: E731
    write(BRAND / "logo-mark.svg", m("tile"))
    write(BRAND / "logo-mark-light.svg", m("light"))
    write(BRAND / "logo-mark-knockout.svg", m("knockout"))
    write(BRAND / "logo-mark-mono-dark.svg", m("mono-dark"))
    write(BRAND / "logo-mark-mono-light.svg", m("mono-light"))
    write(BRAND / "logo-mark-small.svg", m("tile", small=True))
    write(BRAND / "logo-horizontal.svg", horizontal(INK))
    write(BRAND / "logo-horizontal-on-dark.svg", horizontal(WHITE, "light"))
    write(BRAND / "logo-horizontal-mono.svg", horizontal(INK, "mono-dark"))
    write(BRAND / "logo-stacked.svg", stacked(INK))
    write(ROOT / "favicon.svg", svg(32, 32, mark("tile", small=True), NAME, vb="0 0 64 64"))
    old = BRAND / "logo-mark-on-dark.svg"  # replaced by logo-mark-light.svg
    if old.exists():
        old.unlink()
    pngs()


def pngs() -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:  # pragma: no cover
        print("Pillow not installed: skipped PNG icons")
        return

    def render(size: int, pad: float, rounded: bool) -> Image.Image:
        ss = 8
        S = size * ss
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if rounded:
            d.rounded_rectangle([0, 0, S - 1, S - 1], radius=S * TILE_RX / 64, fill=MAROON)
        else:
            d.rectangle([0, 0, S, S], fill=MAROON)
        k = (S - 2 * pad * S) / 64
        o = pad * S
        P = lambda x, y: (o + x * k, o + y * k)  # noqa: E731
        small = size < 64

        def line(pts, w):
            px = [P(*p) for p in pts]
            d.line(px, fill=CREAM, width=round(w * k), joint="curve")
            for x, y in (px[0], px[-1]):
                r = w * k / 2
                d.ellipse([x - r, y - r, x + r, y + r], fill=CREAM)

        def arch(r, w):
            cx, cy = P(32, 30)
            rr = r * k
            d.arc([cx - rr - w * k / 2, cy - rr - w * k / 2, cx + rr + w * k / 2, cy + rr + w * k / 2], 180, 360, fill=CREAM, width=round(w * k))
            line([(32 - r, 30), (32 - r, 52)], w)
            line([(32 + r, 30), (32 + r, 52)], w)

        w, fine = (3.6, 3.6) if small else (2.6, 1.7)
        arch(16, w)
        line([(10, 52), (54, 52)], w)
        line([(24.5, 52), (30.8, 35.5)], fine)
        line([(39.5, 52), (33.2, 35.5)], fine)
        if not small:
            arch(10, fine)
            for th in (150, 120, 90, 60, 30):
                t = math.radians(th)
                line([(32 + 10 * math.cos(t), 30 - 10 * math.sin(t)), (32 + 16 * math.cos(t), 30 - 16 * math.sin(t))], fine)
            for a, b in ((49.5, 46), (42.6, 40.2), (37.8, 36.8)):
                line([(32, a), (32, b)], fine)
        R, r = (5.2, 1.3)
        pts = []
        for i in range(8):
            ang = math.radians(-90 + 45 * i)
            rr = R if i % 2 == 0 else r
            pts.append(P(32 + rr * math.cos(ang), 27 + rr * math.sin(ang)))
        d.polygon(pts, fill=GOLD)
        return img.resize((size, size), Image.LANCZOS)

    for size, name, pad, rounded in ((180, "apple-touch-icon.png", 0.1, False), (192, "icon-192.png", 0.0, True),
                                     (512, "icon-512.png", 0.0, True), (512, "icon-maskable-512.png", 0.14, False)):
        render(size, pad, rounded).save(ROOT / name)
        print("wrote", f"public/{name}")


if __name__ == "__main__":
    main()
