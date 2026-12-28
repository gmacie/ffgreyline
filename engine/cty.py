"""Countries: callsign lookup and search.

The list comes from the best source available: our own copy of CTY.DAT, one that
JTDX or WSJT-X keeps, Logger32's cty.xml, or the built-in list of the 340 DXCC
entities and their main prefixes, which is always there.
"""
from __future__ import annotations

import csv
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from engine.logs import DXCC
from engine.settings import ASSETS

URL = "https://www.country-files.com/cty/cty.dat"
MAX_AGE = 30 * 86400
_LATLON = re.compile(r"<([-\d.]+)/([-\d.]+)>")
_EXTRAS = re.compile(r"\([^)]*\)|\[[^\]]*\]|<[^>]*>|\{[^}]*\}|~[^~]*~")
_PORTABLE = {"P", "M", "MM", "AM", "A", "QRP", "LH"}
_ALIASES = {"USA": "United States", "US": "United States", "UK": "England", "HOLLAND": "Netherlands"}


@dataclass(frozen=True)
class Entity:
    name: str
    prefix: str
    continent: str
    lat: float
    lon: float           # east positive (CTY.DAT itself is west positive)
    dxcc: bool = True    # False for the CQ/WAE-only entries, marked * in the file


@dataclass(frozen=True)
class Place:
    """A search result: somewhere to point at."""
    label: str
    detail: str
    lat: float
    lon: float
    dxcc: int = 0           # 0 when the country isn't known, as for a grid


class Cty:
    source = "CTY.DAT"

    def __init__(self, text: str = ""):
        self.entities: list[Entity] = []
        self._prefixes: dict[str, tuple[Entity, float, float]] = {}
        self._calls: dict[str, tuple[Entity, float, float]] = {}
        for record in text.split(";"):
            self._add(record)

    def _add(self, record: str) -> None:
        parts = record.strip().split(":", 8)
        if len(parts) < 9:
            return
        f = [p.strip() for p in parts]
        try:
            lat, lon = float(f[4]), -float(f[5]) + 0.0
        except ValueError:
            return                          # not a country record
        ent = Entity(f[0], f[7].lstrip("*").upper(), f[3], lat, lon, not f[7].startswith("*"))
        self.entities.append(ent)
        for token in f[8].split(","):
            token = token.strip()
            where = _LATLON.search(token)
            lat, lon = (float(where[1]), -float(where[2])) if where else (ent.lat, ent.lon)
            key = _EXTRAS.sub("", token).strip().upper()
            if key.startswith("="):
                self._calls.setdefault(key[1:], (ent, lat, lon))
            elif key:
                self._prefixes.setdefault(key, (ent, lat, lon))
        self._prefixes.setdefault(ent.prefix, (ent, ent.lat, ent.lon))

    @property
    def dxcc_count(self) -> int:
        return sum(e.dxcc for e in self.entities)

    def lookup(self, call: str) -> tuple[Entity, float, float] | None:
        """Entity for a callsign or prefix, by exact call then longest prefix."""
        call = call.strip().upper()
        if call in self._calls:
            return self._calls[call]
        parts = [p for p in call.split("/") if p]
        if len(parts) > 1:
            keep = [p for p in parts if p not in _PORTABLE and not p.isdigit()]
            if not keep:
                return None
            call = min(keep, key=len)       # KH6/N4LR and N4LR/KH6 are both Hawaii
            if call in self._calls:
                return self._calls[call]
        elif parts:
            call = parts[0]
        for n in range(len(call), 0, -1):
            if call[:n] in self._prefixes:
                return self._prefixes[call[:n]]
        return None

    def search(self, text: str, limit: int = 8) -> list[Place]:
        """Match a country name, prefix or callsign, best first."""
        q = " ".join(text.upper().split())
        if not q:
            return []
        out: list[Place] = []
        seen: set[str] = set()

        def add(e: Entity, lat: float, lon: float, call: str = "") -> None:
            if e.name not in seen:
                seen.add(e.name)
                label = f"{call} ({e.name})" if call else e.name
                out.append(Place(label, f"{e.prefix}  {e.continent}", lat, lon,
                                 int(DXCC.get(e.prefix, 0))))

        def entity(e: Entity) -> None:
            add(e, e.lat, e.lon)

        if q in _ALIASES:
            for e in self.entities:
                if e.name == _ALIASES[q]:
                    entity(e)
        for e in self.entities:
            if e.prefix == q:
                entity(e)
        names = [(e, e.name.upper()) for e in self.entities]
        if q in self._prefixes:
            entity(self._prefixes[q][0])
        elif any(c.isdigit() for c in q) and " " not in q and (hit := self.lookup(q)):
            is_call = len(q) > 3
            add(*hit, call=q if is_call else "")
        for e, n in names:
            if n.startswith(q):
                entity(e)
        if len(q) >= 2:
            for e, n in names:
                if any(w.startswith(q) for w in re.split(r"[ .&/()\-]+", n)):
                    entity(e)
        if len(q) >= 3:
            for e, n in names:
                if q in n:
                    entity(e)
        return out[:limit]


def built_in() -> Cty:
    """The 340 DXCC entities with their main prefixes. Needs nothing but the app itself."""
    cty = Cty()
    cty.source = "the built-in list"
    with open(ASSETS / "countries.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            e = Entity(r["name"], r["prefix"], r["continent"], float(r["lat"]), float(r["lon"]))
            cty.entities.append(e)
            cty._prefixes[e.prefix] = (e, e.lat, e.lon)
    return cty


def from_club_log(path: Path) -> Cty:
    """Logger32 keeps Club Log's cty.xml up to date. It adds every prefix and
    callsign exception in force today to the built-in list."""
    cty = built_in()
    by_number = {int(DXCC[e.prefix]): e for e in cty.entities}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    for section in ET.parse(path).getroot():
        table = {"prefixes": cty._prefixes, "exceptions": cty._calls}.get(section.tag.split("}")[-1])
        if table is None:
            continue
        for item in section:
            v = {c.tag.split("}")[-1]: c.text or "" for c in item}
            e = by_number.get(int(v.get("adif") or 0))
            if e and v.get("call") and (v.get("start") or "0")[:19] <= now <= (v.get("end") or "9")[:19]:
                table[v["call"].upper()] = (e, e.lat, e.lon)
    if len(cty._prefixes) < 1000:
        raise ValueError(f"{path} is incomplete")
    cty.source = "Logger32"
    return cty


def load_cached(path: Path) -> Cty | None:
    try:
        cty = Cty(path.read_text(encoding="latin-1"))
    except (OSError, ValueError):
        return None
    return cty if cty.dxcc_count >= 300 else None


def find_on_pc(logger32: str) -> Cty | None:
    """The newest good cty.dat that JTDX or WSJT-X keeps, or else Logger32's list."""
    local = Path(os.environ.get("LOCALAPPDATA") or "none")
    files = [p for app in ("JTDX", "WSJT-X", "WS") for p in local.glob(f"{app}*/cty.dat")]
    for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
        if cty := load_cached(p):
            cty.source = p.parent.name
            return cty
    try:
        return from_club_log(Path(logger32) / "cty.xml")
    except (OSError, ValueError, KeyError, ET.ParseError):
        return None


def is_stale(path: Path) -> bool:
    try:
        return time.time() - path.stat().st_mtime > MAX_AGE
    except OSError:
        return True


def download(path: Path) -> Cty:
    """Fetch a new copy. The old file is only replaced by one that parses properly."""
    req = urllib.request.Request(URL, headers={"User-Agent": "FFGreyline/2 (N4LR)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        text = r.read().decode("latin-1")
    cty = Cty(text)
    if cty.dxcc_count < 300:
        raise ValueError("the site didn't send a country file")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".new")
    tmp.write_text(text, encoding="latin-1", newline="")
    tmp.replace(path)
    return cty
