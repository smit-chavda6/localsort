"""Draw LocalSort's icon: a grease-pencil tick over a stack of prints.

Writes packaging/build/localsort.png (512 px) and localsort.ico (Windows).
"""

from pathlib import Path

from PIL import Image, ImageDraw

out = Path(__file__).resolve().parent / "build"
out.mkdir(parents=True, exist_ok=True)
S = 1024  # drawn large, scaled down for smoothness
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=210, fill=(48, 49, 50, 255))
# Two prints, the back one tilted.
back = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(back).rounded_rectangle((300, 250, 760, 640), radius=26, fill=(166, 165, 161, 255))
im.alpha_composite(back.rotate(9, center=(530, 445), resample=Image.BICUBIC))
d.rounded_rectangle((250, 330, 720, 730), radius=26, fill=(236, 235, 231, 255))
d.rounded_rectangle((285, 365, 685, 640), radius=10, fill=(38, 39, 40, 255))
d.polygon([(300, 625), (430, 470), (520, 565), (580, 505), (670, 625)], fill=(90, 92, 96, 255))
# The amber tick.
d.line([(470, 690), (590, 800), (840, 470)], fill=(237, 178, 75, 255), width=78, joint="curve")
for x, y in ((470, 690), (840, 470)):
    d.ellipse((x - 39, y - 39, x + 39, y + 39), fill=(237, 178, 75, 255))
icon = im.resize((512, 512), Image.LANCZOS)
icon.save(out / "localsort.png")
icon.save(out / "localsort.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("Icon written to", out)
