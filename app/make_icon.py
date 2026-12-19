"""Draws app/dartcounter.ico (needs: pip install pillow). Only needed to change the icon."""
import os
from PIL import Image, ImageDraw

S = 1024
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)


def disc(r, fill):
    d.ellipse((S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r), fill=fill)


def wedges(r, a, b):
    for k in range(10):      # 10 wide wedges: 20 would be a blur at icon size
        s = k * 36 - 108
        d.pieslice((S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r), s, s + 36, fill=a if k % 2 else b)


disc(505, "#0a0e14")
wedges(470, "#1f9d55", "#c8372d")
wedges(390, "#e9dfc6", "#1b1f26")
wedges(270, "#1f9d55", "#c8372d")
wedges(200, "#e9dfc6", "#1b1f26")
disc(105, "#1f9d55")
disc(58, "#c8372d")
im.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dartcounter.ico"),
        sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])