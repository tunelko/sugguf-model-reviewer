"""The frame of a pane, which sparkles briefly when the focus gets to it."""
from __future__ import annotations

import math
import time

from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual.containers import Vertical
from textual.strip import Strip
from textual.widgets import OptionList, RichLog

from .banner import LIGHT, mixed

LASTS = 0.8  # Seconds.
UNLIT = (63, 78, 104)  # The frame of a pane without the focus.


class Frame:
    """A glint leaves the upper left corner both ways and ends at the opposite one. It lights the frame as it goes by."""
    begun = None  # When the glint left, while there is one.
    ending = None

    def sparkle(self) -> None:
        if self.app.animation_level == "none":
            return
        if self.ending:
            self.ending.stop()
        self.begun, self.auto_refresh = time.monotonic(), 1 / 30
        self.ending = self.set_timer(LASTS, self.settle)

    def settle(self) -> None:
        self.begun = self.auto_refresh = self.ending = None
        self.refresh()

    def render_lines(self, crop) -> list[Strip]:
        strips = super().render_lines(crop)
        if self.begun is None:
            return strips
        wide, high = self.outer_size
        spent, tail = (time.monotonic() - self.begun) / LASTS, 6 + (wide + high * 2) / 8
        head = int(spent * (wide + high * 2 + tail))  # A row is as tall as two columns are wide.

        def lit(strip: Strip, x: int, y: int) -> list[Segment]:
            """These characters of the frame, with the light that reaches each of them."""
            pieces = []
            for text, style, _control in strip:
                for mark in text:
                    behind = head - x - y * 2
                    if style and style.color and mark != " ":
                        star = mark in "─│" and (behind == 0 or (mark == "│" and behind == 1))
                        resting = style.color.get_truecolor()
                        if behind >= 0:
                            colour = LIGHT if star else mixed(resting, LIGHT, math.exp(-behind / tail * 2.5))
                        else:  # The line waits for the glint. The title can be read all the time.
                            colour = resting if mark.isalnum() else mixed(UNLIT, resting, 0.15)
                        pieces.append(Segment("✦" if star else mark, style + Style(color=Color.from_rgb(*colour), bold=star or style.bold)))
                    else:
                        pieces.append(Segment(mark, style))
                    x += 1
            return pieces

        rows = []
        for y, strip in enumerate(strips, crop.y):
            if y in (0, high - 1):
                rows.append(Strip(lit(strip, crop.x, y), strip.cell_length))
            elif crop.x == 0 and strip.cell_length == wide:
                rows.append(Strip([*lit(strip.crop(0, 1), 0, y), *strip.crop(1, wide - 1), *lit(strip.crop(wide - 1, wide), wide - 1, y)], wide))
            else:
                rows.append(strip)
        return rows


class FramedList(Frame, OptionList):
    pass


class FramedLog(Frame, RichLog):
    pass


class FramedBox(Frame, Vertical):
    pass
