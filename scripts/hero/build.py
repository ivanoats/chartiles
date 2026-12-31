"""Build the homepage hero images from the original photo.

Writes the photo and a matching transparent cutout of the mast, rigging and
shoreline. The homepage stacks photo, name and cutout, so the name sits behind them.

    python3 -m pip install numpy pillow scipy
    python3 scripts/hero/build.py path/to/DJI_0487.jpg
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ASSETS = Path(__file__).resolve().parents[2] / 'src' / 'assets'
WIDTHS = (960, 1600, 2400)
# The only part of the frame where the name can overlap the boat or the trees.
LEFT, TOP, RIGHT, BOTTOM = 0.62, 0.32, 0.86, 0.50
CLEAR, SPARS, TREES = 16, 62, 170  # color distance from the sky where each turns solid


def smoothstep(value, low, high):
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def cutout(photo):
    """Return the photo with an alpha channel that keeps only the subject."""
    width, height = photo.size
    box = [round(v) for v in (LEFT * width, TOP * height, RIGHT * width, BOTTOM * height)]
    pixels = np.asarray(photo.crop(box)).astype(float)
    h, w, _ = pixels.shape
    y, x = np.mgrid[0:h, 0:w]
    x, y = x / w, y / h
    terms = np.stack([x**i * y**j for i in range(4) for j in range(4 - i)], -1)

    # Fit a smooth sky, dropping the mast and trees on each pass.
    blue, red = pixels[..., 2], pixels[..., 0]
    sky = (blue > 150) & (blue - red > -5)
    for limit in (40, 22, 14):
        fit, *_ = np.linalg.lstsq(terms[sky][::7], pixels[sky][::7], rcond=None)
        model = terms @ fit
        distance = np.linalg.norm(pixels - model, axis=-1)
        sky = distance < limit

    # Find where the trees start in each column, ignoring the narrow mast.
    darkness = (model - pixels).mean(-1)
    dark = ndimage.uniform_filter1d((darkness > 60).astype(float), 41, axis=0, origin=-20)
    treeline = np.where((dark > .8).any(0), (dark > .8).argmax(0), h)
    treeline = ndimage.median_filter(treeline, 201)
    row = np.arange(h)[:, None]

    # The mast differs less from the sky than the trees do, so it turns solid sooner.
    warm = (pixels[..., 0] - pixels[..., 2] > 25) & (pixels.mean(-1) > 120)
    spars = (darkness < 0) | warm | (row < treeline - 90)
    alpha = smoothstep(distance, CLEAR, np.where(spars, SPARS, TREES))

    # Well below the treeline everything is subject, even where the mast matches the sky.
    # The smoothed treeline can sit above the leaves, so the margin keeps those gaps clear.
    alpha[row > treeline + 60] = 1

    # Remove sky color from soft edges so they don't glow against the dark name.
    a = np.maximum(alpha, .08)[..., None]
    subject = np.clip((pixels - (1 - a) * model) / a, 0, 255)
    result = np.zeros((height, width, 4), np.uint8)
    result[box[1]:box[3], box[0]:box[2]] = np.dstack([subject, alpha * 255]).round()
    return Image.fromarray(result, 'RGBA')


def main():
    photo = Image.open(sys.argv[1]).convert('RGB')
    mask = cutout(photo)
    for width in WIDTHS:
        size = (width, round(width * photo.height / photo.width))
        photo.resize(size, Image.LANCZOS).save(ASSETS / f'blue-star-{width}.webp', quality=74, method=6)
        mask.resize(size, Image.LANCZOS).save(ASSETS / f'blue-star-cutout-{width}.webp', quality=74, method=6)


if __name__ == '__main__':
    main()
