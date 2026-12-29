"""The banner of the window and the status while it works.

The banner is a wrapped sweet with the name on it, and a worm inside, because some models come with something that nobody
mentioned. Each character is a block of four parts, with two colours. While there is work the ends of the wrapper twist, a
glint runs along it and the worm peeps out of a hole. Then it comes out and stays there. The colour of the sweet is that of
one of SCENES, at random each time."""
from __future__ import annotations

from functools import lru_cache
import math
import random
import time
from typing import NamedTuple

from rich.text import Text
from textual.widget import Widget

from . import NAME

# Point by point, with nothing in between: at this size a softened edge cannot be read.
LETTERS = {
    "S": (".########.", "###.......", ".########.", ".......###", "###....###", ".########."),
    "U": ("###....###", "###....###", "###....###", "###....###", "###....###", ".########."),
    "G": (".########.", "###.......", "###..#####", "###....###", "###....###", ".########."),
    "F": ("#########", "###......", "#######..", "###......", "###......", "###......"),
}
ROWS, TALL = 4, 8  # Lines of the terminal that the drawing takes, and its points: two for each line, and two for each column.
SPACING = 2  # Points between two letters.
# Everything but the letters is measured in units: the drawing is HIGH units tall, whatever the points it is made of.
HIGH = 12
MIDDLE, SCALE = HIGH / 2, TALL / HIGH  # SCALE is the columns that a unit takes, and also the points down.
MARGIN, WING = 3.5, 4.7  # From the name to the neck of the sweet and from there to the end of the wrapper.
BLOCKS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"  # By the parts that are lit: 1 and 2 the upper ones, 4 and 8 the lower ones.
BACK, STEEL, LIGHT, CREAM = (17, 21, 29), (124, 140, 166), (244, 249, 255), (255, 246, 228)
RED, GREEN, BLUE, ORANGE, YELLOW, PINK = (226, 62, 80), (52, 172, 116), (58, 134, 222), (238, 124, 44), (246, 196, 78), (240, 134, 170)
LIME, ROSE, DARK = (158, 208, 76), (244, 150, 176), (26, 18, 26)
TURNS, STEPS = 0.6, 15  # Turns of the wrapper per second, while it works, and drawings per second while something moves.
# The way of the worm, from its hole: over the end of the wrapper, down to the ground and up with its head. From the neck, and from the top.
WAY = ((-0.6, 5.4), (0.7, 3.6), (3.6, 3.1), (6.2, 6.0), (8.8, 9.3), (11.6, 9.2), (14.2, 6.9), (15.8, 5.2))
HEAD, RING, APART = 3.05, 2.35, 2.7  # Half the width of its head and of its rings, and from one ring to the next.
OUTING, PEEP = 2.4, 0.18  # Seconds that it takes to come out, and how much of it is seen when it only peeps.
SPARKS = "·✢*✶✻✽✻✶*✢"


class Scene(NamedTuple):
    """What changes from one banner to another. "scene_<key>" in texts.py is its line and "busy_<key>" what the status says."""
    key: str
    flavour: tuple  # The colour of the sweet.
    colours: tuple  # Those of the spark of the status.
    worm: tuple = LIME


SCENES = (
    Scene("christmas", RED, (RED, CREAM, GREEN)),
    Scene("turing", GREEN, (GREEN, CREAM, YELLOW), ROSE),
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
    return min(1.0, max(0.0, 0.5 - distance * SCALE / 0.8))


def lit(colour: tuple, y: float) -> tuple:
    """A colour of a sweet, with the light from above: `y` goes from 0, its top, to 1."""
    return mixed(mixed(colour, LIGHT, 0.26), mixed(colour, (0, 0, 0), 0.42), eased(y))


class Picture:
    """A drawing made of points, that are seen on BACK."""

    def __init__(self, wide: int, points: list | None = None):
        self.wide, self.points = wide, points or [BACK] * (wide * 2 * TALL)

    def paint(self, left: float, right: float, shade, both: bool = True) -> None:
        """`shade` gives the colour of each point between two distances from the centre, and how much it covers. It goes on both sides, or only on the right."""
        for step in range(max(0, int(left * 2 * SCALE)), min(self.wide, math.ceil(right * 2 * SCALE))):
            for y in range(TALL):
                colour, cover = shade((step + 0.5) / 2 / SCALE, (y + 0.5) / SCALE)
                if cover > 0:
                    at = y * 2 * self.wide + self.wide
                    self.points[at + step] = mixed(self.points[at + step], colour, cover)
                    if both:
                        self.points[at - 1 - step] = self.points[at + step]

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
    neck = (sum(len(LETTERS[letter][0]) for letter in NAME.upper()) + SPACING * (len(NAME) - 1)) / 4 / SCALE + MARGIN
    return neck, neck + WING


def span() -> tuple[int, int]:
    """The columns of the drawing: from its left end to the centre of the sweet, and all of them, with the worm out."""
    neck, edge = sizes()
    centre = math.ceil(edge * SCALE)
    return centre, centre + math.ceil((neck + WAY[-1][0] + HEAD) * SCALE)


def placed(room: int, line: str) -> tuple[int, int]:
    """Where the drawing and its line begin, to be in the middle of `room` columns. What does not fit begins on the left."""
    return max(0, room - span()[1]) // 2, max(0, room - len(line)) // 2


def reach(room: int) -> float:
    """How much of the worm comes out in `room` columns, up to 1: it does not go beyond them."""
    way, limit = trail(), room - span()[0] - 0.5  # Its edge is soft, and takes a little more.
    return max((place for place, (x, _y) in enumerate(way) if (x + HEAD) * SCALE <= limit), default=0) / (len(way) - 1)


@lru_cache(maxsize=1)
def trail() -> tuple:
    """The points of a curve through WAY, one for each tenth of a column that the worm goes."""
    neck, curve, points, gone = sizes()[0], [], [], 0.0
    ends = (WAY[0], *WAY, WAY[-1])
    for four in zip(ends, ends[1:], ends[2:], ends[3:]):
        for step in range(100):
            t = step / 100
            curve.append(tuple((2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3) / 2 for a, b, c, d in zip(*four)))
    for before, after in zip(curve, curve[1:]):
        if gone * 10 >= len(points):
            points.append((neck + before[0], before[1]))
        gone += math.dist(before, after)
    return tuple(points)


def worm(picture: Picture, colour: tuple, turn: float, out: float) -> tuple[float, float]:
    """Paints the hole in the wrapper and the part of the worm that is out, up to 1. Says where its head is."""
    way = trail()
    gone, (left, top) = out * (len(way) - 1) / 10, way[0]

    def hole(x: float, y: float) -> tuple:
        distance = (math.hypot((x - left) / 1.9, (y - top) / 2.7) - min(1.0, gone / 3)) * 1.9
        return mixed(CREAM, DARK, within(distance)), within(distance - 0.7)  # With the edge of the torn paper.
    picture.paint(left - 4, left + 4, hole, both=False)
    for ring in range(int(gone / APART), -1, -1):  # The head is the last one, over the others.
        along = gone - ring * APART
        x, y = way[int(along * 10)]
        size = (RING - 0.06 * ring if ring else HEAD) * eased(0.4 + along / 3)
        skin = mixed(colour, DARK, 0.34 * (ring % 2))
        if ring:
            y += 0.5 * math.sin(math.tau * (turn + ring / 4)) * min(1.0, along / 6)

        def shade(across: float, down: float) -> tuple:
            distance = math.hypot(across - x, down - y) - size
            return mixed(lit(skin, (down - y + size) / size / 2), DARK, 0.45 * eased(1 + distance / 0.7)), within(distance)
        picture.paint(x - size - 1, x + size + 1, shade, both=False)
    return x, y


@lru_cache(maxsize=4)
def still(scene: Scene, wide: int) -> tuple:
    """What does not move: the sweet and its name."""
    picture = Picture(wide)
    neck = sizes()[0]
    flavour, deep = scene.flavour, mixed(scene.flavour, BACK, 0.6)

    def body(x: float, y: float) -> tuple:
        down = y - MIDDLE
        edge = math.hypot(max(0.0, x - neck + 5), max(0.0, abs(down) - 0.9)) - 4.8
        colour = lit(flavour, y / HIGH)
        if x > neck - MARGIN + 0.7:  # The stripe of the paper, on each end, clear of the letters.
            colour = mixed(colour, lit(CREAM, y / HIGH), eased(1.7 * math.sin((x - neck) * 2.1 + down * 0.2) - 0.1) * 0.9)
        gloss = within(abs(y - 0.8) - 0.4) * within(x - neck + 6.5)
        return mixed(colour, LIGHT, gloss * 0.65), within(edge)
    picture.paint(0, neck + 1, body)

    left = wide - round((neck - MARGIN) * 2 * SCALE)
    for offset, down, colour in ((1, 1, deep), (0, 0, CREAM)):  # The shadow of the letters, and the letters.
        x = left + offset
        for letter in NAME.upper():
            rows = LETTERS[letter]
            top = (TALL - len(rows)) // 2 + down
            for y, row in enumerate(rows):
                for column, mark in enumerate(row):
                    if mark == "#":
                        at = (top + y) * wide * 2 + x + column
                        picture.points[at] = colour
            x += len(rows[0]) + SPACING
    return tuple(picture.points)


def sketch(scene: Scene, turn: float, moment: int, out: float = 0.0) -> dict:
    """The characters of the drawing, from its left end, with the worm `out` up to 1. A whole number of turns looks the same as none."""
    (neck, edge), (centre, across) = sizes(), span()
    wide = 2 * (across - centre)  # It is painted from its centre, with room for the worm on both sides. The left one is taken out at the end.
    picture = Picture(wide, list(still(scene, wide)))

    def wing(x: float, y: float) -> tuple:
        """The end of the wrapper: it opens like a fan from the knot, with pleats, and its edge is cut in points."""
        along, down = (x - neck) / WING, y - MIDDLE
        high = 1.3 + 4.6 * max(0.0, along) ** 0.8
        phase = math.acos(max(-1.0, min(1.0, down / high))) / math.pi * 4 + turn
        pleat = 0.5 + 0.5 * math.cos(math.tau * phase)
        colour = mixed(mixed(scene.flavour, BACK, 0.45), mixed(scene.flavour, LIGHT, 0.45), pleat)
        return mixed(colour, BACK, 0.45 * math.exp(-max(0.0, along) * 7)), within(abs(down) - high) * within(x - edge + 1.8 - 1.6 * pleat)
    picture.paint(neck - 0.8, edge + 1, wing)
    head = worm(picture, scene.worm, turn, out) if out else None
    cells = picture.cells()

    def over(column: int, row: int, mark: str, colour: tuple, behind: tuple | None = None) -> None:
        if (column, row) in cells:
            cells[column, row] = (mark, colour, behind or mean(list(cells[column, row][1:])))
    if moment % 4 < 3:  # A star on the shine of the paper.
        over(round(wide / 2 + (6 - neck) * SCALE), 0, "✦✧✦"[moment % 4], (255, 255, 255))
    if head:  # Its face. It blinks now and then.
        column, row = round(wide / 2 + head[0] * SCALE - 0.5), int((head[1] * SCALE - 0.4) // 2)
        for eye in (column - 1, column + 1):
            over(eye, row, *(("─", DARK) if moment % 8 == 6 else ("●", DARK, (255, 255, 255))))
        over(column, row + 1, "‿", DARK)
    return {(column - across + 2 * centre, row): cell for (column, row), cell in cells.items()}


def drawn(scene: Scene, wide: int, left: int, turn: float, moment: int, out: float = 0.0) -> Text:
    """The same, ready to be shown in `wide` columns, from the one that is said, with a glint that goes along it on each turn."""
    cells, text, across = sketch(scene, turn, moment, out), Text(no_wrap=True), span()[1]
    for row in range(ROWS):
        for column in range(-left, wide - left):
            if (column, row) not in cells:
                text.append(" ")
                continue
            mark, *colours = cells[column, row]
            shine = math.exp(-(((column + row) / across - turn % 1 * 1.2 + 0.1) / 0.03) ** 2) * 0.55 if turn else 0.0
            text.append(mark, "%s on %s" % tuple(ink(mixed(colour, LIGHT, shine) if colour != BACK else BACK) for colour in colours))
        text.append("\n" if row < ROWS - 1 else "")
    return text


class Banner(Widget):
    """The drawing, with the line of its scene below."""

    def __init__(self, scene: Scene, **more):
        super().__init__(**more)
        self.scene, self.line = scene, ""
        self.working, self.since, self.moving = False, None, None  # `since` when the wrapper turns, and the timer while something moves.
        self.out, self.room = 0.0, 0  # The part of the worm that is out, and the columns that the drawing has for it.

    def on_mount(self) -> None:
        self.auto_refresh = 0.5 if self.moves() else None  # The star and the eyes.

    def fit(self, room: int) -> None:
        """The drawing goes in the middle of its first `room` columns."""
        self.room = room
        if self.moves():
            self.work(self.working)
        else:
            self.out = reach(room)
        self.refresh()

    def moves(self) -> bool:
        return self.app.animation_level != "none"

    def turn(self) -> float:
        return (time.monotonic() - self.since) * TURNS if self.since else 0.0

    def work(self, working: bool) -> None:
        if not self.moves():
            return
        if working:
            self.since = self.since or time.monotonic()
        self.working, self.last = working, math.ceil(self.turn())
        self.moving = self.moving or self.set_interval(1 / STEPS, self.step)

    def hatch(self) -> None:
        """The worm comes out from the beginning."""
        self.out = 0.0
        self.work(self.working)

    def step(self) -> None:
        if self.since and not self.working and self.turn() >= self.last:  # The wrapper has finished its turn, so that it does not jump.
            self.since = None
        goal, pace = PEEP * (time.monotonic() % 3 < 1.8) if self.working else reach(self.room), 1 / STEPS / OUTING
        self.out = goal if abs(goal - self.out) <= pace else self.out + math.copysign(pace, goal - self.out)
        if self.out == goal and not self.since and not self.working:
            self.moving.stop()
            self.moving = None
        self.refresh()

    def render(self) -> Text:
        wide, (left, start) = self.size.width, placed(self.room, self.line)
        drawing = drawn(self.scene, wide, left, self.turn(), int(time.monotonic() * 2) if self.moves() else 0, self.out)
        return drawing.append("\n" + (" " * start + self.line).ljust(wide), ink(STEEL))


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
