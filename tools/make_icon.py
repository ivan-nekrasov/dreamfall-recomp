#!/usr/bin/env python3
"""The application's icon, drawn from the player's own game: make_icon.py <original> <out.icns>

startup.pak holds the main menu: a pencil drawing of a sleeping girl (barely visible in the game), a ring of runes and
the title. Large sizes show the drawing in the ring, 16 and 32 points the D of the title. No art is kept in this repository."""
import io, re, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

FULL, SIDE = 2048, 1648  # the canvas, and the rounded square on it (824 of 1024, as macOS draws them)
OFF = (FULL - SIDE) // 2


def textures(pak):
    """The first texture of each size wanted."""
    data, found = pak.read_bytes(), {}
    for m in re.finditer(rb'DDS \x7c\0\0\0', data):
        h, w = struct.unpack_from('<II', data, m.start() + 12)
        if (w, h) in ((2048, 512), (2048, 1024), (1024, 1024)) and (w, h) not in found:
            found[w, h] = Image.open(io.BytesIO(data[m.start():m.start() + 128 + w * h * 4])).convert('RGBA')
    return found[2048, 512], found[2048, 1024].convert('RGB'), found[1024, 1024]


def grey(values, size=SIDE):
    return np.asarray(Image.fromarray(np.clip(values, 0, 255).astype('uint8')).resize((size, size), Image.LANCZOS)).astype(float)


def rounded():
    r = SIDE * 0.25
    p = np.clip(r - np.minimum(np.arange(SIDE) + .5, SIDE - np.arange(SIDE) - .5), 0, None) / r
    return Image.fromarray((np.clip((1 - (p[None] ** 2.5 + p[:, None] ** 2.5) ** .4) * r + .5, 0, 1) * 255).astype('uint8'))


def ground(menu, zoom, cy, lines):
    """The middle of the menu's picture in the title's violet, its pencil lines `lines` times as strong."""
    r = int(1024 / zoom)
    x, y = 1024 - r // 2, int(cy * 1024 - r / 2)
    tone = menu.crop((x, y, x + r, y + r)).convert('L')
    soft = np.asarray(tone.filter(ImageFilter.GaussianBlur(14))).astype(float)
    line = (grey(np.clip(np.asarray(tone) - soft, -20, 60) * 4 + 80) - 80) / 255
    soft = grey(soft * 2) / 255
    d = (np.arange(SIDE) / SIDE - .5) ** 2
    t = (np.clip(np.sqrt(d[None] + d[:, None]) / .68, 0, 1) ** 1.25)[..., None]
    c = (np.array([104, 92, 214.]) * (1 - t) + np.array([20, 14, 58.]) * t) * (.72 + .75 * soft[..., None])
    c += np.clip(line, 0, 1)[..., None] * np.array([215, 205, 255.]) * lines + np.clip(line, -1, 0)[..., None] * 60
    return Image.fromarray(np.clip(c, 0, 255).astype('uint8'))


def put(picture, layer, size, blur, gain):
    """`layer` in the middle, with a glow."""
    k = size / max(layer.size)
    layer = layer.resize((round(layer.width * k), round(layer.height * k)), Image.LANCZOS)
    full = Image.new('RGBA', (SIDE, SIDE))
    full.paste(layer, ((SIDE - layer.width) // 2, (SIDE - layer.height) // 2))
    light = Image.composite(full.convert('RGB'), Image.new('RGB', full.size), full.getchannel('A'))
    glow = ImageEnhance.Brightness(light.filter(ImageFilter.GaussianBlur(blur))).enhance(gain)
    picture = ImageChops.screen(picture, glow).convert('RGBA')
    picture.alpha_composite(full)
    return picture.convert('RGB')


def runes(ring):
    a = np.asarray(ring).astype(float)
    out = np.zeros(a.shape, 'uint8')
    out[..., :3] = (226, 214, 255)
    out[..., 3] = np.clip(a[..., :3].max(2) * a[..., 3] / 255 * 2.4, 0, 255)
    return Image.fromarray(out)


def first_letter(title):
    a = np.asarray(title)[..., 3]
    used = np.where((a > 60).any(0))[0]
    end = next(x for x in range(used[0], title.width) if not (a[:, x] > 60).any())
    rows = np.where((a[:, used[0]:end] > 20).any(1))[0]
    return title.crop((used[0] - 10, rows.min() - 10, end + 10, rows.max() + 12))


def finish(picture):
    mask = rounded()
    shadow = Image.new('L', (FULL, FULL))
    shadow.paste(mask, (OFF, OFF + 20))
    canvas = Image.new('RGBA', (FULL, FULL))
    canvas.putalpha(shadow.filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * .45)))
    canvas.paste(picture.convert('RGBA'), (OFF, OFF), mask)
    return canvas


def main(game, out):
    title, menu, ring = textures(Path(game) / 'bin/res/startup.pak')
    letter = first_letter(title)
    large = finish(put(ground(menu, 1.32, .485, 2.0), runes(ring), SIDE * .93, 30, 1.5))
    small = finish(put(ground(menu, 1.0, .5, .25), letter, SIDE * .66, 90, 1.2))
    with tempfile.TemporaryDirectory() as tmp:
        icons = Path(tmp) / 'Dreamfall.iconset'
        icons.mkdir()
        for points in (16, 32, 128, 256, 512):
            for k in (1, 2):
                name = f"icon_{points}x{points}{'@2x' if k == 2 else ''}.png"
                (small if points < 128 else large).resize((points * k, points * k), Image.LANCZOS).save(icons / name)
        subprocess.run(['iconutil', '-c', 'icns', str(icons), '-o', str(out)], check=True)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
