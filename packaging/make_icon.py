"""Draw LocalSort's icon: three stacked folders in the app's colours.

Writes packaging/build/localsort.png (512 px) and localsort.ico (Windows).
"""

from pathlib import Path

from PIL import Image, ImageDraw

out = Path(__file__).resolve().parent / "build"
out.mkdir(parents=True, exist_ok=True)
S = 1024  # drawn large, scaled down for smoothness
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=210, fill=(255, 255, 255, 255))
# Three folders, the same as in the app: (left, top, colour), back to front.
RIGHT, GAP = 850, 22
for left, top, color in ((370, 200, "#2b7a39"), (270, 370, "#0b70b0"), (174, 540, "#c2385a")):
    def folder(grow, fill):
        tab, step = left + 230, 72
        d.rounded_rectangle((left - grow, top - grow, tab + grow, top + 200), radius=28, fill=fill)
        d.polygon([(tab - 40, top - grow), (tab + grow * 0.6, top - grow), (tab + step + grow * 0.6, top + step - grow),
                   (tab + step, top + 200), (tab - 40, top + 200)], fill=fill)
        d.rounded_rectangle((left - grow, top + step - grow, RIGHT + grow, 830 + grow), radius=28, fill=fill)
    folder(GAP, (255, 255, 255, 255))
    folder(0, color)
icon = im.resize((512, 512), Image.LANCZOS)
icon.save(out / "localsort.png")
icon.save(out / "localsort.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("Icon written to", out)
