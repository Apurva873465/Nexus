"""Generate the Nexus application icon set (PNG + ICO) for the Tauri bundle.

Run with the project virtualenv:

    .venv/Scripts/python.exe src-tauri/icons/generate_icons.py

The design is a white "N" node mark on an indigo->cyan gradient rounded square.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SIZE = 1024

TOP = (109, 92, 255)  # indigo
BOTTOM = (34, 211, 238)  # cyan
FG = (255, 255, 255, 255)


def _gradient(size: int) -> Image.Image:
    grad = Image.new("RGB", (1, size))
    px = grad.load()
    for y in range(size):
        t = y / (size - 1)
        px[0, y] = tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
    return grad.resize((size, size))


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=radius, fill=255
    )
    return mask


def _base() -> Image.Image:
    grad = _gradient(SIZE).convert("RGBA")
    base = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    base.paste(grad, (0, 0), _rounded_mask(SIZE, int(SIZE * 0.22)))
    return base


def _draw_n(img: Image.Image) -> Image.Image:
    d = ImageDraw.Draw(img)
    width = int(SIZE * 0.115)
    r = width // 2
    left, right = int(SIZE * 0.31), int(SIZE * 0.69)
    top, bottom = int(SIZE * 0.28), int(SIZE * 0.72)

    d.line([(left, top), (left, bottom)], fill=FG, width=width)   # left stem
    d.line([(right, top), (right, bottom)], fill=FG, width=width)  # right stem
    d.line([(left, top), (right, bottom)], fill=FG, width=width)   # diagonal

    for x, y in ((left, top), (left, bottom), (right, top), (right, bottom)):
        d.ellipse((x - r, y - r, x + r, y + r), fill=FG)
    return img


def main() -> None:
    master = _draw_n(_base())
    master.save(HERE / "icon.png")

    for name, size in {
        "32x32.png": 32,
        "128x128.png": 128,
        "128x128@2x.png": 256,
    }.items():
        master.resize((size, size), Image.LANCZOS).save(HERE / name)

    master.save(
        HERE / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Icons written to {HERE}")


if __name__ == "__main__":
    main()
