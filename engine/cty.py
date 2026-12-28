"""CTY.DAT: parsing, callsign lookup, search, and a local cached copy."""
from __future__ import annotations

import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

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


class Cty:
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
        ent = Entity(f[0], f[7].lstrip("*").upper(), f[3], float(f[4]), -float(f[5]) + 0.0,
                     not f[7].startswith("*"))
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
                out.append(Place(label, f"{e.prefix}  {e.continent}", lat, lon))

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


def load_cached(path: Path) -> Cty | None:
    try:
        cty = Cty(path.read_text(encoding="latin-1"))
    except (OSError, ValueError):
        return None
    return cty if cty.dxcc_count >= 300 else None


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
        raise ValueError("the downloaded CTY.DAT is incomplete")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".new")
    tmp.write_text(text, encoding="latin-1", newline="")
    tmp.replace(path)
    return cty
