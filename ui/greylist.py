"""The moving list: each country slides through its greyline from left to right."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

import flet as ft
import flet.canvas as cv

from engine.greyline import Event
from ui import theme as C
from ui.worldmap import fill, stroke

ROW = 38
WIDTH = 388
X1, X2 = 226, WIDTH - 12


def color(e: Event) -> str:
    return C.SUNRISE if e.rise else C.SUNSET


class GreyList(ft.Column):
    def __init__(self, on_pick: Callable[[Event], None]):
        super().__init__(expand=True, scroll=ft.ScrollMode.AUTO, spacing=0)
        self._on_pick = on_pick
        self.rows: list[tuple[Event, str]] = []
        self._canvas = cv.Canvas(width=WIDTH, height=0)
        self.controls = [ft.GestureDetector(self._canvas, on_tap_up=self._tapped,
                                            mouse_cursor=ft.MouseCursor.CLICK)]

    def show(self, rows: list[tuple[Event, str]], t: float, window: float, ahead: float,
             picked: tuple[float, float] | None) -> None:
        """rows are (event, note); note is the small line under the name."""
        self.rows = rows
        span = 2 * window + ahead
        def x_at(offset):       # offset = seconds until the event
            return X1 + (window + ahead - offset) / span * (X2 - X1)
        enter, centre = x_at(window), x_at(0)
        out: list[cv.Shape] = []
        for i, (e, note) in enumerate(rows):
            y = i * ROW
            waiting = e.t - t > window
            col = color(e)
            if picked == (e.spot.lat, e.spot.lon):
                out.append(cv.Rect(0, y + 1, WIDTH, ROW - 2, ft.BorderRadius.all(5), fill(C.RAISED)))
            out.append(cv.Text(8, y + 4, e.spot.name, ft.TextStyle(size=13, color=C.MUTED if waiting else C.TEXT,
                               weight=ft.FontWeight.W_600), max_width=150, max_lines=1, ellipsis="…"))
            out.append(cv.Text(8, y + 21, note, ft.TextStyle(size=11, color=C.MUTED),
                               max_width=205, max_lines=1, ellipsis="…"))
            when = datetime.fromtimestamp(e.t + 30, timezone.utc).strftime("%H:%M")
            out.append(cv.Text(X1 - 14, y + 4, f"{'SR' if e.rise else 'SS'} {when}",
                               ft.TextStyle(size=12, color=col), alignment=ft.Alignment.TOP_RIGHT))
            mid = y + ROW / 2
            out.append(cv.Line(X1, mid, enter, mid, stroke(C.LINE, 2)))
            out.append(cv.Line(enter, mid, X2, mid, stroke(ft.Colors.with_opacity(0.45, col), 5)))
            out.append(cv.Line(centre, mid - 7, centre, mid + 7, stroke(col, 1.5)))
            x = x_at(e.t - t)
            out.append(cv.Circle(x, mid, 6.5, fill(C.NIGHT)))
            out.append(cv.Circle(x, mid, 5, fill(C.MUTED if waiting else "#FFFFFF")))
        self._canvas.shapes = out
        self._canvas.height = len(rows) * ROW

    def _tapped(self, e: ft.TapEvent) -> None:
        i = int(e.local_position.y // ROW) if e.local_position else -1
        if 0 <= i < len(self.rows):
            self._on_pick(self.rows[i][0])
