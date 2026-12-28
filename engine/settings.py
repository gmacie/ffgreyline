"""Settings, kept in the app's own data folder."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

# In the packaged .exe the code unpacks to a temporary folder, so what we save goes
# beside the .exe instead.
CODE = Path(__file__).resolve().parent.parent
APP = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else CODE
ASSETS = CODE / "assets"
DATA = APP / "data"
EXPORTS = APP / "exports"
FILE = DATA / "settings.json"
OLD_FILE = Path.home() / ".dark_overlap_config.json"


@dataclass
class Settings:
    home_name: str = "Lucedale, MS"
    home_lat: float = 30.925
    home_lon: float = -88.590
    default_days: int = 10
    greyline_minutes: int = 30
    show_grid: bool = False
    show_long_path: bool = True
    view: str = "greyline"              # greyline or station
    own_minutes: int = 30               # your side of the greyline
    ahead_minutes: int = 30             # how early to show what's on the way
    bands: str = "160m 80m 60m 40m 30m"
    needed_only: bool = False
    need_until: str = "confirmed"       # confirmed or worked
    hide_na: bool = True                # hide US and Canada
    logger: str = ""                    # Logger32, Log4OM, N3FJP, ADIF, None, or "" to look
    log_path: str = ""

    def save(self, path: Path = FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".new")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)


def load(path: Path = FILE, old: Path = OLD_FILE) -> Settings:
    """Read settings; on the first run, bring them over from the old version."""
    s = Settings()
    for source in (path, old):
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for f in fields(s):
            if f.name in raw:
                try:
                    setattr(s, f.name, type(getattr(s, f.name))(raw[f.name]))
                except (TypeError, ValueError):
                    pass
        break
    if not (-90 <= s.home_lat <= 90 and -180 <= s.home_lon <= 180):
        s.home_lat, s.home_lon = Settings.home_lat, Settings.home_lon
    s.default_days = min(max(s.default_days, 1), 366)
    s.greyline_minutes = min(max(s.greyline_minutes, 5), 120)
    s.own_minutes = min(max(s.own_minutes, 5), 180)
    s.ahead_minutes = min(max(s.ahead_minutes, 0), 180)
    return s
