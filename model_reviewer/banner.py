"""The banner of the window and the status while it works.

The banner is a wrapped sweet with the name on it, because some models come with a gift inside. Each character is a block
of four parts, with two colours. While there is work the ends of the wrapper twist and a glint runs along it. The colour of
the sweet is that of one of SCENES, at random each time."""
from __future__ import annotations

from functools import lru_cache
import math
import random
import time
from typing import NamedTuple

from rich.text import Text
from textual.widget import Widget

from . import NAME

# After Pangram Sans Rounded Extrabold. How much of each point is covered, up to 9.
LETTERS = {
    "S": ("0037999996200", "0799976899950", "0999910037720", "0299999752000", "0002579999940", "0588200199991", "0999976799990", "0037999997300"),
    "U": ("0499600000069940", "0999900000099990", "0999900000099990", "0999900000099990", "0999900000099990", "0699930000399960", "0089999779999800", "0002699999962000"),
    "G": ("00004799999862000", "00599998789999400", "07999400000032000", "19996004666666650", "09996009999999992", "07999400000299990", "00599998789999700", "00004799999851000"),
    "F": ("39999999994", "69998666661", "69991000000", "69996555520", "69999999940", "69991000000", "69991000000", "39960000000"),
}
ROWS, TALL = 6, 12  # Lines of the terminal that the drawing takes, and its points: two for each line, and two for each column.
MIDDLE, SPACING = TALL / 2, 1  # SPACING is the points between two letters.
MARGIN, WING = 4.0, 6.6  # From the name to the neck of the sweet and from there to the end of the wrapper. In columns.
BLOCKS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"  # By the parts that are lit: 1 and 2 the upper ones, 4 and 8 the lower ones.
BACK, STEEL, LIGHT, CREAM = (17, 21, 29), (124, 140, 166), (244, 249, 255), (255, 246, 228)
RED, GREEN, BLUE, ORANGE, YELLOW, PINK = (226, 62, 80), (52, 172, 116), (58, 134, 222), (238, 124, 44), (246, 196, 78), (240, 134, 170)
TURNS = 0.6  # Turns of the wrapper per second, while it works.
SPARKS = "·✢*✶✻✽✻✶*✢"


class Scene(NamedTuple):
    """What changes from one banner to another. "scene_<key>" in texts.py is its line and "busy_<key>" what the status says."""
    key: str
    flavour: tuple  # The colour of the sweet.
    colours: tuple  # Those of the spark of the status.


SCENES = (
    Scene("christmas", RED, (RED, CREAM, GREEN)),
    Scene("turing", GREEN, (GREEN, CREAM, YELLOW)),
    Scene("linux", BLUE, (BLUE, CREAM, ORANGE)),
    Scene("bug", ORANGE, (ORANGE, CREAM, PINK)),
)


def mixed(first: tuple, second: tuple, share: float) -> tuple:
    return tuple(round(a + (b - a) * share) for a, b in zip(first, second))


def ink(colour: tuple) -> str:
    """A colour as Rich writes it."""
    return "#%02x%02x%02x" % colour


def eased(share: float) -> float:
    share = min(1.0, max(0.0, share))
    return share * share * (3 - 2 * share)


def within(distance: float) -> float:
    """How much of a point is covered by a shape whose edge is at that distance, which is negative inside."""
    return min(1.0, max(0.0, 0.5 - distance / 0.8))


def lit(colour: tuple, y: float) -> tuple:
    """A colour of a sweet, with the light from above: `y` goes from 0, its top, to 1."""
    return mixed(mixed(colour, LIGHT, 0.26), mixed(colour, (0, 0, 0), 0.42), eased(y))


class Picture:
    """A drawing made of points, that are seen on BACK."""

    def __init__(self, wide: int, points: list | None = None):
        self.wide, self.points = wide, points or [BACK] * (wide * 2 * TALL)

    def paint(self, left: float, right: float, shade) -> None:
        """`shade` gives the colour of each point between two distances from the centre, and how much it covers. It goes on both sides."""
        for step in range(max(0, int(left * 2)), min(self.wide, math.ceil(right * 2))):
            for y in range(TALL):
                colour, cover = shade((step + 0.5) / 2, y + 0.5)
                if cover > 0:
                    at = y * 2 * self.wide + self.wide
                    self.points[at + step] = self.points[at - 1 - step] = mixed(self.points[at + step], colour, cover)

    def cells(self) -> dict:
        """The character of each place, with its colour and that of what is behind."""
        cells, across, points = {}, self.wide * 2, self.points
        for row in range(ROWS):
            for column in range(self.wide):
                at = row * 2 * across + column * 2
                four = points[at], points[at + 1], points[at + across], points[at + across + 1]
                if four[0] == four[1] == four[2] == four[3]:
                    if four[0] != BACK:
                        cells[column, row] = ("█", four[0], four[0])
                    continue
                first, second = max(((a, b) for number, a in enumerate(four) for b in four[number + 1:]), key=lambda pair: apart(*pair))
                if apart(first, BACK) < apart(second, BACK):
                    first, second = second, first
                parts = [apart(point, first) <= apart(point, second) for point in four]
                fore, back = (mean([point for point, part in zip(four, parts) if part is side]) for side in (True, False))
                cells[column, row] = (BLOCKS[sum(1 << number for number, part in enumerate(parts) if part)], fore, back)
        return cells


def apart(first: tuple, second: tuple) -> int:
    return abs(first[0] - second[0]) + abs(first[1] - second[1]) + abs(first[2] - second[2])


def mean(colours: list) -> tuple:
    return tuple(round(sum(part) / len(colours)) for part in zip(*colours))


def sizes() -> tuple[float, float]:
    """From the centre to the neck of the sweet and to the end of its wrapper."""
    neck = (sum(len(LETTERS[letter][0]) for letter in NAME.upper()) + SPACING * (len(NAME) - 1)) / 4 + MARGIN
    return neck, neck + WING


@lru_cache(maxsize=4)
def still(scene: Scene, wide: int) -> tuple:
    """What does not move: the sweet and its name."""
    picture = Picture(wide)
    neck = sizes()[0]
    flavour, deep = scene.flavour, mixed(scene.flavour, BACK, 0.6)

    def body(x: float, y: float) -> tuple:
        down = y - MIDDLE
        edge = math.hypot(max(0.0, x - neck + 5), max(0.0, abs(down) - 0.9)) - 4.8
        colour = lit(flavour, y / TALL)
        if x > neck - MARGIN + 0.7:  # The stripe of the paper, on each end, clear of the letters.
            colour = mixed(colour, lit(CREAM, y / TALL), eased(1.7 * math.sin((x - neck) * 2.1 + down * 0.2) - 0.1) * 0.9)
        gloss = within(abs(y - 1.5) - 0.4) * within(x - neck + 6.5)
        return mixed(colour, LIGHT, gloss * 0.65), within(edge)
    picture.paint(0, neck + 1, body)

    left = wide - round((neck - MARGIN) * 2)
    for offset, down, colour in ((1, 1, deep), (0, 0, CREAM)):  # The shadow of the letters, and the letters.
        x = left + offset
        for letter in NAME.upper():
            rows = LETTERS[letter]
            top = round(MIDDLE - len(rows) / 2) + down
            for y, row in enumerate(rows):
                for column, cover in enumerate(row):
                    if cover != "0":
                        at = (top + y) * wide * 2 + x + column
                        picture.points[at] = mixed(picture.points[at], colour, int(cover) / 9)
            x += len(rows[0]) + SPACING
    return tuple(picture.points)


def sketch(scene: Scene, wide: int, turn: float, moment: int) -> dict:
    """The characters of the drawing, `wide` columns across. A whole number of turns looks the same as none."""
    picture = Picture(wide, list(still(scene, wide)))
    neck, edge = sizes()

    def wing(x: float, y: float) -> tuple:
        """The end of the wrapper: it opens like a fan from the knot, with pleats, and its edge is cut in points."""
        along, down = (x - neck) / WING, y - MIDDLE
        high = 1.3 + 4.6 * max(0.0, along) ** 0.8
        phase = math.acos(max(-1.0, min(1.0, down / high))) / math.pi * 4 + turn
        pleat = 0.5 + 0.5 * math.cos(math.tau * phase)
        colour = mixed(mixed(scene.flavour, BACK, 0.45), mixed(scene.flavour, LIGHT, 0.45), pleat)
        return mixed(colour, BACK, 0.45 * math.exp(-max(0.0, along) * 7)), within(abs(down) - high) * within(x - edge + 1.8 - 1.6 * pleat)
    picture.paint(neck - 0.8, edge + 1, wing)
    cells = picture.cells()

    if moment % 4 < 3:  # A star on the shine of the paper.
        place = round(wide / 2 - neck + 6), 0
        cells[place] = ("✦✧✦"[moment % 4], (255, 255, 255), mean(list(cells[place][1:])))
    return cells


def drawn(scene: Scene, wide: int, turn: float, moment: int) -> Text:
    """The same, ready to be shown, with a glint that goes along it on each turn."""
    cells, text = sketch(scene, wide, turn, moment), Text(no_wrap=True)
    for row in range(ROWS):
        for column in range(wide):
            if (column, row) not in cells:
                text.append(" ")
                continue
            mark, *colours = cells[column, row]
            shine = math.exp(-(((column + row) / wide - turn % 1 * 1.2 + 0.1) / 0.03) ** 2) * 0.55 if turn else 0.0
            text.append(mark, "%s on %s" % tuple(ink(mixed(colour, LIGHT, shine) if colour != BACK else BACK) for colour in colours))
        text.append("\n" if row < ROWS - 1 else "")
    return text


class Banner(Widget):
    """The drawing, with the line of its scene below."""

    def __init__(self, scene: Scene, **more):
        super().__init__(**more)
        self.scene, self.line, self.since, self.resting = scene, "", None, None

    def on_mount(self) -> None:
        self.rest()

    def moves(self) -> bool:
        return self.app.animation_level != "none"

    def turn(self) -> float:
        return (time.monotonic() - self.since) * TURNS if self.since else 0.0

    def work(self, working: bool) -> None:
        if self.resting:
            self.resting.stop()
            self.resting = None
        if not self.moves():
            return
        if working:
            self.since, self.auto_refresh = self.since or time.monotonic(), 1 / 15
        elif self.since:  # It finishes its turn, so that it does not jump.
            self.resting = self.set_timer((1 - self.turn() % 1) / TURNS, self.rest)

    def rest(self) -> None:
        self.since, self.auto_refresh = None, 0.5 if self.moves() else None
        self.refresh()

    def render(self) -> Text:
        wide = self.size.width
        drawing = drawn(self.scene, wide, self.turn(), int(time.monotonic() * 2) if self.moves() else 0)
        return drawing.append("\n" + self.line.center(wide), ink(STEEL))


class Status(Widget):
    """What is shown while it works: a spark, what it is up to, and for how long."""

    def __init__(self, sayings: list[str], scene: Scene):
        super().__init__()
        self.sayings, self.scene, self.since = random.sample(sayings, len(sayings)), scene, time.monotonic()

    def on_mount(self) -> None:
        self.auto_refresh = 1 / 10 if self.app.animation_level != "none" else 1

    def render(self) -> Text:
        spent = time.monotonic() - self.since
        colours = self.scene.colours
        spark = SPARKS[int(spent * 10) % len(SPARKS)] if self.app.animation_level != "none" else "✻"
        return Text.assemble((spark + " ", "bold " + ink(colours[int(spent * 2) % len(colours)])), self.sayings[int(spent / 2) % len(self.sayings)] + "…",
                             (f" ({int(spent)} s)", ink(STEEL)))
