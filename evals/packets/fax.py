"""Make a drawn or borrowed page look like it came through a fax machine.

The levels follow the ClinOCR-Bench scans: `clean` is their normal-quality set, `bad`
their legible poor-quality scans, and `unreadable` the blurred ones nobody could read.
All randomness comes from one seed per page, and evidence boxes move with the page.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from evals.packets.case import Damage
from evals.packets.render import HEIGHT, WIDTH, Box, font

HEADER_HEIGHT = 46


@dataclass(frozen=True)
class Level:
    skew: float  # most degrees of tilt, either way
    shift: int  # most pixels off centre
    lines_lost: int  # vertical resolution is divided by this (standard-mode fax is 2)
    blur: float
    noise: int  # how far grain moves a pixel, 0-255
    fade: int  # how much ink is lost at the faded side, 0-255
    specks: int
    streaks: int
    edge: int  # width of the dark band a badly seated page leaves down one side
    threshold: int  # darker than this prints black


LEVELS: dict[Damage, Level] = {
    "clean": Level(0.3, 6, 1, 0.4, 20, 0, 15, 0, 0, 150),
    "typical": Level(0.9, 18, 1, 0.9, 60, 25, 120, 0, 0, 160),
    "bad": Level(1.8, 40, 2, 1.3, 75, 35, 700, 2, 40, 170),
    "unreadable": Level(2.5, 40, 4, 8.0, 45, 30, 2500, 9, 90, 205),
}


def grain(rng: random.Random, amount: int) -> Image.Image:
    noise = Image.frombytes("L", (WIDTH, HEIGHT), rng.randbytes(WIDTH * HEIGHT))
    return noise.point([round(v * amount / 255) for v in range(256)])


def faded(page: Image.Image, rng: random.Random, amount: int) -> Image.Image:
    """Ink gets lighter towards one side, as from a worn drum."""
    ramp = Image.linear_gradient("L").rotate(rng.choice([0, 90, 180, 270]))
    ramp = ramp.resize((WIDTH, HEIGHT)).point([round(v * amount / 255) for v in range(256)])
    return ImageChops.add(page, ramp)


def move_box(box: Box, degrees: float, dx: int, dy: int) -> Box:
    """Where a box ends up after the page is turned about its centre and shifted."""
    cx, cy = WIDTH / 2, HEIGHT / 2
    # Image.rotate turns counter-clockwise on screen, where y points down.
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    corners = [(x, y) for x in (box[0], box[2]) for y in (box[1], box[3])]
    xs = [cx + (x - cx) * cos + (y - cy) * sin + dx for x, y in corners]
    ys = [cy - (x - cx) * sin + (y - cy) * cos + dy for x, y in corners]
    return (
        max(0, math.floor(min(xs))),
        max(0, math.floor(min(ys))),
        min(WIDTH, math.ceil(max(xs))),
        min(HEIGHT, math.ceil(max(ys))),
    )


def stamp(page: Image.Image, text: str) -> None:
    """The line the sending machine prints along the top, never skewed."""
    draw = ImageDraw.Draw(page)
    draw.rectangle((0, 0, WIDTH, HEADER_HEIGHT), fill=255)
    draw.text((60, 10), text, font=font("mono", 26), fill=0)


def fax(
    page: Image.Image, boxes: list[Box], damage: Damage, seed: str, header: str
) -> tuple[Image.Image, list[Box]]:
    level = LEVELS[damage]
    rng = random.Random(seed)
    degrees = rng.uniform(-level.skew, level.skew)
    dx, dy = rng.randint(-level.shift, level.shift), rng.randint(0, level.shift)

    out = page.rotate(degrees, Image.Resampling.BICUBIC, translate=(dx, dy), fillcolor=255)
    moved = [move_box(b, degrees, dx, dy) for b in boxes]
    if level.lines_lost > 1:
        out = out.resize((WIDTH, HEIGHT // level.lines_lost), Image.Resampling.BOX)
        out = out.resize((WIDTH, HEIGHT), Image.Resampling.NEAREST)
    out = out.filter(ImageFilter.GaussianBlur(level.blur))
    out = faded(out, rng, level.fade)
    if level.edge:
        shadow = Image.linear_gradient("L").rotate(90).resize((level.edge, HEIGHT))
        left = rng.random() < 0.5
        strip = shadow if left else ImageOps.mirror(shadow)
        x = 0 if left else WIDTH - level.edge
        under = out.crop((x, 0, x + level.edge, HEIGHT))
        out.paste(ImageChops.darker(under, strip), (x, 0))
    # Grain both lightens ink and darkens paper.
    out = ImageChops.add(out, grain(rng, level.noise))
    out = ImageChops.subtract(out, grain(rng, level.noise))

    draw = ImageDraw.Draw(out)
    for _ in range(level.specks):
        x, y, r = rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.choice([1, 1, 1, 2, 3])
        draw.ellipse((x, y, x + r, y + r), fill=0)
    for _ in range(level.streaks):
        x = rng.randrange(WIDTH)
        draw.line([(x, 0), (x + rng.randint(-3, 3), HEIGHT)], fill=rng.choice([0, 255]), width=2)
    stamp(out, header)
    black_or_white = [0 if v < level.threshold else 255 for v in range(256)]
    return out.point(black_or_white).convert("1", dither=Image.Dither.NONE), moved


def refax(scan: Image.Image, header: str) -> Image.Image:
    """A borrowed scan is already damaged: fit it to the page and fax it as halftone."""
    grey = ImageOps.autocontrast(scan.convert("L"), cutoff=2)
    grey = ImageOps.pad(grey, (WIDTH, HEIGHT - HEADER_HEIGHT), color=255)
    page = Image.new("L", (WIDTH, HEIGHT), 255)
    page.paste(grey, (0, HEADER_HEIGHT))
    stamp(page, header)
    return page.convert("1")
