"""Draw the existing sidebar glyph at Windows icon resolutions."""
from pathlib import Path

from PIL import Image, ImageDraw


def create_icon(target: Path) -> None:
    """Render the three-bar DataRefine mark."""
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 255, 255), 72, "#5454df")
    for x, height in zip((56, 112, 168), (72, 144, 104), strict=True):
        draw.rounded_rectangle((x, 200 - height, x + 32, 200), 15, "white")
    image.save(target, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])
