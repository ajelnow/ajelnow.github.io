#!/usr/bin/env python3
"""Add a short "quick questions" block plus FAQPage schema to each video page.

Reads every data/faqs*.json, shaped {"<videoId>": [["question", "answer"], ...]}, and
rewrites dist/v/<id>.html in place after build.py has run. The visible block and
the FAQPage schema carry exactly the same wording, so nothing in the markup is
hidden from the reader. Runs quietly and exits 0 when there are no faqs files.
"""
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FAQ_DIR = os.path.join(ROOT, "data")
DIST = os.path.join(ROOT, "dist", "v")

STYLE = (
    "<style>"
    ".faq{margin:16px 0;background:#1a1a1a;border:1px solid #303030;border-radius:12px;padding:14px 16px}"
    ".faq h2{font-size:16px;margin:0 0 12px;color:#f1f1f1;border-inline-start:4px solid #ff0033;"
    "padding-inline-start:10px;font-weight:800}"
    ".fq{margin:0 0 12px}.fqq{font-weight:800;font-size:14.5px;color:#fff;margin-bottom:4px}"
    ".fqa{font-size:14px;line-height:1.9;color:#cfcfcf}"
    ".fqn{font-size:12.5px;color:#8f8f8f;margin:0 0 12px;line-height:1.7}"
    "</style>"
)


def esc(s):
    return html.escape(s, quote=True)


def publish_dates():
    path = os.path.join(ROOT, "data", "videos.json")
    try:
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
        return {r["id"]: (r.get("published") or "")[:10] for r in rows if r.get("id")}
    except Exception:
        return {}


def note(vid, dates):
    day = dates.get(vid) or ""
    if day:
        head = "الفيديو منشور في %s." % day
    else:
        head = "الفيديو منشور قبل تاريخ النشر المسجل."
    return ("<p class='fqn'>%s الأسئلة والأجوبة دي بتوصف محتواه وقت النشر، "
            "ومش نشرة أو تحذير حالي.</p>" % head)


def block(items, vid, dates):
    rows = [
        "<div class='fq'><div class='fqq'>س: %s</div><div class='fqa'>ج: %s</div></div>"
        % (esc(q), esc(a))
        for q, a in items
    ]
    return ("<section class='faq'><h2>أسئلة سريعة</h2>" + note(vid, dates)
            + "".join(rows) + "</section>")


def schema(items):
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "inLanguage": "ar",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in items
        ],
    }
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + "</script>"


def main():
    import glob
    faqs = {}
    for path in sorted(glob.glob(os.path.join(FAQ_DIR, "faqs*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                part = json.load(fh)
        except Exception as exc:
            print("faq: skip %s (%s)" % (path, exc), file=sys.stderr)
            continue
        if isinstance(part, dict):
            faqs.update(part)
    if not faqs:
        print("faq: no data/faqs*.json entries, nothing to do")
        return 0
    dates = publish_dates()
    done = 0
    for vid, items in faqs.items():
        if not items:
            continue
        path = os.path.join(DIST, vid + ".html")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        if "<section class='faq'>" in page:
            continue
        cut = page.find("<details class='tr'>")
        if cut < 0:
            print("faq: no transcript block on %s, skipped" % vid, file=sys.stderr)
            continue
        page = page[:cut] + block(items, vid, dates) + page[cut:]
        head = page.find("</head>")
        if head > 0:
            page = page[:head] + STYLE + schema(items) + page[head:]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page)
        done += 1
    print("faq: %d pages updated" % done)
    return 0


if __name__ == "__main__":
    sys.exit(main())
