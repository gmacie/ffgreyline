"""Reads your log: Logger32, Log4OM 2, N3FJP, DXKeeper or any ADIF file. Never writes to it.

The readers come from LRDigiMon (github.com/gmacie/LRDigiMon, MIT license), kept
as close to the original as possible so that fixes can be copied across.
"""
import datetime as dt, glob, json, os, pathlib, re
import shutil, sqlite3, struct, subprocess, tempfile, time

from engine import settings

LOGGER32 = r"C:\Logger32"
LOGBOOK = "Logbook32"
COPY = str(settings.DATA / "log_copy.json")
EXPORTS = r"reports\*_all_*.adi"     # used only until the database is read once

LOGGERS = ["Logger32", "Log4OM", "N3FJP", "DXKeeper", "ADIF"]
PLAN = [(1.8, 2, "160m"), (3.5, 4, "80m"), (5, 5.5, "60m"), (7, 7.3, "40m"),
        (10.1, 10.15, "30m"), (14, 14.35, "20m"), (18, 18.2, "17m"),
        (21, 21.45, "15m"), (24.8, 25, "12m"), (28, 29.7, "10m"), (50, 54, "6m")]
FIELD = re.compile(r"<([A-Za-z0-9_]+):\d+[^>]*>([^<]*)")


def band_of(mhz):
    return next((b for lo, hi, b in PLAN if lo <= mhz <= hi), None)


class LogError(Exception):
    """A problem with the log or country file, worded for the person."""


# cty.dat identifies countries by prefix; this gives each its DXCC number.
# European-only extras (Sicily, Shetland...) map to the country they count as.
DXCC = dict(p.split(":") for p in (
    "1A:246 1S:247 3A:260 3B6:4 3B8:165 3B9:207 3C:49 3C0:195 3D2:176 3D2/C:489 "
    "3D2/R:460 3DA:468 3V:474 3W:293 3X:107 3Y/B:24 3Y/P:199 4J:18 4L:75 4O:514 "
    "4S:315 4U1I:117 4U1U:289 4U1V:206 4W:511 4X:336 5A:436 5B:215 5H:470 5N:450 "
    "5R:438 5T:444 5U:187 5V:483 5W:190 5X:286 5Z:430 6W:456 6Y:82 7O:492 7P:432 "
    "7Q:440 7X:400 8P:62 8Q:159 8R:129 9A:497 9G:424 9H:257 9J:482 9K:348 9L:458 "
    "9M2:299 9M6:46 9N:369 9Q:414 9U:404 9V:381 9X:454 9Y:90 A2:402 A3:160 A4:370 "
    "A5:306 A6:391 A7:376 A9:304 AP:372 BS7:506 BV:386 BV9P:505 BY:318 C2:157 "
    "C3:203 C5:422 C6:60 C9:181 CE:112 CE0X:217 CE0Y:47 CE0Z:125 CE9:13 CM:70 "
    "CN:446 CP:104 CT:272 CT3:256 CU:149 CX:144 CY0:211 CY9:252 D2:401 D4:409 "
    "D6:411 DL:230 DU:375 E3:51 E4:510 E5/N:191 E5/S:234 E6:188 E7:501 EA:281 "
    "EA6:21 EA8:29 EA9:32 EI:245 EK:14 EL:434 EP:330 ER:179 ES:52 ET:53 EU:27 "
    "EX:135 EY:262 EZ:280 F:227 FG:79 FH:169 FJ:516 FK:162 FK/C:512 FM:84 FO:175 "
    "FO/A:508 FO/C:36 FO/M:509 FP:277 FR:453 FS:213 FT/G:99 FT/J:124 FT/T:276 "
    "FT/W:41 FT/X:131 FT/Z:10 FW:298 FY:63 G:223 GD:114 GI:265 GJ:122 GM:279 "
    "GM/S:279 GU:106 GW:294 H4:185 H40:507 HA:239 HB:287 HB0:251 HC:120 HC8:71 "
    "HH:78 HI:72 HK:116 HK0/A:216 HK0/M:161 HL:137 HP:88 HR:80 HS:387 HV:295 HZ:378 "
    "I:248 IG9:248 IS:225 IT9:248 J2:382 J3:77 J5:109 J6:97 J7:95 J8:98 JA:339 "
    "JD/M:177 JD/O:192 JT:363 JW:259 JW/B:259 JX:118 JY:342 K:291 KG4:105 KH0:166 "
    "KH1:20 KH2:103 KH3:123 KH4:174 KH5:197 KH6:110 KH7K:138 KH8:9 KH8/S:515 "
    "KH9:297 KL:6 KP1:182 KP2:285 KP4:202 KP5:43 LA:266 LU:100 LX:254 LY:146 LZ:212 "
    "OA:136 OD:354 OE:206 OH:224 OH0:5 OJ0:167 OK:503 OM:504 ON:209 OX:237 OY:222 "
    "OZ:221 P2:163 P4:91 P5:344 PA:263 PJ2:517 PJ4:520 PJ5:519 PJ7:518 PY:108 "
    "PY0F:56 PY0S:253 PY0T:273 PZ:140 R1FJ:61 S0:302 S2:305 S5:499 S7:379 S9:219 "
    "SM:284 SP:269 ST:466 SU:478 SV:236 SV/A:180 SV5:45 SV9:40 T2:282 T30:301 "
    "T31:31 T32:48 T33:490 T5:232 T7:278 T8:22 TA:390 TA1:390 TF:242 TG:76 TI:308 "
    "TI9:37 TJ:406 TK:214 TL:408 TN:412 TR:420 TT:410 TU:428 TY:416 TZ:442 UA:54 "
    "UA2:126 UA9:15 UK:292 UN:130 UR:288 V2:94 V3:66 V4:249 V5:464 V6:173 V7:168 "
    "V8:345 VE:1 VK:150 VK0H:111 VK0M:153 VK9C:38 VK9L:147 VK9M:171 VK9N:189 "
    "VK9W:303 VK9X:35 VP2E:12 VP2M:96 VP2V:65 VP5:89 VP6:172 VP6/D:513 VP8:141 "
    "VP8/G:235 VP8/H:241 VP8/O:238 VP8/S:240 VP9:64 VQ9:33 VR:321 VU:324 VU4:11 "
    "VU7:142 XE:50 XF4:204 XT:480 XU:312 XW:143 XX9:152 XZ:309 YA:3 YB:327 YI:333 "
    "YJ:158 YK:384 YL:145 YN:86 YO:275 YS:74 YU:296 YV:148 YV0:17 Z2:452 Z3:502 "
    "Z6:522 Z8:521 ZA:7 ZB:233 ZC4:283 ZD7:250 ZD8:205 ZD9:274 ZF:69 ZK3:270 ZL:170 "
    "ZL7:34 ZL8:133 ZL9:16 ZP:132 ZS:462 ZS8:201 "
    ).split())


class Log:
    """What has been worked and confirmed. Each logger has its own reader below."""

    @staticmethod
    def _parse(text):
        r = {k.upper(): v.strip() for k, v in FIELD.findall(text)}
        return r if {"CALL", "BAND", "QSO_DATE", "TIME_ON"} <= r.keys() else None

    @staticmethod
    def _key(r):
        return r["CALL"], r["BAND"].lower(), r["QSO_DATE"], r["TIME_ON"][:4]

    def _index(self, qsos):
        self.count = len(qsos)
        self.worked, self.confirmed = set(), set()      # {(DXCC number, band)}
        for r in qsos:
            slot = int(r.get("DXCC") or 0), r["BAND"].lower()
            if slot[0]:
                self.worked.add(slot)
                if r.get("LOTW_QSL_RCVD") == "Y" or r.get("QSL_RCVD") == "Y":
                    self.confirmed.add(slot)

    def status(self, dxcc, bands):
        """(never worked, worked but not confirmed, done), each a list of bands."""
        new = [b for b in bands if (dxcc, b) not in self.worked]
        done = [b for b in bands if (dxcc, b) in self.confirmed or b == "60m" and b not in new]
        return new, [b for b in bands if b not in new and b not in done], done

    def needed(self, dxcc, bands, until="confirmed"):
        """The bands in `bands` where this country is still needed.
        60m earns no DXCC credit, so there working it is enough."""
        done = self.confirmed if until == "confirmed" else self.worked
        return [b for b in bands
                if (dxcc, b) not in (self.worked if b == "60m" else done)]


class Logger32Log(Log):
    """The Logger32 logbook, kept current.

    Logger32 locks its database while it is open. So: read the database when it
    is free and keep a copy in the data folder; while Logger32 is running, use
    that copy plus the audit trail, where Logger32 records each change at once.
    With no copy yet, the newest full ADIF export stands in for it.
    """
    # Database field number -> ADIF name
    DB_FIELDS = {4: "BAND", 5: "CALL", 12: "DXCC", 14: "GRIDSQUARE", 19: "MODE",
                 28: "QSL_RCVD", 61: "LOTW_QSL_RCVD"}
    KEEP = list(DB_FIELDS.values()) + ["QSO_DATE", "TIME_ON"]
    DB_RETRY_SEC = 30

    def __init__(self, folder):
        if not os.path.isdir(folder):
            raise LogError(f"Logger32 folder not found: {folder}\n"
                           "Choose the logger you use, and where its log is.")
        self.folder = folder
        self.db = os.path.join(folder, LOGBOOK + ".isd")
        self.audit = os.path.join(folder, "ADIF audit trail.txt")
        self.base = self.stamp = self.db_stamp = None
        self.next_try = 0
        self._load_copy()
        self._read_db()
        if self.base is None:
            self._load_export()
        self.refresh()

    # -- the database
    def _read_db(self):
        """Read the database if it changed and isn't locked. True if it was read."""
        if time.monotonic() < self.next_try:
            return False
        self.next_try = time.monotonic() + self.DB_RETRY_SEC
        try:
            st = os.stat(self.db)
            stamp = [st.st_mtime_ns, st.st_size]
            if stamp == self.db_stamp:
                return False
            mark = self._audit_mark()       # before the read, so nothing is missed
            with open(self.db, "rb") as f:
                data = f.read()
            st = os.stat(self.db)
            if [st.st_mtime_ns, st.st_size] != stamp:
                return False                # changed while being read
        except OSError:
            return False                    # Logger32 has it open
        try:
            base = self._decode(data)
        except (ValueError, KeyError, struct.error) as e:
            print(f"Note: couldn't decode {os.path.basename(self.db)} ({e}).")
            self.db_stamp = stamp           # don't retry until it changes
            return False
        self.base, self.db_stamp, self.mark = base, stamp, mark
        self.source = "Logger32 database"
        self._save_copy()
        return True

    @classmethod
    def _decode(cls, data):
        """Records are a date serial, then numbered fields: id, '$', length, text."""
        qsos = {}
        for m in re.finditer(rb"\xfe(\d+(?:\.\d+)?)\x01\x00\$", data):
            pos, last, f = m.end() - 3, 0, {}
            while pos + 5 <= len(data):
                num, mark, size = struct.unpack_from("<HBH", data, pos)
                if num != last + 1 or mark != 0x24:
                    break
                if num in cls.DB_FIELDS:
                    f[cls.DB_FIELDS[num]] = \
                        data[pos + 5:pos + 5 + size].decode("latin-1").strip()
                pos, last = pos + 5 + size, num
            if len(f) != len(cls.DB_FIELDS):
                raise ValueError("incomplete record")
            when = dt.datetime(1899, 12, 30) + \
                dt.timedelta(seconds=round(float(m[1]) * 86400))
            f["QSO_DATE"], f["TIME_ON"] = when.strftime("%Y%m%d"), when.strftime("%H%M%S")
            if not f["CALL"] or not f["BAND"] or not (f["DXCC"] or "0").isdigit():
                raise ValueError("unexpected layout")
            qsos[cls._key(f)] = f
        if not qsos:
            raise ValueError("no QSOs found")
        return qsos

    # -- the saved copy
    def _load_copy(self):
        try:
            with open(COPY, encoding="utf-8") as f:
                c = json.load(f)
            if c["db"] != os.path.normcase(os.path.abspath(self.db)):
                return                      # belongs to another logbook
            rows = [dict(zip(self.KEEP, q)) for q in c["qsos"]]
            self.base = {self._key(r): r for r in rows}
            self.db_stamp, self.mark = c["stamp"], c["audit"]
            self.source = "saved copy of the Logger32 database"
        except (OSError, ValueError, KeyError, TypeError):
            self.base = None

    def _save_copy(self):
        c = {"db": os.path.normcase(os.path.abspath(self.db)), "stamp": self.db_stamp,
             "audit": self.mark,
             "qsos": [[r[k] for k in self.KEEP] for r in self.base.values()]}
        try:
            with open(COPY + ".tmp", "w", encoding="utf-8") as f:
                json.dump(c, f, separators=(",", ":"))
            os.replace(COPY + ".tmp", COPY)
        except OSError as e:
            print("Note: couldn't save a copy of the log:", e)

    # -- the ADIF export, only until the database has been read once
    def _load_export(self):
        head, tail = os.path.split(os.path.join(self.folder, *EXPORTS.split("\\")))
        rx = re.compile(re.escape(tail).replace(r"\*", ".*"), re.I)
        files = [os.path.join(head, f) for f in os.listdir(head) if rx.fullmatch(f)] \
            if os.path.isdir(head) else []
        if not files:
            raise LogError(f"Can't read {self.db}.\nIf Logger32 is open, close it, start "
                     "FFGreyline once, then reopen Logger32.")
        export = max(files, key=os.path.getmtime)
        with open(export, encoding="latin-1") as f:
            text = f.read()
        self.base, top = {}, 0
        for rec in re.split(r"<EOR>", re.split(r"<EOH>", text, maxsplit=1, flags=re.I)[-1],
                            flags=re.I):
            r = self._parse(rec)
            if r:
                self.base[self._key(r)] = r
                top = max(top, int(r.get("APP_LOGGER32_QSO_NUMBER") or 0))
        # The audit trail counts from just after the export's last logged QSO.
        pos = start = 0
        try:
            with open(self.audit, "rb") as f:
                for line in f:
                    pos += len(line)
                    if b"APP_QSO_LOGGED" in line:
                        m = re.search(rb"APP_LOGGER32_QSO_NUMBER:\d+>(\d+)", line)
                        if m and int(m[1]) <= top:
                            start = pos
        except OSError:
            pass
        self.mark = self._audit_mark(start)
        self.source = os.path.basename(export)

    # -- the audit trail
    def _audit_mark(self, pos=None):
        """[position, preceding text], so a cleared audit trail is noticed."""
        try:
            with open(self.audit, "rb") as f:
                pos = f.seek(0, 2) if pos is None else pos
                f.seek(max(0, pos - 200))
                return [pos, f.read(min(pos, 200)).decode("latin-1")]
        except OSError:
            return [0, ""]

    def refresh(self):
        """Pick up changes to the log. True when needs were rebuilt."""
        fresh = self._read_db()
        if fresh and self.stamp:
            print(f"Log re-read from the database: {len(self.base):,} QSOs")
        year = dt.datetime.now(dt.timezone.utc).year    # rebuild at New Year
        try:
            s = os.stat(self.audit)
            stamp = (s.st_mtime_ns, s.st_size, year)
            if stamp == self.stamp and not fresh:
                return False
            pos = self.mark[0]
            if self._audit_mark(pos) != self.mark:
                pos = 0                                 # audit trail was cleared
            with open(self.audit, "rb") as f:
                f.seek(pos)
                lines = f.read().decode("latin-1").splitlines()
        except OSError:
            if self.stamp and not fresh:
                return False                            # busy; try again next time
            stamp, lines = (0, 0, year), []
        qsos = dict(self.base)
        for r in filter(None, map(self._parse, lines)):
            k = self._key(r)
            if "APP_QSO_DELETED" in r:
                qsos.pop(k, None)
            else:
                qsos[k] = {**qsos.get(k, {}), **r}
        self.stamp = stamp
        self._index(qsos.values())
        return True


class FileLog(Log):
    """A logger that keeps its log in one file, re-read whenever that changes."""
    RETRY_SEC = 5

    def __init__(self, path, cty):
        self.path, self.cty = path, cty
        self.stamp, self.next_try, self.trouble = None, 0, ""
        if not os.path.isfile(path):
            raise LogError(f"Log file not found: {path}")
        self.source = f"{self.label} ({os.path.basename(path)})"
        self.refresh()
        if self.stamp is None:
            raise LogError(f"Couldn't read {path}.\n{self.trouble}")

    def _stamp(self):
        stamp = [dt.datetime.now(dt.timezone.utc).year]
        for p in (self.path, self.path + "-wal"):       # -wal: SQLite's pending changes
            try:
                st = os.stat(p)
                stamp += [st.st_mtime_ns, st.st_size]
            except FileNotFoundError:
                pass
        return stamp

    def refresh(self):
        try:
            stamp = self._stamp()
            if stamp == self.stamp or time.monotonic() < self.next_try:
                return False
            self.next_try = time.monotonic() + self.RETRY_SEC
            qsos = self.read()
            if not qsos and self.stamp:
                return False                # emptied, or caught mid-save
        except (OSError, sqlite3.Error, subprocess.SubprocessError) as e:
            self.trouble = str(e)           # busy; try again shortly
            return False
        for r in qsos:
            r["CALL"] = r["CALL"].strip().upper()
            r["BAND"] = re.sub(r"\s", "", r["BAND"]).lower()
            if re.fullmatch(r"\d+", r["BAND"]):
                r["BAND"] += "m"            # N3FJP writes 20, not 20m
            # Fill in a blank country, but leave a recorded 0 (no valid entity) alone.
            dxcc = str("" if r.get("DXCC") is None else r["DXCC"]).strip()
            r["DXCC"] = dxcc if dxcc.isdigit() else self.cty.find(r["CALL"]) or 0
        self.stamp = stamp
        self._index([r for r in qsos if r["CALL"] and r["BAND"]])
        return True


class Log4OM(FileLog):
    """Log4OM 2's SQLite logbook. Safe to read while Log4OM is running."""
    label = "Log4OM"

    def read(self):
        uri = pathlib.Path(self.path).resolve().as_uri() + "?mode=ro"
        try:
            return self._query(uri)
        except sqlite3.OperationalError:
            if os.path.exists(self.path + "-wal"):
                raise
            return self._query(uri + "&immutable=1")
        except sqlite3.DatabaseError as e:
            raise LogError(f"{self.path} isn't a Log4OM 2 SQLite logbook ({e}).")

    @staticmethod
    def _query(uri):
        db = sqlite3.connect(uri, uri=True, timeout=2)
        try:
            have = {r[1].lower() for r in db.execute("PRAGMA table_info(log)")}
            want = ["callsign", "band", "mode", "qsodate", "dxcc", "gridsquare",
                    "qsoconfirmations"]
            missing = [w for w in want if w not in have]
            if missing:
                raise LogError("This isn't a Log4OM 2 logbook I recognize (missing: "
                               + ", ".join(missing) + ").")
            rows = db.execute(f"SELECT {', '.join(want)} FROM log").fetchall()
        finally:
            db.close()
        out = []
        for call, band, mode, date, dxcc, grid, conf in rows:
            r = {"CALL": call or "", "BAND": band or "", "MODE": mode or "",
                 "DXCC": dxcc, "GRIDSQUARE": grid or "",
                 "QSO_DATE": re.sub(r"\D", "", str(date))[:8]}
            r.update(Log4OM._confirmed(conf))
            out.append(r)
        return out

    @staticmethod
    def _confirmed(text):
        """[{"CT": "LOTW", "R": "Yes", ...}, ...]; only cards and LoTW count for DXCC."""
        out = {}
        try:
            for c in json.loads(text or "[]"):
                c = {k.upper(): str(v) for k, v in c.items()}
                field = {"LOTW": "LOTW_QSL_RCVD", "QSL": "QSL_RCVD"}.get(
                    c.get("CT", "").upper())
                if field and c.get("R", "")[:1].upper() in ("Y", "V"):  # Yes, Validated
                    out[field] = "Y"
        except (ValueError, AttributeError, TypeError):
            pass
        return out


class AccessLog(FileLog):
    """A log kept in an Access database, read with the Access engine that is part of
    Windows. That engine is 32-bit, hence the 32-bit PowerShell. It works on a
    temporary copy so that the live log is never opened by it."""
    TABLE, FIELDS = "", []
    SCRIPT = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
$c=$null;$why=''
foreach($p in 'Microsoft.Jet.OLEDB.4.0','Microsoft.ACE.OLEDB.16.0','Microsoft.ACE.OLEDB.12.0'){
  try{
    $b=New-Object System.Data.OleDb.OleDbConnectionStringBuilder
    $b['Provider']=$p;$b['Data Source']=$env:FFGREYLINE_MDB
    $c=New-Object System.Data.OleDb.OleDbConnection($b.ConnectionString)
    $c.Open();break
  }catch{$why+=$p+': '+$_.Exception.Message+' ';$c=$null}
}
if($c -eq $null){[Console]::Error.WriteLine($why);exit 2}
$q=$c.CreateCommand();$q.CommandText='SELECT * FROM ['+$env:FFGREYLINE_TABLE+']'
$r=$q.ExecuteReader()
$n=@{};for($i=0;$i -lt $r.FieldCount;$i++){$n[$r.GetName($i).ToLower()]=$i}
$w=@($env:FFGREYLINE_FIELDS.Split(','))
$m=@($w|Where-Object{-not $n.ContainsKey($_.ToLower())})
if($m.Count){[Console]::Error.WriteLine('missing fields: '+($m -join ', '));exit 3}
$o=@($w|ForEach-Object{$n[$_.ToLower()]})
$t=[string][char]9
while($r.Read()){
  $v=foreach($i in $o){([string]$r.GetValue($i)) -replace '\s+',' '}
  [Console]::Out.WriteLine($v -join $t)
}
$c.Close()
"""

    def read(self):
        root = os.environ.get("SystemRoot", r"C:\Windows")
        shell = os.path.join(root, "SysWOW64", "WindowsPowerShell", "v1.0",
                             "powershell.exe")
        if not os.path.isfile(shell):
            shell = "powershell"
        with tempfile.TemporaryDirectory(prefix="ffgreyline_") as tmp:
            copy = os.path.join(tmp, "log.mdb")
            shutil.copyfile(self.path, copy)
            env = dict(os.environ, FFGREYLINE_MDB=copy, FFGREYLINE_TABLE=self.TABLE,
                       FFGREYLINE_FIELDS=",".join(self.FIELDS))
            done = subprocess.run(
                [shell, "-NoProfile", "-NonInteractive", "-Command", self.SCRIPT],
                env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode:
            raise subprocess.SubprocessError(
                done.stderr.decode("utf-8", "replace").strip()[:500]
                or f"PowerShell stopped with code {done.returncode}")
        out = []
        for line in done.stdout.decode("utf-8", "replace").splitlines():
            v = line.split("\t")
            if len(v) != len(self.FIELDS):
                continue
            out.append(self.record(*v))
        return out

    @staticmethod
    def record(*values):
        raise NotImplementedError


class N3FJP(AccessLog):
    """N3FJP Amateur Contact Log's LogData.mdb."""
    label = "N3FJP"
    TABLE = "tblContacts"
    FIELDS = ["fldCall", "fldBand", "fldMode", "fldCountryDXCC", "fldQSLR", "fldQSLConfByR"]

    @staticmethod
    def record(call, band, mode, dxcc, rcvd, by):
        r = {"CALL": call, "BAND": band, "MODE": mode, "DXCC": dxcc}
        # Confirmed by: C card, L LoTW. E, Q and B don't count for DXCC. N3FJP often
        # leaves "QSL received" at N for a LoTW confirmation, so go by the letters.
        by = by.strip().upper()
        if "L" in by:
            r["LOTW_QSL_RCVD"] = "Y"
        if "C" in by or (not by and rcvd.strip().upper() == "Y"):
            r["QSL_RCVD"] = "Y"
        return r


class DXKeeper(AccessLog):
    """DXLab's DXKeeper log (.mdb)."""
    label = "DXKeeper"
    TABLE = "QSOs"
    FIELDS = ["Call", "Band", "Mode", "DXCCID", "QSL_Rcvd", "APP_DXKeeper_LotW_QSL_RCVD",
              "PrimaryInvalid"]

    @staticmethod
    def record(call, band, mode, dxcc, card, lotw, invalid):
        r = {"CALL": call, "BAND": band, "MODE": mode, "DXCC": dxcc}
        if invalid.strip().upper() == "Y":      # marked as not valid for DXCC
            r["DXCC"] = "0"
        for field, value in (("QSL_RCVD", card), ("LOTW_QSL_RCVD", lotw)):
            if value.strip().upper() in ("Y", "V"):         # yes, or verified (credited)
                r[field] = "Y"
        return r


class AdifLog(FileLog):
    """Any ADIF file: an export, or one that a program keeps up to date."""
    label = "ADIF"

    def read(self):
        with open(self.path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        if re.search(r"<EOH>", text, re.I):
            text = re.split(r"<EOH>", text, maxsplit=1, flags=re.I)[1]
        out = []
        for rec in re.split(r"<EOR>", text, flags=re.I):
            r = {k.upper(): v.strip() for k, v in FIELD.findall(rec)}
            if "BAND" not in r and r.get("FREQ"):
                try:
                    r["BAND"] = band_of(float(r["FREQ"])) or ""
                except ValueError:
                    pass
            if r.get("CALL") and r.get("BAND"):
                r.setdefault("QSO_DATE", "")
                out.append(r)
        if text.strip() and not out:
            raise LogError(f"No QSOs found in {self.path}. Is it an ADIF file?")
        return out


def _newest(paths):
    return max((p for p in paths if os.path.isfile(p)), key=os.path.getmtime, default="")


def _documents():
    home = os.path.expanduser("~")
    return {os.path.join(home, "Documents"),
            os.path.join(os.environ.get("OneDrive") or home, "Documents")}


def _find_log4om():
    """The logbook named in Log4OM's own settings."""
    found = []
    roots = [os.path.join(d, "LOG4OM2") for d in _documents()]
    roots.append(os.path.join(os.environ.get("APPDATA") or "none", "Log4OM2"))
    for root in roots:
        for path in glob.glob(os.path.join(glob.escape(root), "**", "*.json"), recursive=True):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read(5_000_000)
            except OSError:
                continue
            for m in re.findall(r'"([^"\r\n]+\.sqlite)"', text, re.I):
                found.append(m.replace("\\\\", "\\"))
    return _newest(found)


def find_log(kind):
    """Where this logger usually keeps its log; the most recently used one, or ''."""
    if kind == "Logger32":
        return LOGGER32 if os.path.isfile(os.path.join(LOGGER32, LOGBOOK + ".isd")) else ""
    if kind == "Log4OM":
        return _find_log4om()
    if kind == "N3FJP":
        return _newest(p for d in _documents() for p in glob.glob(os.path.join(
            glob.escape(d), "Affirmatech", "N3FJP Software", "*", "LogData.mdb")))
    if kind == "DXKeeper":
        return _newest(p for root in (r"C:\DXLab", r"C:\Program Files (x86)\DXLab")
                       for p in glob.glob(os.path.join(root, "DXKeeper", "*.mdb")))
    return ""


def open_log(kind, path, cty):
    path = path or find_log(kind)
    if not path:
        raise LogError(f"Choose your {kind} log in Settings.")
    if kind == "Logger32":
        return Logger32Log(path)
    return {"Log4OM": Log4OM, "N3FJP": N3FJP, "DXKeeper": DXKeeper,
            "ADIF": AdifLog}[kind](path, cty)
