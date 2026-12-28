"""World map built from independent layers.

To add a feature, write a Layer with a draw() that returns canvas shapes and pass it
to WorldMap.add_layer(). Each layer has its own canvas, so it can be shown, hidden or
redrawn without touching the others.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import flet as ft
import flet.canvas as cv

from engine import grid, sun
from ui import theme as C


@dataclass
class Scene:
    """What the map is showing. Layers read this and nothing else."""
    t: float
    home: tuple[float, float]
    home_name: str
    dx: tuple[float, float] | None = None
    dx_name: str = ""
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Projection:
    """Plain lat/lon map, 2:1, longitude -180 at the left edge."""
    width: float
    height: float
    zoom: float = 1.0

    def px(self, n: float) -> float:
        """A size that stays n pixels on screen however far the map is zoomed."""
        return n / self.zoom

    def xy(self, lat: float, lon: float) -> tuple[float, float]:
        return (lon + 180) / 360 * self.width, (90 - lat) / 180 * self.height

    def latlon(self, x: float, y: float) -> tuple[float, float]:
        return 90 - y / self.height * 180, x / self.width * 360 - 180


def stroke(color, width=1.5, dash=None) -> ft.Paint:
    return ft.Paint(color=color, stroke_width=width, style=ft.PaintingStyle.STROKE,
                    stroke_dash_pattern=dash, stroke_cap=ft.StrokeCap.ROUND)


def fill(color) -> ft.Paint:
    return ft.Paint(color=color, style=ft.PaintingStyle.FILL)


def polyline(p: Projection, points, paint, close=False, shift=0.0) -> cv.Path:
    els, last = [], None
    for lat, lon in points:
        jump = last is None or (not close and abs(lon - last) > 180)
        els.append((cv.Path.MoveTo if jump else cv.Path.LineTo)(*p.xy(lat, lon + shift)))
        last = lon
    if close:
        els.append(cv.Path.Close())
    return cv.Path(elements=els, paint=paint)


class Layer:
    name = ""
    visible = True

    def draw(self, p: Projection, s: Scene) -> list[cv.Shape]:
        raise NotImplementedError


class NightLayer(Layer):
    """Night shading that deepens through twilight, with the greyline on its edge."""
    name = "night"

    def draw(self, p, s):
        out = []
        for alt, alpha in ((-0.833, 0.38), (-6, 0.25), (-12, 0.25), (-18, 0.25)):
            cap = sun.terminator_cap(s.t, alt)
            paint = fill(ft.Colors.with_opacity(alpha, C.NIGHT))
            out += [polyline(p, cap, paint, True, k) for k in (-360, 0, 360)]
        edge = sun.terminator_cap(s.t, sun.SUNSET_ALT)[:181]
        for w, a in ((9, 0.22), (2, 0.95)):
            paint = stroke(ft.Colors.with_opacity(a, C.GREY), p.px(w))
            out += [polyline(p, edge, paint, False, k) for k in (-360, 0, 360)]
        x, y = p.xy(*sun.subsolar(s.t))
        out += [cv.Circle(x, y, p.px(13), fill(ft.Colors.with_opacity(0.3, C.GREY))),
                cv.Circle(x, y, p.px(7), fill(C.GREY))]
        return out


class GridLayer(Layer):
    """Maidenhead fields (EM, JO, PM ...)."""
    name = "grid"

    def draw(self, p, s):
        line = stroke(ft.Colors.with_opacity(0.28, "#FFFFFF"), p.px(0.7))
        out = [cv.Line(*p.xy(90, lon), *p.xy(-90, lon), line) for lon in range(-160, 180, 20)]
        out += [cv.Line(*p.xy(lat, -180), *p.xy(lat, 180), line) for lat in range(-80, 90, 10)]
        style = ft.TextStyle(size=p.px(max(8, p.width / 105)), color=ft.Colors.with_opacity(0.6, "#FFFFFF"))
        for lon in range(-170, 180, 20):
            for lat in range(-85, 90, 10):
                x, y = p.xy(lat, lon)
                out.append(cv.Text(x, y, grid.from_latlon(lat, lon)[:2], style,
                                   alignment=ft.Alignment.CENTER))
        return out


class PathLayer(Layer):
    """Short path solid, long path dashed."""
    name = "path"
    long_path = True

    def draw(self, p, s):
        if not s.dx:
            return []
        km, brg = sun.distance_bearing(s.home, s.dx)
        out = []
        if self.long_path:
            lp = sun.path_points(s.home, (brg + 180) % 360, 40030.17 - km, 180)
            out.append(polyline(p, lp, stroke(ft.Colors.with_opacity(0.75, C.DX), p.px(1.6), [p.px(2), p.px(6)])))
        out.append(polyline(p, sun.path_points(s.home, brg, km), stroke(C.DX, p.px(2.4))))
        return out


class GreylineLayer(Layer):
    """Countries at sunrise or sunset. Rings are on the way in; dots are brightest at
    the moment itself. The app puts (lat, lon, tag, color, closeness) rows in
    scene.extra["greyline"]; closeness is 0..1, or below 0 while still on the way."""
    name = "greyline"

    def draw(self, p, s):
        out, labels = [], []
        for lat, lon, tag, color, close in s.extra.get("greyline", []):
            x, y = p.xy(lat, lon)
            if close < 0:
                out += [cv.Circle(x, y, p.px(4.5), stroke(C.NIGHT, p.px(3.5))),
                        cv.Circle(x, y, p.px(4.5), stroke(color, p.px(1.5)))]
                continue
            r = 4 + 3 * close
            out += [cv.Circle(x, y, p.px(r + 5), fill(ft.Colors.with_opacity(0.35 * close, color))),
                    cv.Circle(x, y, p.px(r + 1.5), fill(C.NIGHT)),
                    cv.Circle(x, y, p.px(r), fill(ft.Colors.with_opacity(0.55 + 0.45 * close, color)))]
            labels.append((close, x, y - p.px(r + 9), tag, color))
        # Where countries crowd together, label the closest to sunrise/sunset. Zoom in for the rest.
        placed = []
        for _, x, y, tag, color in sorted(labels, reverse=True):
            half = p.px(4 * len(tag) + 2)
            if any(abs(x - x2) < half + half2 and abs(y - y2) < p.px(13) for x2, y2, half2 in placed):
                continue
            placed.append((x, y, half))
            for d, col in ((1, C.NIGHT), (0, color)):
                out.append(cv.Text(x + p.px(d), y + p.px(d), tag,
                                   ft.TextStyle(size=p.px(11), weight=ft.FontWeight.W_600, color=col),
                                   alignment=ft.Alignment.CENTER))
        return out


class StationLayer(Layer):
    name = "stations"

    def draw(self, p, s):
        out = []
        for pos, name, color in ((s.home, s.home_name, C.HOME), (s.dx, s.dx_name, C.DX)):
            if not pos:
                continue
            x, y = p.xy(*pos)
            left = x > p.width * 0.82
            out += [cv.Circle(x, y, p.px(8), fill(C.NIGHT)), cv.Circle(x, y, p.px(5.5), fill(color))]
            for dx, dy, col in ((1, 1, C.NIGHT), (0, 0, "#FFFFFF")):
                out.append(cv.Text(x + p.px((-13 if left else 13) + dx), y + p.px(dy), name,
                                   ft.TextStyle(size=p.px(13), weight=ft.FontWeight.W_600, color=col),
                                   alignment=ft.Alignment.CENTER_RIGHT if left else ft.Alignment.CENTER_LEFT))
        return out


class WorldMap(ft.Container):
    def __init__(self, scene: Scene, on_pick: Callable[[float, float], None]):
        super().__init__()
        self.scene = scene
        self._on_pick = on_pick
        self._p: Projection | None = None
        self._layers: list[tuple[Layer, cv.Canvas]] = []
        self._stack = ft.Stack(
            [ft.Image(src="world.png", fit=ft.BoxFit.FILL, gapless_playback=True,
                      filter_quality=ft.FilterQuality.MEDIUM, left=0, top=0, right=0, bottom=0),
             cv.Canvas(on_resize=self._resized, resize_interval=60, left=0, top=0, right=0, bottom=0)],
            expand=True)
        self.aspect_ratio = 2
        self.border_radius = 8
        self.clip_behavior = ft.ClipBehavior.ANTI_ALIAS
        self._zoom = 1.0
        self._viewer = ft.InteractiveViewer(
            content=ft.GestureDetector(self._stack, on_tap_up=self._tapped,
                                       mouse_cursor=ft.MouseCursor.PRECISE),
            min_scale=1, max_scale=8, scale_factor=550,     # higher is gentler per wheel click
            on_transform_changed=self._zoomed)
        self.content = self._viewer

    @property
    def ready(self) -> bool:
        """True once the map is on screen and has a size."""
        return self._p is not None

    def add_layer(self, layer: Layer) -> None:
        canvas = cv.Canvas(visible=layer.visible, left=0, top=0, right=0, bottom=0)
        self._layers.append((layer, canvas))
        self._stack.controls.append(canvas)

    def redraw(self, *names: str) -> None:
        """Redraw the named layers, or all of them. The caller updates the page."""
        if not self._p:
            return
        for layer, canvas in self._layers:
            canvas.visible = layer.visible
            if layer.visible and (not names or layer.name in names):
                canvas.shapes = layer.draw(self._p, self.scene)

    async def reset_zoom(self) -> None:
        await self._viewer.reset(200)

    def _zoomed(self, e: ft.InteractiveViewerTransformEvent) -> None:
        zoom = e.scale
        if self._p and abs(zoom / self._zoom - 1) > 0.02:     # panning alone needs no redraw
            self._zoom = zoom
            self._p = Projection(self._p.width, self._p.height, zoom)
            self.redraw()
            self.update()

    async def _resized(self, e: cv.CanvasResizeEvent) -> None:
        if e.width > 0 and e.height > 0:
            if self._zoom != 1:
                await self._viewer.reset()
                self._zoom = 1.0
            self._p = Projection(e.width, e.height)
            self.redraw()
            self.update()

    def _tapped(self, e: ft.TapEvent) -> None:
        if self._p and e.local_position:
            self._on_pick(*self._p.latlon(e.local_position.x, e.local_position.y))
