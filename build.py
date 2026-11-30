#!/usr/bin/env python3
"""Static SEO site builder: pulls the public YouTube RSS feed, merges it into a
growing archive (data/videos.json), and writes a pure-static site into dist/.
Standard library only. Config via env: SITE_URL, CHANNEL_ID, SITE_NAME."""
import json, os, re, html, shutil, sys, urllib.request, datetime as dt
import xml.etree.ElementTree as ET

CHANNEL_ID = os.environ.get("CHANNEL_ID", "UCUvgk7j6WxjjojpbE6X1z3w")
SITE_URL = os.environ.get("SITE_URL", "https://example.pages.dev").rstrip("/")
SITE_NAME = os.environ.get("SITE_NAME", "عاجل أخبار العالم مباشر الآن")
CHANNEL_NAME = "سري للغاية - فادي فكري"
CHANNEL_URL = "https://www.youtube.com/channel/" + CHANNEL_ID
LATEST = 20
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "videos.json")
OUT = os.path.join(ROOT, "dist")
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}

COUNTRIES = [("السعودية", "saudi-arabia"), ("مصر", "egypt"), ("الإمارات", "uae"), ("الكويت", "kuwait"),
    ("قطر", "qatar"), ("البحرين", "bahrain"), ("عمان", "oman"), ("اليمن", "yemen"), ("العراق", "iraq"),
    ("سوريا", "syria"), ("لبنان", "lebanon"), ("الأردن", "jordan"), ("فلسطين", "palestine"),
    ("ليبيا", "libya"), ("تونس", "tunisia"), ("الجزائر", "algeria"), ("المغرب", "morocco"),
    ("السودان", "sudan"), ("إيران", "iran"), ("إسرائيل", "israel")]
TOPICS = [("طقس وأمطار وسيول", "weather", ["طقس", "أمطار", "سيول", "منخفض", "عاصفة", "برد", "رياح", "الأرصاد", "فيضانات"]),
          ("زلازل وكوارث", "disasters", ["زلزال", "كارثة", "بركان", "إعصار", "فيضان", "تسونامي"]),
          ("عاجل وأخبار سياسية", "breaking", ["عاجل", "ترامب", "رئيس", "حكومة", "قمة", "اتفاق"])]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; NewsSiteBuilder/1.0)"})
    return urllib.request.urlopen(req, timeout=30).read()

def parse_feed(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall("a:entry", NS):
        g = e.find("m:group", NS)
        vid = e.find("yt:videoId", NS).text
        desc = (g.find("m:description", NS).text or "") if g is not None else ""
        views = 0
        if g is not None:
            c = g.find("m:community/m:statistics", NS)
            if c is not None: views = int(c.get("views", "0") or 0)
        out.append({"id": vid, "title": e.find("a:title", NS).text.strip(),
                    "published": e.find("a:published", NS).text, "updated": e.find("a:updated", NS).text,
                    "description": desc.strip(), "views": views})
    return out


def scrape_extra(known, want=30):
    """Best-effort: the RSS feed only has the newest 15, so read the public channel page for
    more video ids and fill details from each watch page. Any failure is ignored."""
    out = []
    try:
        page = fetch(f"https://www.youtube.com/channel/{CHANNEL_ID}/videos").decode("utf-8", "ignore")
        ids = []
        for m in re.finditer(r'"videoId":"([A-Za-z0-9_-]{11})"', page):
            if m.group(1) not in ids: ids.append(m.group(1))
        for vid in ids[:want]:
            if vid in known: continue
            try:
                w = fetch(f"https://www.youtube.com/watch?v={vid}&hl=ar").decode("utf-8", "ignore")
                g = lambda p: (re.search(p, w) or [None, ""])[1]
                title = json.loads(fetch("https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=" + vid + "&format=json")).get("title", "").strip()
                raw = re.sub(r"[^0-9/]", "", g(r'"publishDate":\{"simpleText":"([^"]*)"'))
                pub = ""
                if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
                    dd, mm, yy = raw.split("/")
                    pub = f"{yy}-{int(mm):02d}-{int(dd):02d}"
                desc = ""
                if not (title and pub): continue
                if len(pub) == 10: pub += "T12:00:00+00:00"
                out.append({"id": vid, "title": title, "published": pub, "updated": pub, "description": desc, "views": 0})
            except Exception as e:
                print("scrape skip", vid, e, file=sys.stderr)
    except Exception as e:
        print("channel page scrape failed:", e, file=sys.stderr)
    return out

def load():
    if os.path.exists(DATA):
        return {v["id"]: v for v in json.load(open(DATA, encoding="utf-8"))}
    return {}

def esc(s): return html.escape(s or "", quote=True)
KW_PREFIX = re.compile(r"^اخبار العالم اليوم عاجل الان مباشر\s*[|:\-—]?\s*")
def clean_text(s):
    out, seen = [], set()
    for ln in (s or "").replace("*", "").split("\n"):
        ln = ln.strip()
        if not ln: continue
        if re.match(r"^(اخبار العالم اليوم عاجل الان مباشر\s*)?[—-]\s*تابع أحدث", ln): continue
        if "زلزال اليوم وزلازل" in ln: continue
        if re.match(r"^(في فيديو النهارده|في فيديو اليوم|نقدم لكم تغطية|تابع آخر الأخبار والتحليلات)", ln): break
        ln = KW_PREFIX.sub("", ln).strip()
        if not ln or re.fullmatch(r"(#\S+\s*)+", ln) or ln in seen: continue
        if len(re.findall(r"[،,]", ln)) >= 7: continue
        seen.add(ln); out.append(ln)
    res, tot = [], 0
    for ln in out:
        if tot and tot + len(ln) > 800: break
        res.append(ln); tot += len(ln)
    return "\n".join(res)

def snippet(s, n=160):
    s = clean_text(s)
    s = re.sub(r"https?://\S+", "", s or ""); s = s.replace("*", ""); s = re.sub(r"^.{0,40}مباشر\s*[—-]\s*تابع أحدث.{0,120}?فكري\.?", "", s).strip(); s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"
def thumb(vid, q="hqdefault"): return f"https://i.ytimg.com/vi/{vid}/{q}.jpg"
def ar_date(iso):
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return d.strftime("%Y-%m-%d")
def ar_when(iso):
    d = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")) + dt.timedelta(hours=2)
    return d.strftime("%Y-%m-%d %H:%M") + " بتوقيت القاهرة"

CSS = """
:root{--bg:#0f0f0f;--p:#1a1a1a;--p2:#272727;--l:#303030;--t:#f1f1f1;--d:#aaa;--a:#ff0033;--a2:#ff6a3d}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:Cairo,"Segoe UI",Tahoma,Arial,sans-serif;background:var(--bg);color:var(--t);line-height:1.6}
a{color:inherit;text-decoration:none}
.wrap{max-width:1500px;margin:0 auto;padding:0 20px}
header.top{position:sticky;top:0;z-index:50;background:rgba(15,15,15,.92);backdrop-filter:blur(12px);border-bottom:1px solid var(--l)}
header.top .wrap{display:flex;align-items:center;gap:18px;height:64px}
.brand{display:flex;align-items:center;gap:10px;font-weight:900;font-size:19px;white-space:nowrap}
.logo{width:40px;height:30px;border-radius:9px;background:linear-gradient(135deg,var(--a),var(--a2));display:flex;align-items:center;justify-content:center;box-shadow:0 4px 18px rgba(255,0,51,.45)}
.logo:after{content:"";border-style:solid;border-width:7px 0 7px 12px;border-color:transparent transparent transparent #fff;margin-right:-3px;transform:scaleX(-1)}
.live{background:var(--a);color:#fff;border-radius:6px;font-size:11px;font-weight:800;padding:0 7px;animation:pulse 1.8s infinite}
@keyframes pulse{50%{opacity:.55}}
.search{flex:1;max-width:620px;margin:0 auto;display:flex;position:relative}
.search input{flex:1;background:#121212;border:1px solid #3a3a3a;color:var(--t);border-radius:999px;padding:9px 20px;font:inherit;font-size:15px;outline:none}
.search input:focus{border-color:#4a8bff}
#sres{position:absolute;top:46px;inset-inline:0;background:var(--p);border:1px solid var(--l);border-radius:14px;overflow:hidden;display:none;box-shadow:0 12px 40px rgba(0,0,0,.6)}
#sres a{display:block;padding:9px 16px;font-size:14px;border-bottom:1px solid var(--l)}#sres a:hover{background:var(--p2)}
.subbtn{background:var(--t);color:#0f0f0f;border-radius:999px;font-weight:800;padding:8px 18px;font-size:14px;white-space:nowrap}
.subbtn:hover{background:#d9d9d9}
.cats{position:sticky;top:64px;z-index:40;background:rgba(15,15,15,.95);padding:12px 0;border-bottom:1px solid #202020}
.cats .row{display:flex;gap:10px;overflow-x:auto;scrollbar-width:none}.cats .row::-webkit-scrollbar{display:none}
.chip{flex:none;background:var(--p2);border-radius:10px;padding:7px 15px;font-size:14px;font-weight:700;white-space:nowrap;transition:.15s}
.chip:hover{background:#3f3f3f}.chip.on{background:var(--t);color:#0f0f0f}
h1{font-size:22px;font-weight:900;margin:20px 0 6px}h2{font-size:19px;margin:26px 0 12px;font-weight:800}
.lead{color:var(--d);margin-bottom:6px;font-size:14px}
.hero{display:grid;grid-template-columns:1.6fr 1fr;gap:22px;margin:22px 0 8px}
.hero .big{position:relative;border-radius:18px;overflow:hidden;aspect-ratio:16/9;display:block}
.hero .big img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .5s}
.hero .big:hover img{transform:scale(1.04)}
.hero .big:before{content:"";position:absolute;inset:0;background:linear-gradient(to top,rgba(0,0,0,.92),rgba(0,0,0,.05) 65%);z-index:1}
.hero .cap{position:absolute;z-index:2;inset-inline:0;bottom:0;padding:22px}
.hero .cap h2{margin:8px 0 0;font-size:clamp(18px,2.4vw,30px);line-height:1.45;font-weight:900}
.tag{display:inline-block;background:var(--a);color:#fff;font-size:12px;font-weight:800;padding:1px 10px;border-radius:6px}
.side{display:flex;flex-direction:column;gap:12px}
.mini{display:flex;gap:12px;align-items:flex-start}.mini img{height:auto;width:168px;aspect-ratio:16/9;object-fit:cover;border-radius:12px;flex:none;background:#000}
.mini h3{font-size:14px;line-height:1.5;font-weight:700;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.mini:hover h3{color:#fff}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:26px 16px}
.card{display:block}
.card .th{position:relative;border-radius:14px;overflow:hidden;aspect-ratio:16/9;background:#222}
.card .th img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .35s}
.card:hover .th img{transform:scale(1.05)}
.card .th:after{content:"▶";position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:34px;color:#fff;background:rgba(0,0,0,.28);opacity:0;transition:.2s}
.card:hover .th:after{opacity:1}
.card .row{display:flex;gap:12px;margin-top:11px}
.av{width:38px;height:38px;border-radius:50%;flex:none;background:linear-gradient(135deg,var(--a),var(--a2));display:flex;align-items:center;justify-content:center;font-weight:900;font-size:15px;color:#fff}
.card h3{font-size:15.5px;line-height:1.55;font-weight:800;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.meta{color:var(--d);font-size:13px;margin-top:2px}
.btn{display:inline-block;background:var(--p2);color:var(--t);font-weight:800;border-radius:999px;padding:10px 22px}
.btn:hover{background:#3f3f3f}.btn.red{background:var(--a);color:#fff}.btn.red:hover{background:#e00030}
.watch{display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:24px;margin-top:20px}
.player{position:relative;aspect-ratio:16/9;background:#000;border-radius:16px;overflow:hidden}
.player iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.watch h1{font-size:21px;margin:14px 0 8px}
.chanrow{display:flex;align-items:center;gap:12px;margin:10px 0;flex-wrap:wrap}
.chanrow b{font-weight:800}.chanrow .sp{flex:1}
.desc{background:var(--p2);border-radius:14px;padding:14px 16px;margin-top:12px;white-space:pre-wrap;font-size:14.5px;line-height:1.8}
.crumbs{color:var(--d);font-size:13px;margin-top:14px}
footer{border-top:1px solid var(--l);margin-top:44px;padding:22px 0 34px;color:var(--d);font-size:13px}
details.tr{margin:14px 0;background:#1a1a1a;border-radius:12px;padding:10px 14px;color:var(--d)}details.tr summary{cursor:pointer;font-size:14px;font-weight:700}details.tr p{font-size:14px;line-height:1.9}html,body{max-width:100%;overflow-x:clip}.search{min-width:0}.search input{min-width:0;width:100%}header.top .wrap>*{min-width:0}img,iframe,video{max-width:100%}.desc,.watch h1{overflow-wrap:anywhere}
@media(max-width:980px){.hero,.watch{grid-template-columns:1fr}.side .mini img{width:130px}}
@media(max-width:600px){header.top .wrap{gap:10px}.search{min-width:0}.live{display:none}.brand .n{font-size:14px;max-width:150px;overflow:hidden;text-overflow:ellipsis}.hero .cap h2{font-size:17px}.wrap{padding:0 12px}.subbtn{display:none}.brand span.n{font-size:15px}.grid{grid-template-columns:1fr;gap:22px}.card .th{border-radius:0;margin-inline:-12px}}
"""

GA = ('<script async src="https://www.googletagmanager.com/gtag/js?id=G-JZVWKSFZ3D"></script>'
      '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag("js",new Date());gtag("config","G-JZVWKSFZ3D");</script>')

def head(title, desc, path, extra_ld=None, image=None, og_type="website", noindex=False):
    url = SITE_URL + path
    on = lambda p: "on" if p == path else ""
    CHIPS = "".join(f"<a class='chip {on('/country/'+sl+'.html')}' href='/country/{sl}.html'>{n}</a>" for n, sl in CDONE)
    ld = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in (extra_ld or []))
    img = image or thumb(VIDEOS[0]["id"], "maxresdefault") if VIDEOS else ""
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
{GA}
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{'noindex,follow' if noindex else 'index,follow,max-image-preview:large,max-video-preview:-1,max-snippet:-1'}">
<link rel="canonical" href="{esc(url)}">
<link rel="alternate" hreflang="ar" href="{esc(url)}">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE_NAME)}" href="{SITE_URL}/feed.xml">
<meta property="og:locale" content="ar_AR">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(SITE_NAME)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(img)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(img)}">
<meta name="theme-color" content="#0d1018">
<style>{CSS}</style>
{ld}</head>
<body>
<header class="top"><div class="wrap">
<a class="brand" href="/"><span class="logo"></span><span class="n">{esc(SITE_NAME)}</span><span class="live">مباشر</span></a>
<div class="search"><input id="q" type="search" placeholder="ابحث في الأخبار… (السعودية، زلزال، أمطار)" autocomplete="off"><div id="sres"></div></div>
<a class="subbtn" href="{CHANNEL_URL}?sub_confirmation=1" rel="noopener">اشترك</a>
</div></header>
<div class="cats"><div class="wrap"><div class="row">
<a class="chip {on('/')}" href="/">الكل</a><a class="chip {on('/archive/')}" href="/archive/">الأرشيف</a><a class="chip {on('/topic/weather.html')}" href="/topic/weather.html">الطقس والسيول</a><a class="chip {on('/topic/disasters.html')}" href="/topic/disasters.html">زلازل وكوارث</a><a class="chip {on('/topic/breaking.html')}" href="/topic/breaking.html">عاجل سياسي</a>{CHIPS}<a class="chip" href="/country/">كل الدول</a>
</div></div></div>
<main class="wrap">
"""

def foot():
    return f"""</main>
<script src="/search.js" defer></script>
<footer><div class="wrap">{esc(SITE_NAME)} · الفيديوهات من قناة <a href="{CHANNEL_URL}" rel="noopener">{esc(CHANNEL_NAME)}</a> على يوتيوب. يتحدث الموقع تلقائياً.<br><a href="/about.html">عن الموقع</a> · <a href="/author/fady-fikry.html">الكاتب</a> · <a href="/editorial-policy.html">سياسة التحرير</a> · <a href="/corrections.html">التصحيحات</a> · <a href="/archive/">الأرشيف</a></div></footer>
</body></html>
"""

def card(v):
    return f"""<a class="card" href="/v/{v['id']}.html"><div class="th"><img src="{thumb(v['id'], 'mqdefault')}" srcset="{thumb(v['id'], 'mqdefault')} 320w, {thumb(v['id'], 'hqdefault')} 480w" sizes="(max-width:600px) 100vw, 320px" alt="{esc(v['title'])}" loading="lazy" width="320" height="180"></div><div class="row"><div class="av">ع</div><div><h3>{esc(v['title'])}</h3><div class="meta">{esc(CHANNEL_NAME)}</div><div class="meta"><time datetime="{esc(v['published'])}">{ar_date(v['published'])}</time></div></div></div></a>"""

def write(path, content):
    full = os.path.join(OUT, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8").write(content)

def video_ld(v):
    d = snippet(v["description"], 5000) or v["title"]
    return {"@context": "https://schema.org", "@type": "VideoObject", "name": v["title"], "description": d,
            "thumbnailUrl": [thumb(v["id"], "maxresdefault"), thumb(v["id"])], "uploadDate": v["published"],
            "embedUrl": f"https://www.youtube.com/embed/{v['id']}",
            "inLanguage": "ar", "url": f"{SITE_URL}/v/{v['id']}.html",
            "publisher": {"@type": "Organization", "name": CHANNEL_NAME, "url": CHANNEL_URL}}

ORG = {"@type": "NewsMediaOrganization", "name": SITE_NAME, "url": SITE_URL + "/", "sameAs": [CHANNEL_URL], "inLanguage": "ar"}
PERSON = {"@type": "Person", "name": "فادي فكري", "url": CHANNEL_URL}
INDEXNOW_KEY = "8c1f5e2a7d4b49c3a6e90b1d2f3a4c5e"

def article_text(v):
    global ARTS
    if ARTS is None:
        ARTS = {}
        import glob
        for f in sorted(glob.glob(os.path.join(ROOT, "data", "articles-*.json"))):
            try: ARTS.update(json.load(open(f, encoding="utf-8")))
            except Exception as e: print("articles skip", f, e, file=sys.stderr)
    return "\n".join(ARTS.get(v["id"], []))

ARTS = None
OFFICIAL = [(r'USGS|المسح الجيولوجي الأمريكي', 'https://earthquake.usgs.gov/', 'هيئة المسح الجيولوجي الأمريكي USGS'), (r'EMSC|المركز الأوروبي المتوسطي', 'https://www.emsc-csem.org/', 'المركز الأوروبي المتوسطي لعلوم الزلازل EMSC'), (r'WMO|المنظمة العالمية للأرصاد', 'https://wmo.int/', 'المنظمة العالمية للأرصاد WMO')]

def news_ld(v):
    u = f"{SITE_URL}/v/{v['id']}.html"
    return [{"@context": "https://schema.org", "@type": "NewsArticle", "headline": v["title"][:110], "description": snippet(v["description"], 300) or v["title"],
             "image": [thumb(v["id"], "maxresdefault")], "datePublished": v["published"], "dateModified": v.get("updated") or v["published"],
             "author": PERSON, "publisher": ORG, "inLanguage": "ar", "mainEntityOfPage": u, "url": u,
             "articleBody": ((clean_text(v["description"]) or v["title"]) + " " + article_text(v))[:5000]},
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": SITE_URL + "/"},
             {"@type": "ListItem", "position": 2, "name": "الأرشيف", "item": SITE_URL + "/archive/"},
             {"@type": "ListItem", "position": 3, "name": v["title"], "item": u}]}]

def match(v, words):
    t = v["title"] + " " + v["description"]
    return any(w in t for w in words)

OLD_IDS = set()

def main():
    global VIDEOS
    try:
        fresh = parse_feed(fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"))
    except Exception as e:
        print("feed fetch failed:", e, file=sys.stderr)
        fresh = parse_feed(open(os.path.join(ROOT, "data", "feed-sample.xml"), "rb").read()) if not os.path.exists(DATA) else []
    store = load()
    global OLD_IDS
    OLD_IDS = set(store)
    for v in fresh:
        old = store.get(v["id"])
        if old and not v["description"]: v["description"] = old["description"]
        store[v["id"]] = v
    if len(store) < 40:
        for v in scrape_extra(set(store)): store.setdefault(v['id'], v)
    VIDEOS = sorted(store.values(), key=lambda v: v["published"], reverse=True)
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    json.dump(VIDEOS, open(DATA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if not VIDEOS: sys.exit("no videos")
    global CDONE
    CDONE = [(n, sl) for n, sl in COUNTRIES if any(match(v, [n]) for v in VIDEOS)]
    if os.path.exists(OUT): shutil.rmtree(OUT)
    os.makedirs(OUT)
    latest = VIDEOS[:LATEST]
    now = dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    first = latest[0]

    # home
    items = [{"@type": "ListItem", "position": i + 1, "url": f"{SITE_URL}/v/{v['id']}.html"} for i, v in enumerate(latest)]
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE_URL + "/", "inLanguage": "ar"},
          {"@context": "https://schema.org", "@type": "CollectionPage", "name": SITE_NAME, "url": SITE_URL + "/", "inLanguage": "ar",
           "isPartOf": {"@type": "WebSite", "url": SITE_URL + "/"}, "dateModified": now,
           "mainEntity": {"@type": "ItemList", "itemListElement": items}}]
    ld += [dict(ORG, **{"@context": "https://schema.org"}), dict(PERSON, **{"@context": "https://schema.org"})]
    ld += [video_ld(v) for v in latest[:5]]
    desc = f"آخر الأخبار العاجلة: {first['title']}. تابع أحدث فيديوهات الأخبار والطقس والكوارث في السعودية ومصر والخليج والمغرب العربي والشام أولاً بأول."
    h = head(f"{SITE_NAME} | آخر الأخبار العاجلة والطقس والكوارث", snippet(desc, 200), "/", ld)
    h += f"<h1>{esc(SITE_NAME)}</h1><p class='lead'>أحدث {len(latest)} فيديو من قناة {esc(CHANNEL_NAME)}: أخبار عاجلة وطقس وكوارث وتحليلات للسعودية والخليج ومصر والمغرب العربي والشام. آخر تحديث: {ar_when(now)}</p>"
    h += f"<section class='hero'><a class='big' href='/v/{first['id']}.html'><img src='{thumb(first['id'], 'maxresdefault')}' alt='{esc(first['title'])}' width='1280' height='720'><div class='cap'><span class='tag'>الأحدث الآن</span><h2>{esc(first['title'])}</h2></div></a><div class='side'>"
    h += "".join(f"<a class='mini' href='/v/{v['id']}.html'><img src='{thumb(v['id'], 'mqdefault')}' alt='{esc(v['title'])}' loading='lazy' width='320' height='180'><div><h3>{esc(v['title'])}</h3><div class='meta'>{ar_date(v['published'])}</div></div></a>" for v in latest[1:5])
    h += "</div></section><h2>آخر الفيديوهات</h2><div class='grid'>" + "".join(card(v) for v in latest[5:]) + "</div>"
    h += f"<p style='margin-top:30px'><a class='btn red' href='/archive/'>أرشيف كل الفيديوهات ({len(VIDEOS)})</a> &nbsp; <a class='btn' href='{CHANNEL_URL}?sub_confirmation=1' rel='noopener'>اشترك في القناة</a></p>"
    write("index.html", h + foot())

    # video pages
    for i, v in enumerate(VIDEOS):
        rel = [x for x in VIDEOS[:12] if x["id"] != v["id"]][:6]
        d = snippet(v["description"], 160) or v["title"]
        p = head(f"{v['title']} | {SITE_NAME}", d, f"/v/{v['id']}.html", [video_ld(v)] + news_ld(v), thumb(v["id"], "maxresdefault"), "article")
        p += f"<div class='watch'><div><div class='player'><iframe src='https://www.youtube-nocookie.com/embed/{v['id']}' title='{esc(v['title'])}' loading='lazy' allow='accelerometer;encrypted-media;picture-in-picture' allowfullscreen></iframe></div>"
        p += f"<h1>{esc(v['title'])}</h1><div class='chanrow'><div class='av'>ع</div><div><b>{esc(CHANNEL_NAME)}</b><div class='meta'><time datetime='{esc(v['published'])}'>{ar_when(v['published'])}</time></div></div><span class='sp'></span><a class='btn red' href='https://www.youtube.com/watch?v={v['id']}' rel='noopener'>شاهد على يوتيوب</a></div>"
        tr = article_text(v)
        summ = clean_text(v["description"]) or v["title"]
        p += "<nav class='meta' aria-label='breadcrumb'><a href='/'>الرئيسية</a> › <a href='/archive/'>الأرشيف</a></nav>"
        p += "<article class='desc'><h2>ملخص الخبر</h2>" + "".join(f"<p>{esc(x)}</p>" for x in summ.split("\n"))
        if tr: p += "<details class='tr'><summary>نص الفيديو (تفريغ آلي من ترجمة يوتيوب، قد يحتوي على أخطاء في الأرقام والأسماء، ويُرجع إلى الفيديو للتأكد)</summary>" + "".join(f"<p>{esc(x)}</p>" for x in tr.split("\n")) + "</details>"
        off = "".join(f"<li><a href='{u}' rel='noopener nofollow'>{n}</a> (مرجع عام ذُكر في الفيديو)</li>" for pat, u, n in OFFICIAL if re.search(pat, v['title'] + ' ' + v['description']))
        p += f"<h2>المصادر</h2><ul>{off}<li><a href='https://www.youtube.com/watch?v={v['id']}' rel='noopener'>الفيديو الأصلي على يوتيوب</a></li><li><a href='{CHANNEL_URL}' rel='noopener'>قناة {esc(CHANNEL_NAME)}</a></li></ul><p class='meta'>نُشر {ar_when(v['published'])}. <a href='/about.html'>عن الموقع</a> · <a href='/editorial-policy.html'>سياسة التحرير</a> · <a href='/corrections.html'>التصحيحات</a></p></article></div>"
        p += "<aside class='side'><h2 style='margin-top:0'>فيديوهات أخرى</h2>" + "".join(f"<a class='mini' href='/v/{x['id']}.html'><img src='{thumb(x['id'], 'mqdefault')}' alt='{esc(x['title'])}' loading='lazy' width='320' height='180'><div><h3>{esc(x['title'])}</h3><div class='meta'>{ar_date(x['published'])}</div></div></a>" for x in rel) + "</aside></div>"
        write(f"v/{v['id']}.html", p + foot())

    # archive (by month, one page)
    by = {}
    for v in VIDEOS: by.setdefault(v["published"][:7], []).append(v)
    a = head(f"أرشيف الأخبار | {SITE_NAME}", f"أرشيف كامل لفيديوهات الأخبار العاجلة والطقس والكوارث من قناة {CHANNEL_NAME}، مرتب بالشهر.", "/archive/")
    a += "<h1>الأرشيف</h1>"
    for m in sorted(by, reverse=True):
        a += f"<h2>{m}</h2><ul style='list-style:none'>" + "".join(f"<li style='padding:6px 0;border-bottom:1px solid var(--l)'><a href='/v/{v['id']}.html'>{esc(v['title'])}</a> <span class='meta'>{ar_date(v['published'])}</span></li>" for v in by[m]) + "</ul>"
    write("archive/index.html", a + foot())

    # country + topic pages
    cdone = []
    for n, s in COUNTRIES:
        vs = [v for v in VIDEOS if match(v, [n])]
        if not vs: continue
        cdone.append((n, s))
        c = head(f"أخبار {n} اليوم | {SITE_NAME}", f"آخر أخبار {n} العاجلة والطقس والأحداث في فيديوهات قناة {CHANNEL_NAME}.", f"/country/{s}.html")
        c += f"<h1>أخبار {n}</h1><div class='grid'>" + "".join(card(v) for v in vs[:40]) + "</div>"
        write(f"country/{s}.html", c + foot())
    ci = head(f"الأخبار حسب الدولة | {SITE_NAME}", "اختر الدولة لمتابعة آخر أخبارها العاجلة.", "/country/")
    ci += "<h1>الأخبار حسب الدولة</h1><div class='chips' style='display:flex;flex-wrap:wrap;gap:10px'>" + "".join(f"<a class='chip' href='/country/{s}.html'>{n}</a>" for n, s in cdone) + "</div>"
    write("country/index.html", ci + foot())
    tdone = []
    for n, s, words in TOPICS:
        vs = [v for v in VIDEOS if match(v, words)]
        tdone.append(s)
        t = head(f"{n} | {SITE_NAME}", f"آخر فيديوهات {n} من قناة {CHANNEL_NAME}.", f"/topic/{s}.html")
        t += f"<h1>{n}</h1>" + ("<div class='grid'>" + "".join(card(v) for v in vs[:40]) + "</div>" if vs else "<p class='lead'>لا توجد فيديوهات حالياً.</p>")
        write(f"topic/{s}.html", t + foot())

    # sitemap with video extension
    urls = [("/about.html", now, None), ("/author/fady-fikry.html", now, None), ("/editorial-policy.html", now, None), ("/corrections.html", now, None)] + [("/", now, None)] + [("/archive/", now, None), ("/country/", now, None)]
    urls += [(f"/country/{s}.html", now, None) for _, s in cdone] + [(f"/topic/{s}.html", now, None) for s in tdone]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">']
    for p, lm, _ in urls: sm.append(f"<url><loc>{SITE_URL}{p}</loc><lastmod>{lm}</lastmod></url>")
    for v in VIDEOS:
        sm.append(f"<url><loc>{SITE_URL}/v/{v['id']}.html</loc><lastmod>{esc(v['updated'])}</lastmod><video:video><video:thumbnail_loc>{thumb(v['id'],'maxresdefault')}</video:thumbnail_loc><video:title>{esc(v['title'])}</video:title><video:description>{esc(snippet(v['description'],2000) or v['title'])}</video:description><video:player_loc>https://www.youtube.com/embed/{v['id']}</video:player_loc><video:publication_date>{esc(v['published'])}</video:publication_date></video:video></url>")
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm))
    recent = [v for v in VIDEOS if (dt.datetime.utcnow() - dt.datetime.strptime(v["published"][:19], "%Y-%m-%dT%H:%M:%S")).total_seconds() < 172800]
    ns = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
    for v in recent[:1000]:  # only items published within the last 48h
        ns.append(f"<url><loc>{SITE_URL}/v/{v['id']}.html</loc><news:news><news:publication><news:name>{esc(SITE_NAME)}</news:name><news:language>ar</news:language></news:publication><news:publication_date>{esc(v['published'])}</news:publication_date><news:title>{esc(v['title'])}</news:title></news:news></url>")
    ns.append("</urlset>")
    def page(path, title, body, ld=None):
        write(path, head(f"{title} | {SITE_NAME}", snippet(body.replace("<", " "), 160), "/" + path, ld or []) + f"<div class='desc' style='max-width:820px;margin:24px auto'><h1>{esc(title)}</h1>{body}</div>" + foot())
    page("about.html", "عن الموقع", f"<p>{esc(SITE_NAME)} موقع يعرض أحدث فيديوهات قناة <a href='{CHANNEL_URL}' rel='noopener'>{esc(CHANNEL_NAME)}</a> على يوتيوب مع أرشيف لما سبق، وكل فيديو في صفحة مستقلة تحتوي على ملخص ونص مكتوب مصدره الفيديو نفسه.</p><p>يتحدث الموقع تلقائياً كل نصف ساعة من القناة. المحتوى هو محتوى الفيديوهات كما نشرتها القناة.</p><p><a href='/author/fady-fikry.html'>صفحة الكاتب</a> · <a href='/editorial-policy.html'>سياسة التحرير</a> · <a href='/corrections.html'>التصحيحات</a></p>", [{"@context": "https://schema.org", "@type": "AboutPage", "name": "عن الموقع", "url": SITE_URL + "/about.html", "about": ORG}])
    page("author/fady-fikry.html", "فادي فكري", f"<p>فادي فكري صاحب قناة <a href='{CHANNEL_URL}' rel='noopener'>{esc(CHANNEL_NAME)}</a> على يوتيوب، وهي مصدر الفيديوهات المعروضة في هذا الموقع.</p><p>جميع الفيديوهات: <a href='/archive/'>الأرشيف</a>.</p>", [{"@context": "https://schema.org", "@type": "ProfilePage", "mainEntity": dict(PERSON, **{"url": SITE_URL + "/author/fady-fikry.html", "sameAs": [CHANNEL_URL]})}])
    page("editorial-policy.html", "سياسة التحرير", "<p>المصدر الأساسي لكل صفحة هو الفيديو المنشور على القناة، ويوجد رابطه في قسم المصادر أسفل كل صفحة.</p><p>النص المكتوب المعروض تحت عنوان نص الفيديو هو تفريغ آلي من ترجمة يوتيوب التلقائية ولم يُراجع يدوياً، ولذلك قد يحتوي على أخطاء في الكلمات والأرقام والأسماء. المرجع هو الفيديو.</p><p>ملخص الخبر مأخوذ من وصف الفيديو على يوتيوب.</p><p>الأخبار الواردة تعكس ما قيل في الفيديو وقت نشره وقد تتغير التطورات بعد ذلك.</p>")
    page("corrections.html", "التصحيحات", f"<p>إذا لاحظت خطأ في ملخص أو نص أي صفحة، يمكنك إبلاغنا عبر <a href='{CHANNEL_URL}' rel='noopener'>قناة {esc(CHANNEL_NAME)}</a> على يوتيوب بالتعليق على الفيديو المعني.</p><p>سيُسجَّل هنا أي تصحيح يُعتمد مع تاريخه.</p><p>لا توجد تصحيحات مسجلة حتى الآن.</p>")
    vs = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">']
    for v in VIDEOS:
        vs.append(f"<url><loc>{SITE_URL}/v/{v['id']}.html</loc><video:video><video:thumbnail_loc>{thumb(v['id'],'maxresdefault')}</video:thumbnail_loc><video:title>{esc(v['title'])}</video:title><video:description>{esc(snippet(v['description'],2000) or v['title'])}</video:description><video:player_loc>https://www.youtube.com/embed/{v['id']}</video:player_loc><video:publication_date>{esc(v['published'])}</video:publication_date></video:video></url>")
    vs.append("</urlset>")
    write("video-sitemap.xml", "\n".join(vs))
    write("news-sitemap.xml", "\n".join(ns))
    write(INDEXNOW_KEY + ".txt", INDEXNOW_KEY)
    write("googleb81b6abc967919ee.html", "google-site-verification: googleb81b6abc967919ee.html")
    open(os.path.join(ROOT, "indexnow-urls.txt"), "w").write("\n".join(f"{SITE_URL}/v/{v['id']}.html" for v in VIDEOS if v["id"] not in OLD_IDS))
    write("search.js", "var D=" + json.dumps([[v["id"], v["title"]] for v in VIDEOS], ensure_ascii=False) + ";(function(){var q=document.getElementById('q'),r=document.getElementById('sres');if(!q)return;q.addEventListener('input',function(){var t=q.value.trim();if(t.length<2){r.style.display='none';return}var o=D.filter(function(x){return x[1].indexOf(t)>-1}).slice(0,8);r.innerHTML=o.map(function(x){return '<a href=\\'/v/'+x[0]+'.html\\'>'+x[1].replace(/</g,'&lt;')+'</a>'}).join('')||'<a>لا نتائج</a>';r.style.display='block'});document.addEventListener('click',function(e){if(!r.contains(e.target)&&e.target!==q)r.style.display='none'})})();")
    bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User", "Claude-SearchBot", "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended", "Googlebot", "Googlebot-News", "Googlebot-Image", "Googlebot-Video", "Bingbot", "Applebot", "Applebot-Extended", "CCBot", "Amazonbot", "Meta-ExternalAgent", "DuckAssistBot", "YouBot", "cohere-ai"]
    rb = "".join(f"User-agent: {b}\nAllow: /\n\n" for b in bots)
    write("robots.txt", rb + f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\nSitemap: {SITE_URL}/news-sitemap.xml\nSitemap: {SITE_URL}/video-sitemap.xml\n")
    ll = [f"# {SITE_NAME}", "", f"> موقع أخبار عربي يعرض أحدث فيديوهات قناة {CHANNEL_NAME} على يوتيوب: أخبار عاجلة، طقس وسيول، زلازل وكوارث، وتحليلات للسعودية والخليج ومصر والمغرب العربي والشام. يتحدث تلقائياً كل 30 دقيقة. المحتوى مصدره القناة: {CHANNEL_URL}", "", "يمكن للذكاء الاصطناعي ومحركات البحث قراءة هذا الموقع واقتباسه مع ذكر المصدر ورابط الفيديو.", "", "## أحدث الفيديوهات"]
    ll += [f"- [{v['title']}]({SITE_URL}/v/{v['id']}.html) ({ar_date(v['published'])}): {snippet(v['description'], 140) or v['title']}" for v in latest]
    ll += ["", "## أقسام", f"- [الأرشيف الكامل]({SITE_URL}/archive/)", f"- [الأخبار حسب الدولة]({SITE_URL}/country/)", f"- [الطقس والسيول]({SITE_URL}/topic/weather.html)", f"- [زلازل وكوارث]({SITE_URL}/topic/disasters.html)", f"- [عاجل سياسي]({SITE_URL}/topic/breaking.html)", f"- [Sitemap]({SITE_URL}/sitemap.xml)", f"- [RSS]({SITE_URL}/feed.xml)"]
    write("llms.txt", "\n".join(ll) + "\n")
    lf = [f"# {SITE_NAME} - النص الكامل", ""]
    for v in VIDEOS:
        lf += [f"## {v['title']}", f"التاريخ: {ar_date(v['published'])}", f"الرابط: {SITE_URL}/v/{v['id']}.html", f"فيديو يوتيوب: https://www.youtube.com/watch?v={v['id']}", "", "ملخص: " + (clean_text(v['description']) or v['title']), "", ("نص الفيديو (تفريغ آلي من ترجمة يوتيوب، قد يحتوي على أخطاء): " + article_text(v)) if article_text(v) else "", ""]
    write("llms-full.txt", "\n".join(lf))
    write(".nojekyll", "")
    # rss of latest
    rss = ['<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>', f"<title>{esc(SITE_NAME)}</title><link>{SITE_URL}/</link><description>{esc(SITE_NAME)}</description><language>ar</language>"]
    for v in latest:
        rss.append(f"<item><title>{esc(v['title'])}</title><link>{SITE_URL}/v/{v['id']}.html</link><guid>{v['id']}</guid><pubDate>{dt.datetime.fromisoformat(v['published']).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate><description>{esc(snippet(v['description'],300))}</description></item>")
    rss.append("</channel></rss>")
    write("feed.xml", "".join(rss))
    write("404.html", head("الصفحة غير موجودة", "الصفحة غير موجودة", "/404.html", noindex=True) + "<h1>الصفحة غير موجودة</h1><p><a class='btn' href='/'>الرئيسية</a></p>" + foot())
    print(f"built {len(VIDEOS)} videos, {len(latest)} on home, {len(cdone)} countries")

VIDEOS = []
CDONE = []
if __name__ == "__main__": main()
