#!/usr/bin/env python3
"""Fetch upcoming fixtures and write site/fixtures.json.

Sources
  J1/J2/J3 : data.j-league.or.jp (match search table)
  JFL      : www.jfl.or.jp (season schedule page)
  K1/K2    : www.kleague.com (getScheduleList.do JSON)

Venue coordinates and team names live in data/*.json. If a source fails, the
previous matches of that league are kept so one broken site never empties the page.
Standard library only.
"""
import datetime as dt
import html
import json
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "fixtures.json"
UA = "football-around-now/1.0 (+https://github.com/Kang-Hoon/football-around-now)"
KST = dt.timezone(dt.timedelta(hours=9))
# 'Today' anywhere on Earth (UTC-12), so evening games in the Americas are kept until their local day is over
TODAY = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=12)).date()

VENUES = json.loads((DATA / "venues.json").read_text(encoding="utf-8"))
TEAMS = json.loads((DATA / "teams.json").read_text(encoding="utf-8"))
OFFSEASON = json.loads((DATA / "offseason.json").read_text(encoding="utf-8"))
warnings = []


def warn(msg):
    warnings.append(msg)
    print("WARN", msg, file=sys.stderr)


def get(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "ignore")


def nfkc(s):
    return unicodedata.normalize("NFKC", s)


def strip(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def round_label(s):
    m = re.match(r"第(\d+)節", nfkc(s))
    return f"{m[1]}라운드" if m else nfkc(s)


def season_year(today):
    """Autumn-spring season label used by J.League / JFL (e.g. 2026 for 2026/27)."""
    return today.year if today.month >= 7 else today.year - 1


def jp_team(abbr):
    t = TEAMS["jp"].get(abbr)
    if not t:
        warn(f"unknown JP team {abbr!r}")
        return {"name": nfkc(abbr), "home": None}
    return t


def jp_venue(abbr, home_abbr):
    vid = "jp:" + abbr
    if vid in VENUES and "未定" not in abbr:
        return vid, False
    home = jp_team(home_abbr)["home"]
    if "未定" not in abbr and abbr:
        warn(f"unknown JP venue {abbr!r} (home {home_abbr}); using home ground")
    return home, True


def scrape_jleague():
    out = []
    year = season_year(TODAY)
    for fid, lg in [(1, "J1"), (2, "J2"), (3, "J3")]:
        s = get(f"https://data.j-league.or.jp/SFMS01/search?competition_years={year}&competition_frame_ids={fid}")
        n = 0
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
            c = [strip(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(c) < 9 or not re.match(r"\d\d/\d\d/\d\d", c[3]):
                continue
            y, m, d = c[3][:8].split("/")
            date = f"20{y}-{m}-{d}"
            n += 1
            if date < TODAY.isoformat():
                continue
            vid, tbd = jp_venue(c[8], c[5])
            if not vid:
                continue
            out.append(dict(lg=lg, d=date, t=c[4], h=jp_team(c[5])["name"], a=jp_team(c[7])["name"], v=vid, r=round_label(c[2]), vt=tbd))
        if n == 0:
            raise RuntimeError(f"{lg}: no rows parsed")
    return out


def scrape_jfl():
    year = season_year(TODAY)
    s = get(f"https://www.jfl.or.jp/jfl-pc/view/s.php?a=2591&f={year}A001_spc.html")
    out, n = [], 0
    for blk in re.split(r'<th colspan="6" class="season">', s)[1:]:
        head = nfkc(strip(blk.split("</th>")[0]))
        tentative = re.findall(r"(\d+)月(\d+)日", head)
        for row in re.findall(r"<tr>(.*?)</tr>", blk, re.S):
            def cell(cls):
                m = re.search(rf'class="{cls}">(.*?)</td>', row, re.S)
                return strip(m.group(1)) if m else ""
            dtext = cell("result-date")
            if not dtext:
                continue
            n += 1
            m = re.match(r"(\d+)月(\d+)日", dtext)
            approx = None
            if m:
                mo, da = int(m[1]), int(m[2])
            elif tentative:
                mo, da = int(tentative[0][0]), int(tentative[0][1])
                approx = " 또는 ".join(f"{int(a)}/{int(b)}" for a, b in tentative) + " 중"
            else:
                continue
            y = year if mo >= 7 else year + 1
            date = f"{y}-{mo:02d}-{da:02d}"
            if date < TODAY.isoformat():
                continue
            home, away = cell("team1"), cell("team2")
            vid, tbd = jp_venue(cell("place"), home)
            if not vid:
                continue
            t = cell("result-time")
            rec = dict(lg="JFL", d=date, t="" if "未定" in t else t, h=jp_team(home)["name"], a=jp_team(away)["name"],
                       v=vid, r=round_label(re.split(r"[（(]", head)[0]), vt=tbd)
            if approx:
                rec["approx"] = approx
            out.append(rec)
    if n == 0:
        raise RuntimeError("JFL: no rows parsed")
    return out


def kr_venue(field, home_short):
    vid = "kr:" + field
    if vid in VENUES:
        return vid, False
    home = TEAMS["kr_home"].get(TEAMS["kr"].get(home_short, home_short))
    warn(f"unknown KR venue {field!r} (home {home_short}); using home ground")
    return home, True


def scrape_kleague():
    out = []
    months = []
    d = TODAY.replace(day=1)
    for _ in range(13):
        months.append((d.year, d.month))
        d = (d + dt.timedelta(days=32)).replace(day=1)
    for lg in (1, 2):
        for y, m in months:
            body = json.dumps({"leagueId": str(lg), "year": str(y), "month": f"{m:02d}"}).encode()
            res = json.loads(get("https://www.kleague.com/getScheduleList.do", body, {"Content-Type": "application/json"}))
            for x in res["data"]["scheduleList"]:
                date = x["gameDate"].replace(".", "-")
                if date < TODAY.isoformat():
                    continue
                vid, tbd = kr_venue(x.get("fieldNameFull") or x.get("fieldName") or "", x["homeTeamName"])
                if not vid:
                    continue
                if lg == 1:
                    r = f"{x['roundId']}라운드" + (f" · {x['codeName']}" if x.get("codeName") else "")
                else:
                    r = "준플레이오프" if x.get("isSemiPlayOff") == "Y" else (x.get("codeName") or f"{x['roundId']}라운드")
                kt = TEAMS["kr"]
                out.append(dict(lg=f"K{lg}", d=date, t=x["gameTime"], h=kt.get(x["homeTeamName"], x["homeTeamName"]),
                                a=kt.get(x["awayTeamName"], x["awayTeamName"]), v=vid, r=r, vt=tbd))
    return out


ESPN_LEAGUES = [("eng.1", "E1"), ("eng.2", "E2"), ("eng.3", "E3"), ("eng.4", "E4"), ("sco.1", "SC1"), ("fra.1", "FR1"), ("fra.2", "FR2"), ("esp.1", "ES1"), ("esp.2", "ES2"), ("ita.1", "IT1"), ("ita.2", "IT2"), ("ned.1", "NL1"), ("ned.2", "NL2"), ("bel.1", "BE1"), ("tur.1", "TR1"), ("mex.1", "MX1"), ("mex.2", "MX2"),
                ("usa.1", "US1"), ("usa.usl.1", "US2"), ("usa.usl.l1", "US3"),
                ("usa.ncaa.m.1", "NCM"), ("usa.ncaa.w.1", "NCW"),
                ("afc.champions", "ACLE"), ("afc.cup", "ACL2")]
ESPN_VENUES = {"SC1": ("sc:", "sc_home"), "FR1": ("fr:", "fr_home"), "FR2": ("fr:", "fr_home"), "ES1": ("es:", "es_home"), "ES2": ("es:", "es_home"), "IT1": ("it:", "it_home"), "IT2": ("it:", "it_home"), "NL1": ("nl:", "nl_home"), "NL2": ("nl:", "nl_home"), "BE1": ("be:", "be_home"), "TR1": ("tr:", "tr_home"), "MX1": ("mx:", "mx_home"), "MX2": ("mx:", "mx_home"), "US1": ("us:", "us_home"), "US2": ("us:", "us_home"), "US3": ("us:", "us_home"), "NCM": ("nc:", "ncm_home"), "NCW": ("nc:", "ncw_home")}  # default: ("en:", "en_home")
ESPN_TZ = {"FR1": "Europe/Paris", "FR2": "Europe/Paris", "ES1": "Europe/Madrid", "ES2": "Europe/Madrid", "IT1": "Europe/Rome", "IT2": "Europe/Rome", "NL1": "Europe/Amsterdam", "NL2": "Europe/Amsterdam", "BE1": "Europe/Brussels", "TR1": "Europe/Istanbul"}  # default Europe/London; AFC uses each venue's tz
ESPN_ROUND = {"ACLE": "리그 스테이지", "ACL2": "조별리그"}
ENG_DAYS = 200  # ESPN's scoreboard only answers one date per request


def espn_day(slug, day):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day:%Y%m%d}&limit=500"
    last = None
    for _ in range(3):
        try:
            return json.loads(get(url)).get("events", [])
        except Exception as e:  # transient network errors
            last = e
    raise RuntimeError(f"{slug} {day}: {last}")


NOTE_KO = [(r"\b1st Leg\b", "1차전"), (r"\b2nd Leg\b", "2차전"), (r"Tied on aggregate", "합계 동점"),
           (r"(.+?) win (\d+-\d+) on aggregate", r"합계 \2로 \1 진출"), (r"(.+?) win on away goals", r"원정 다득점으로 \1 진출"),
           (r"(.+?) win (\d+-\d+) on penalties", r"승부차기 \2로 \1 승리"), (r"\bFinal\b", "결승"), (r"Semifinals?", "준결승"),
           (r"Quarterfinals?", "8강"), (r"Round of 16", "16강"), (r"Series tied (\d+-\d+)", r"시리즈 \1 동률"),
           (r"(.+?) leads series (\d+-\d+)", r"\1 시리즈 \2 리드")]


def season_label(e):
    if (e.get("season") or {}).get("slug", "").startswith("college-cup") or "ncaa-division" in (e.get("season") or {}).get("slug", ""):
        slug = e["season"]["slug"]
        if slug.startswith("college-cup"):
            return "칼리지컵 준결승" if "semi" in slug else "칼리지컵 결승"
        md = e["date"][5:10]
        return "NCAA 토너먼트" if md >= "11-20" or md < "01-15" else "정규시즌"
    """ESPN season slugs such as 'eastern-conference-playoffs---semifinals' -> Korean label."""
    slug = (e.get("season") or {}).get("slug") or ""
    if "playoff" not in slug and "final" not in slug:
        return ""
    conf = "동부 " if "eastern" in slug else "서부 " if "western" in slug else ""
    stage = ("결승" if slug.endswith("final") or slug.endswith("finals") and "semi" not in slug and "quarter" not in slug else
             "준결승" if "semi" in slug else "8강" if "quarter" in slug else "1라운드" if "round-one" in slug else "")
    return f"{conf}플레이오프 {stage}".strip() if "playoff" in slug else ("결승" if "final" in slug else "")


def note_ko(text):
    for pat, rep_ in NOTE_KO:
        text = re.sub(pat, rep_, text)
    return text


def scrape_espn():
    from concurrent.futures import ThreadPoolExecutor
    from zoneinfo import ZoneInfo

    days = [TODAY + dt.timedelta(days=i) for i in range(-1, ENG_DAYS)]
    jobs = [(slug, lg, d) for slug, lg in ESPN_LEAGUES for d in days]
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(lambda j: (j[1], espn_day(j[0], j[2])), jobs))
    seen, out = set(), []
    for lg, events in results:
        for e in events:
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            comp = e["competitions"][0]
            if comp.get("status", {}).get("type", {}).get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED"):
                continue
            side = {c["homeAway"]: c["team"]["displayName"] for c in comp["competitors"]}
            if any(n.startswith("TBD") for n in side.values()):
                continue  # playoff slot not decided yet
            vname = comp.get("venue", {}).get("fullName", "")
            tbd = False
            if lg.startswith("ACL"):
                vid = TEAMS["afc_venue"].get(vname)
                if not vid:
                    warn(f"unknown {lg} venue {vname!r} ({e['name']}); add it to data/venues.json + teams.json afc_venue")
                    continue
                names = TEAMS["afc_names"]
                home, away = names.get(side["home"], side["home"]), names.get(side["away"], side["away"])
            else:
                prefix, home_key = ESPN_VENUES.get(lg, ("en:", "en_home"))
                vid = prefix + vname
                if lg in ("NCM", "NCW") and side["home"] in TEAMS["nc_team_venue"]:
                    vid = TEAMS["nc_team_venue"][side["home"]]  # schools sharing a generic venue name
                if vid not in VENUES:
                    vid, tbd = TEAMS[home_key].get(side["home"]), True
                    if vname or not vid:  # a missing venue (schedule just published) is normal; an unknown one is not
                        warn(f"unknown {lg} venue {vname!r} (home {side['home']}); using home ground")
                    if not vid:
                        continue
                home, away = side["home"], side["away"]
            tz = ZoneInfo(VENUES[vid].get("tz") or ESPN_TZ.get(lg, "Europe/London"))
            utc = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            local = utc.astimezone(tz)
            if local.date() < TODAY:
                continue
            out.append(dict(lg=lg, d=local.date().isoformat(), t=local.strftime("%H:%M"), h=home, a=away,
                            v=vid, r=" · ".join(x for x in (season_label(e), note_ko((comp.get("notes") or [{}])[0].get("headline") or "")) if x) or ESPN_ROUND.get(lg, "정규리그"), vt=tbd,
                            utc=utc.strftime("%Y-%m-%dT%H:%MZ")))
    if not out:
        raise RuntimeError("ESPN: no fixtures parsed")
    return out


def scrape_wales():
    """JD Cymru Premier from the FAW fixtures page (match cards carry kickoff UTC and a team slug)."""
    from zoneinfo import ZoneInfo

    london = ZoneInfo("Europe/London")
    s = get("https://faw.cymru/cymru-leagues/cymru-premier/fixtures-and-results/")
    cards = re.findall(r'data-match-kickoff-utc="(\d+)"><div class="match-link__wrapper"><a class="match-link" '
                       r'href="https://faw.cymru/cymru-leagues/match/([^"/]+)/"', s)
    if not cards:
        raise RuntimeError("Wales: no match cards parsed")
    out = []
    for ms, slug in cards:
        m = re.match(r"(.+?)-vs-(.+?)-cymru-premier-(.+)$", slug)
        if not m:
            continue
        utc = dt.datetime.fromtimestamp(int(ms) / 1000, dt.timezone.utc)
        local = utc.astimezone(london)
        if local.date() < TODAY:
            continue
        home, away = (TEAMS["wa"].get(x) for x in (m[1], m[2]))
        if not home or not away:
            warn(f"unknown Welsh team in {slug!r}")
            continue
        phase = "2단계" if "phase-two" in m[3] else "1단계"
        out.append(dict(lg="WA1", d=local.date().isoformat(), t=local.strftime("%H:%M"), h=home["name"], a=away["name"],
                        v=home["home"], r=phase, vt=False, utc=utc.strftime("%Y-%m-%dT%H:%MZ")))
    return out


def scrape_germany():
    """Bundesliga, 2. Bundesliga, 3. Liga from OpenLigaDB. Venue = home club's ground (data rarely has one)."""
    from zoneinfo import ZoneInfo

    berlin = ZoneInfo("Europe/Berlin")
    out = []
    for code, lg in [("bl1", "DE1"), ("bl2", "DE2"), ("bl3", "DE3")]:
        matches = json.loads(get(f"https://api.openligadb.de/getmatchdata/{code}/{season_year(TODAY)}"))
        if not matches:
            raise RuntimeError(f"{code}: empty season")
        for m in matches:
            if m.get("matchIsFinished"):
                continue
            utc = dt.datetime.fromisoformat(m["matchDateTimeUTC"].replace("Z", "+00:00"))
            local = utc.astimezone(berlin)
            if local.date() < TODAY:
                continue
            vid = TEAMS["de_home"].get(str(m["team1"]["teamId"]))
            if not vid:
                warn(f"unknown German club {m['team1']['teamName']!r} (id {m['team1']['teamId']})")
                continue
            rnd = re.match(r"(\d+)\.", m["group"]["groupName"] or "")
            out.append(dict(lg=lg, d=local.date().isoformat(), t=local.strftime("%H:%M"), h=m["team1"]["teamName"],
                            a=m["team2"]["teamName"], v=vid, r=f"{rnd[1]}라운드" if rnd else (m["group"]["groupName"] or ""),
                            vt=False, utc=utc.strftime("%Y-%m-%dT%H:%MZ")))
    return out


def scrape_seriec():
    """Serie C (Italy, tier 3, groups A-C) from TuttoMercatoWeb's season calendar. Each row of round n lists
    the first-leg score or date and the return-leg date (round n+19, home/away swapped)."""
    from zoneinfo import ZoneInfo

    rome = ZoneInfo("Europe/Rome")
    s = get(f"https://www.tuttomercatoweb.com/calendario_classifica/serie_c/{season_year(TODAY)}-{season_year(TODAY) + 1}")
    out, rows_seen = [], 0
    blocks = re.split(r'<a id="(\d+)"></a>', s)
    for i in range(1, len(blocks), 2):
        body = blocks[i + 1]
        g = re.search(r">Girone ([ABC])<", body)
        if not g:
            continue
        body = body.split('<a id="classifica')[0]
        for gm in re.split(r'<h3 class="fs-7 m-0 px-0">Giornata n\. ', body)[1:]:
            n = int(re.match(r"(\d+)", gm)[1])
            for row in re.findall(r'<div class="col-sm-6 col-6">(.*?)</div>\s*<div class="col-sm-3 col-3 text-center">(.*?)</div>'
                                  r'<div class="col-sm-3 col-3 text-center">(.*?)</div>', gm, re.S):
                teams_txt, first, second = (strip(x) for x in row)
                pair = [re.sub(r"\s*\(.*?\)$", "", p).strip() for p in teams_txt.split("-")]
                if len(pair) != 2:
                    warn(f"Serie C: cannot split {teams_txt!r}")
                    continue
                rows_seen += 1
                for rnd, home, away, cell in [(n, pair[0], pair[1], first), (n + 19, pair[1], pair[0], second)]:
                    m = re.match(r"(\d\d)/(\d\d)/(\d\d)(?: (\d\d:\d\d))?$", cell)
                    if not m:
                        continue  # already played (score shown)
                    date = f"20{m[3]}-{m[2]}-{m[1]}"
                    if date < TODAY.isoformat():
                        continue
                    vid = TEAMS["it3_home"].get(home)
                    if not vid:
                        warn(f"unknown Serie C club {home!r}")
                        continue
                    rec = dict(lg="IT3", d=date, t=m[4] or "", h=home, a=away, v=vid, r=f"지로네 {g[1]} · {rnd}라운드", vt=False)
                    if m[4]:
                        local = dt.datetime.fromisoformat(f"{date}T{m[4]}").replace(tzinfo=rome)
                        rec["utc"] = local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
                    out.append(rec)
    if rows_seen == 0:
        raise RuntimeError("Serie C: no rows parsed")
    return out


def scrape_belgium2():
    """Challenger Pro League (Belgium, tier 2). proleague.be only publishes the current matchday in its page data,
    so each run adds that matchday and keeps future matches already collected on earlier days."""
    from zoneinfo import ZoneInfo

    brussels = ZoneInfo("Europe/Brussels")
    s = get("https://www.proleague.be/cpl-kalender")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S)
    if not m:
        raise RuntimeError("Challenger Pro League: no page data")
    found = []

    def walk(o):
        if isinstance(o, dict):
            if {"homeTeam", "awayTeam", "date"} <= set(o):
                found.append(o)
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads(m.group(1)))
    if not found:
        raise RuntimeError("Challenger Pro League: no matches in page data")
    out = []
    for g in found:
        home, away = g["homeTeam"]["name"], g["awayTeam"]["name"]
        vname = (g.get("venue") or {}).get("name", "")
        vid = TEAMS["be2_venue"].get(vname) or TEAMS["be2_home"].get(home)
        if not vid:
            warn(f"unknown Challenger Pro League venue {vname!r} (home {home!r})")
            continue
        rec = dict(lg="BE2", d=g["date"], t="", h=home, a=away, v=vid, r=f"{g['gameweek']['week']}라운드", vt=False)
        if g.get("time"):
            utc = dt.datetime.fromisoformat(g["time"].replace("Z", "+00:00"))
            local = utc.astimezone(brussels)
            rec.update(d=local.date().isoformat(), t=local.strftime("%H:%M"), utc=utc.strftime("%Y-%m-%dT%H:%MZ"))
        if rec["d"] >= TODAY.isoformat():
            out.append(rec)
    if OUT.exists():  # keep matches from earlier matchdays that are still to come
        seen = {(r["h"], r["a"]) for r in out}
        for r in json.loads(OUT.read_text(encoding="utf-8")).get("matches", []):
            if r["lg"] == "BE2" and r["d"] >= TODAY.isoformat() and (r["h"], r["a"]) not in seen:
                out.append(r)
    return out


def scrape_turkey2():
    """TFF 1. Lig (Turkey, tier 2) from tff.org's weekly fixture pages (dates for every week, times when set)."""
    from zoneinfo import ZoneInfo

    istanbul = ZoneInfo("Europe/Istanbul")
    out, rows_seen = [], 0
    for week in range(1, 39):
        req = urllib.request.Request(f"https://www.tff.org/Default.aspx?pageID=142&hafta={week}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            s = r.read().decode("cp1254", "replace")
        for row in re.split(r'dtlHaftaninMaclari_ctl\d+_lblTarih">', s)[1:]:
            def cell(key):
                m = re.search(rf'_{key}"[^>]*>(.*?)</span>', row, re.S)
                return strip(m.group(1)) if m else ""
            dm = re.match(r"\s*(\d\d)\.(\d\d)\.(\d{4})", row)
            if not dm:
                continue
            rows_seen += 1
            date = f"{dm[3]}-{dm[2]}-{dm[1]}"
            if date < TODAY.isoformat():
                continue
            home, away, t = TEAMS["tr2"].get(cell("Label4")), TEAMS["tr2"].get(cell("Label1")), cell("lblSaat")
            if not home or not away:
                warn(f"unknown 1. Lig club in {cell('Label4')!r} - {cell('Label1')!r}")
                continue
            rec = dict(lg="TR2", d=date, t=t if re.fullmatch(r"\d\d:\d\d", t) else "", h=home["name"], a=away["name"],
                       v=home["home"], r=f"{week}라운드", vt=False)
            if rec["t"]:
                local = dt.datetime.fromisoformat(f"{date}T{rec['t']}").replace(tzinfo=istanbul)
                rec["utc"] = local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
            out.append(rec)
    if rows_seen == 0:
        raise RuntimeError("1. Lig: no rows parsed")
    return out


def scrape_rfef():
    """Primera Federación (Spain, tier 3) from the official RFEF calendars (data/rfef_2026.json).
    Dates are each round's nominal Sunday; RFEF announces kickoff times week by week."""
    data = json.loads((DATA / "rfef_2026.json").read_text(encoding="utf-8"))
    return [dict(lg="ES3", d=m["date"], t="", h=m["home"], a=m["away"], v=m["venue"], r=f"그룹 {m['group']} · {m['round']}라운드",
                 vt=False, approx=f"{int(m['date'][5:7])}월 {int(m['date'][8:])}일 주말")
            for m in data["matches"] if m["date"] >= TODAY.isoformat()]


def scrape_ligue3():
    """Ligue 3 from the official FFF calendar (data/ligue3_2026.json): round dates only, kickoff times TBD.
    The FFF site blocks automated access, so this file is refreshed by hand when a new calendar is published."""
    data = json.loads((DATA / "ligue3_2026.json").read_text(encoding="utf-8"))
    return [dict(lg="FR3", d=m["date"], t="", h=m["home"], a=m["away"], v=m["venue"], r=f"{m['round']}라운드",
                 vt=False, approx=f"{int(m['date'][5:7])}월 {int(m['date'][8:])}일 전후")
            for m in data["matches"] if m["date"] >= TODAY.isoformat()]


def main():
    previous = {}
    if OUT.exists():
        for m in json.loads(OUT.read_text(encoding="utf-8")).get("matches", []):
            previous.setdefault(m["lg"], []).append(m)

    matches = []
    for leagues, fn in [(("J1", "J2", "J3"), scrape_jleague), (("JFL",), scrape_jfl), (("K1", "K2"), scrape_kleague),
                       (("E1", "E2", "E3", "E4", "SC1", "FR1", "FR2", "ES1", "ES2", "IT1", "IT2", "NL1", "NL2", "BE1", "TR1", "MX1", "MX2", "US1", "US2", "US3", "NCM", "NCW", "ACLE", "ACL2"), scrape_espn),
                       (("WA1",), scrape_wales),
                       (("DE1", "DE2", "DE3"), scrape_germany),
                       (("FR3",), scrape_ligue3),
                       (("ES3",), scrape_rfef),
                       (("IT3",), scrape_seriec),
                       (("BE2",), scrape_belgium2),
                       (("TR2",), scrape_turkey2)]:
        try:
            matches += fn()
        except Exception as e:  # keep yesterday's data for this source
            warn(f"{fn.__name__} failed: {e}; keeping previous data")
            for lg in leagues:
                matches += [m for m in previous.get(lg, []) if m["d"] >= TODAY.isoformat()]

    # Japan/Korea feeds give local time only (UTC+9, no DST): add UTC so the page can convert to the viewer's zone
    for m in matches:
        if "utc" not in m and m["lg"][0] in "JK" and re.fullmatch(r"\d{2}:\d{2}", m["t"] or ""):
            local = dt.datetime.fromisoformat(f"{m['d']}T{m['t']}").replace(tzinfo=KST)
            m["utc"] = local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    matches.sort(key=lambda m: (m.get("utc") or m["d"] + "T99", m["lg"]))
    used = {m["v"] for m in matches} | {o["v"] for o in OFFSEASON}
    venues = [{"id": k, **VENUES[k]} for k in sorted(used) if k in VENUES]
    out = {"asof": dt.datetime.now(KST).date().isoformat(), "venues": venues, "matches": matches, "offseason": OFFSEASON, "warnings": warnings}
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    counts = {}
    for m in matches:
        counts[m["lg"]] = counts.get(m["lg"], 0) + 1
    print(f"{TODAY}: {len(matches)} matches {counts}, {len(venues)} venues, {len(warnings)} warnings")


if __name__ == "__main__":
    main()
