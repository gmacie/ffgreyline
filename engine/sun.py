"""Sun position, darkness periods and overlaps. All times are UTC POSIX seconds."""
from __future__ import annotations

from dataclasses import dataclass
from math import acos, asin, atan2, cos, degrees, floor, pi, radians, sin

SUNSET_ALT = -0.833          # upper limb on the horizon, normal refraction
_J2000 = 946728000.0         # 2000-01-01 12:00 UTC as POSIX seconds
_STEP = 300.0


def subsolar(t: float) -> tuple[float, float]:
    """(lat, lon) in degrees of the point where the sun is overhead."""
    d = (t - _J2000) / 86400.0
    g = radians((357.529 + 0.98560028 * d) % 360)
    lam = radians((280.459 + 0.98564736 * d) % 360 + 1.915 * sin(g) + 0.020 * sin(2 * g))
    ecl = radians(23.439 - 0.00000036 * d)
    ra = degrees(atan2(cos(ecl) * sin(lam), cos(lam)))
    gmst = (280.46061837 + 360.98564736629 * d) % 360
    return degrees(asin(sin(ecl) * sin(lam))), (ra - gmst + 180) % 360 - 180


def elevation(lat: float, lon: float, t: float) -> float:
    """Geometric height of the sun above the horizon, in degrees."""
    slat, slon = subsolar(t)
    a, b = radians(lat), radians(slat)
    s = sin(a) * sin(b) + cos(a) * cos(b) * cos(radians(lon - slon))
    return degrees(asin(max(-1.0, min(1.0, s))))


def is_dark(lat: float, lon: float, t: float) -> bool:
    return elevation(lat, lon, t) < SUNSET_ALT


@dataclass(frozen=True)
class Dark:
    """One stretch of darkness. sunset/sunrise is None where the search ended first
    (polar night, or simply the edge of the range asked for)."""
    start: float
    end: float
    sunset: float | None
    sunrise: float | None


def dark_periods(lat: float, lon: float, start: float, end: float) -> list[Dark]:
    def crossing(a: float, b: float) -> float:
        dark_a = is_dark(lat, lon, a)
        while b - a > 1:
            m = (a + b) / 2
            if is_dark(lat, lon, m) == dark_a:
                a = m
            else:
                b = m
        return (a + b) / 2

    out: list[Dark] = []
    t, dark = start, is_dark(lat, lon, start)
    begun, sunset = start, None
    while t < end:
        n = min(t + _STEP, end)
        now = is_dark(lat, lon, n)
        if now != dark:
            x = crossing(t, n)
            if now:
                begun = sunset = x
            else:
                out.append(Dark(begun, x, sunset, x))
            dark = now
        t = n
    if dark:
        out.append(Dark(begun, end, sunset, None))
    return out


@dataclass(frozen=True)
class Overlap:
    """Both ends dark. opens/closes say which event bounds it."""
    start: float
    end: float
    opens: str      # "Your sunset", "DX sunset" or "Already dark"
    closes: str     # "Your sunrise", "DX sunrise" or "Stays dark"

    @property
    def minutes(self) -> int:
        return round((self.end - self.start) / 60)


def overlaps(home: tuple[float, float], dx: tuple[float, float],
             start: float, end: float) -> list[Overlap]:
    """Every shared-darkness period that touches start..end, with its true limits."""
    pad = 86400.0
    lo, hi = start - pad, end + pad
    a_list, b_list = dark_periods(*home, lo, hi), dark_periods(*dx, lo, hi)
    out = []
    for a in a_list:
        for b in b_list:
            s, e = max(a.start, b.start), min(a.end, b.end)
            if s >= e or e <= start or s >= end:
                continue
            opens = "Already dark" if s == lo else ("Your sunset" if a.start >= b.start else "DX sunset")
            closes = "Stays dark" if e == hi else ("Your sunrise" if a.end <= b.end else "DX sunrise")
            out.append(Overlap(max(s, start) if s == lo else s, min(e, end) if e == hi else e,
                               opens, closes))
    return sorted(out, key=lambda o: o.start)


def terminator_cap(t: float, altitude: float, n: int = 180) -> list[tuple[float, float]]:
    """Closed (lat, lon) outline of the area where the sun is below `altitude` (<= 0).

    Longitudes are unwrapped, so they can run past +/-180: draw the outline three
    times, shifted by -360, 0 and +360. An outline round a pole is closed along
    that pole's edge of the map.
    """
    slat, slon = subsolar(t)
    clat, clon = radians(-slat), slon + 180
    r = radians(90 + altitude)
    pts = []
    for i in range(n + 1):
        brg = 2 * pi * i / n
        lat = asin(sin(clat) * cos(r) + cos(clat) * sin(r) * cos(brg))
        dlon = atan2(sin(brg) * sin(r) * cos(clat), cos(r) - sin(clat) * sin(lat))
        lon = clon + degrees(dlon)
        if pts:
            while lon - pts[-1][1] > 180:
                lon -= 360
            while lon - pts[-1][1] < -180:
                lon += 360
        pts.append((degrees(lat), lon))
    # Start on the map itself, so three copies always cover it.
    base = 360 * floor((pts[0][1] + 180) / 360)
    pts = [(la, lo - base) for la, lo in pts]
    if abs(pts[-1][1] - pts[0][1]) > 180:
        pole = 90.0 if clat > 0 else -90.0
        pts += [(pole, pts[-1][1]), (pole, pts[0][1])]
    return pts


def distance_bearing(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    """Short-path great-circle distance (km) and initial bearing (degrees)."""
    p1, p2, dl = radians(a[0]), radians(b[0]), radians(b[1] - a[1])
    c = sin(p1) * sin(p2) + cos(p1) * cos(p2) * cos(dl)
    dist = 6371.0 * acos(max(-1.0, min(1.0, c)))
    brg = degrees(atan2(sin(dl) * cos(p2), cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl)))
    return dist, brg % 360


def path_points(a: tuple[float, float], bearing: float, km: float, n: int = 90) -> list[tuple[float, float]]:
    """Points along a great circle leaving `a` on `bearing` for `km`."""
    p1, l1, th = radians(a[0]), radians(a[1]), radians(bearing)
    out = []
    for i in range(n + 1):
        d = km / 6371.0 * i / n
        lat = asin(sin(p1) * cos(d) + cos(p1) * sin(d) * cos(th))
        lon = l1 + atan2(sin(th) * sin(d) * cos(p1), cos(d) - sin(p1) * sin(lat))
        out.append((degrees(lat), (degrees(lon) + 180) % 360 - 180))
    return out
