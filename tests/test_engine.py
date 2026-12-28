from datetime import datetime, timezone

import pytest

from engine import cty, grid, settings, sun

HOME = (30.925, -88.590)
SAMPLE = """Japan:                    25:  45:  AS:   36.40:  -138.38:    -9.0:  JA:
    7J,7K,JA,JE,JF,JG,
    JH,JI,JR,JS,=JA1ZZZ(25)[45];
Hawaii:                   31:  61:  OC:   21.12:   157.48:    10.0:  KH6:
    AH6,KH6,NH6,WH6;
United States:            05:  08:  NA:   37.60:    91.87:     5.0:  K:
    K,N,W,AA,=N4XYZ<21.0/157.0>;
Shetland Islands:         14:  27:  EU:   60.50:     1.50:     0.0:  *GM/s:
    =GM3ZET;
"""


def ts(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


def test_solstice_and_equinox():
    assert sun.subsolar(ts(2026, 6, 21, 12))[0] == pytest.approx(23.44, abs=0.02)
    assert sun.subsolar(ts(2026, 3, 20, 14, 46))[0] == pytest.approx(0, abs=0.02)


@pytest.mark.parametrize("dx", [(36.4, 138.38), (21.12, -157.48), (51, 10), (78, 16), (-53.08, 73.5)])
@pytest.mark.parametrize("start", [ts(2026, 6, 15), ts(2026, 12, 28), ts(2026, 3, 18)])
@pytest.mark.parametrize("home", [HOME, (36.4, 138.38)])
def test_overlaps_match_minute_by_minute_truth(home, dx, start):
    end = start + 4 * 86400
    found = sun.overlaps(home, dx, start, end)
    t = start + 30
    while t < end:
        both = sun.is_dark(*home, t) and sun.is_dark(*dx, t)
        assert both == any(o.start <= t < o.end for o in found) or \
            min(abs(t - e) for o in found for e in (o.start, o.end)) < 2
        t += 420


def test_polar_day_has_no_overlap():
    assert sun.overlaps(HOME, (78, 16), ts(2026, 6, 15), ts(2026, 6, 20)) == []


def test_overlap_labels():
    o = sun.overlaps(HOME, (36.4, 138.38), ts(2026, 12, 28), ts(2026, 12, 29))[0]
    assert (o.opens, o.closes) == ("DX sunset", "Your sunrise")


def test_cap_boundary_is_at_the_right_altitude():
    for t in (ts(2026, 6, 21, 3), ts(2026, 12, 21, 17), ts(2026, 3, 20, 9)):
        for alt in (-0.833, -18):
            for lat, lon in sun.terminator_cap(t, alt)[:181]:
                assert sun.elevation(lat, lon, t) == pytest.approx(alt, abs=0.01)


def inside(poly, lat, lon):
    hit = False
    for (la1, lo1), (la2, lo2) in zip(poly, poly[1:] + poly[:1]):
        if (la1 > lat) != (la2 > lat) and lon < (lat - la1) / (la2 - la1) * (lo2 - lo1) + lo1:
            hit = not hit
    return hit


def test_map_shading_covers_exactly_the_dark_area_all_year():
    for hours in range(0, 8760, 251):
        t = ts(2026, 1, 1) + hours * 3600
        for alt in (-0.833, -18):
            cap = sun.terminator_cap(t, alt)
            for lat in range(-85, 90, 17):
                for lon in range(-175, 180, 25):
                    e = sun.elevation(lat, lon, t)
                    if abs(e - alt) < 0.5:
                        continue
                    copies = sum(inside(cap, lat, lon - k) for k in (-360, 0, 360))
                    assert copies == (e < alt), (hours, alt, lat, lon)


def test_distance_and_path_end_at_target():
    km, brg = sun.distance_bearing(HOME, (36.4, 138.38))
    lat, lon = sun.path_points(HOME, brg, km)[-1]
    assert (lat, lon) == (pytest.approx(36.4, abs=1e-6), pytest.approx(138.38, abs=1e-6))
    lat, lon = sun.path_points(HOME, (brg + 180) % 360, 2 * 3.141592653589793 * 6371 - km)[-1]
    assert (lat, lon) == (pytest.approx(36.4, abs=1e-6), pytest.approx(138.38, abs=1e-6))


def test_grid():
    assert grid.from_latlon(*HOME) == "EM50qw"
    assert grid.to_latlon("JJ00") == (0.5, 1.0)
    for g in ("EM50qw", "RR99xx", "AA00aa", "PM95vq"):
        assert grid.from_latlon(*grid.to_latlon(g)) == g
    assert not grid.is_grid("ZZ99")


def test_cty_lookup():
    c = cty.Cty(SAMPLE)
    assert c.dxcc_count == 3
    for call in ("JH1ABC", "7J1AAA", "JR1ABC", "JA1ZZZ"):
        assert c.lookup(call)[0].name == "Japan"
    assert c.lookup("N4LR")[0].name == "United States"
    assert c.lookup("KH6/N4LR")[0].name == c.lookup("N4LR/KH6")[0].name == "Hawaii"
    assert c.lookup("N4LR/P")[0].name == "United States"
    assert c.lookup("N4XYZ")[1:] == (21.0, -157.0)
    assert c.lookup("JA1XYZ")[2] == 138.38


def test_search():
    c = cty.Cty(SAMPLE)
    assert c.search("jh")[0].label == "Japan"
    assert c.search("haw")[0].label == "Hawaii"
    assert c.search("usa")[0].label == "United States"
    assert c.search("JH1ABC")[0].label == "JH1ABC (Japan)"
    assert c.search("zzzz") == []


def test_old_settings_are_brought_over(tmp_path):
    old = tmp_path / "old.json"
    old.write_text('{"home_name": "Test", "home_lat": 10.5, "home_lon": "bad", "default_days": 7}')
    s = settings.load(tmp_path / "none.json", old)
    assert (s.home_name, s.home_lat, s.home_lon, s.default_days) == ("Test", 10.5, -88.59, 7)
    s.save(tmp_path / "new.json")
    assert settings.load(tmp_path / "new.json", old) == s


def test_greyline_window_and_arrivals():
    from engine import greyline
    c = cty.Cty(SAMPLE)
    places = greyline.spots(c)
    assert {s.dxcc for s in places} == {339, 110, 291}
    assert sum(s.prefix == "K" for s in places) == 10
    f = greyline.Forecast(places, HOME, ts(2026, 12, 28))
    japan = next(e for e in f.events if e.spot.prefix == "JA" and e.rise)
    has = lambda t: japan in f.at(t, 1800, 1800)
    assert [has(japan.t + m * 60) for m in (-61, -59, 0, 29, 31)] == [False, True, True, True, False]
    sunset = f.next_own(ts(2026, 12, 28, 19), False)
    assert abs(sun.elevation(*HOME, sunset) - sun.SUNSET_ALT) < 0.01
    assert f.own(sunset + 1700, 1800) == (sunset, False) and f.own(sunset + 1900, 1800) is None


def test_needed_bands(tmp_path):
    from engine import logs
    adif = tmp_path / "log.adi"
    rec = "<CALL:5>JA1AA<BAND:3>{}<QSO_DATE:8>20260101<TIME_ON:4>0000<DXCC:3>339{}<EOR>\n"
    adif.write_text("<EOH>" + rec.format("40m", "<LOTW_QSL_RCVD:1>Y") + rec.format("80m", "") + rec.format("60m", ""))
    log = logs.open_log("ADIF", str(adif), None)
    bands = ["160m", "80m", "60m", "40m"]
    assert log.needed(339, bands) == ["160m", "80m"]
    assert log.needed(339, bands, "worked") == ["160m"]
    assert log.needed(110, bands) == bands


def test_built_in_countries_are_complete():
    from engine.logs import DXCC
    c = cty.built_in()
    assert c.dxcc_count == 340 and len({DXCC[e.prefix] for e in c.entities}) == 340
    assert c.search("cambodia")[0].label == "Cambodia"
    assert all(abs(e.lat) <= 90 and abs(e.lon) <= 180 for e in c.entities)


def test_web_page_instead_of_country_file(tmp_path):
    page = tmp_path / "cty.dat"
    page.write_text("<script>a:b:c:d:0x165,x:f:g:h:i;var j=1;</script>")
    assert cty.load_cached(page) is None


def test_logger32_country_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "none"))
    item = "<prefix><call>{}</call><adif>{}</adif>{}</prefix>"
    many = "".join(item.format(f"Q{n}", 291, "") for n in range(1000))
    (tmp_path / "cty.xml").write_text(
        '<clublog xmlns="https://clublog.org/cty/v1.2"><prefixes>' + item.format("JH", 339, "") +
        item.format("XX1", 339, "<end>1990-01-01T00:00:00+00:00</end>") + many + "</prefixes><exceptions>"
        "<exception><call>N4XYZ</call><adif>110</adif></exception></exceptions></clublog>")
    c = cty.find_on_pc(str(tmp_path))
    assert c.lookup("JH1ABC")[0].name == "Japan" and c.lookup("N4XYZ")[0].name == "Hawaii"
    assert "XX1" not in c._prefixes
    assert cty.find_on_pc(str(tmp_path / "missing")) is None
