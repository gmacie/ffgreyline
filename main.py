"""FFGreyline: when is it dark at both ends? In honor of K2FF. 73 de N4LR"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import flet as ft

from engine import __version__, cty, greyline, grid, logs, settings, sun
from ui import theme as C
from ui.greylist import GreyList, color
from ui.timeline import Timeline
from ui.worldmap import GreylineLayer, GridLayer, NightLayer, PathLayer, Scene, StationLayer, WorldMap

DAY = 86400.0
CTY_FILE = settings.DATA / "cty.dat"


def utc(t: float, fmt: str = "%H:%M") -> str:
    # Rounded to the nearest minute, so 12:59:58 reads 13:00.
    return datetime.fromtimestamp(t + 30, timezone.utc).strftime(fmt)


def midnight(t: float) -> float:
    return t // DAY * DAY


def span(seconds: float) -> str:
    h, m = divmod(max(0, round(seconds / 60)), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def text(value="", size=13, color=C.TEXT, bold=False, mono=False, **kw) -> ft.Text:
    return ft.Text(value, size=size, color=color, font_family=C.MONO if mono else None,
                   weight=ft.FontWeight.W_600 if bold else None, **kw)


def field(label: str, value: str = "", **kw) -> ft.TextField:
    return ft.TextField(label=label, value=value, text_size=14, dense=True, border_color=C.LINE,
                        focused_border_color=C.HOME, label_style=ft.TextStyle(color=C.MUTED), **kw)


class Finder:
    """Gives the log readers a DXCC number for a callsign that was logged without one."""
    def __init__(self, c: cty.Cty):
        self.cty = c

    def find(self, call: str) -> int:
        hit = self.cty.lookup(call)
        return int(logs.DXCC.get(hit[0].prefix, 0)) if hit else 0


class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.cfg = settings.load()
        self.cty = cty.load_cached(CTY_FILE) or cty.built_in()
        self.cty_ready = asyncio.Event()    # set once we've looked for a fuller list on this PC
        self.places: list[cty.Place] = []
        self.found: list[sun.Overlap] = []
        self.log: logs.Log | None = None
        self.log_note = "Reading your log…"
        self.forecast: greyline.Forecast | None = None
        self.spots: list[greyline.Spot] = []
        self.playing = False
        self.live = True
        self.selected: float | None = None
        now = time.time()
        self.start_day = midnight(now)
        self.days = self.cfg.default_days
        self.scene = Scene(now, (self.cfg.home_lat, self.cfg.home_lon), self.cfg.home_name)

        page.title = f"FFGreyline {__version__}"
        page.theme_mode = ft.ThemeMode.DARK
        page.theme = page.dark_theme = ft.Theme(color_scheme_seed=C.HOME)
        page.bgcolor = C.BG
        page.padding = 14
        if not page.web:
            page.window.width, page.window.height = 1480, 860
            page.window.icon = "icon.ico"
            page.window.min_width, page.window.min_height = 1140, 680
        self.build()
        self.set_time(now)
        self.recalculate()

    # ---- layout ---------------------------------------------------------
    def build(self) -> None:
        self.clock = text(size=22, bold=True, mono=True)
        self.home_label = text(color=C.HOME, bold=True, size=14)
        self.target = field("DX: country, prefix, callsign or grid", autofocus=True, expand=True,
                            on_change=self.on_target_typed, on_submit=self.on_target_submit)
        self.suggest = ft.Column(spacing=0, visible=False)
        self.dx_info = text(color=C.MUTED, size=12)
        self.dx_needs = text(size=14, visible=False)
        self.dx_dxcc = 0
        self.start_field = field("Start (UTC)", utc(self.start_day, "%Y-%m-%d"), width=124,
                                 on_submit=self.on_start, on_blur=self.on_start)
        self.days_pick = ft.SegmentedButton(
            segments=[ft.Segment(value=str(d), label=ft.Text(str(d) + ("d" if d < 100 else ""), no_wrap=True, size=13)) for d in self.day_choices()],
            selected=[str(self.days)], show_selected_icon=False, on_change=self.on_days)
        self.status = text(size=16, bold=True)
        self.status_sub = text(size=12, color=C.MUTED)
        self.message = text(size=12, color=C.MUTED)
        self.results = ft.ListView(expand=True, spacing=2)

        self.build_greyline()
        self.station_panel = ft.Column([
            ft.Row([self.target]),
            self.suggest,
            self.dx_info,
            self.dx_needs,
            ft.Container(height=2),
            ft.Row([self.start_field, self.days_pick], spacing=10),
            ft.Divider(height=8, color=C.LINE),
            self.status, self.status_sub,
            self.results,
            ft.Row([ft.TextButton("Export", icon=ft.Icons.SAVE_ALT, on_click=self.export)],
                   alignment=ft.MainAxisAlignment.END),
        ], spacing=8, expand=True)
        self.view_pick = ft.SegmentedButton(
            segments=[ft.Segment(value="greyline", label=ft.Text("Greyline now", no_wrap=True)),
                      ft.Segment(value="station", label=ft.Text("One station", no_wrap=True))],
            selected=[self.cfg.view if self.cfg.view == "station" else "greyline"],
            show_selected_icon=False, on_change=self.on_view)
        self.show_view()
        left = ft.Container(
            ft.Column([
                ft.Row([self.home_label,
                        ft.IconButton(ft.Icons.SETTINGS_OUTLINED, icon_size=20, icon_color=C.MUTED,
                                      tooltip="Settings", on_click=self.open_settings)],
                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                self.view_pick, self.grey_panel, self.station_panel,
                ft.Row([self.message]),
            ], spacing=8),
            width=420, bgcolor=C.PANEL, border_radius=8, padding=ft.Padding(16, 10, 16, 10))
        self.message.expand = True

        self.map = WorldMap(self.scene, self.on_map_pick)
        self.grid_layer, self.path_layer = GridLayer(), PathLayer()
        self.grid_layer.visible = self.cfg.show_grid
        self.path_layer.long_path = self.cfg.show_long_path
        for layer in (NightLayer(), self.grid_layer, self.path_layer, self.grey_layer, StationLayer()):
            self.map.add_layer(layer)

        self.timeline = Timeline(self.on_scrub)
        self.map_time = text(size=15, bold=True, mono=True)
        self.live_button = ft.FilledButton("Live", icon=ft.Icons.SCHEDULE, on_click=self.go_live)
        controls = ft.Row([
            ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Previous day", on_click=lambda e: self.step_day(-1)),
            self.map_time,
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Next day", on_click=lambda e: self.step_day(1)),
            self.live_button,
            self.play_button,
            ft.Container(expand=True),
            ft.IconButton(ft.Icons.ZOOM_OUT_MAP, tooltip="Whole map", on_click=self.whole_map),
            ft.Checkbox("Grid fields", value=self.cfg.show_grid, on_change=self.on_grid),
            ft.Checkbox("Long path", value=self.cfg.show_long_path, on_change=self.on_long_path),
        ], spacing=4)

        header = ft.Row([
            ft.Image(src="k2ff_spider.png", width=69, height=45, fit=ft.BoxFit.COVER, border_radius=4,
                     tooltip="K2FF, the DX Spider"),
            ft.Column([text("FFGreyline", 22, bold=True),
                       text("Dark at both ends. In honor of K2FF.", 12, C.MUTED)], spacing=0, expand=True),
            self.clock,
        ], spacing=12)

        self.page.add(ft.Column([
            header,
            ft.Row([left,
                    ft.Column([ft.Container(self.map, expand=True, alignment=ft.Alignment.CENTER),
                               controls, self.timeline], expand=True, spacing=6)],
                   expand=True, spacing=14, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ], expand=True, spacing=12))

    def day_choices(self) -> list[int]:
        return sorted({7, 10, 14, 30, self.days})

    # ---- greyline now ---------------------------------------------------
    def build_greyline(self) -> None:
        on = self.cfg.bands.split()
        self.band_picks = [ft.Checkbox(b, value=b in on, on_change=self.on_filter,
                                       label_style=ft.TextStyle(size=12), visual_density=ft.VisualDensity.COMPACT)
                           for b in greyline.BANDS]
        self.need_switch = ft.Switch(label="Only ones I need", value=self.cfg.needed_only, disabled=True,
                                     on_change=self.on_filter)
        self.na_check = ft.Checkbox("Hide US and Canada", value=self.cfg.hide_na, on_change=self.on_filter)
        self.kind_pick = ft.SegmentedButton(
            segments=[ft.Segment(value=v, label=ft.Text(n, no_wrap=True, size=13))
                      for v, n in (("both", "Both"), ("rise", "Their sunrise"), ("set", "Their sunset"))],
            selected=["both"], show_selected_icon=False, on_change=self.on_filter)
        self.own_text = text(size=16, bold=True)
        self.own_sub = text(size=12, color=C.MUTED)
        self.jump_rise = ft.OutlinedButton("", on_click=lambda e: self.jump_own(True))
        self.jump_set = ft.OutlinedButton("", on_click=lambda e: self.jump_own(False))
        self.jumps = ft.Row([self.jump_set, self.jump_rise], spacing=8)
        self.grey_list = GreyList(self.on_country)
        self.log_text = text(self.log_note, size=12, color=C.MUTED)
        self.grey_layer = GreylineLayer()
        self.play_button = ft.OutlinedButton("Play", icon=ft.Icons.PLAY_ARROW, on_click=self.toggle_play,
                                             tooltip="Run through your greyline in a few seconds")
        self.grey_panel = ft.Column([
            ft.Row([self.need_switch, self.na_check], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row(self.band_picks, spacing=0, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.kind_pick,
            ft.Divider(height=8, color=C.LINE),
            self.own_text, self.own_sub, self.jumps, self.grey_list, self.log_text,
        ], spacing=8, expand=True)

    @property
    def grey_view(self) -> bool:
        return self.cfg.view != "station"

    def show_view(self) -> None:
        self.grey_panel.visible = self.grey_layer.visible = self.grey_view
        self.station_panel.visible = not self.grey_view

    def on_view(self, e) -> None:
        self.cfg.view = list(self.view_pick.selected)[0]
        self.show_view()
        self.save()
        self.show_greyline()
        self.page.update()

    def on_filter(self, e) -> None:
        self.cfg.needed_only = bool(self.need_switch.value)
        self.cfg.hide_na = bool(self.na_check.value)
        self.cfg.bands = " ".join(c.label for c in self.band_picks if c.value)
        self.save()
        self.show_greyline()
        self.page.update()

    def rows_at(self, t: float) -> list[tuple[greyline.Event, str]]:
        c, bands = self.cfg, self.cfg.bands.split()
        kind = list(self.kind_pick.selected)[0]
        out = []
        for e in self.forecast.at(t, c.greyline_minutes * 60, c.ahead_minutes * 60):
            if c.hide_na and e.spot.prefix in greyline.NORTH_AMERICA or kind == ("set" if e.rise else "rise"):
                continue
            note = e.spot.prefix
            if self.log:
                need = self.log.needed(e.spot.dxcc, bands, c.need_until)
                if c.needed_only and not need:
                    continue
                note = ("Need " + " ".join(b[:-1] for b in need)) if need else "Nothing needed"
            out.append((e, note))
        return out

    def show_greyline(self) -> None:
        """Refresh the list, the map dots and your own greyline status for the map's time."""
        if not self.grey_view:
            self.map.redraw("greyline")
            return
        c, t = self.cfg, self.scene.t
        if not self.spots:
            self.spots = greyline.spots(self.cty)
        if not self.forecast or not self.forecast.covers(t):
            self.forecast = greyline.Forecast(self.spots, self.scene.home, midnight(t))
        f, window, ahead = self.forecast, c.greyline_minutes * 60, c.ahead_minutes * 60
        own = f.own(t, c.own_minutes * 60)
        rows = self.rows_at(t) if own else []
        self.jumps.visible = not own
        if own:
            what = "sunrise" if own[1] else "sunset"
            mins = round((own[0] - t) / 60)
            self.own_text.value = f"Your {what}" + (" now" if mins == 0 else f" in {mins} min" if mins > 0
                                                    else f" was {-mins} min ago")
            self.own_text.color = C.SUNRISE if own[1] else C.SUNSET
            here = sum(e.t - t <= window for e, _ in rows)
            names = len({e.spot.dxcc for e, _ in rows if e.t - t <= window})
            self.own_sub.value = (f"{names} {'country' if names == 1 else 'countries'} in the greyline, "
                                  f"{len(rows) - here} more on the way") if rows else \
                ("Check at least one band to see what you need" if c.needed_only and not c.bands else
                 "Nothing you need in the greyline right now" if c.needed_only else "Nothing in the greyline right now")
        else:
            nexts = [(x, r) for r in (True, False) if (x := f.next_own(t, r))]
            self.own_text.color = C.TEXT
            if nexts:
                x, rise = min(nexts)
                self.own_text.value = f"Your greyline starts in {span(x - c.own_minutes * 60 - t)}"
                self.own_sub.value = f"{'Sunrise' if rise else 'Sunset'} at {utc(x)}Z. See what will be there:"
            else:
                self.own_text.value, self.own_sub.value = "No sunrise or sunset at your QTH today", ""
            for b, r, name in ((self.jump_set, False, "Next sunset"), (self.jump_rise, True, "Next sunrise")):
                x = f.next_own(t, r)
                b.visible = x is not None
                b.content = f"{name} {utc(x)}Z" if x else ""
        self.grey_list.show(rows, t, window, ahead, self.scene.dx)
        self.scene.extra["greyline"] = [
            (e.spot.lat, e.spot.lon, e.spot.tag, color(e),
             -1 if e.t - t > window else 1 - abs(e.t - t) / window) for e, _ in rows]
        self.map.redraw("greyline")

    def jump_own(self, rise: bool) -> None:
        x = self.forecast and self.forecast.next_own(self.scene.t, rise)
        if x:
            self.on_scrub(x)

    def on_country(self, e: greyline.Event) -> None:
        self.choose(cty.Place(e.spot.name, e.spot.prefix, e.spot.lat, e.spot.lon, e.spot.dxcc))

    def toggle_play(self, e=None) -> None:
        self.playing = not self.playing
        self.show_play()
        self.page.update()
        if self.playing:
            self.page.run_task(self.play)

    def show_play(self) -> None:
        self.play_button.content = "Stop" if self.playing else "Play"
        self.play_button.icon = ft.Icons.STOP if self.playing else ft.Icons.PLAY_ARROW

    async def play(self) -> None:
        """From the start of the greyline you're in (or the next one) to its end."""
        own_w = self.cfg.own_minutes * 60
        self.live = False
        t = end = self.scene.t
        f = self.forecast
        if self.grey_view and f:
            own = f.own(t, own_w)
            x = own[0] if own else min((n for r in (True, False) if (n := f.next_own(t, r))), default=None)
            if x:
                t, end = x - own_w + 1, x + own_w - 1
        if end <= t:
            end = t + 5400
        while self.playing and t <= end:
            self.set_time(t)
            self.page.update()
            t += 30
            await asyncio.sleep(0.12)
        if self.playing:
            self.playing = False
            self.show_play()
            self.page.update()

    async def watch_log(self) -> None:
        """Open the log, then pick up new QSOs every minute."""
        await self.cty_ready.wait()
        key = None
        while True:
            want = self.log_choice()
            if want != key:
                key, self.log = want, None
                if not want[0]:
                    self.log_note = "No log chosen. Add yours in Settings to see what you need."
                else:
                    try:
                        log = await asyncio.to_thread(logs.open_log, *want, Finder(self.cty))
                        if want == self.log_choice():
                            self.log = log
                    except Exception as ex:
                        self.log_note = str(ex).splitlines()[0] if str(ex) else f"Couldn't read the log ({ex!r})"
                self.show_log()
            elif self.log:
                try:
                    if await asyncio.to_thread(self.log.refresh):
                        self.show_log()
                except Exception:       # busy or being saved: the next pass tries again
                    pass
            for _ in range(60):
                await asyncio.sleep(1)
                if self.log_choice() != key:
                    break

    def log_choice(self) -> tuple[str, str]:
        c = self.cfg
        if c.logger:
            return ("", "") if c.logger == "None" else (c.logger, c.log_path)
        found = settings.Path(logs.LOGGER32, logs.LOGBOOK + ".isd").exists()
        return ("Logger32", logs.LOGGER32) if found else ("", "")

    def show_log(self) -> None:
        if self.log:
            self.log_note = f"{self.log.count:,} QSOs from {self.log.source}"
        self.log_text.value = self.log_note
        self.need_switch.disabled = self.log is None
        if self.log is None:
            self.need_switch.value = False
        else:
            self.need_switch.value = self.cfg.needed_only
        self.show_needs()
        self.show_greyline()
        self.page.update()

    # ---- choosing the DX ------------------------------------------------
    def find(self, q: str) -> list[cty.Place]:
        q = q.strip()
        out = []
        if grid.is_grid(q):
            g = q[:2].upper() + q[2:4] + q[4:].lower()
            out.append(cty.Place(g, "Grid", *grid.to_latlon(g)))
        out += self.cty.search(q)
        return out[:8]

    def on_target_typed(self, e) -> None:
        self.places = self.find(self.target.value or "")
        self.suggest.controls = [
            ft.Container(ft.Row([text(p.label, expand=True, no_wrap=True), text(p.detail, 12, C.MUTED)]),
                         padding=ft.Padding(12, 7, 12, 7), ink=True, bgcolor=C.RAISED,
                         on_click=lambda e, p=p: self.choose(p))
            for p in self.places]
        self.suggest.visible = bool(self.places)
        self.page.update()

    def on_target_submit(self, e) -> None:
        q = self.target.value or ""
        places = self.find(q)
        if places:
            self.choose(places[0])
        elif q.strip():
            self.say(f"Nothing matches “{q.strip()}”. Try a prefix, a country or a grid.", C.ERROR)
            self.page.update()

    def on_map_pick(self, lat: float, lon: float) -> None:
        g = grid.from_latlon(lat, lon, 4)
        self.choose(cty.Place(g, "Grid", *grid.to_latlon(g)))

    def choose(self, p: cty.Place) -> None:
        self.scene.dx, self.scene.dx_name = (p.lat, p.lon), p.label
        self.dx_dxcc = p.dxcc
        self.target.value = p.label
        self.suggest.visible = False
        self.selected = None
        self.say("")
        self.map.redraw("path", "stations")
        self.show_greyline()
        self.recalculate()

    def show_needs(self) -> None:
        """Which low bands this country is still needed on, for the One station view."""
        self.dx_needs.visible = bool(self.scene.dx and self.log and self.dx_dxcc)
        if not self.dx_needs.visible:
            return
        groups = zip(("Need", "Not confirmed", "Done"), (C.GREY, C.SUNSET, C.MUTED),
                     self.log.status(self.dx_dxcc, greyline.BANDS))
        self.dx_needs.spans = [
            ft.TextSpan(f"{name} {' '.join(b[:-1] for b in bands)}     ",
                        ft.TextStyle(color=col, weight=None if name == "Done" else ft.FontWeight.W_600))
            for name, col, bands in groups if bands]

    # ---- dates ----------------------------------------------------------
    def on_start(self, e) -> None:
        try:
            d = datetime.strptime((self.start_field.value or "").strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if not 1970 < d.year < 2100:
                raise ValueError
        except ValueError:
            self.start_field.error = "YYYY-MM-DD"
            self.page.update()
            return
        self.start_field.error = None
        if d.timestamp() != self.start_day:
            self.start_day = d.timestamp()
            self.selected = None
            self.recalculate()
        else:
            self.page.update()

    def on_days(self, e) -> None:
        self.days = int(list(self.days_pick.selected)[0])
        self.recalculate()

    # ---- results --------------------------------------------------------
    def recalculate(self) -> None:
        s = self.scene
        self.home_label.value = f"{s.home_name}  {grid.from_latlon(*s.home)}"
        if s.dx:
            km, brg = sun.distance_bearing(s.home, s.dx)
            self.dx_info.value = (f"{grid.from_latlon(*s.dx, 4)}   {km * 0.621371:,.0f} mi / {km:,.0f} km   "
                                  f"SP {round(brg) % 360}°   LP {round(brg + 180) % 360}°")
            self.found = sun.overlaps(s.home, s.dx, self.start_day, self.start_day + self.days * DAY)
        else:
            self.dx_info.value = "Pick a DX station here, or click it on the map."
            self.found = []
        self.show_needs()
        self.show_results()
        self.show_status()
        self.show_day()
        self.page.update()

    def show_results(self) -> None:
        self.results.controls = [self.result_row(o) for o in self.found]
        if self.scene.dx and not self.found:
            self.results.controls = [text("No shared darkness in these dates. Try another season or the greyline "
                                          "windows on the strip below the map.", color=C.MUTED)]

    def result_row(self, o: sun.Overlap) -> ft.Control:
        next_day = midnight(o.end) > midnight(o.start)
        days = int((midnight(o.end) - midnight(o.start)) / DAY)
        return ft.Container(
            ft.Row([
                text(utc(o.start, "%a %b %d"), width=82, color=C.MUTED, size=12),
                ft.Column([
                    text(f"{utc(o.start)} – {utc(o.end)}Z" + (f" +{days}" if next_day else ""), 15, bold=True, mono=True),
                    text(f"{o.opens} to {o.closes[0].lower() + o.closes[1:] if not o.closes.startswith('DX') else o.closes}",
                         12, C.MUTED),
                ], spacing=1, expand=True),
                text(span(o.end - o.start), 13, C.DX, mono=True),
            ]),
            padding=ft.Padding(10, 6, 10, 6), border_radius=6, ink=True,
            bgcolor=C.RAISED if o.start == self.selected else None,
            on_click=lambda e: self.on_result(o))

    def on_result(self, o: sun.Overlap) -> None:
        self.live, self.selected = False, o.start
        self.set_time(o.start + 60)
        self.show_results()
        self.page.update()

    def show_status(self) -> None:
        s = self.scene
        if not s.dx:
            self.status.value, self.status_sub.value = "", ""
            return
        now = time.time()
        soon = sun.overlaps(s.home, s.dx, now, now + 2 * DAY)
        self.status.color = C.TEXT
        if soon and soon[0].start <= now + 1:
            self.status.value, self.status.color = "Dark at both ends now", C.DX
            self.status_sub.value = ("Stays that way for at least two days" if soon[0].closes == "Stays dark" else
                                     f"{span(soon[0].end - now)} left, until {utc(soon[0].end)}Z")
        elif soon:
            self.status.value = f"Opens in {span(soon[0].start - now)}"
            self.status_sub.value = f"{utc(soon[0].start, '%a')} {utc(soon[0].start)}Z, {soon[0].opens}"
        else:
            self.status.value = "Not dark at both ends in the next two days"
            self.status_sub.value = ""
        total = sum(o.end - o.start for o in self.found)
        if self.found:
            n = len(self.found)
            self.status_sub.value += f"   |   {n} period{'s' * (n != 1)} listed, {total / 3600:.1f} h"

    # ---- time -----------------------------------------------------------
    def set_time(self, t: float) -> None:
        self.scene.t = t
        self.map_time.value = datetime.fromtimestamp(t, timezone.utc).strftime("%a %b %d %Y  %H:%M") + "Z"
        self.live_button.disabled = self.live
        self.map.redraw("night")
        if midnight(t) != self.timeline.day:
            self.show_day()
        self.timeline.set_time(t)
        self.show_greyline()

    def show_day(self) -> None:
        s = self.scene
        rows = [(s.home_name, s.home, C.HOME)] + ([(s.dx_name, s.dx, C.DX)] if s.dx else [])
        self.timeline.show(midnight(s.t), rows, self.cfg.greyline_minutes)
        self.timeline.set_time(s.t)

    def on_scrub(self, t: float) -> None:
        self.live = False
        if self.playing:
            self.playing = False
            self.show_play()
        self.set_time(t)
        self.page.update()

    def step_day(self, n: int) -> None:
        self.on_scrub(self.scene.t + n * DAY)

    def go_live(self, e=None) -> None:
        self.live, self.playing = True, False
        self.show_play()
        if self.selected is not None:
            self.selected = None
            self.show_results()
        self.set_time(time.time())
        self.page.update()

    async def tick(self) -> None:
        drawn = 0.0
        while True:
            now = time.time()
            self.clock.value = datetime.fromtimestamp(now, timezone.utc).strftime("%H:%M:%S") + " UTC"
            if now - drawn >= 20:
                drawn = now
                self.show_status()
                if self.live:
                    self.set_time(now)
                self.page.update()
            else:
                self.clock.update()
            await asyncio.sleep(1 - time.time() % 1)

    # ---- map options ----------------------------------------------------
    async def whole_map(self, e) -> None:
        await self.map.reset_zoom()

    def on_grid(self, e) -> None:
        self.grid_layer.visible = self.cfg.show_grid = bool(e.control.value)
        self.map.redraw("grid")
        self.save()
        self.page.update()

    def on_long_path(self, e) -> None:
        self.path_layer.long_path = self.cfg.show_long_path = bool(e.control.value)
        self.map.redraw("path")
        self.save()
        self.page.update()

    # ---- settings, export, country file ---------------------------------
    def say(self, msg: str, color: str = C.MUTED) -> None:
        self.message.value, self.message.color = msg, color

    def save(self) -> bool:
        try:
            self.cfg.save()
            return True
        except OSError as ex:
            self.say(f"Couldn't save settings: {ex}", C.ERROR)
            return False

    def open_settings(self, e) -> None:
        c = self.cfg
        name = field("Name", c.home_name, width=440)
        g = field("Grid square (4 or 6 characters)", grid.from_latlon(c.home_lat, c.home_lon), width=440)
        lat = field("Latitude (north +)", f"{c.home_lat:.4f}", expand=True)
        lon = field("Longitude (east +)", f"{c.home_lon:.4f}", expand=True)
        days = field("Days to list at startup", str(c.default_days), expand=True)
        mins = field("Their greyline, ± minutes", str(c.greyline_minutes), expand=True)
        own = field("My greyline, ± minutes", str(c.own_minutes), expand=True)
        ahead = field("Show arrivals, minutes ahead", str(c.ahead_minutes), expand=True)
        kind, where = self.log_choice()
        logger = ft.Dropdown(label="Logger", value=kind or "None", width=150, dense=True, border_color=C.LINE,
                             options=[ft.DropdownOption(key=k, text=k) for k in logs.LOGGERS + ["None"]])
        path = field("Log file, or Logger32 folder", where, expand=True)

        def on_logger(e):
            path.value = logs.find_log(logger.value)
            problem.value = "" if path.value or logger.value == "None" else \
                f"Couldn't find your {logger.value} log. Click the folder to choose it."
            self.page.update()

        async def browse(e):
            picker = ft.FilePicker()
            if logger.value == "Logger32":
                chosen = await picker.get_directory_path(dialog_title="Logger32 folder")
            else:
                types = {"Log4OM": ["sqlite"], "N3FJP": ["mdb"], "DXKeeper": ["mdb"]}.get(
                    logger.value, ["adi", "adif"])
                files = await picker.pick_files(dialog_title=f"{logger.value} log", allowed_extensions=types,
                                                file_type=ft.FilePickerFileType.CUSTOM)
                chosen = files[0].path if files else None
            if chosen:
                path.value, problem.value = chosen, ""
                self.page.update()

        logger.on_select = on_logger
        until = ft.Dropdown(label="I need a band until it is", value=c.need_until, width=440, dense=True,
                            border_color=C.LINE,
                            options=[ft.DropdownOption(key="confirmed", text="Confirmed by LoTW or card"),
                                     ft.DropdownOption(key="worked", text="Worked")])
        problem = text(color=C.ERROR)

        def from_grid(e):
            if grid.is_grid(g.value):
                la, lo = grid.to_latlon(g.value)
                lat.value, lon.value = f"{la:.4f}", f"{lo:.4f}"
                self.page.update()

        def from_latlon(e):
            try:
                la, lo = float(lat.value), float(lon.value)
            except ValueError:
                return
            if abs(la) <= 90 and abs(lo) <= 180:
                g.value = grid.from_latlon(la, lo)
                self.page.update()

        def done(e):
            try:
                la, lo, d, m = float(lat.value), float(lon.value), int(days.value), int(mins.value)
                o, a = int(own.value), int(ahead.value)
                if not (abs(la) <= 90 and abs(lo) <= 180):
                    raise ValueError
            except ValueError:
                problem.value = "Latitude, longitude, days and minutes must be numbers in range."
                self.page.update()
                return
            if not (1 <= d <= 366 and 5 <= m <= 120 and 5 <= o <= 180 and 0 <= a <= 180):
                problem.value = "Days: 1 to 366. Theirs: 5 to 120. Mine: 5 to 180. Ahead: 0 to 180."
                self.page.update()
                return
            c.home_name, c.home_lat, c.home_lon = name.value.strip() or "Home", la, lo
            c.default_days, c.greyline_minutes, c.own_minutes, c.ahead_minutes = d, m, o, a
            c.need_until = until.value
            chosen = (logger.value, path.value.strip().strip('"'))
            if chosen[0] == "None":
                chosen = ("None", "")
            if chosen != (kind or "None", where):
                c.logger, c.log_path = chosen
            self.forecast = None
            self.scene.home, self.scene.home_name = (la, lo), c.home_name
            if self.save():
                self.say("Settings saved.")
            self.page.pop_dialog()
            self.map.redraw("path", "stations")
            self.show_greyline()
            self.recalculate()

        g.on_change, lat.on_change, lon.on_change = from_grid, from_latlon, from_latlon
        self.page.show_dialog(ft.AlertDialog(
            title="Settings", bgcolor=C.PANEL,
            content=ft.Column([name, g, ft.Row([lat, lon]), ft.Row([mins, own]), ft.Row([ahead, days]),
                               ft.Row([logger, path, ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="Choose the log",
                                                                   on_click=browse)]), until, problem],
                              width=440, tight=True, spacing=14),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=done)]))

    def export(self, e) -> None:
        if not self.found:
            self.say("Nothing to export yet. Pick a DX station first.", C.ERROR)
            self.page.update()
            return
        s = self.scene
        safe = "".join(ch if ch.isalnum() else "_" for ch in s.dx_name).strip("_")
        out = settings.EXPORTS / f"{safe}_{utc(self.start_day, '%Y%m%d')}_{self.days}d.txt"
        lines = ["FFGreyline: dark at both ends",
                 f"Home: {s.home_name} ({grid.from_latlon(*s.home)})",
                 f"DX:   {s.dx_name} ({grid.from_latlon(*s.dx, 4)})",
                 "", f"{'Start (UTC)':<18}{'End (UTC)':<18}{'Length':<10}{'Opens':<14}Closes"]
        lines += [f"{utc(o.start, '%Y-%m-%d %H:%M'):<18}{utc(o.end, '%Y-%m-%d %H:%M'):<18}"
                  f"{span(o.end - o.start):<10}{o.opens:<14}{o.closes}" for o in self.found]
        try:
            out.parent.mkdir(exist_ok=True)
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.say(f"Saved exports\\{out.name}")
        except OSError as ex:
            self.say(f"Couldn't export: {ex}", C.ERROR)
        self.page.update()

    async def refresh_cty(self) -> None:
        """Move up to the fullest country list on this PC, then try for a newer CTY.DAT."""
        have_own = self.cty.source == "CTY.DAT"
        if not have_own:
            folder = self.cfg.log_path if self.cfg.logger == "Logger32" else logs.LOGGER32
            found = await asyncio.to_thread(cty.find_on_pc, folder)
            if found:
                self.use_cty(found)
        self.cty_ready.set()
        if have_own and not cty.is_stale(CTY_FILE):
            return
        try:
            self.use_cty(await asyncio.to_thread(cty.download, CTY_FILE))
        except Exception:           # offline, or the site turned us away: what we have is fine
            if self.cty.source == "the built-in list":
                self.say("Using the built-in country list. For full callsign lookup, save cty.dat from "
                         "country-files.com in the data folder.")
                self.page.update()

    def use_cty(self, new: cty.Cty) -> None:
        self.cty = new
        self.spots, self.forecast = [], None
        self.show_greyline()
        self.page.update()


async def smoke_test(app: App) -> None:
    """For the release build: open, draw, show the next sunset, save, take a picture, close."""
    try:
        for _ in range(60):
            await asyncio.sleep(1)
            if app.map.ready:
                break
        if not app.map.ready:
            raise RuntimeError("the map never appeared")
        app.jump_own(False)
        app.cfg.save()
        await asyncio.sleep(3)
        (settings.DATA / "smoke.png").write_bytes(await app.page.take_screenshot())
        code = 0
    except Exception as ex:
        settings.DATA.mkdir(exist_ok=True)
        (settings.DATA / "smoke-error.txt").write_text(repr(ex), encoding="utf-8")
        code = 1
    SMOKE["code"] = code
    await app.page.window.close()
    await asyncio.sleep(5)
    os._exit(code)                      # in case closing the window wasn't enough


SMOKE = {"on": "--smoke-test" in sys.argv, "code": 1}


def main(page: ft.Page) -> None:
    page.enable_screenshots = SMOKE["on"]
    app = App(page)
    if SMOKE["on"]:
        page.run_task(smoke_test, app)
    page.run_task(app.tick)
    page.run_task(app.refresh_cty)
    page.run_task(app.watch_log)


if __name__ == "__main__":
    ft.run(main, assets_dir=str(settings.ASSETS))
    if SMOKE["on"]:
        sys.exit(SMOKE["code"])
