#!/usr/bin/env python3
"""Build the guides section (public/guides/, public/ko/guides/) from content/guides/.

Each article is an HTML fragment in content/guides/<lang>/<slug>.html whose first line is
an HTML comment holding JSON metadata:

    <!--
    {"title": "...", "seo_title": "...", "desc": "...", "topic": "exam", "published": "2026-10-09",
     "updated": "2026-10-09", "image": "/img/blog/x.jpg",
     "cta": ["/signature-image.html", "Make your signature image", "One line about the tool"],
     "faq": [["Question?", "Answer."], ...]}
    -->
    <p>Body…</p>

The cta button appears under the first paragraph, in the end box, and in a bar that guide.js
shows while reading; clicks on it and on tool links in the text are Umami `guide-cta` events.
`topic` (see TOPICS) picks the related guides listed at the end; clicks on those are `guide-related`.

Articles exist in one language only (no hreflang pair); the two hub pages are paired.
This also adds a Guides link to every page footer. Run it before gen_ko.py, which
rebuilds the Korean tool pages from the English ones:

    python3 tools/gen_guides.py && python3 tools/gen_ko.py && python3 tools/gen_llms.py && python3 tools/bump_versions.py
"""
import glob, html, json, os, re, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "public")
SRC = os.path.join(HERE, "..", "content", "guides")
SITE = "https://pdfslimio.com"
ADSENSE = "ca-pub-5339352429300786"
UMAMI = "ab53f00a-b92a-4d4d-aaf0-6b5329869de7"
# topic -> broader group. exam: photos/signatures for exam, school and job forms;
# id: passport, licence and visa photos; pdf: making and shrinking PDFs.
TOPICS = {"exam": "photo", "id": "photo", "pdf": "pdf"}
TOOL_START, TOOL_END = "<!-- guide-tool:start -->", "<!-- guide-tool:end -->"
COVER = {"en": "/og-cover.png", "ko": "/og-cover-ko.jpg"}   # share cards (link previews in KakaoTalk, Naver, X)

T = {
    "en": dict(guides="Guides", home="SlimIO", compress="Compress", all_tools="All tools", by="By SlimIO",
               updated="Updated", read="min read", faq="Questions", more="Related guides", try_it="Try it free", close="Close",
               hub_title="Guides — Photo, Signature and PDF Size Help | SlimIO",
               hub_h1="Guides", hub_lead="Practical, sourced answers for the size rules on application forms: photos, signatures and PDFs.",
               hub_desc="Guides to photo, signature and PDF size requirements for exam and job applications, with the official numbers and how to meet them.",
               other_lang="한국어 가이드", other_flag="/img/flag-kr.svg", rss="SlimIO guides",
               groups={"exam": ("Exam and job application photos and signatures", "Photo and signature rules on exam and job application portals."),
                       "id": ("Passport, visa and ID photos", "Photo rules for passports, visas and ID cards."),
                       "pdf": ("Making and shrinking PDFs", "Making, signing and shrinking PDFs to fit upload and email limits.")},
               foot=('<a href="/about.html">About</a> · <a href="/terms.html">Terms</a> · <a href="/privacy.html">Privacy Policy</a> · <a href="/contact.html">Contact</a>'),
               foot2="© 2026 SlimIO · Free PDF tools", foot3="Runs in your browser · No signup",
               months=["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]),
    "ko": dict(guides="가이드", home="SlimIO", compress="PDF 압축", all_tools="전체 도구", by="SlimIO 작성",
               updated="업데이트", read="분 분량", faq="자주 묻는 질문", more="함께 보면 좋은 가이드", try_it="무료로 해 보기", close="닫기",
               hub_title="가이드 — 사진·서명·PDF 용량 규격 정리 | SlimIO",
               hub_h1="가이드", hub_lead="원서·서류 제출에서 막히는 사진, 서명, PDF 규격을 공식 기준과 함께 정리했어요.",
               hub_desc="시험 원서 사진 규격, PDF 용량 줄이기 원리 등 서류 제출에 필요한 사진·서명·PDF 규격을 공식 기준과 함께 정리한 가이드.",
               other_lang="English guides", other_flag="/img/flag-us.svg", rss="SlimIO 가이드",
               groups={"exam": ("시험·원서·취업 사진", "큐넷·공무원·토익·대입 원서처럼 시험과 지원서에 올리는 사진·서명 규격이에요."),
                       "id": ("여권·신분증·비자 사진", "여권, 주민등록증, 운전면허, 해외 비자 신청에 쓰는 사진 규격이에요."),
                       "pdf": ("PDF·서류 제출", "PDF 만들기·줄이기, 서명·도장, 정부24·연말정산·장학금 서류를 내는 방법이에요.")},
               foot=('<a href="/ko/about.html">서비스 소개</a> · <a href="/ko/terms.html">이용약관</a> · <a href="/ko/privacy.html">개인정보처리방침</a> · <a href="/ko/contact.html">문의하기</a>'),
               foot2="© 2026 SlimIO · 무료 PDF 도구", foot3="브라우저에서 처리 · 회원가입 없음",
               months=None),
}


def hub_path(lang): return "/guides/" if lang == "en" else "/ko/guides/"
def art_path(lang, slug): return hub_path(lang) + slug + ".html"


def fmt_date(iso, lang):
    d = datetime.date.fromisoformat(iso)
    return f"{T['en']['months'][d.month - 1]} {d.day}, {d.year}" if lang == "en" else f"{d.year}년 {d.month}월 {d.day}일"


def load():
    arts = []
    for lang in ("en", "ko"):
        for f in sorted(glob.glob(os.path.join(SRC, lang, "*.html"))):
            s = open(f).read()
            m = re.match(r"\s*<!--(.*?)-->\s*", s, re.S)
            meta = json.loads(m.group(1))
            assert meta.get("topic") in TOPICS, f"{f}: topic must be one of {list(TOPICS)}"
            body = s[m.end():].strip()
            words = len(re.sub(r"<[^>]+>", " ", body).split())
            chars = len(re.sub(r"\s", "", re.sub(r"<[^>]+>", "", body)))
            minutes = max(2, round(words / 220)) if lang == "en" else max(2, round(chars / 500))
            arts.append(dict(meta, lang=lang, slug=os.path.basename(f)[:-5], body=body, minutes=minutes, words=words))
    return arts


def head(lang, title, desc, path, og_type="article", image=None, alternates=None, ld=(), scripts=()):
    t = T[lang]
    alt = ""
    if alternates:
        alt = "".join(f'<link rel="alternate" hreflang="{hl}" href="{SITE}{p}" />\n' for hl, p in alternates)
    image = image or COVER[lang]   # hubs have no picture of their own: the site's share card in that language
    img = f'<meta property="og:image" content="{SITE}{image}" />\n'
    rss = f'<link rel="alternate" type="application/rss+xml" title="{t["rss"]}" href="{SITE}{hub_path(lang)}rss.xml" />\n'
    js = "".join(f'<script defer src="{x}?v=0"></script>\n' for x in scripts)
    lds = "".join(f'<script type="application/ld+json">\n{json.dumps(x, ensure_ascii=False, indent=2)}\n</script>\n' for x in ld)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}" />
<meta name="robots" content="index, follow" />
<meta name="theme-color" content="#0b0d12" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
<link rel="canonical" href="{SITE}{path}" />
{alt}{rss}<meta property="og:type" content="{og_type}" />
<meta property="og:title" content="{html.escape(title)}" />
<meta property="og:description" content="{html.escape(desc)}" />
<meta property="og:url" content="{SITE}{path}" />
{img}<link rel="stylesheet" href="/style.css?v=0" />
{js}<script defer src="https://cloud.umami.is/script.js" data-website-id="{UMAMI}" data-domains="pdfslimio.com"></script>
<meta name="google-adsense-account" content="{ADSENSE}" />
{lds}</head>
<body>
<div class="wrap">
      <nav>
           <a class="brand" href="{'/' if lang == 'en' else '/ko/'}"><span class="logo">📄</span> SlimIO</a>
           <div class="nav-links">
               <a href="{'/' if lang == 'en' else '/ko/'}">{t['compress']}</a>
               <a href="{'/#tools' if lang == 'en' else '/ko/#tools'}">{t['all_tools']}</a>
               <a href="{hub_path(lang)}">{t['guides']}</a>
               <a href="{hub_path('ko' if lang == 'en' else 'en')}" class="lang-switch"><img src="{t['other_flag']}" alt="" width="20" height="14" style="vertical-align:-2px;border-radius:2px;margin-right:6px" />{t['other_lang']}</a>
           </div>
      </nav>
</div>
"""


def foot(lang):
    t = T[lang]
    return f"""
<div class="wrap">
      <footer>
          <div class="foot">
              <div class="foot-links"><a href="{hub_path(lang)}">{t['guides']}</a> · {t['foot']}</div>
              <div>{t['foot2']}</div>
              <div>{t['foot3']}</div>
          </div>
      </footer>
</div>
</body>
</html>
"""


def track(pos, guide, to=None):
    """Umami counts clicks on elements carrying data-umami-event (its script waits for the
    event before following the link)."""
    return (f' data-umami-event="guide-cta" data-umami-event-pos="{pos}" data-umami-event-guide="{guide}"'
            + (f' data-umami-event-to="{to}"' if to else ""))


def tag_tool_links(body, guide):
    """Mark links from the article text to tool pages (not other guides or images) so clicks are counted."""
    def sub(m):
        href = m.group(2)
        if "/guides/" in href or href.startswith("/img/") or "data-umami-event" in m.group(0):
            return m.group(0)
        return f'<a{m.group(1)}href="{href}"{m.group(3)}{track("body", guide, href.split("?")[0])}>'
    return re.sub(r'<a\b([^>]*?)href="(/[^"]*)"([^>]*)>', sub, body)


def related(a, others, n=4):
    """Guides on the same subject first: someone who came for one exam's photo rules is more
    likely to open another exam's than the newest guide about PDFs. Links between the two
    articles count too; ties keep the order of `others` (newest first)."""
    def links(x, y): return art_path(y["lang"], y["slug"]) in x["body"]
    def score(s):
        return ((6 if s["topic"] == a["topic"] else 0) + (3 if TOPICS[s["topic"]] == TOPICS[a["topic"]] else 0)
                + (3 if links(a, s) else 0) + (2 if links(s, a) else 0))
    return sorted(others, key=score, reverse=True)[:n]


def article_page(a, siblings):
    lang, t = a["lang"], T[a["lang"]]
    path = art_path(lang, a["slug"])
    guide = ("ko/" if lang == "ko" else "") + a["slug"]
    ld = [{
        "@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a["desc"],
        "datePublished": a["published"], "dateModified": a["updated"], "inLanguage": lang,
        "author": {"@type": "Organization", "name": "SlimIO", "url": SITE + ("/about.html" if lang == "en" else "/ko/about.html")},
        "publisher": {"@type": "Organization", "name": "SlimIO", "url": SITE + "/"},
        "mainEntityOfPage": SITE + path, **({"image": SITE + a["image"]} if a.get("image") else {}),
    }, {
        "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "SlimIO", "item": SITE + ("/" if lang == "en" else "/ko/")},
            {"@type": "ListItem", "position": 2, "name": t["guides"], "item": SITE + hub_path(lang)},
            {"@type": "ListItem", "position": 3, "name": a["title"], "item": SITE + path}],
    }]
    if a.get("faq"):
        ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", ans)}} for q, ans in a["faq"]]})
    out = head(lang, a["seo_title"] + " | SlimIO", a["desc"], path, image=a.get("image"), ld=ld, scripts=["/guide.js"] if a.get("cta") else [])
    body = tag_tool_links(a["body"], guide)
    # "tool": ["kr-korcham", "kr-kpc"] puts the ID photo tool itself under the intro, set to the
    # first size (all of them become chips). Small sites rank on Google with per-exam pages that
    # carry the tool, and the guide's readers went to it anyway. The article column is split around
    # the tool (the column's text styles would restyle it), and gen_guide_tools.py fills the slot
    # after gen_ko.py has built the Korean tool page it copies. The end buttons then scroll up to it.
    tool = a.get("tool")
    i = body.find("</p>") + len("</p>")
    if tool:
        href, arrow = "#tool", "↑"
        label, line = a["cta"][1:]
        body = body[:i] + f"""
</div>
<div class="wrap guide-tool" id="tool" data-presets="{' '.join(tool)}">
{TOOL_START}{TOOL_END}
</div>
<div class="content article">""" + body[i:]
    elif a.get("cta"):
        # Search visitors decide on the first screen: put the tool button right under the intro
        # (it used to be only at the end, 5-7 phone screens down).
        href, label, line = a["cta"]
        arrow = "→"
        body = body[:i] + f"""
      <p class="cta-top"><a class="cta-btn" href="{href}"{track("top", guide)}>{label} →</a><span>{line}</span></p>""" + body[i:]
    main = '<main>\n<div class="content article">' if tool else '<main class="content article">'
    out += f"""
{main}
      <p class="crumbs"><a href="{'/' if lang == 'en' else '/ko/'}">SlimIO</a> › <a href="{hub_path(lang)}">{t['guides']}</a></p>
      <h1>{a['title']}</h1>
      <p class="byline">{t['by']} · {t['updated']} <time datetime="{a['updated']}">{fmt_date(a['updated'], lang)}</time> · {a['minutes']} {t['read']}</p>
{body}
"""
    if a.get("cta"):
        out += f"""      <div class="cta-box">
          <div><b>{t['try_it']}</b><p>{line}</p></div>
          <a class="cta-btn" href="{href}"{track("bottom", guide)}>{label} {arrow}</a>
      </div>
      <div class="cta-sticky"><a class="cta-btn" href="{href}"{track("sticky", guide)}>{label} {arrow}</a><button type="button" aria-label="{t['close']}">✕</button></div>
"""
    out += "</div>\n</main>\n" if tool else "</main>\n"
    if a.get("faq"):
        out += f'\n<section class="faq">\n      <h2>{t["faq"]}</h2>\n'
        out += "".join(f"      <details>\n          <summary>{q}</summary>\n          <p>{ans}</p>\n      </details>\n" for q, ans in a["faq"])
        out += "</section>\n"
    if siblings:
        out += f'\n<section class="content related">\n      <h2>{t["more"]}</h2>\n      <div class="guide-list">\n'
        out += "".join(f'          <a class="guide-card" href="{art_path(s["lang"], s["slug"])}" data-umami-event="guide-related" data-umami-event-guide="{guide}"'
                       f' data-umami-event-to="{s["slug"]}"><b>{s["title"]}</b><small>{s["desc"]}</small></a>\n' for s in siblings)
        out += "      </div>\n</section>\n"
    return out + foot(lang)


def hub_page(lang, arts):
    t = T[lang]
    alts = [("en", "/guides/"), ("ko", "/ko/guides/"), ("x-default", "/guides/")]
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": t["hub_h1"], "description": t["hub_desc"],
           "url": SITE + hub_path(lang), "inLanguage": lang,
           "hasPart": [{"@type": "Article", "headline": a["title"], "url": SITE + art_path(lang, a["slug"])} for a in arts]}]
    out = head(lang, t["hub_title"], t["hub_desc"], hub_path(lang), og_type="website", alternates=alts, ld=ld)
    out += f"""
<main class="content article">
      <h1>{t['hub_h1']}</h1>
      <p class="lead">{t['hub_lead']}</p>
"""
    for topic, (name, intro) in t["groups"].items():   # grouped by topic, newest first inside each group
        group = [a for a in arts if a["topic"] == topic]
        if not group: continue
        out += f'      <h2 id="{topic}">{name}</h2>\n      <p>{intro}</p>\n      <div class="guide-list">\n'
        out += "".join(f'          <a class="guide-card" href="{art_path(lang, a["slug"])}"><b>{a["title"]}</b><small>{a["desc"]}</small>'
                       f'<span class="meta">{t["updated"]} {fmt_date(a["updated"], lang)} · {a["minutes"]} {t["read"]}</span></a>\n' for a in group)
        out += "      </div>\n"
    out += "</main>\n"
    return out + foot(lang)


def rss_feed(lang, arts):
    """RSS 2.0 of the guides, newest change first, for Naver Search Advisor (요청 > RSS 제출) and feed readers.
    pubDate is the article's 'updated' date, so a guide whose facts were updated shows up again; lastBuildDate is the
    newest of those, so the file only changes when a guide does."""
    t = T[lang]
    def rfc822(iso):
        d = datetime.date.fromisoformat(iso)
        return f"{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][d.weekday()]}, {d.day:02d} " \
               f"{['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.month - 1]} {d.year} 00:00:00 +0900"
    arts = sorted(arts, key=lambda a: (a["updated"], a["published"]), reverse=True)
    e = lambda x: html.escape(x, quote=False)
    feed = SITE + hub_path(lang) + "rss.xml"
    items = "".join(f"""  <item>
    <title>{e(a["title"])}</title>
    <link>{SITE}{art_path(lang, a["slug"])}</link>
    <guid isPermaLink="true">{SITE}{art_path(lang, a["slug"])}</guid>
    <description>{e(a["desc"])}</description>
    <pubDate>{rfc822(a["updated"])}</pubDate>
  </item>
""" for a in arts)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{e(t["rss"])}</title>
  <link>{SITE}{hub_path(lang)}</link>
  <description>{e(t["hub_desc"])}</description>
  <language>{lang}</language>
  <lastBuildDate>{rfc822(arts[0]["updated"])}</lastBuildDate>
  <atom:link href="{feed}" rel="self" type="application/rss+xml" />
{items}</channel>
</rss>
"""


def footer_links():
    """Add the Guides link to every other page's footer (idempotent)."""
    n = 0
    for f in glob.glob(os.path.join(ROOT, "**", "*.html"), recursive=True):
        if "/guides/" in f.replace(os.sep, "/"):
            continue
        s = open(f).read()
        ko = "/ko/" in f.replace(os.sep, "/")
        link = '<a href="/ko/guides/">가이드</a> · ' if ko else '<a href="/guides/">Guides</a> · '
        new = re.sub(r'(<div class="foot-links">)(?!<a href="/(?:ko/)?guides/">)', lambda m: m.group(1) + link, s)
        if new != s:
            open(f, "w").write(new)
            n += 1
    return n


def build():
    arts = load()
    for lang in ("en", "ko"):
        mine = sorted([a for a in arts if a["lang"] == lang], key=lambda a: a["published"], reverse=True)
        os.makedirs(os.path.join(ROOT, hub_path(lang).strip("/")), exist_ok=True)
        open(os.path.join(ROOT, hub_path(lang).strip("/"), "index.html"), "w").write(hub_page(lang, mine))
        open(os.path.join(ROOT, hub_path(lang).strip("/"), "rss.xml"), "w").write(rss_feed(lang, mine))
        for a in mine:
            open(os.path.join(ROOT, art_path(lang, a["slug"]).lstrip("/")), "w").write(article_page(a, related(a, [s for s in mine if s is not a])))
            print(f"  {art_path(lang, a['slug'])}  {a['words']} words, {a['minutes']} min")
    print(f"guides: {len(arts)} articles · footer links added to {footer_links()} page(s)")


if __name__ == "__main__":
    build()
