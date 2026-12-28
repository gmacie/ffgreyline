# FFGreyline

Shows which countries are at their sunrise or sunset while you are at yours, on a live
greyline map. For the low bands: 160, 80, 60, 40 and 30 meters. In honor of K2FF.

It never changes your log, and it sends nothing off your PC.

## Install

**The easy way:** download `FFGreyline.exe` from the
[latest release](https://github.com/gmacie/ffgreyline/releases), put it in a folder of its own,
and run it. You don't need Python. The program isn't code-signed, so Windows may say "Windows
protected your PC". If so, click **More info**, then **Run anyway**.

**From source:** install [Python](https://www.python.org/downloads/) 3.14 on Windows, download
this repository, and double-click `run.bat`.

Start by setting your location and logger in Settings (the gear). It works offline.

FFGreyline comes with a list of the 340 DXCC entities. For full callsign lookup it uses the
country file that JTDX, WSJT-X or Logger32 keeps, or a `cty.dat` from
[country-files.com](https://www.country-files.com/) saved in its `data` folder.

## Greyline now

Each country is a dot sliding left to right. The thin line is on the way in, the thick part is
the greyline, and the tick is their sunrise (SR) or sunset (SS). The map shows the same
countries, with rings for the ones on the way. Click one in the list to see its path.

- **Only ones I need** reads your log and shows the bands you still need.
- **Band boxes:** uncheck a band to ignore it, such as 160 on a noisy night. On 60m, which earns
  no DXCC credit, worked is enough.
- **Next sunset / Next sunrise** shows what will be there. **Play** runs through your greyline.
- The minutes, and whether you need a band worked or confirmed, are in Settings.

Large countries such as Russia, China, Australia and Brazil are split into regions.

## One station

Type a country, prefix, callsign or grid, or click the map, to list every period when both ends
are dark, and the bands you still need that country on. Click one to see it on the map. **Export** saves the list as a text file.

The strip under the map shows daylight, dark and greyline at each end. Click or drag it to
change the time, and **Live** returns to now.

## Works with

Logger32, Log4OM 2 (SQLite logbooks), N3FJP Amateur Contact Log, DXKeeper, and any ADIF file. LoTW and
paper cards count as confirmed. eQSL doesn't, because it doesn't count for DXCC. Choose your
logger in Settings, and FFGreyline looks for its log in the usual place. The log readers
come from [LRDigiMon](https://github.com/gmacie/LRDigiMon).

**Logger32 users:** Logger32 locks its database while it's open. Close it once with FFGreyline
running, and FFGreyline saves a copy to use alongside Logger32's audit trail. Until then it uses
your newest full ADIF export, if there is one.

Settings, the country list and the log copy are kept in a `data` folder beside the program. If you
share FFGreyline, send only the `.exe`.

## For developers

- `engine/` has the sun, grid, country, log and greyline code, with no UI in it.
- `ui/worldmap.py` is the map. Each feature is a `Layer`, added with `map.add_layer()`.
- `main.py` is the main screen.
- Run the tests with `python -m pytest`. `build_exe.bat` builds the `.exe` on your own PC.

To release, change `__version__` in `engine/__init__.py`, merge to `main`, then push a matching tag
such as `v2.1.0`. GitHub builds the `.exe` and attaches it to a pre-release.

Map data: Natural Earth (public domain). Country data: AD1C, [country-files.com](https://www.country-files.com/).

## License

[MIT](LICENSE)
