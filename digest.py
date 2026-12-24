#!/usr/bin/env python3
"""Build a written daily digest page for each day that has one.

Reads data/digests.json, shaped {"YYYY-MM-DD": ["sentence", ...]}, and writes
dist/daily/<date>.html plus dist/daily/index.html. Adds the digest URLs to
dist/sitemap.xml and puts a link to the newest digest on dist/index.html.
It also writes one weekly page per ISO week that has digests (dist/weekly/),
links each daily page to its week, and puts a link to the current week on the
homepage. A week with no digests is skipped, so a quiet week changes nothing.

The sentences are plain prose written by hand about the videos published that
day; the page also lists those videos with links. Runs after build.py and exits
0 quietly when there is nothing to do.
"""
import datetime
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://ajelnow.github.io"
DATA = os.path.join(ROOT, "data")
DIST = os.path.join(ROOT, "dist")
DAILY = os.path.join(DIST, "daily")
WEEKLY = os.path.join(DIST, "weekly")

AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
AR_WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]

STYLE = """<style>
:root{--bg:#0f0f0f;--p:#1a1a1a;--p2:#272727;--l:#303030;--t:#f1f1f1;--d:#aaa;--a:#ff0033;--a2:#ff6a3d}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Cairo,"Segoe UI",Tahoma,Arial,sans-serif;background:var(--bg);color:var(--t);line-height:1.8}
.wrap{max-width:900px;margin:0 auto;padding:24px 20px 60px}
a{color:inherit;text-decoration:none}
h1{font-size:26px;line-height:1.4;margin:18px 0 6px;font-weight:900}
.date{color:var(--d);font-size:14px;margin-bottom:18px}
p.lead{font-size:17px;margin:0 0 14px}
.note{background:var(--p2);border-radius:12px;padding:12px 14px;color:var(--d);font-size:13.5px;margin:18px 0}
ul.vids{list-style:none;margin:10px 0 0}
ul.vids li{background:var(--p);border:1px solid var(--l);border-radius:12px;padding:12px 14px;margin-bottom:10px}
ul.vids a{font-weight:800}
.back{display:inline-block;margin-top:22px;color:var(--a2);font-weight:700}
</style>"""


def esc(s):
    return html.escape(s, quote=True)


def load(name):
    path = os.path.join(DATA, name)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def videos_by_day(videos):
    days = {}
    for v in videos:
        day = (v.get("published") or "")[:10]
        if day:
            days.setdefault(day, []).append(v)
    for day in days:
        days[day].sort(key=lambda v: v.get("published") or "")
    return days


def page(day, sentences, vids):
    title = "نشرة %s — عاجل أخبار العالم مباشر الآن" % day
    body = ["<div class='wrap'>",
            "<a href='/' style='color:#ff6a3d;font-weight:800'>عاجل أخبار العالم مباشر الآن</a>",
            "<h1>نشرة %s</h1>" % day,
            "<div class='date'>ملخص مكتوب لأهم ما نُشر في هذا اليوم</div>"]
    for s in sentences:
        body.append("<p class='lead'>%s</p>" % esc(s))
    if vids:
        body.append("<h2 style='font-size:19px;margin:22px 0 6px'>فيديوهات اليوم</h2><ul class='vids'>")
        for v in vids:
            body.append("<li><a href='/v/%s.html'>%s</a></li>" % (v["id"], esc(v.get("title") or v["id"])))
        body.append("</ul>")
    body.append("<div class='note'>النشرة دي ملخص مكتوب لمحتوى فيديوهات اليوم، ومش نشرة طقس أو تحذير حالي. "
                "المعلومات التفصيلية في كل فيديو على صفحته.</div>")
    body.append("<a class='back' href='/'>كل الفيديوهات</a> · <a class='back' href='/daily/'>كل النشرات</a>")
    body.append("</div>")
    schema = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": "نشرة %s" % day,
        "datePublished": (vids[0].get("published") if vids else day + "T12:00:00+02:00"),
        "dateModified": (vids[-1].get("published") if vids else day + "T12:00:00+02:00"),
        "inLanguage": "ar",
        "articleBody": " ".join(sentences),
        "author": {"@type": "Person", "name": "فادي فكري"},
        "publisher": {"@type": "Organization", "name": "عاجل أخبار العالم مباشر الآن", "url": SITE + "/"},
        "mainEntityOfPage": "%s/daily/%s.html" % (SITE, day),
    }
    if vids:
        schema["about"] = [{"@type": "VideoObject", "name": v.get("title") or v["id"],
                            "url": "%s/v/%s.html" % (SITE, v["id"])} for v in vids[:8]]
    return ("<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>%s</title><link rel='canonical' href='%s/daily/%s.html'>"
            "%s<script type=\"application/ld+json\">%s</script></head><body>%s</body></html>"
            % (esc(title), SITE, day, STYLE, json.dumps(schema, ensure_ascii=False), "".join(body)))


def index_page(days):
    rows = "".join("<li><a href='/daily/%s.html'>نشرة %s</a></li>" % (d, d) for d in sorted(days, reverse=True))
    return ("<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>نشرات يومية</title><link rel='canonical' href='%s/daily/'>%s</head><body>"
            "<div class='wrap'><a href='/' style='color:#ff6a3d;font-weight:800'>عاجل أخبار العالم مباشر الآن</a>"
            "<h1>النشرات اليومية</h1><ul class='vids'>%s</ul>"
            "<a class='back' href='/'>كل الفيديوهات</a></div></body></html>" % (SITE, STYLE, rows))


def add_to_sitemap(days):
    path = os.path.join(DIST, "sitemap.xml")
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        xml = fh.read()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    added = 0
    for d in sorted(days):
        loc = "%s/daily/%s.html" % (SITE, d)
        if loc in xml:
            continue
        block = "<url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (loc, stamp)
        cut = xml.find("</urlset>")
        if cut < 0:
            break
        xml = xml[:cut] + block + xml[cut:]
        added += 1
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(xml)
    return added


def link_on_home(days):
    path = os.path.join(DIST, "index.html")
    if not os.path.exists(path) or not days:
        return False
    latest = max(days)
    with open(path, encoding="utf-8") as fh:
        page_html = fh.read()
    if "/daily/%s.html" % latest in page_html:
        return False
    card = ("<a href='/daily/%s.html' style='display:block;background:#272727;border:1px solid #303030;"
            "border-radius:14px;padding:12px 16px;margin:12px 0;font-weight:800'>"
            "نشرة %s — ملخص مكتوب لأهم اللي نزل في اليوم ده</a>" % (latest, latest))
    anchor = "</p>"
    pos = page_html.find("<p class='lead'>")
    if pos < 0:
        return False
    end = page_html.find(anchor, pos)
    if end < 0:
        return False
    end += len(anchor)
    page_html = page_html[:end] + card + page_html[end:]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page_html)
    return True


def ar_date(d):
    return "%d %s %d" % (d.day, AR_MONTHS[d.month - 1], d.year)


def week_key(day):
    d = datetime.date.fromisoformat(day)
    y, w, _ = d.isocalendar()
    return "%d-W%02d" % (y, w)


def week_bounds(key):
    y, w = key.split("-W")
    return datetime.date.fromisocalendar(int(y), int(w), 1), datetime.date.fromisocalendar(int(y), int(w), 7)


def week_page(key, entries, by_day):
    monday, sunday = week_bounds(key)
    title = "نشرة الأسبوع من %s إلى %s — عاجل أخبار العالم مباشر الآن" % (ar_date(monday), ar_date(sunday))
    body = ["<div class='wrap'>",
            "<a href='/' style='color:#ff6a3d;font-weight:800'>عاجل أخبار العالم مباشر الآن</a>",
            "<h1>نشرة الأسبوع من %s إلى %s</h1>" % (ar_date(monday), ar_date(sunday)),
            "<div class='date'>ملخص مكتوب لكل يوم فيه نشرة، في صفحة واحدة</div>"]
    all_sentences = []
    for day, sentences in entries:
        wd = AR_WEEKDAYS[datetime.date.fromisoformat(day).weekday()]
        body.append("<h2 style='font-size:19px;margin:22px 0 4px'>%s %s</h2>" % (wd, ar_date(datetime.date.fromisoformat(day))))
        for s in sentences:
            body.append("<p class='lead'>%s</p>" % esc(s))
            all_sentences.append(s)
        vids = by_day.get(day, [])
        if vids:
            body.append("<ul class='vids'>")
            for v in vids:
                body.append("<li><a href='/v/%s.html'>%s</a></li>" % (v["id"], esc(v.get("title") or v["id"])))
            body.append("</ul>")
        body.append("<a class='back' href='/daily/%s.html'>نشرة %s كاملة</a>" % (day, day))
    body.append("<div class='note'>الصفحة دي تجميع لمقالات النشرة اليومية المكتوبة، ومش نشرة طقس أو تحذير حالي. "
                "التفاصيل في كل فيديو على صفحته.</div>")
    body.append("<a class='back' href='/'>كل الفيديوهات</a> · <a class='back' href='/daily/'>كل النشرات اليومية</a> · <a class='back' href='/weekly/'>كل الأسابيع</a>")
    body.append("</div>")
    schema = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": "نشرة الأسبوع من %s إلى %s" % (ar_date(monday), ar_date(sunday)),
        "datePublished": entries[0][0] + "T12:00:00+02:00",
        "dateModified": entries[-1][0] + "T12:00:00+02:00",
        "inLanguage": "ar",
        "articleBody": " ".join(all_sentences),
        "author": {"@type": "Person", "name": "فادي فكري"},
        "publisher": {"@type": "Organization", "name": "عاجل أخبار العالم مباشر الآن", "url": SITE + "/"},
        "mainEntityOfPage": "%s/weekly/%s.html" % (SITE, key),
        "about": [{"@type": "Article", "name": "نشرة %s" % d, "url": "%s/daily/%s.html" % (SITE, d)}
                  for d, _ in entries],
    }
    return ("<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>%s</title><link rel='canonical' href='%s/weekly/%s.html'>"
            "%s<script type=\"application/ld+json\">%s</script></head><body>%s</body></html>"
            % (esc(title), SITE, key, STYLE, json.dumps(schema, ensure_ascii=False), "".join(body)))


def weekly_index_page(keys):
    rows = []
    for key in sorted(keys, reverse=True):
        monday, sunday = week_bounds(key)
        rows.append("<li><a href='/weekly/%s.html'>من %s إلى %s</a></li>" % (key, ar_date(monday), ar_date(sunday)))
    return ("<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>نشرات الأسبوع</title><link rel='canonical' href='%s/weekly/'>%s</head><body>"
            "<div class='wrap'><a href='/' style='color:#ff6a3d;font-weight:800'>عاجل أخبار العالم مباشر الآن</a>"
            "<h1>نشرات الأسبوع</h1><ul class='vids'>%s</ul>"
            "<a class='back' href='/'>كل الفيديوهات</a> · <a class='back' href='/daily/'>كل النشرات اليومية</a></div></body></html>"
            % (SITE, STYLE, "".join(rows)))


def add_weekly_to_sitemap(keys):
    path = os.path.join(DIST, "sitemap.xml")
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        xml = fh.read()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    locs = ["%s/weekly/" % SITE] + ["%s/weekly/%s.html" % (SITE, k) for k in sorted(keys)]
    added = 0
    for loc in locs:
        if loc in xml:
            continue
        cut = xml.find("</urlset>")
        if cut < 0:
            break
        xml = xml[:cut] + "<url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (loc, stamp) + xml[cut:]
        added += 1
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(xml)
    return added


def link_daily_to_week(days):
    linked = 0
    marker = "<a class='back' href='/'>كل الفيديوهات</a>"
    for day in days:
        path = os.path.join(DAILY, day + ".html")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            doc = fh.read()
        if "/weekly/" in doc or marker not in doc:
            continue
        link = "<a class='back' href='/weekly/%s.html'>نشرة الأسبوع</a> · " % week_key(day)
        doc = doc.replace(marker, link + marker, 1)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(doc)
        linked += 1
    return linked


def link_week_on_home(keys):
    path = os.path.join(DIST, "index.html")
    if not os.path.exists(path) or not keys:
        return False
    latest = max(keys)
    with open(path, encoding="utf-8") as fh:
        doc = fh.read()
    if "/weekly/" in doc:
        return False
    monday, sunday = week_bounds(latest)
    card = ("<a href='/weekly/%s.html' style='display:block;background:#272727;border:1px solid #303030;"
            "border-radius:14px;padding:12px 16px;margin:12px 0;font-weight:800'>"
            "نشرة الأسبوع من %s إلى %s — كل أيام الأسبوع في صفحة واحدة</a>"
            % (latest, ar_date(monday), ar_date(sunday)))
    anchor = "</p>"
    pos = doc.find("<p class='lead'>")
    if pos < 0:
        return False
    end = doc.find(anchor, pos)
    if end < 0:
        return False
    end += len(anchor)
    doc = doc[:end] + card + doc[end:]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)
    return True


def build_weekly(days, by_day):
    weeks = {}
    for day in sorted(days):
        weeks.setdefault(week_key(day), []).append(day)
    os.makedirs(WEEKLY, exist_ok=True)
    made = 0
    for key in sorted(weeks):
        entries = []
        for day in weeks[key]:
            sentences = [s for s in (DIGEST_CACHE.get(day) or []) if isinstance(s, str) and s.strip()]
            if sentences:
                entries.append((day, sentences))
        if not entries:
            continue
        with open(os.path.join(WEEKLY, key + ".html"), "w", encoding="utf-8") as fh:
            fh.write(week_page(key, entries, by_day))
        made += 1
    with open(os.path.join(WEEKLY, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(weekly_index_page(list(weeks)))
    return made, list(weeks)


DIGEST_CACHE = {}

def main():
    digests = load("digests.json") or {}
    videos = load("videos.json") or []
    if not digests:
        print("digest: no data/digests.json, nothing to do")
        return 0
    by_day = videos_by_day(videos)
    DIGEST_CACHE.clear()
    DIGEST_CACHE.update(digests)
    os.makedirs(DAILY, exist_ok=True)
    days = []
    for day in sorted(digests):
        sentences = [s for s in digests[day] if isinstance(s, str) and s.strip()]
        if not sentences:
            continue
        vids = by_day.get(day, [])
        with open(os.path.join(DAILY, day + ".html"), "w", encoding="utf-8") as fh:
            fh.write(page(day, sentences, vids))
        days.append(day)
    with open(os.path.join(DAILY, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(index_page(days))
    added = add_to_sitemap(days)
    linked = link_on_home(days)
    weeks, keys = build_weekly(days, by_day)
    weekly_added = add_weekly_to_sitemap(keys) if weeks else 0
    daily_links = link_daily_to_week(days) if weeks else 0
    week_home = link_week_on_home(keys) if weeks else False
    print("digest: %d pages, %d sitemap entries, home link %s" % (len(days), added, "added" if linked else "already there"))
    print("weekly: %d pages, %d sitemap entries, %d daily links, home link %s"
          % (weeks, weekly_added, daily_links, "added" if week_home else "already there"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
