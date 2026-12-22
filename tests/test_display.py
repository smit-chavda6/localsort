"""Photos on screen look as good as they do on disk, whatever kind of file they are."""

import io
import threading

import numpy as np
import pytest
from PIL import Image, ImageCms, ImageDraw

from localsort import display


def _img(data):
    return Image.open(io.BytesIO(data[0] if isinstance(data, tuple) else data))


def _detailed(w, h):
    rng = np.random.default_rng(1)
    return Image.fromarray(rng.integers(0, 255, (h // 8, w // 8, 3), dtype=np.uint8)).resize((w, h), Image.NEAREST)


def test_photo_that_fits_is_sent_untouched(tmp_path):
    p = tmp_path / "a.jpg"
    _detailed(1600, 1000).save(p, quality=95)
    data, ctype = display.picture(p)
    assert data == p.read_bytes() and ctype == "image/jpeg"


def test_big_photo_is_scaled_for_the_window_and_complete_when_zooming(tmp_path):
    p = tmp_path / "a.jpg"
    _detailed(4000, 3000).save(p, quality=90)
    assert _img(display.picture(p)).size == (2560, 1920)
    assert display.picture(p, full=True)[0] == p.read_bytes()
    heavy = tmp_path / "a.tif"
    _detailed(4000, 3000).save(heavy)
    data, ctype = display.picture(heavy, full=True)
    assert _img(data).size == (4000, 3000) and ctype == "image/jpeg"


def test_thumbnail_sizes_fit_the_screen_and_never_enlarge(tmp_path):
    p, small = tmp_path / "a.jpg", tmp_path / "s.jpg"
    _detailed(4000, 3000).save(p)
    _detailed(200, 120).save(small)
    assert [display.snap(s) for s in (None, 1, 300, 801, 9999)] == [512, 256, 512, 1200, 1200]
    assert _img(display.thumbnail(p, 1200)).size == (1200, 900)
    assert _img(display.thumbnail(small, 1200)).size == (200, 120)


@pytest.mark.parametrize("orientation", [1, 2, 3, 4, 5, 6, 7, 8])
@pytest.mark.parametrize("ext", ["jpg", "png"])
def test_every_way_a_camera_can_be_held(tmp_path, orientation, ext):
    from PIL import ImageOps

    im = Image.new("RGB", (900, 600), "white")
    ImageDraw.Draw(im).rectangle((0, 0, 300, 200), fill="red")  # one corner marked
    exif = Image.Exif()
    exif[274] = orientation
    p = tmp_path / f"a.{ext}"
    im.save(p, exif=exif)
    want = np.asarray(ImageOps.exif_transpose(Image.open(p)).convert("RGB").resize((30, 30)), dtype=int)
    got = [_img(display.thumbnail(p, 512))]
    if ext == "png":  # JPEGs are sent as they are; the window turns them
        got.append(_img(display.picture(p)))
    for g in got:
        assert (g.width > g.height) == (orientation < 5)
        assert abs(np.asarray(g.convert("RGB").resize((30, 30)), dtype=int) - want).mean() < 6


def test_unusual_pictures(tmp_path):
    ramp = np.tile(np.linspace(0, 65535, 800, dtype=np.uint16), (600, 1))
    Image.fromarray(ramp).save(tmp_path / "16bit.png")
    clear = Image.new("RGBA", (800, 600), (0, 0, 255, 0))
    clear.save(tmp_path / "clear.png")
    Image.new("CMYK", (800, 600), (0, 255, 255, 0)).save(tmp_path / "cmyk.jpg")
    Image.new("P", (800, 600), 3).save(tmp_path / "a.gif")

    g = np.asarray(_img(display.thumbnail(tmp_path / "16bit.png", 512)).convert("L"), dtype=int)
    assert g[:, 0].mean() < 6 and abs(g[:, 256].mean() - 127) < 6 and g[:, -1].mean() > 249
    assert _img(display.picture(tmp_path / "16bit.png")).format == "JPEG"
    # See-through parts are white, not black.
    assert min(_img(display.thumbnail(tmp_path / "clear.png", 512)).getpixel((5, 5))) > 250
    r, gr, b = _img(display.picture(tmp_path / "cmyk.jpg")).getpixel((5, 5))
    assert r > 180 and gr < 90 and b < 90
    assert _img(display.thumbnail(tmp_path / "a.gif", 512)).size == (512, 384)


def test_colours_are_converted_from_the_photos_own_profile(tmp_path):
    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    p = tmp_path / "a.png"
    Image.new("RGB", (900, 900), (200, 40, 90)).save(p, icc_profile=lab.tobytes())
    r, g, b = _img(display.thumbnail(p, 256)).getpixel((9, 9))
    assert abs(r - 200) < 5 and abs(g - 40) < 5 and abs(b - 90) < 5
    Image.new("RGB", (900, 900), (200, 40, 90)).save(p, icc_profile=b"not a profile")
    assert abs(_img(display.thumbnail(p, 256)).getpixel((9, 9))[0] - 200) < 5


def test_faces_are_square_and_stay_inside_the_photo(tmp_path):
    p = tmp_path / "a.jpg"
    _detailed(3000, 2000).save(p)
    assert _img(display.face(p, (0.4, 0.3, 0.2, 0.3))).size == (480, 480)
    corner = _img(display.face(p, (0.0, 0.0, 0.1, 0.15)))
    assert abs(corner.width - corner.height) <= 1


def test_cache_is_bounded_and_safe_between_requests():
    c = display.Cache(limit=1000)
    errors = []

    def hammer(n):
        try:
            for i in range(3000):
                c.put((n * i % 50,), b"x" * 90)
                c.get((i % 50,))
        except Exception as e:
            errors.append(e)

    ts = [threading.Thread(target=hammer, args=(n,)) for n in range(1, 9)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert not errors and c._size == sum(map(len, c._items.values())) <= 1000
