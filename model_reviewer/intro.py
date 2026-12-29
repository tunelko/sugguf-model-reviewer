"""What is seen on opening: an old phosphor terminal starts, and the banner grows in it out of the signs of the templates,
among snow and with a star that crosses the sky. The review is already working below. Any key skips it."""
from __future__ import annotations

from functools import lru_cache
import math
import random
import time

from rich.segment import Segment
from rich.style import Style
from textual.app import ComposeResult
from textual.screen import Screen
from textual.strip import Strip
from textual.widget import Widget

from .banner import BACK, LIGHT, ROWS, STEEL, Scene, eased, mixed, placed, sketch, span

PHOSPHOR, GLASS, CASE = (128, 232, 162), (10, 29, 21), (3, 6, 5)  # What is lit, the screen when it is off, and around it.
SIGNS = "{}%#|-+=<>[]()/*:.~$"  # Those of a template.
DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))  # Those of a Braille character.
FRAMES = 24  # Per second.
# Seconds. The tube lights up, the text is written, the banner grows, takes its colours and goes to its place.
LIT, WRITTEN, GROWN, COLOURED, MOVED, END = 0.35, 1.5, 3.0, 3.9, 4.4, 4.6
TREMBLE = 0.45  # How long a sign takes to become a part of the drawing.
TAIL = 34  # Of the star, in characters.


@lru_cache(maxsize=16384)
def style(colour: tuple, back: tuple) -> Style:
    return Style.parse("#%02x%02x%02x on #%02x%02x%02x" % (*colour, *back))


def coarse(colour: tuple) -> tuple:
    """A colour among fewer: neighbours share it, and the terminal has less to write."""
    return tuple(min(255, max(0, int(part) + 2 & ~3)) for part in colour)


class Film:
    """The whole scene as a function of time. `place` is where the banner ends: the columns that it has and its row, or None if the window has none."""

    def __init__(self, scene: Scene, wide: int, high: int, lines: list[str], motto: str, place: tuple[int, int] | None):
        self.wide, self.high, self.lines, self.motto, self.place = wide, high, lines, motto, place
        chance = random.Random(7)
        self.left, self.middle = wide // 2 - span()[0], max(0, (high - ROWS - 1) // 2)  # The banner grows in the middle of the screen.
        cells = sketch(scene, 0, 0)
        self.cells = []  # Column, row, mark, its colour and that behind it, when it is born and a number of its own.
        for column in range(2 - self.left, wide - 2 - self.left):
            for row in range(ROWS):
                far = abs(column + 0.5 - span()[0]) / (wide / 2)  # From the ends to the name.
                born = WRITTEN - 0.2 + (1 - far) * (GROWN - WRITTEN - TREMBLE) + chance.random() * 0.4
                if (column, row) in cells:
                    self.cells.append((column, row, *cells[column, row], born, chance.randrange(1 << 16)))
                elif chance.random() < 0.22:  # Shoots that come to nothing.
                    self.cells.append((column, row, "", STEEL, BACK, born, chance.randrange(1 << 16)))
        self.flakes = [(chance.random() * wide * 2, chance.random() * high * 4, depth, chance.random() * math.tau)
                       for depth in (0.35, 0.6, 1.0) for _ in range(round(wide * high / 90))]
        self.shade = [[self._shade(x, y) for x in range(wide)] for y in range(high)]

    def _shade(self, x: int, y: int) -> float:
        """The light that reaches each point of the glass: less in the corners, and none outside them."""
        across, down = abs(x + 0.5 - self.wide / 2) / (self.wide / 2), abs(y + 0.5 - self.high / 2) / (self.high / 2)
        edge = across ** 8 + down ** 8
        return 0.0 if edge > 1.25 else round((1 - 0.42 * min(1.0, edge) - 0.16 * across * down) * 12) / 12

    def at(self, moment: float) -> list[Strip]:
        """The rows of the screen at that moment."""
        wide, high = self.wide, self.high
        old = 1 - eased((moment - GROWN - 0.3) / (MOVED - GROWN - 0.3))  # How much it is still an old terminal.
        drawn: dict[tuple[int, int], tuple[str, tuple, float]] = {}

        def dot(x: int, y: int, colour: tuple, level: float) -> None:
            cell, bits = (x // 2, y // 4), DOTS[y % 4][x % 2]
            mark, kept, best = drawn.get(cell, ("\u2800", colour, 0.0))
            drawn[cell] = (chr(ord(mark) | bits), colour if level > best else kept, max(best, level))

        # Snow, in dots, in three layers: the nearest one falls faster and has bigger flakes.
        falling = eased((moment - 0.8) / 0.8) * eased((END - 0.1 - moment) / 0.7)
        if falling > 0.02:
            for x, y, depth, own in self.flakes:
                column = int(x + moment * 7 * depth + math.sin(moment * 1.7 + own) * 3 * depth) % (wide * 2)
                row = int(y + moment * 17 * depth) % (high * 4)
                for beside in (0, 1) if depth == 1.0 else (0,):
                    dot((column + beside) % (wide * 2), row, mixed(LIGHT, PHOSPHOR, old * 0.6), (0.3 + 0.55 * depth) * falling)

        # The star: it rises, crosses the sky and goes down, with its tail behind.
        path = (moment - 1.0) / (MOVED - 1.1)
        star = path * (wide + TAIL) - 4
        if 0 < path < 1:
            def height(x: float) -> float:
                return max(0.6, self.middle * (0.8 - 0.62 * math.sin(math.pi * min(1.0, max(0.0, x / wide)))))
            for step in range(TAIL * 2, 0, -1):
                x, glow = star - step / 2, (1 - step / TAIL / 2) ** 1.4
                if 0 <= x < wide and glow > 0.04:
                    dot(int(x * 2), int(height(x) * 4 + 2), mixed(PHOSPHOR, LIGHT, glow), glow)
            across, up, wink = int(star), int(height(star)), 0.35 + 0.35 * math.sin(moment * 11)
            for x, y, mark in ((across - 1, up, "╶"), (across + 1, up, "╴"), (across, up - 1, "╷"), (across, up + 1, "╵")):
                drawn[x, y] = (mark, LIGHT, wink)
            drawn[across, up] = ("✦", LIGHT, 1.0)

        # The text of the start, as it is typed, and it goes out when the banner comes.
        fading = 1 - eased((moment - WRITTEN - 0.1) / 0.5)
        if moment > LIT and fading > 0:
            typed = int((moment - LIT) * 130)
            for number, line in enumerate(self.lines):
                for x, mark in enumerate(line[:max(0, typed)]):
                    if mark != " ":
                        drawn[x + 4, number + 2] = (mark, PHOSPHOR, (1.0 if typed - x < 12 else 0.78) * fading)
                if 0 <= typed <= len(line):
                    drawn[typed + 4, number + 2] = ("█", PHOSPHOR, fading)
                typed -= len(line) + 4

        # The banner: each part is born as a sign that trembles, then takes its shape and later its colour.
        coloured = eased((moment - GROWN) / (COLOURED - GROWN))
        moving = eased((moment - COLOURED) / (MOVED - COLOURED)) if self.place is not None else 0.0
        room, last = self.place or (0, 0)
        top, left, start = (round(first + (end - first) * moving) for first, end in zip(
            (self.middle, self.left, (wide - len(self.motto)) // 2), (last, *(2 + begin for begin in placed(room, self.motto)))))
        leaving = 1.0 if self.place is not None else eased((END - moment) / 0.4)
        behind = {}  # The colour behind each character of the banner, and how much of it is seen.
        for column, row, mark, colour, under, born, own in self.cells:
            age = moment - born
            if age < 0:
                continue
            if age < TREMBLE:
                if mark or age < TREMBLE * 0.6:
                    drawn[column + left, row + top] = (SIGNS[(own + int(moment * 16) * 7) % len(SIGNS)], PHOSPHOR, 1.0 if mark else 0.4)
            elif mark:
                lit = max(0.0, 1 - (age - TREMBLE) / 0.5)  # What has just been lit takes a while to settle.
                near = math.exp(-((column + left - star) / 5) ** 2) * 0.6 if 0 < path < 1 else 0.0
                place = column + left, row + top
                shown = [mixed(mixed(mixed(GLASS, PHOSPHOR, sum(part) / 640), part, coloured), LIGHT, max(lit * 0.5, near)) for part in (colour, under)]
                drawn[place] = (mark, shown[0], leaving)
                if under != BACK:
                    behind[place] = shown[1]
        written = self.motto[:max(0, int((moment - GROWN + 0.2) * 110))]
        for x, mark in enumerate(written):
            if mark != " ":
                drawn[start + x, top + ROWS] = (mark, mixed(STEEL, PHOSPHOR, 1 - coloured), leaving)

        # The tube: the phosphor glows around what is lit. It lights up from a line, and it has rows, a band that goes down, a tremble, and dark corners.
        opened = eased(moment / LIT) * high / 2 + 0.6
        flash = math.exp(-max(0.0, moment - LIT * 0.5) / 0.14) if moment < 1.2 else 0.0
        tremble = 1 - 0.07 * old * random.random()
        band = (moment * 0.62 % 1.25 - 0.1) * high
        base, case = mixed(BACK, GLASS, old), mixed(BACK, CASE, old)
        grown = 0.13 * old * eased((moment - WRITTEN) / (GROWN - WRITTEN))
        halo = (int(star), int(height(star))) if 0 < path < 1 else (-99, -99)
        rows = []
        for y in range(high):
            if abs(y + 0.5 - high / 2) > opened:
                rows.append(Strip([Segment(" " * wide, style((0, 0, 0), CASE))], wide))
                continue
            light = tremble * (1 - 0.2 * old * (y % 2)) * (1 + 0.35 * old * math.exp(-((y - band) / 1.6) ** 2))
            pieces, text, last, shades = [], [], None, self.shade[y]
            backs, glow = {}, grown * math.exp(-max(0, top - y, y - top - ROWS + 1) / 1.8)
            for x in range(wide):
                shade, bright = shades[x], 0
                if abs(x - halo[0]) < 12 and abs(y - halo[1]) < 6:
                    bright = round(16 * math.exp(-(((x - halo[0]) / 2.2) ** 2 + (y - halo[1]) ** 2) / 4))
                if (shade, bright) not in backs:
                    lit = 1 + (shade * light - 1) * old
                    shown = min(1.0, flash * 0.4 + glow * shade ** 2 + bright / 16 * 0.2 * old)
                    backs[shade, bright] = (lit, coarse(mixed([part * lit for part in base], PHOSPHOR, shown)) if shade else coarse(case))
                lit, back = backs[shade, bright]
                cell = drawn.get((x, y)) if shade or old < 0.5 else None
                if cell:
                    mark, colour, level = cell
                    level = min(1.0, level * min(1.1, lit))
                    now = style(coarse(mixed(back, colour, level)), coarse(mixed(back, behind[x, y], level)) if (x, y) in behind else back)
                else:
                    mark, now = " ", style((0, 0, 0), back)
                if now is not last and text:
                    pieces.append(Segment("".join(text), last))
                    text = []
                text.append(mark)
                last = now
            pieces.append(Segment("".join(text), last))
            rows.append(Strip(pieces, wide))
        return rows


class Projector(Widget):
    """Shows the film."""
    DEFAULT_CSS = "Projector { width: 100%; height: 100%; }"

    def __init__(self, scene: Scene, lines: list[str], motto: str, place):
        super().__init__()
        self.scene, self.typed, self.motto, self.place = scene, lines, motto, place
        self.film, self.shown, self.begun = None, [], time.monotonic()

    def on_mount(self) -> None:
        self.set_interval(1 / FRAMES, self.advance)

    def on_resize(self) -> None:
        self.film = Film(self.scene, *self.size, self.typed, self.motto, self.place(*self.size))

    def advance(self) -> None:
        moment = time.monotonic() - self.begun
        if moment >= END:
            self.screen.skip()
        elif self.film:
            self.shown = self.film.at(moment)
            self.refresh()

    def render_line(self, y: int) -> Strip:
        return self.shown[y] if y < len(self.shown) else Strip([Segment(" " * self.size.width, style((0, 0, 0), CASE))], self.size.width)


class Intro(Screen):
    def __init__(self, scene: Scene, lines: list[str], motto: str, place):
        super().__init__()
        self.projector = Projector(scene, lines, motto, place)

    def compose(self) -> ComposeResult:
        yield self.projector

    def on_key(self, event) -> None:
        event.stop()
        self.skip()

    def on_click(self) -> None:
        self.skip()

    def skip(self) -> None:
        if self.is_current:  # A key and the end can come together.
            self.dismiss()
