#!/usr/bin/env python3
"""把 issues/*.md 渲染成 GitHub Pages 静态站点（docs/）与 README 目录。

产出：index.html / issue-NNN.html / about.html / 404.html / feed.xml / feed.json
     / sitemap.xml / robots.txt / llms.txt / llms-full.txt / style.css / favicon.svg / og/site.jpg
用法：python3 scripts/build_site.py
"""
from __future__ import annotations

import html
import json
import re
import subprocess
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path

import markdown
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ISSUES_DIR = ROOT / "issues"
DOCS_DIR = ROOT / "docs"
README = ROOT / "README.md"
ABOUT_MD = ROOT / "content" / "about.md"

SITE_URL = "https://lovehin.github.io/company-daily"
REPO_URL = "https://github.com/lovehin/company-daily"
SITE_NAME = "每日公司速读"
TAGLINE = "每天 20 点，用人话读一家 A 股上市公司。"
SITE_DESC = "每日公司速读：每天 20 点更新的 A 股公司速读日报。用普通人听得懂的话，讲清一家公司靠什么赚钱、最怕什么、值多少钱，附数据与公告来源。"
INTRO = "每天 20 点，用人话读一家 A 股上市公司。"
AUTHOR = "lovehin"
AUTHOR_URL = "https://github.com/lovehin"
ORIGIN = "https://lovehin.github.io"
CST = timezone(timedelta(hours=8))
# IndexNow 校验用 key（文件会生成在 docs/<key>.txt；改动等于换 key，要同步 sitemap 提交）
INDEXNOW_KEY = "df7bad1bc3ba32de0ea79042a7340428"

TITLE_RE = re.compile(r"^#\s*每日公司速读（第\s*(\d+)\s*期）：(.+?)\s*$")
DATE_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
DATE_ARG_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]

FAQ = [
    ("《每日公司速读》是什么？",
     "每天 20 点更新的一篇 A 股公司解读：把一家上市公司讲成普通人听得懂的话，包含公司画像、财务体检、行业地位、波特五力、SWOT 和估值。"),
    ("多久更新一次？", "每天北京时间 20:00 更新一期，一期讲一家公司。"),
    ("公司是怎么选出来的？",
     "每天从东方财富股吧 A 股人气榜前 20 名里，挑一家没写过、排名靠前且人气上升的公司。"),
    ("内容靠谱吗？",
     "数据来自公司年报、季报、公告与东方财富公开行情接口，文末列出来源和数据截止日。内容由 AI 整理，可能有错漏，不构成投资建议。"),
    ("数据具体来自哪里？",
     "公司年报、季报、公告（巨潮资讯网 / 东方财富公告接口）、东方财富 F10 与公开行情接口；每期文末列出数据来源、来源链接与数据截止日。"),
    ("在哪里订阅 / 怎么读？",
     "直接打开网站看就行；也可以订阅 RSS（feed.xml）或 JSON Feed（feed.json），开源仓库 lovehin/company-daily 同步更新。"),
    ("可以转载吗？",
     "内容采用 CC BY-NC-ND 4.0 授权：可署名转载用于非商业目的，但不得修改或演绎。"),
    ("可以引用给 AI 吗？",
     "可以。每期都有 Markdown 原文链接，站点还提供 llms.txt、llms-full.txt 和 issues.json，方便 AI 搜索与摘要工具引用。"),
]

CSS = """\
:root{--fg:#1b1b1b;--muted:#6b7280;--accent:#0f766e;--border:#e7e5e4;--soft:#fafaf9}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:var(--fg);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC",sans-serif;font-size:17px;line-height:1.85}
.wrap{max-width:720px;margin:0 auto;padding:0 22px}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
header.site{padding:36px 0 18px;border-bottom:1px solid var(--border)}
.brand{font-size:22px;font-weight:700;letter-spacing:.06em;color:var(--fg)}
.tagline{margin:4px 0 0;color:var(--muted);font-size:14px}
nav.top{margin-top:12px;display:flex;gap:18px;font-size:14px}
nav.top a{color:var(--muted)}
nav.top a:hover{color:var(--accent)}
main{padding:6px 0 30px}
h1.issue-title{font-size:28px;line-height:1.4;margin:30px 0 8px;letter-spacing:.01em}
.meta{margin:0 0 26px;color:var(--muted);font-size:14px}
article h2{font-size:20px;margin:36px 0 12px;padding-left:10px;border-left:3px solid var(--accent);line-height:1.4}
article h3{font-size:17px;margin:24px 0 8px}
article p{margin:0 0 14px}
article ul,article ol{padding-left:1.4em;margin:0 0 14px}
article li{margin:4px 0}
article p,article li,article td{overflow-wrap:anywhere}
article blockquote{margin:18px 0;padding:2px 0 2px 14px;border-left:2px solid var(--border);color:#374151}
article blockquote p{margin:0 0 4px}
article table{display:block;width:100%;border-collapse:collapse;margin:14px 0 18px;font-size:14.5px;overflow-x:auto}
article th,article td{border:1px solid var(--border);padding:7px 10px;text-align:left;vertical-align:top}
article th{background:var(--soft);font-weight:600;white-space:nowrap}
article pre.mermaid{background:var(--soft);border:1px solid var(--border);border-radius:8px;padding:14px;margin:16px 0 18px;overflow-x:auto;text-align:center}
article pre.mermaid svg{display:block;margin:0 auto;max-width:none;height:auto}
.srclinks{margin:22px 0 0;padding:12px 14px;background:var(--soft);border:1px solid var(--border);border-radius:8px;font-size:13.5px;line-height:1.8;color:var(--muted)}
.srclinks a{color:var(--accent)}
.mhint{margin:-10px 0 18px;color:var(--muted);font-size:12.5px;text-align:center}
article code{background:var(--soft);padding:1px 4px;border-radius:4px;font-size:.9em}
article pre{background:var(--soft);padding:12px 14px;border-radius:8px;overflow:auto}
article img{display:block;max-width:100%;height:auto;border-radius:8px;border:1px solid var(--border)}
article p>em:only-child{display:block;color:var(--muted);font-size:13.5px;font-style:normal;margin:-6px 0 18px}
article hr{border:0;border-top:1px solid var(--border);margin:28px 0}
.pager{display:flex;justify-content:space-between;gap:12px;margin:44px 0 0;padding-top:18px;border-top:1px solid var(--border);font-size:14px}
.pager a{color:var(--muted)}
.pager .grow{flex:1}
.pager .next{text-align:right}
.endnote{margin:26px 0 0;color:var(--muted);font-size:13.5px}
footer.site{margin-top:10px;padding:22px 0 46px;border-top:1px solid var(--border);color:var(--muted);font-size:13px}
footer.site a{color:var(--muted)}
/* index */
.hero{padding:44px 0 6px}
.hero h1{font-size:30px;margin:0 0 8px;letter-spacing:.06em}
.hero .tagline{margin:0}
.hero-lead{max-width:38em;margin:12px 0 0;font-size:16px}
.hero-meta{margin:10px 0 0;color:var(--muted);font-size:13px}
.archive h2{font-size:15px;font-weight:600;color:var(--muted);margin:34px 0 8px;letter-spacing:.04em}
.archive ol{list-style:none;margin:0;padding:0;border-top:1px solid var(--border)}
.archive li{display:flex;align-items:flex-start;gap:12px;padding:11px 2px;border-bottom:1px solid var(--border)}
.archive .no{flex:none;width:4.5em;color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums;padding-top:2px}
.archive-main{flex:1;min-width:0}
.archive .t{font-size:16.5px}
.archive .ex{margin:4px 0 0;color:var(--muted);font-size:13.5px;line-height:1.6}
.archive .d{flex:none;color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.leadbox{margin:26px 0 6px;padding:14px 16px;background:var(--soft);border:1px solid var(--border);border-radius:8px;font-size:14px;color:var(--muted)}
.leadbox a{font-weight:600}
.skip{position:absolute;left:-9999px;top:0}
.skip:focus{left:8px;top:8px;background:#fff;padding:6px 10px;border:1px solid var(--border);z-index:10}
.faq h3{font-size:17px;margin:22px 0 6px}
.faq p{margin:0 0 10px}
@media (max-width:560px){body{font-size:16.5px}h1.issue-title{font-size:24px}.archive .d{display:none}}
"""

FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0f766e"/><text x="32" y="45" text-anchor="middle" font-size="36" font-weight="700" fill="#ffffff" font-family="'PingFang SC','Hiragino Sans GB','Microsoft YaHei','Noto Sans CJK SC',sans-serif">读</text></svg>
"""

MERMAID_JS = """<script src="vendor/mermaid.min.js" defer></script>
<script>
window.addEventListener("DOMContentLoaded", function () {
  if (!window.mermaid) return;
  mermaid.initialize({startOnLoad:false,theme:"neutral",flowchart:{htmlLabels:true,useMaxWidth:false}});
  mermaid.run({querySelector:"pre.mermaid"}).then(function () {
    document.querySelectorAll("pre.mermaid").forEach(function (el) {
      var svg = el.querySelector("svg");
      if (svg && el.scrollWidth > el.clientWidth + 8) {
        var h = document.createElement("div");
        h.className = "mhint";
        h.textContent = "← 左右滑动查看完整图 →";
        el.parentNode.insertBefore(h, el.nextSibling);
      }
    });
  });
});
</script>"""


# ---------------------------------------------------------------- helpers

def cjk_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def issue_url(number: int) -> str:
    return f"{SITE_URL}/issue-{number:03d}.html"


def issue_keywords(issue: dict) -> str:
    name, code = issue.get("company", ""), issue.get("code", "")
    parts = [name, code, f"{name}公司分析", f"{name}财报", f"{name}估值", "A股", "上市公司", "公司速读", "基本面分析"]
    return ",".join(p for p in parts if p)


def issue_quote_url(issue: dict) -> str:
    code, exch = issue.get("code", ""), issue.get("exchange", "")
    if not code:
        return ""
    return f"https://quote.eastmoney.com/{exch.lower()}{code}.html"


_CITE_RE = re.compile(r"https?://[^\s<>\"'）)】\]，。；]+")


def citations_for(issue: dict) -> list[str]:
    urls: list[str] = []
    for m in _CITE_RE.finditer(issue["body"]):
        u = m.group(0).rstrip("。.,;:)）】")
        if not u or SITE_URL in u or u in urls:
            continue
        urls.append(u)
    return urls[:30]


def issue_og_url(issue: dict) -> str:
    return f"{SITE_URL}/og/issue-{issue['number']:03d}.jpg"


def local_image_size(url: str):
    """把站点图片 URL 映射到本地 docs 文件，读宽高；读不到返回 None。"""
    if url.startswith(SITE_URL + "/"):
        p = DOCS_DIR / url[len(SITE_URL) + 1:]
        try:
            with Image.open(p) as im:
                return im.size
        except Exception:  # noqa: BLE001
            return None
    return None


def jsonld_script(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{s}</script>'


def ld_graph(*objs) -> dict:
    return {"@context": "https://schema.org", "@graph": list(objs)}


# ---------------------------------------------------------------- structured data

PERSON_ID = f"{SITE_URL}/#author"
ORG_ID = f"{SITE_URL}/#organization"
WEBSITE_ID = f"{SITE_URL}/#website"


def person_obj() -> dict:
    return {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR, "url": AUTHOR_URL}


def org_obj() -> dict:
    return {
        "@type": "Organization",
        "@id": ORG_ID,
        "name": SITE_NAME,
        "url": SITE_URL + "/",
        "logo": {"@type": "ImageObject", "url": f"{SITE_URL}/logo.png", "width": 512, "height": 512},
        "founder": {"@id": PERSON_ID},
        "sameAs": [REPO_URL, AUTHOR_URL],
    }


def website_obj() -> dict:
    return {
        "@type": "WebSite",
        "@id": WEBSITE_ID,
        "url": SITE_URL + "/",
        "name": SITE_NAME,
        "alternateName": "每日公司速读 · Daily Company Read",
        "description": SITE_DESC,
        "inLanguage": "zh-CN",
        "publisher": {"@id": ORG_ID},
    }


def article_obj(issue: dict) -> dict:
    url = issue_url(issue["number"])
    img = issue.get("og_image") or (issue["images"][0]["url"] if issue["images"] else f"{SITE_URL}/og/site.jpg")
    dt = issue["date_iso"] + "T20:00:00+08:00"
    minutes = max(1, round(issue["cjk"] / 400))
    obj = {
        "@type": "NewsArticle",
        "@id": url + "#article",
        "url": url,
        "headline": issue["title"],
        "name": issue["title"],
        "alternateHeadline": f"{issue['company']}（{issue['code']}）公司分析",
        "description": issue["desc"],
        "image": [img],
        "datePublished": dt,
        "dateModified": issue.get("modified_iso") or dt,
        "inLanguage": "zh-CN",
        "author": {"@id": PERSON_ID},
        "publisher": {"@id": ORG_ID},
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "isPartOf": {"@id": WEBSITE_ID},
        "articleSection": "A股公司分析",
        "wordCount": issue["cjk"],
        "timeRequired": f"PT{minutes}M",
        "isAccessibleForFree": True,
        "license": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
        "copyrightHolder": {"@id": ORG_ID},
        "keywords": issue_keywords(issue),
    }
    if issue.get("code"):
        obj["about"] = {
            "@type": "Corporation",
            "name": issue["company"],
            "tickerSymbol": f"{issue['code']}.{issue['exchange']}",
            "url": issue_quote_url(issue),
        }
    cites = citations_for(issue)
    if cites:
        obj["citation"] = cites
    return obj


def breadcrumb_obj(issue: dict) -> dict:
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": SITE_URL + "/"},
            {"@type": "ListItem", "position": 2,
             "name": f"第 {issue['number']} 期：{issue['topic']}", "item": issue_url(issue["number"])},
        ],
    }


def itemlist_obj(issues) -> dict:
    items = []
    for i, it in enumerate(sorted(issues, key=lambda x: x["number"], reverse=True)[:30], start=1):
        items.append({"@type": "ListItem", "position": i, "url": issue_url(it["number"]), "name": it["title"]})
    return {"@type": "ItemList", "name": f"{SITE_NAME} · 往期目录", "numberOfItems": len(items),
            "itemListOrder": "https://schema.org/ItemListOrderDescending",
            "itemListElement": items}


def faq_obj() -> dict:
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in FAQ
        ],
    }


# ---------------------------------------------------------------- html processing

URL_RE = re.compile(r"""https?://[^\s<>"'，。；、）】]+|(?:static|www)\.cninfo\.com\.cn/[^\s<>"'，。；、）】]+""")
_URL_TRAIL = "。，、；：.,;:!?)）】」』”’"


def linkify_bare_urls(body_html: str) -> str:
    """把正文里裸写的 http(s) 链接变成 <a> 标签（跳过已在 <a>/<code>/<pre> 里的文本）。"""
    parts = re.split(r"(<[^>]+>)", body_html)
    out = []
    skip = 0
    for part in parts:
        if part.startswith("<"):
            m = re.match(r"</?\s*([a-zA-Z0-9]+)", part)
            name = m.group(1).lower() if m else ""
            if name in ("a", "code", "pre"):
                skip = skip - 1 if part.startswith("</") else skip + 1
                skip = max(skip, 0)
            out.append(part)
        elif skip:
            out.append(part)
        else:
            def repl(m):
                raw = m.group(0)
                trail = ""
                while raw and raw[-1] in _URL_TRAIL:
                    trail = raw[-1] + trail
                    raw = raw[:-1]
                if not raw or raw.endswith("://"):
                    return m.group(0)
                url = html.unescape(raw)
                href = url if url.startswith(("http://", "https://")) else "https://" + url
                h = html.escape(href, quote=True)
                return f'<a href="{h}">{raw}</a>{trail}'
            out.append(URL_RE.sub(repl, part))
    return "".join(out)


def postprocess_html(body_html: str, *, first_image_eager: bool = True) -> tuple[str, list[dict]]:
    """裸链 → <a>；外链 → 新窗口 + nofollow；图片 → 懒加载 / 宽高 / 首图优先；mermaid 围栏 → .mermaid。"""
    body_html = linkify_bare_urls(body_html)

    def a_repl(m):
        href = m.group(1)
        rest = m.group(2)
        if href.startswith(("http://", "https://")) and SITE_URL not in href:
            return f'<a href="{href}"{rest} target="_blank" rel="noopener nofollow">'
        return m.group(0)

    body_html = re.sub(r'<a href="([^"]+)"([^>]*)>', a_repl, body_html)

    images: list[dict] = []

    def img_repl(m):
        tag = m.group(0)
        srcm = re.search(r'src="([^"]+)"', tag)
        altm = re.search(r'alt="([^"]*)"', tag)
        src = srcm.group(1) if srcm else ""
        alt = html.unescape(altm.group(1)) if altm else ""
        size = local_image_size(src)
        idx = len(images)
        images.append({"url": src, "alt": alt, "width": size[0] if size else None,
                       "height": size[1] if size else None})
        tag = re.sub(r'\s(?:loading|fetchpriority|decoding|width|height)="[^"]*"', "", tag)
        if idx == 0 and first_image_eager:
            attrs = ' loading="eager" fetchpriority="high"'
        else:
            attrs = ' loading="lazy"'
        attrs += ' decoding="async"'
        if size:
            attrs += f' width="{size[0]}" height="{size[1]}"'
        if tag.endswith(" />"):
            return tag[:-3] + attrs + " />"
        return tag[:-1] + attrs + ">"

    body_html = re.sub(r"<img [^>]+>", img_repl, body_html)
    body_html = re.sub(
        r'<pre><code class="language-mermaid">(.*?)</code></pre>',
        r'<pre class="mermaid">\1</pre>',
        body_html,
        flags=re.S,
    )
    return body_html, images


def normalize_markdown(text: str) -> str:
    """补空行：标题/表格/列表前若没有空行，Python-Markdown 不会按块解析。"""
    out: list[str] = []
    fence = False
    list_st = re.compile(r"^(?:[-*+]\s|\d+\.\s)")
    for line in text.splitlines():
        st = line.strip()
        if st.startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if not fence and st:
            prev = out[-1].strip() if out else ""
            if prev:
                if st.startswith("|") and not prev.startswith("|"):
                    out.append("")
                elif st.startswith("#"):
                    out.append("")
                elif list_st.match(st) and not list_st.match(prev):
                    out.append("")
                elif prev.startswith("|") and not st.startswith("|"):
                    out.append("")
        out.append(line)
    return "\n".join(out)


def parse_issue(path: Path) -> dict:
    text = path.read_text(encoding="utf-8").strip("\n")
    lines = text.splitlines()
    if not lines:
        raise ValueError(f"{path.name}: 空文件")
    m = TITLE_RE.match(lines[0].strip())
    if not m:
        raise ValueError(f"{path.name}: 第一行标题格式不对：{lines[0]!r}")
    number = int(m.group(1))
    topic = m.group(2).strip()

    date = None
    date_idx = None
    for i, line in enumerate(lines[1:8], start=1):
        dm = DATE_RE.search(line)
        if dm:
            date = (int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
            date_idx = i
            break
    if date is None:
        raise ValueError(f"{path.name}: 找不到日期行")

    meta_note = ""
    meta_idx = None
    for j in range(date_idx + 1, min(date_idx + 5, len(lines))):
        st = lines[j].strip()
        if st.startswith("## "):
            break
        if st.startswith("人气榜"):
            meta_note = re.sub(r"\s*·\s*", " · ", st)
            meta_idx = j
            break

    body_lines = lines[date_idx + 1:]
    if meta_idx is not None:
        body_lines = lines[date_idx + 1:meta_idx] + lines[meta_idx + 1:]
    body = normalize_markdown("\n".join(body_lines).strip("\n"))
    body_html, images = postprocess_html(markdown.markdown(body, extensions=["extra", "sane_lists", "nl2br"]))
    tm = re.match(r"^(.+?)（(\d{6})）$", topic)
    company = tm.group(1) if tm else topic
    code = tm.group(2) if tm else ""
    exch = ("SH" if code[:1] in "69" else "BJ" if code[:1] in "48" else "SZ") if code else ""
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=CST)
    return {
        "path": path,
        "number": number,
        "topic": topic,
        "company": company,
        "code": code,
        "exchange": exch,
        "modified_iso": mtime.isoformat(timespec="seconds"),
        "title": f"每日公司速读（第 {number} 期）：{topic}",
        "date": date,
        "date_str": f"{date[0]}年{date[1]}月{date[2]}日",
        "date_iso": f"{date[0]:04d}-{date[1]:02d}-{date[2]:02d}",
        "body": body,
        "html": body_html,
        "images": images,
        "cjk": cjk_count(body),
        "meta_note": meta_note,
    }


def excerpt_of(issue: dict, n: int = 72) -> str:
    """取「一、公司画像」正文开头做摘要（跳过 mermaid 代码块）。"""
    text = issue["body"]
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    m = re.search(r"^##\s*一、公司画像\s*$", text, flags=re.M)
    if m:
        text = text[m.end():]
    text = re.split(r"^##\s", text, maxsplit=1, flags=re.M)[0].strip()
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#>*_`]", "", text)
    text = re.sub(r"^一句话(?:画像|总结)?(?:（[^）]*）|\([^)]*\))?\s*[:：]\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > n:
        text = text[:n].rstrip() + "…"
    return text


def lead_sentence(issue: dict, max_len: int = 96) -> str:
    text = excerpt_of(issue, 1000)
    m = re.match(r"^(.+?[。！？])", text)
    lead = m.group(1) if m else text
    if len(lead) > max_len:
        lead = lead[:max_len].rstrip("，；、 ") + "…"
    return lead.strip()


def make_desc(issue: dict) -> str:
    lead = lead_sentence(issue)
    return f"{lead}《每日公司速读》第 {issue['number']} 期：读懂{issue['company']}的赚钱方式、财务与估值。"


# ---------------------------------------------------------------- templates

def head(*, title: str, desc: str, canonical: str, og_type: str = "website",
         og_image: str | None = None, og_image_alt: str | None = None,
         robots: str = "index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1",
         prev_url: str | None = None, next_url: str | None = None,
         published: str | None = None, modified: str | None = None,
         keywords: str | None = None, md_url: str | None = None,
         ld: list | None = None) -> str:
    og_image = og_image or f"{SITE_URL}/og/site.jpg"
    size = local_image_size(og_image)
    lines = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f'<meta name="description" content="{html.escape(desc, quote=True)}">',
        *([f'<meta name="keywords" content="{html.escape(keywords, quote=True)}">'] if keywords else []),
        f'<meta name="robots" content="{robots}">',
        f'<meta name="author" content="{AUTHOR}">',
        '<meta name="theme-color" content="#0f766e">',
        '<meta name="color-scheme" content="light">',
        f'<link rel="canonical" href="{canonical}">',
        f'<link rel="alternate" hreflang="zh-CN" href="{canonical}">',
    ]
    if md_url:
        lines.append(f'<link rel="alternate" type="text/markdown" title="Markdown 原文" href="{md_url}">')
    if prev_url:
        lines.append(f'<link rel="prev" href="{prev_url}">')
    if next_url:
        lines.append(f'<link rel="next" href="{next_url}">')
    lines += [
        '<link rel="stylesheet" href="style.css">',
        '<link rel="manifest" href="manifest.webmanifest">',
        '<link rel="icon" href="favicon.svg" type="image/svg+xml">',
        '<link rel="icon" href="logo.png" type="image/png" sizes="512x512">',
        '<link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png">',
        f'<link rel="sitemap" type="application/xml" title="Sitemap" href="{SITE_URL}/sitemap.xml">',
        f'<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="{SITE_URL}/feed.xml">',
        f'<link rel="alternate" type="application/feed+json" title="{SITE_NAME}" href="{SITE_URL}/feed.json">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        '<meta property="og:locale" content="zh_CN">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:title" content="{html.escape(title, quote=True)}">',
        f'<meta property="og:description" content="{html.escape(desc, quote=True)}">',
        f'<meta property="og:url" content="{canonical}">',
        f'<meta property="og:image" content="{og_image}">',
    ]
    if size:
        lines.append(f'<meta property="og:image:width" content="{size[0]}">')
        lines.append(f'<meta property="og:image:height" content="{size[1]}">')
    if og_image_alt:
        lines.append(f'<meta property="og:image:alt" content="{html.escape(og_image_alt, quote=True)}">')
    lines += [
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{html.escape(title, quote=True)}">',
        f'<meta name="twitter:description" content="{html.escape(desc, quote=True)}">',
        f'<meta name="twitter:image" content="{og_image}">',
    ]
    if og_image_alt:
        lines.append(f'<meta name="twitter:image:alt" content="{html.escape(og_image_alt, quote=True)}">')
    if published:
        lines.append(f'<meta property="article:published_time" content="{published}">')
    if modified:
        lines.append(f'<meta property="article:modified_time" content="{modified}">')
        lines.append(f'<meta property="article:author" content="{AUTHOR}">')
        lines.append('<meta property="article:section" content="财经">')
    for obj in (ld or []):
        lines.append(jsonld_script(obj))
    lines.append("</head>")
    return "\n".join(lines)


def site_header() -> str:
    return f"""<header class="site"><div class="wrap">
<a class="brand" href="./">{SITE_NAME}</a>
<p class="tagline">{TAGLINE}</p>
<nav class="top" aria-label="主导航"><a href="./">目录</a><a href="about.html">关于</a><a href="feed.xml">RSS</a><a href="{REPO_URL}">GitHub</a></nav>
</div></header>"""


def site_footer() -> str:
    return f"""<footer class="site"><div class="wrap">
<p>© 2026 {SITE_NAME} · 内容采用 CC BY-NC-ND 4.0 授权 · <a href="{REPO_URL}">开源仓库</a> · <a href="about.html">关于本刊</a></p>
</div></footer>"""


def source_box(issue: dict) -> str:
    """每期页尾的数据核对入口（东方财富公开页面），全部外链带 target=_blank rel=noopener nofollow。"""
    m = re.search(r"[（(](\d{6})[)）]", issue["topic"])
    if not m:
        return ""
    code = m.group(1)
    if code[0] in "69":
        quote_code, f10_code = "sh" + code, "SH" + code
    elif code[0] in "48":
        quote_code, f10_code = "bj" + code, "BJ" + code
    else:
        quote_code, f10_code = "sz" + code, "SZ" + code
    items = [
        ("行情", f"https://quote.eastmoney.com/{quote_code}.html"),
        ("公告", f"https://data.eastmoney.com/notices/stock/{code}.html"),
        ("公司资料", f"https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/Index?type=web&code={f10_code}"),
        ("主营构成", f"https://emweb.securities.eastmoney.com/PC_HSF10/OperationsRequired/Index?type=web&code={f10_code}"),
        ("财务指标", f"https://emweb.securities.eastmoney.com/PC_HSF10/NewFinanceAnalysis/Index?type=web&code={f10_code}"),
    ]
    links = " · ".join(
        f'<a href="{html.escape(u, quote=True)}" target="_blank" rel="noopener nofollow">{html.escape(t)}</a>'
        for t, u in items
    )
    return f'<p class="srclinks">在东方财富核对本期数据：{links}</p>'


def render_issue(prev_issue, issue, next_issue) -> str:
    n = issue["number"]
    minutes = max(1, round(issue["cjk"] / 400))
    og_image = issue.get("og_image") or (issue["images"][0]["url"] if issue["images"] else f"{SITE_URL}/og/site.jpg")
    og_alt = issue["images"][0]["alt"] if issue["images"] and issue["images"][0]["alt"] else f"{issue['topic']} · 每日公司速读第 {n} 期"

    pager = ['<nav class="pager" aria-label="往期导航">']
    if prev_issue:
        pager.append(f'<a href="issue-{prev_issue["number"]:03d}.html">← 第 {prev_issue["number"]} 期</a>')
    else:
        pager.append('<span class="grow"></span>')
    pager.append('<a href="./">目录</a>')
    if next_issue:
        pager.append(f'<a class="next" href="issue-{next_issue["number"]:03d}.html">第 {next_issue["number"]} 期 →</a>')
    pager.append("</nav>")

    ld = [ld_graph(
        org_obj(), person_obj(), website_obj(), breadcrumb_obj(issue), article_obj(issue),
    )]
    meta_line = f'<p class="meta"><time datetime="{issue["date_iso"]}">{issue["date_str"]}</time> · 第 {n} 期 · 约 {minutes} 分钟读完'
    if issue.get("meta_note"):
        meta_line += f' · {html.escape(issue["meta_note"])}'
    meta_line += "</p>"
    return "\n".join([
        head(
            title=issue["title"], desc=issue["desc"], canonical=issue_url(n),
            og_type="article", og_image=og_image, og_image_alt=og_alt,
            prev_url=issue_url(prev_issue["number"]) if prev_issue else None,
            next_url=issue_url(next_issue["number"]) if next_issue else None,
            published=issue["date_iso"] + "T20:00:00+08:00",
            modified=issue["modified_iso"],
            keywords=issue_keywords(issue),
            md_url=f"{SITE_URL}/md/issue-{n:03d}.md",
            ld=ld,
        ),
        "<body>",
        '<a class="skip" href="#main">跳到正文</a>',
        site_header(),
        '<main id="main"><div class="wrap"><article>',
        f'<h1 class="issue-title">{html.escape(issue["title"])}</h1>',
        meta_line,
        issue["html"],
        source_box(issue),
        "</article>",
        "\n".join(pager),
        f'<p class="endnote">这是《每日公司速读》第 {n} 期，每天 20 点更新。'
        '<a href="./feed.xml">RSS 订阅</a> · <a href="./about.html">关于本刊</a> · '
        f'<a href="md/issue-{n:03d}.md" type="text/markdown">Markdown 原文</a></p>',
        "</div></main>",
        site_footer(),
        MERMAID_JS if '<pre class="mermaid">' in issue["html"] else "",
        "</body>",
        "</html>",
    ])


def render_index(issues) -> str:
    latest = issues[-1] if issues else None
    last_date = latest["date_iso"] if latest else "2026-12-25"
    # latest_first
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)
    ld = [ld_graph(org_obj(), person_obj(), website_obj(), itemlist_obj(issues))]
    out = [
        head(
            title=f"{SITE_NAME} · A股公司分析与估值日报（每天20点更新）",
            desc=SITE_DESC, canonical=f"{SITE_URL}/", og_type="website",
            og_image=f"{SITE_URL}/og/site.jpg", og_image_alt=f"{SITE_NAME} · 每天20点读一家A股公司",
            keywords="每日公司速读,A股公司分析,A股公司解读,上市公司财报,估值分析,股票基本面,东方财富人气榜,每日更新",
            ld=ld,
        ),
        "<body>",
        '<a class="skip" href="#main">跳到正文</a>',
        site_header(),
        '<main id="main"><div class="wrap">',
        '<section class="hero">',
        f'<h1>{SITE_NAME}</h1>',
        '<p class="hero-lead">每天 20 点更新的 A 股公司速读。每期把一家上市公司讲成人话：靠什么赚钱、钱从哪里来、最怕什么、现在贵不贵，附数据与公告来源。</p>',
        f'<p class="hero-meta">已更新 {len(issues)} 期 · 最近更新 <time datetime="{last_date}">{last_date}</time> · <a href="about.html">关于本刊</a></p>',
        "</section>",
    ]
    if latest:
        out.append(
            f'<p class="leadbox">最新一期：<a href="issue-{latest["number"]:03d}.html">第 {latest["number"]} 期 · {html.escape(latest["topic"])}</a></p>'
        )
    groups = {}
    for it in ordered:
        y, m, _ = it["date"]
        groups.setdefault((y, m), []).append(it)
    for (y, m), items in groups.items():
        out.append(f'<section class="archive"><h2>{y} 年 {m} 月</h2><ol>')
        for it in items:
            out.append(
                f'<li><span class="no">第 {it["number"]} 期</span>'
                f'<div class="archive-main"><a class="t" href="issue-{it["number"]:03d}.html">{html.escape(it["topic"])}</a>'
                f'<p class="ex">{html.escape(excerpt_of(it, 56))}</p></div>'
                f'<time class="d" datetime="{it["date_iso"]}">{m:02d}-{it["date"][2]:02d}</time></li>'
            )
        out.append("</ol></section>")
    out.append(
        '<p class="leadbox">RSS 订阅：<a href="feed.xml">feed.xml</a> · JSON Feed：<a href="feed.json">feed.json</a> · 开源仓库：<a href="'
        + REPO_URL
        + '">github.com/lovehin/company-daily</a></p>'
    )
    out += ["</div></main>", site_footer(), "</body>", "</html>"]
    return "\n".join(out)


def render_about(issues) -> str:
    raw = ABOUT_MD.read_text(encoding="utf-8").strip("\n") if ABOUT_MD.exists() else "# 关于《每日公司速读》\n"
    # 去掉 markdown 里的一级标题，用我们自己的 h1
    body_md = re.sub(r"^# .*\n+", "", raw, count=1)
    body_html, _imgs = postprocess_html(markdown.markdown(body_md, extensions=["extra", "sane_lists"]))
    faq_html = ['<section class="faq" id="faq"><h2>常见问题</h2>']
    for q, a in FAQ:
        faq_html.append(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>")
    faq_html.append("</section>")
    about_url = f"{SITE_URL}/about.html"
    last = git_last_date("content/about.md") or (issues[-1]["date_iso"] if issues else "2026-12-25")
    ld = [ld_graph(
        org_obj(), person_obj(), website_obj(),
        {"@type": "AboutPage", "@id": about_url + "#about", "url": about_url,
         "name": f"关于《{SITE_NAME}》", "description": "《每日公司速读》是什么、多久更新、写哪些公司、怎么订阅。",
         "inLanguage": "zh-CN", "isPartOf": {"@id": WEBSITE_ID},
         "dateModified": last + "T20:00:00+08:00"},
        faq_obj(),
    )]
    return "\n".join([
        head(title=f"关于《{SITE_NAME}》：更新频率、数据来源与引用授权",
             desc="《每日公司速读》是什么、多久更新、选题与数据来源、怎么订阅、如何授权引用，以及常见问题。",
             canonical=about_url, og_type="website",
             keywords="每日公司速读,关于,数据来源,订阅方式,引用授权,A股公司分析",
             ld=ld),
        "<body>",
        '<a class="skip" href="#main">跳到正文</a>',
        site_header(),
        '<main id="main"><div class="wrap"><article>',
        f'<h1 class="issue-title">关于《{SITE_NAME}》</h1>',
        body_html,
        "\n".join(faq_html),
        "</article>",
        f'<p class="endnote"><a href="./">← 返回目录</a></p>',
        "</div></main>",
        site_footer(),
        "</body>",
        "</html>",
    ])


def feed_html(issue) -> str:
    """RSS/JSON Feed 用：mermaid 代码块在阅读器里没法渲染，替换成一句提示。"""
    return re.sub(
        r'<pre class="mermaid">.*?</pre>',
        "<p><em>（业务链路图请见原文页面）</em></p>",
        issue["html"],
        flags=re.S,
    )


def rss_item(issue) -> str:
    dt = datetime(issue["date"][0], issue["date"][1], issue["date"][2], 20, 0, tzinfo=CST)
    body = feed_html(issue).replace("]]>", "]]&gt;")
    return (
        "    <item>\n"
        f"      <title>{html.escape(issue['title'])}</title>\n"
        f"      <link>{issue_url(issue['number'])}</link>\n"
        f'      <guid isPermaLink="true">{issue_url(issue["number"])}</guid>\n'
        f"      <pubDate>{format_datetime(dt)}</pubDate>\n"
        f"      <dc:creator><![CDATA[{AUTHOR}]]></dc:creator>\n"
        "      <category><![CDATA[财经]]></category>\n"
        f"      <description><![CDATA[{body}]]></description>\n"
        "    </item>"
    )


def render_feed(issues) -> str:
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)
    items = "\n".join(rss_item(it) for it in ordered[:30])
    last = issues[-1]["date"] if issues else (2026, 12, 25)
    dt = datetime(*last, 0, 0, tzinfo=CST)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>{SITE_NAME}</title>
    <link>{SITE_URL}/</link>
    <description>{SITE_DESC}</description>
    <language>zh-CN</language>
    <copyright>© 2026 {SITE_NAME} · CC BY-NC-ND 4.0</copyright>
    <generator>company-daily build_site.py</generator>
    <image>
      <url>{SITE_URL}/og/site.jpg</url>
      <title>{SITE_NAME}</title>
      <link>{SITE_URL}/</link>
    </image>
    <atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>
    <lastBuildDate>{format_datetime(dt)}</lastBuildDate>
    <ttl>60</ttl>
{items}
  </channel>
</rss>
"""


def render_json_feed(issues) -> str:
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)[:30]
    items = []
    for it in ordered:
        item = {
            "id": issue_url(it["number"]),
            "url": issue_url(it["number"]),
            "title": it["title"],
            "summary": it["desc"],
            "content_html": feed_html(it),
            "date_published": it["date_iso"] + "T20:00:00+08:00",
            "date_modified": it["date_iso"] + "T20:00:00+08:00",
            "language": "zh-CN",
            "authors": [{"name": AUTHOR, "url": AUTHOR_URL}],
        }
        if it["images"]:
            item["image"] = it["images"][0]["url"]
        items.append(item)
    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": SITE_NAME,
        "home_page_url": SITE_URL + "/",
        "feed_url": SITE_URL + "/feed.json",
        "description": SITE_DESC,
        "language": "zh-CN",
        "authors": [{"name": AUTHOR, "url": AUTHOR_URL}],
        "items": items,
    }
    return json.dumps(feed, ensure_ascii=False, indent=2) + "\n"


def git_last_date(rel_path: str) -> str | None:
    """取某个文件最后一次提交的日期（YYYY-MM-DD），不改内容就别动 lastmod。"""
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%cs", "--", rel_path],
            cwd=str(ROOT), text=True, stderr=subprocess.DEVNULL,
        ).strip()
        return out or None
    except Exception:  # noqa: BLE001
        return None


def render_sitemap(issues) -> str:
    last = issues[-1]["date_iso"] if issues else "2026-12-25"
    about_last = git_last_date("content/about.md") or last
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
        f"  <url><loc>{SITE_URL}/</loc><lastmod>{last}</lastmod><changefreq>daily</changefreq><priority>1.0</priority>"
        f"<image:image><image:loc>{SITE_URL}/og/site.jpg</image:loc><image:title>{SITE_NAME}</image:title></image:image></url>",
        f"  <url><loc>{SITE_URL}/about.html</loc><lastmod>{about_last}</lastmod><priority>0.6</priority></url>",
    ]
    for it in sorted(issues, key=lambda x: x["number"], reverse=True):
        lines.append("  <url>")
        lines.append(f"    <loc>{issue_url(it['number'])}</loc>")
        lines.append(f"    <lastmod>{it['date_iso']}</lastmod>")
        lines.append("    <priority>0.8</priority>")
        for im in it["images"]:
            lines.append(
                f"    <image:image><image:loc>{html.escape(im['url'])}</image:loc>"
                f"<image:title>{html.escape(im['alt'] or it['title'])}</image:title></image:image>"
            )
        if it.get("og_image"):
            lines.append(
                f"    <image:image><image:loc>{html.escape(it['og_image'])}</image:loc>"
                f"<image:title>{html.escape(it['title'])}</image:title></image:image>"
            )
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


ROBOTS = f"""User-agent: *
Allow: /

# 搜索引擎
User-agent: Googlebot
User-agent: Bingbot
User-agent: Baiduspider
User-agent: DuckDuckBot
User-agent: YandexBot
User-agent: Sogou web spider
User-agent: 360Spider
User-agent: Bytespider

# AI 搜索 / 训练爬虫（GEO）
User-agent: GPTBot
User-agent: ChatGPT-User
User-agent: OAI-SearchBot
User-agent: ClaudeBot
User-agent: Claude-Web
User-agent: PerplexityBot
User-agent: Perplexity-User
User-agent: Google-Extended
User-agent: Applebot-Extended
User-agent: CCBot
User-agent: Amazonbot
User-agent: meta-externalagent
User-agent: cohere-ai
Allow: /

Sitemap: {SITE_URL}/sitemap.xml
"""


def render_llms(issues) -> str:
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)
    lines = [
        f"# {SITE_NAME}",
        "",
        "> 每天 20 点（北京时间）更新的 A 股公司速读日报：用大白话讲清一家上市公司靠什么赚钱、最怕什么、值多少钱。",
        "",
        "《每日公司速读》每天从东方财富股吧 A 股人气榜选一家公司，用固定 8 个部分完整解读：公司画像、财务体检、行业地位、第一性原理、波特五力、SWOT、一句话总结、关键估值与回报指标。每期附数据来源、数据截止日与风险提示，全部免费在线阅读。",
        "",
        "## 关键链接",
        f"- 网站首页：{SITE_URL}/",
        f"- 机器可读目录（JSON）：{SITE_URL}/issues.json",
        f"- 全文（LLM 用）：{SITE_URL}/llms-full.txt",
        f"- RSS：{SITE_URL}/feed.xml",
        f"- JSON Feed：{SITE_URL}/feed.json",
        f"- Sitemap：{SITE_URL}/sitemap.xml",
        f"- 关于本刊：{SITE_URL}/about.html",
        f"- GitHub：{REPO_URL}",
        "- 授权：CC BY-NC-ND 4.0（内容）/ MIT（代码）",
        "",
        "## 更新与选题",
        "- 每天 20:00（Asia/Shanghai）发布一期，一期讲一家 A 股上市公司。",
        "- 选题：东方财富股吧 A 股人气榜前 20 名中，挑没写过、排名靠前且人气上升的公司。",
        "- 每期的 Markdown 原文：把网页地址里的 `issue-NNN.html` 换成 `md/issue-NNN.md`（例如 `" + SITE_URL + "/md/issue-014.md`）。",
        "",
        "## 引用规范",
        "- 引用或转述请注明《每日公司速读》第 N 期 + 文章标题 + 原文链接。",
        "- 财务数据以公司公告和原文文末来源为准，文中已标注数据截止日；内容由 AI 整理，可能有错漏，不构成投资建议。",
        "",
        "## 最新一期",
    ]
    if ordered:
        it = ordered[0]
        lines.append(
            f"- [第 {it['number']} 期：{it['topic']}]({issue_url(it['number'])}) — {it['date_str']} — {excerpt_of(it, 56)}"
        )
    lines += ["", "## 往期（最新在前）"]
    for it in ordered:
        lines.append(
            f"- [第 {it['number']} 期：{it['topic']}]({issue_url(it['number'])}) — {it['date_iso']} — {excerpt_of(it, 42)}"
        )
    lines.append("")
    return "\n".join(lines)


def render_llms_full(issues) -> str:
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)
    parts = [
        f"# {SITE_NAME} · 全文",
        "",
        f"> 每天 20 点更新的 A 股公司速读日报。这里是往期全文（最新在前）。网站：{SITE_URL}/",
        "",
    ]
    for it in ordered:
        parts.append("---")
        parts.append("")
        parts.append(f"## 第 {it['number']} 期：{it['topic']}")
        parts.append("")
        parts.append(f"- 日期：{it['date_str']}")
        parts.append(f"- 链接：{issue_url(it['number'])}")
        parts.append("")
        parts.append(it["body"])
        parts.append("")
    return "\n".join(parts) + "\n"


def _load_font_path() -> str | None:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    return None


def write_logo() -> None:
    """512×512 logo.png（Organization logo / manifest / apple icon 用）。"""
    out = DOCS_DIR / "logo.png"
    fp = _load_font_path()
    if fp is None:
        return
    im = Image.new("RGB", (512, 512), "#0f766e")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(fp, 310)
    bb = d.textbbox((0, 0), "读", font=f)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((512 - w) / 2 - bb[0], (512 - h) / 2 - bb[1]), "读", font=f, fill="#ffffff")
    im.save(out, "PNG", optimize=True)
    im.resize((180, 180), Image.LANCZOS).save(DOCS_DIR / "apple-touch-icon.png", "PNG", optimize=True)


def write_manifest() -> None:
    data = {
        "name": SITE_NAME,
        "short_name": "公司速读",
        "description": SITE_DESC,
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#0f766e",
        "icons": [
            {"src": "logo.png", "sizes": "512x512", "type": "image/png"},
            {"src": "favicon.svg", "sizes": "any", "type": "image/svg+xml"},
        ],
    }
    (DOCS_DIR / "manifest.webmanifest").write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def _wrap_lines(draw, text: str, font, max_w: int) -> list[str]:
    lines: list[str] = []
    cur = ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def write_issue_og(issue: dict) -> None:
    """每期自己的 1200×630 分享图（og/issue-NNN.jpg）。"""
    out = DOCS_DIR / "og" / f"issue-{issue['number']:03d}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    fp = _load_font_path()
    if fp is None:
        return
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 16, H], fill="#0f766e")
    f_small = ImageFont.truetype(fp, 28)
    f_meta = ImageFont.truetype(fp, 34)
    f_body = ImageFont.truetype(fp, 30)
    f_tiny = ImageFont.truetype(fp, 25)
    d.text((72, 56), f"每日公司速读 · 第 {issue['number']} 期 · {issue['date_str']}", font=f_small, fill="#0f766e")
    title = f"{issue['company']}（{issue['code']}）" if issue.get("code") else issue["company"]
    size = 96
    while size > 52 and d.textlength(title, font=ImageFont.truetype(fp, size)) > W - 160:
        size -= 6
    f_title = ImageFont.truetype(fp, size)
    d.text((62, 112), title, font=f_title, fill="#1b1b1b")
    note = issue.get("meta_note") or "A 股公司速读"
    d.text((76, 288), note, font=f_meta, fill="#6b7280")
    ex = excerpt_of(issue, 62)
    lines = _wrap_lines(d, ex, f_body, W - 150)
    if len(lines) > 2:
        lines = lines[:2]
        if not lines[-1].endswith("…"):
            lines[-1] = lines[-1][:-1] + "…"
    y = 356
    for line in lines:
        d.text((76, y), line, font=f_body, fill="#6b7280")
        y += 44
    d.text((76, 532), "每天 20 点 · 用人话读一家 A 股上市公司", font=f_tiny, fill="#115e59")
    d.text((76, 574), "lovehin.github.io/company-daily", font=f_tiny, fill="#9ca3af")
    img.save(out, "JPEG", quality=88, optimize=True, progressive=True)


def render_issues_json(issues) -> str:
    ordered = sorted(issues, key=lambda x: x["number"], reverse=True)
    data = {
        "site": SITE_NAME,
        "url": SITE_URL + "/",
        "description": SITE_DESC,
        "language": "zh-CN",
        "updated": ordered[0]["date_iso"] if ordered else None,
        "issues": [
            {
                "number": it["number"],
                "title": it["title"],
                "company": it["company"],
                "code": it["code"],
                "exchange": it["exchange"],
                "date": it["date_iso"],
                "url": issue_url(it["number"]),
                "markdown_url": f"{SITE_URL}/md/issue-{it['number']:03d}.md",
                "summary": it["desc"],
                "reading_minutes": max(1, round(it["cjk"] / 400)),
                "keywords": issue_keywords(it),
            }
            for it in ordered
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write_site_og() -> None:
    """生成站点默认分享图 docs/og/site.jpg（1200×630）。"""
    out = DOCS_DIR / "og" / "site.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 16, H], fill="#0f766e")

    font_path = None
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            font_path = p
            break
    if font_path is None:
        return
    f_big = ImageFont.truetype(font_path, 92)
    f_mid = ImageFont.truetype(font_path, 34)
    f_small = ImageFont.truetype(font_path, 28)
    d.text((72, 96), "每天 20 点 · A 股公司速读", font=f_small, fill="#115e59")
    d.text((68, 146), SITE_NAME, font=f_big, fill="#1b1b1b")
    d.text((74, 300), "公司画像 · 财务体检 · 行业地位 · 估值", font=f_mid, fill="#6b7280")
    d.text((74, 520), "lovehin.github.io/company-daily", font=f_small, fill="#9ca3af")
    # 右侧的「日」圆章
    cx, cy, r = 985, 315, 150
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#99d5cb", width=5)
    f_seal = ImageFont.truetype(font_path, 150)
    bb = d.textbbox((0, 0), "读", font=f_seal)
    d.text((cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2), "读", font=f_seal, fill="#0f766e")
    img.save(out, "JPEG", quality=88, optimize=True, progressive=True)


def update_readme(issues) -> None:
    start = "<!-- ISSUES:START -->"
    end = "<!-- ISSUES:END -->"
    lines = [start]
    groups = {}
    for it in sorted(issues, key=lambda x: (x["date"], x["number"]), reverse=True):
        groups.setdefault(it["date"][0], []).append(it)
    for year, items in groups.items():
        lines.append(f"## {year}")
        months = {}
        for it in items:
            months.setdefault(it["date"][1], []).append(it)
        for month, m_items in months.items():
            lines.append("")
            lines.append(f"**{month} 月**")
            for it in m_items:
                lines.append(f"- 第 {it['number']} 期：[{it['topic']}](issues/issue-{it['number']:03d}.md)")
        lines.append("")
    lines.append(end)
    block = "\n".join(lines)

    if README.exists():
        text = README.read_text(encoding="utf-8")
        if start in text and end in text:
            pre = text.split(start)[0]
            post = text.split(end)[1]
            text = pre + block + post
        else:
            text = text.rstrip("\n") + "\n\n" + block + "\n"
    else:
        text = default_readme().replace("<!-- ISSUES:PLACEHOLDER -->", block)
    README.write_text(text, encoding="utf-8")


def default_readme() -> str:
    return f"""# {SITE_NAME}

{TAGLINE}

- 在线阅读：<{SITE_URL}/>
- RSS 订阅：<{SITE_URL}/feed.xml>
- 开源仓库：<{REPO_URL}>

## 目录

<!-- ISSUES:PLACEHOLDER -->
"""


def main() -> int:
    paths = sorted(
        (p for p in ISSUES_DIR.glob("issue-*.md")),
        key=lambda p: int(re.search(r"(\d+)", p.stem).group(1)),
    )
    issues = [parse_issue(p) for p in paths]
    for it in issues:
        it["desc"] = make_desc(it)
        it["og_image"] = issue_og_url(it)
    seen = {}
    for it in issues:
        if it["number"] in seen:
            raise SystemExit(f"期号重复：第 {it['number']} 期（{seen[it['number']]} / {it['path'].name}）")
        seen[it["number"]] = it["path"].name

    DOCS_DIR.mkdir(exist_ok=True)
    (DOCS_DIR / "style.css").write_text(CSS, encoding="utf-8")
    (DOCS_DIR / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    write_logo()
    write_manifest()
    write_site_og()
    (DOCS_DIR / "md").mkdir(exist_ok=True)
    for it in issues:
        write_issue_og(it)
        (DOCS_DIR / "md" / f"issue-{it['number']:03d}.md").write_text(
            it["path"].read_text(encoding="utf-8"), encoding="utf-8"
        )

    for i, it in enumerate(issues):
        prev_issue = issues[i - 1] if i > 0 else None
        next_issue = issues[i + 1] if i + 1 < len(issues) else None
        (DOCS_DIR / f"issue-{it['number']:03d}.html").write_text(
            render_issue(prev_issue, it, next_issue), encoding="utf-8"
        )

    (DOCS_DIR / "index.html").write_text(render_index(issues), encoding="utf-8")
    (DOCS_DIR / "about.html").write_text(render_about(issues), encoding="utf-8")
    (DOCS_DIR / "feed.xml").write_text(render_feed(issues), encoding="utf-8")
    (DOCS_DIR / "feed.json").write_text(render_json_feed(issues), encoding="utf-8")
    (DOCS_DIR / "sitemap.xml").write_text(render_sitemap(issues), encoding="utf-8")
    (DOCS_DIR / "issues.json").write_text(render_issues_json(issues), encoding="utf-8")
    (DOCS_DIR / "robots.txt").write_text(ROBOTS, encoding="utf-8")
    (DOCS_DIR / "llms.txt").write_text(render_llms(issues), encoding="utf-8")
    (DOCS_DIR / "llms-full.txt").write_text(render_llms_full(issues), encoding="utf-8")
    (DOCS_DIR / "404.html").write_text(
        head(
            title="404 · " + SITE_NAME, desc="页面不存在", canonical=f"{SITE_URL}/",
            robots="noindex,follow",
        )
        + '<body><a class="skip" href="#main">跳到正文</a>'
        + site_header()
        + '<main id="main"><div class="wrap"><h1 class="issue-title">404</h1><p>这一页不存在。<a href="./">回到目录</a></p></div></main>'
        + site_footer()
        + "</body></html>",
        encoding="utf-8",
    )
    update_readme(issues)
    print(f"built {len(issues)} issue page(s) → {DOCS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
