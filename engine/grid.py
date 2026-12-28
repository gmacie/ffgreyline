"""Maidenhead grid squares."""
import re

_GRID = re.compile(r"^[A-R]{2}[0-9]{2}([A-X]{2})?$", re.I)


def is_grid(text: str) -> bool:
    return bool(_GRID.match(text.strip()))


def to_latlon(grid: str) -> tuple[float, float]:
    """Centre of a 4- or 6-character square."""
    g = grid.strip().upper()
    if not is_grid(g):
        raise ValueError(f"{grid!r} is not a 4- or 6-character grid square")
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
    if len(g) == 6:
        return lat + (ord(g[5]) - 65 + 0.5) / 24, lon + (ord(g[4]) - 65 + 0.5) / 12
    return lat + 0.5, lon + 1.0


def from_latlon(lat: float, lon: float, chars: int = 6) -> str:
    x = (lon + 180) % 360
    y = min(max(lat + 90, 0.0), 179.999999)
    g = chr(65 + int(x // 20)) + chr(65 + int(y // 10)) + str(int(x % 20 // 2)) + str(int(y % 10))
    if chars == 6:
        g += chr(97 + int(x % 2 * 12)) + chr(97 + int(y % 1 * 24))
    return g
