"""Each logger's reader. The Access ones build a real .mdb, so they only run on Windows."""
import os
import sqlite3
import subprocess
import sys

import pytest

from engine import logs

BANDS = ["160m", "80m", "40m", "30m"]
windows = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows' Access engine")


def make_mdb(path, *statements):
    script = ("$ErrorActionPreference='Stop';$s='Provider=Microsoft.Jet.OLEDB.4.0;Data Source='+$env:MDB;"
              "$x=New-Object -ComObject ADOX.Catalog;[void]$x.Create($s);$x.ActiveConnection.Close();"
              "$c=New-Object System.Data.OleDb.OleDbConnection($s);$c.Open();"
              "foreach($q in $env:SQL.Split('|')){$k=$c.CreateCommand();$k.CommandText=$q;"
              "[void]$k.ExecuteNonQuery()};$c.Close()")
    shell = os.path.join(os.environ["SystemRoot"], "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
    subprocess.run([shell, "-NoProfile", "-Command", script], check=True,
                   env=dict(os.environ, MDB=str(path), SQL="|".join(statements)))


@windows
def test_n3fjp_database(tmp_path):
    db = tmp_path / "LogData.mdb"
    row = "INSERT INTO tblContacts VALUES ('JA1ABC','{}','FT8','339','{}','{}')"
    make_mdb(db, "CREATE TABLE tblContacts (fldCall TEXT(20), fldBand TEXT(5), fldMode TEXT(10), "
                 "fldCountryDXCC TEXT(5), fldQSLR TEXT(1), fldQSLConfByR TEXT(10))",
             row.format("160", "N", "L"), row.format("80", "Y", ""), row.format("40", "N", "E"))
    log = logs.open_log("N3FJP", str(db), None)
    assert log.count == 3
    assert log.needed(339, BANDS) == ["40m", "30m"]
    assert log.needed(339, BANDS, "worked") == ["30m"]


@windows
def test_dxkeeper_database(tmp_path):
    db = tmp_path / "mylog.mdb"
    row = "INSERT INTO QSOs VALUES ('JA1ABC','{}','CW','339','{}','{}','{}')"
    make_mdb(db, "CREATE TABLE QSOs ([Call] TEXT(13), [Band] TEXT(6), [Mode] TEXT(12), [DXCCID] TEXT(3), "
                 "[QSL_Rcvd] TEXT(1), [APP_DXKeeper_LotW_QSL_RCVD] TEXT(1), [PrimaryInvalid] TEXT(1))",
             row.format("160M", "", "Y", "N"), row.format("80M", "V", "", "N"),
             row.format("40M", "", "R", "N"), row.format("30M", "Y", "", "Y"))
    log = logs.open_log("DXKeeper", str(db), None)
    assert log.count == 4
    assert log.needed(339, BANDS) == ["40m", "30m"]
    assert log.needed(339, BANDS, "worked") == ["30m"]


def test_n3fjp_lotw_without_qsl_received():
    r = logs.N3FJP.record("JA1ABC", "160", "FT8", "339", "N", "L")
    assert r.get("LOTW_QSL_RCVD") == "Y" and "QSL_RCVD" not in r
    assert "QSL_RCVD" not in logs.N3FJP.record("JA1ABC", "160", "FT8", "339", "Y", "E")


def test_log4om_database(tmp_path):
    path = tmp_path / "log.SQLite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE log (callsign, band, mode, qsodate, dxcc, gridsquare, qsoconfirmations)")
    for band, conf in (("160m", '[{"CT":"LOTW","R":"Yes"}]'), ("80m", '[{"CT":"EQSL","R":"Yes"}]')):
        db.execute("INSERT INTO log VALUES ('JA1ABC', ?, 'FT8', '2026-01-01 00:00:00', 339, '', ?)", (band, conf))
    db.commit()
    db.close()
    log = logs.open_log("Log4OM", str(path), None)
    assert log.needed(339, BANDS) == ["80m", "40m", "30m"]
    assert log.needed(339, BANDS, "worked") == ["40m", "30m"]
    assert log.status(339, BANDS) == (["40m", "30m"], ["80m"], ["160m"])


def test_log4om_log_is_found_from_its_settings(tmp_path, monkeypatch):
    path = tmp_path / "my.SQLite"
    path.write_bytes(b"")
    (tmp_path / "Log4OM2").mkdir()
    (tmp_path / "Log4OM2" / "config.json").write_text('{"x": "%s"}' % str(path).replace("\\", "\\\\"))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(logs, "_documents", lambda: set())
    assert logs.find_log("Log4OM") == str(path)
