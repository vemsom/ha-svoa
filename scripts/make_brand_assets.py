"""Rita brand-ikoner (icon.png/logo.png) för integrationen."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "custom_components" / "svoa" / "brand"
OUT.mkdir(parents=True, exist_ok=True)

BG = (21, 101, 192, 255)  # #1565C0
FG = (255, 255, 255, 255)


def draw_bin(draw: ImageDraw.ImageDraw, size: int, offset_y: int = 0, scale: float = 1.0) -> None:
    def box(x0: float, y0: float, x1: float, y1: float, r: int) -> tuple[float, float, float, float]:
        cx, cy = size / 2, size / 2 + offset_y
        return (
            cx + (x0 - size / 2) * scale,
            cy + (y0 - size / 2) * scale,
            cx + (x1 - size / 2) * scale,
            cy + (y1 - size / 2) * scale,
        )

    # lock/handtag
    draw.rounded_rectangle(box(112, 66, 144, 88, 8), radius=max(2, int(8 * scale)), fill=FG)
    # lock
    draw.rounded_rectangle(box(74, 86, 182, 106, 8), radius=max(2, int(8 * scale)), fill=FG)
    # kropp
    draw.rounded_rectangle(box(86, 110, 170, 202, 12), radius=max(3, int(12 * scale)), fill=FG)
    # räfflor
    for x0 in (112, 128, 144):
        draw.rounded_rectangle(
            box(x0 - 4, 126, x0 + 4, 186, 4), radius=max(1, int(4 * scale)), fill=BG
        )


def make_icon(path: Path, size: int, rounded: bool) -> None:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if rounded:
        draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.22), fill=BG)
    else:
        draw.ellipse((0, 0, size - 1, size - 1), fill=BG)
    draw_bin(draw, size, scale=0.92)
    img.save(path)
    print(f"skrev {path} ({size}x{size})")


make_icon(OUT / "icon.png", 256, rounded=True)
make_icon(OUT / "logo.png", 512, rounded=False)
