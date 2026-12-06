from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
BUILD.mkdir(parents=True, exist_ok=True)

size = 512
image = Image.new("RGBA", (size, size), "#0b1014")
draw = ImageDraw.Draw(image)

draw.rounded_rectangle((20, 20, 492, 492), radius=92, fill="#111920", outline="#26333d", width=8)

# Diamond chassis
cx = cy = 256
outer = [(cx, 92), (420, cy), (cx, 420), (92, cy)]
draw.polygon(outer, fill="#ff7a45")
inner = [(cx, 126), (382, cy), (cx, 386), (130, cy)]
draw.polygon(inner, fill="#0f151a")

# Circuit traces
trace = "#36c5b4"
draw.line((172, 236, 340, 236), fill=trace, width=18)
draw.line((256, 172, 256, 340), fill=trace, width=18)
draw.line((184, 188, 328, 328), fill="#6b7c8a", width=10)

for x, y, radius, color in [
    (172, 236, 17, "#e7eef4"),
    (340, 236, 17, "#e7eef4"),
    (256, 172, 17, "#e7eef4"),
    (256, 340, 17, "#e7eef4"),
    (184, 188, 11, "#ffb18f"),
    (328, 328, 11, "#ffb18f"),
]:
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)

draw.rounded_rectangle((190, 238, 322, 274), radius=10, fill="#111920")
draw.text((219, 242), "RS", fill="#e7eef4")

image.resize((256, 256), Image.Resampling.LANCZOS).save(BUILD / "icon.png")
image.save(
    BUILD / "icon.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(BUILD / "icon.ico")
