"""Which countries are at their sunrise or sunset, and which are on the way."""
from __future__ import annotations

from dataclasses import dataclass

from engine import sun
from engine.cty import Cty
from engine.logs import DXCC

BANDS = ["160m", "80m", "60m", "40m", "30m"]
NORTH_AMERICA = {"K", "VE"}

# Countries too wide for one point: prefix -> (label, lat, lon) for each part.
SPLIT = {
    "K": [("W1", 42.5, -71.8), ("W2", 42.5, -75), ("W3", 40.5, -77), ("W4", 34.5, -83), ("W5", 33, -97),
          ("W6", 36.5, -119.5), ("W7", 43, -114), ("W8", 40.5, -82.5), ("W9", 41.5, -88.5), ("W0", 41.5, -97)],
    "VE": [("VO1", 48, -54), ("VE1", 45.5, -63), ("VE2", 47.5, -72), ("VE3", 44.5, -79.5), ("VE4", 50.5, -98),
           ("VE5", 51.5, -106), ("VE6", 52.5, -113.5), ("VE7", 50, -122), ("VY1", 61, -135)],
    "UA": [("UA1", 59.9, 30.3), ("UA3", 55.7, 37.6), ("UA4", 53.2, 49), ("UA6", 45, 40)],
    "UA9": [("UA9 Urals", 56.8, 60.6), ("UA9 Novosibirsk", 55, 83), ("UA0 Irkutsk", 52.3, 104.3),
            ("UA0 Vladivostok", 43.1, 131.9), ("UA0 Kamchatka", 53, 158.6)],
    "BY": [("Beijing", 40, 116), ("Shanghai", 31, 121), ("Guangzhou", 23, 113), ("Chengdu", 30.6, 104),
           ("Urumqi", 43.8, 87.6)],
    "VK": [("VK2", -33.5, 150), ("VK3", -37.5, 145), ("VK4", -24, 150), ("VK5", -34.5, 138.7),
           ("VK6", -32, 116), ("VK7", -42.5, 147), ("VK8", -15, 131.5)],
    "PY": [("PY2", -23, -46), ("PY5", -27, -51), ("PY7", -8, -36), ("PY8", -3, -60)],
}


@dataclass(frozen=True)
class Spot:
    """A country, or one part of a wide one."""
    name: str
    tag: str            # short label for the map
    prefix: str
    dxcc: int
    lat: float
    lon: float


@dataclass(frozen=True)
class Event:
    t: float
    rise: bool          # True at sunrise, False at sunset
    spot: Spot


def spots(cty: Cty) -> list[Spot]:
    out = []
    for e in cty.entities:
        if not e.dxcc:
            continue
        n = int(DXCC.get(e.prefix, 0))
        parts = SPLIT.get(e.prefix)
        if parts:
            out += [Spot(tag if e.prefix == "UA9" else f"{e.name} {tag}", tag.split()[0] if tag[-1].isdigit() or " " in tag else e.prefix,
                         e.prefix, n, la, lo) for tag, la, lo in parts]
        else:
            out.append(Spot(e.name, e.prefix, e.prefix, n, e.lat, e.lon))
    return out


def sun_events(lat: float, lon: float, start: float, end: float) -> list[tuple[float, bool]]:
    """Every (time, is_sunrise) in the range."""
    out = []
    for d in sun.dark_periods(lat, lon, start, end):
        out += [(x, rise) for x, rise in ((d.sunset, False), (d.sunrise, True)) if x]
    return out


class Forecast:
    """Sunrise and sunset everywhere for a few days, so that moving through time is instant."""

    def __init__(self, places: list[Spot], home: tuple[float, float], day: float):
        self.start, self.end = day - 86400, day + 2 * 86400
        self.home = sun_events(*home, self.start, self.end)
        self.events = sorted((Event(t, rise, s) for s in places
                              for t, rise in sun_events(s.lat, s.lon, self.start, self.end)),
                             key=lambda e: e.t)

    def covers(self, t: float) -> bool:
        return self.start + 43200 <= t < self.end - 43200

    def at(self, t: float, window: float, ahead: float) -> list[Event]:
        """Events that are in their window now, or will be within `ahead` seconds.
        Ordered by event time: the ones about to leave come first."""
        return [e for e in self.events if t - window <= e.t <= t + window + ahead]

    def own(self, t: float, window: float) -> tuple[float, bool] | None:
        """Your own sunrise or sunset, if t is within its window."""
        near = min(self.home, key=lambda e: abs(e[0] - t), default=None)
        return near if near and abs(near[0] - t) <= window else None

    def next_own(self, t: float, rise: bool) -> float | None:
        return next((x for x, r in self.home if r == rise and x >= t), None)
