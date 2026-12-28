"""24-hour UTC strip: daylight, greyline and darkness at each end. Click or drag to set the time."""
from __future__ import annotations

from typing import Callable

import flet as ft
import flet.canvas as cv

from engine import sun
from ui import theme as C
from ui.worldmap import fill, stroke

LABEL = 104
TOP = 20
ROW = 22
GAP = 5
HEIGHT = TOP + 2 * ROW + GAP + 12
DAY = 86400.0


class Timeline(ft.GestureDetector):
    def __init__(self, on_scrub: Callable[[float], None]):
        super().__init__()
        self._on_scrub = on_scrub
        self._w = 0.0
        self._bars = cv.Canvas(on_resize=self._resized, resize_interval=60, height=HEIGHT, expand=True)
        self._cursor = cv.Canvas(left=0, top=0, right=0, bottom=0)
        self.content = ft.Stack([ft.Row([self._bars]), self._cursor], height=HEIGHT)
        self.mouse_cursor = ft.MouseCursor.RESIZE_LEFT_RIGHT
        self.drag_interval = 40
        self.on_tap_down = self._moved
        self.on_horizontal_drag_update = self._moved
        self.day = 0.0
        self.t = 0.0
        self.rows: list[tuple[str, tuple[float, float], str]] = []
        self.margin_s = 1800

    def show(self, day: float, rows, margin_minutes: int) -> None:
        self.day, self.rows, self.margin_s = day, rows, margin_minutes * 60
        self._draw_bars()

    def set_time(self, t: float) -> None:
        self.t = t
        self._draw_cursor()

    def _x(self, t: float) -> float:
        return LABEL + min(max((t - self.day) / DAY, 0), 1) * (self._w - LABEL - 8)

    def _resized(self, e) -> None:
        self._w = e.width
        self._draw_bars()
        self._draw_cursor()
        self.update()

    def _moved(self, e) -> None:
        if self._w > LABEL + 8 and e.local_position:
            f = (e.local_position.x - LABEL) / (self._w - LABEL - 8)
            self._on_scrub(self.day + min(max(f, 0), 0.99999) * DAY)

    def _draw_bars(self) -> None:
        if not self._w:
            return
        out: list[cv.Shape] = []
        small = ft.TextStyle(size=11, color=C.MUTED, font_family=C.MONO)
        for h in range(0, 25, 3):
            x = self._x(self.day + h * 3600)
            out.append(cv.Text(x, 8, f"{h:02d}", small, alignment=ft.Alignment.CENTER))
        darks = []
        for i, (name, pos, color) in enumerate(self.rows):
            y = TOP + i * (ROW + GAP)
            out.append(cv.Text(0, y + ROW / 2, name, ft.TextStyle(size=12, color=color, weight=ft.FontWeight.W_600),
                               alignment=ft.Alignment.CENTER_LEFT, max_width=LABEL - 10, max_lines=1, ellipsis="…"))
            out.append(self._bar(self.day, self.day + DAY, y, C.DAY))
            periods = sun.dark_periods(*pos, self.day - DAY, self.day + 2 * DAY)
            darks.append(periods)
            for d in periods:
                out.append(self._bar(d.start, d.end, y, C.DARK_BAR))
            for d in periods:
                for edge in (d.sunset, d.sunrise):
                    if edge:
                        out.append(self._bar(edge - self.margin_s, edge + self.margin_s, y, C.GREY))
        if len(darks) == 2:
            y = TOP + 2 * ROW + GAP + 6
            for o in sun.overlaps(self.rows[0][1], self.rows[1][1], self.day, self.day + DAY):
                x1, x2 = self._x(o.start), self._x(o.end)
                out.append(cv.Line(x1, y, x2, y, stroke(C.DX, 4)))
        self._bars.shapes = [s for s in out if s]

    def _bar(self, a: float, b: float, y: float, color: str):
        x1, x2 = self._x(a), self._x(b)
        return cv.Rect(x1, y, x2 - x1, ROW, paint=fill(color)) if x2 > x1 else None

    def _draw_cursor(self) -> None:
        if not self._w or not self.day <= self.t < self.day + DAY:
            self._cursor.shapes = []
            return
        x = self._x(self.t)
        self._cursor.shapes = [cv.Line(x, TOP - 4, x, HEIGHT - 2, stroke("#000000", 5)),
                               cv.Line(x, TOP - 4, x, HEIGHT - 2, stroke("#FFFFFF", 2))]
