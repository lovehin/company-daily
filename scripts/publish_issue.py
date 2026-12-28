#!/usr/bin/env python3
"""校验并发布一期「每日公司速读」。

用法：
  python3 scripts/publish_issue.py drafts/2026-12-28.md [--no-push]

约定：
- 草稿第一行：# 每日公司速读（第 N 期）：<公司名>（<代码>）
- 前 10 行内：2026年12月28日
- 必有小节：公司画像 / 财务体检 / 行业地位 / 第一性原理 / 波特五力 / SWOT / 总结 / 估值
- 全文 3000–25000 汉字；至少 1 张配图（业务链路图）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUES_DIR = ROOT / "issues"
SITE_URL = "https://lovehin.github.io/company-daily"
CST = timezone(timedelta(hours=8))

TITLE_RE = re.compile(r"^#\s*每日公司速读（第\s*(\d+)\s*期）：(.+?)\s*$")
DATE_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
CODE_RE = re.compile(r"[（(](\d{6})[)）]\s*$")
IMG_MD_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
REQUIRED = ["公司画像", "财务体检", "行业地位", "第一性原理", "波特五力", "SWOT", "总结", "估值"]


def cjk_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def read_issue_meta(path: Path):
    text = path.read_text(encoding="utf-8")
    m = TITLE_RE.match(text.splitlines()[0].strip()) if text else None
    number = int(m.group(1)) if m else None
    date = None
    for line in text.splitlines()[1:10]:
        dm = DATE_RE.search(line)
        if dm:
            date = (int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
            break
    return number, date, text


def existing_issues():
    out = []
    for p in ISSUES_DIR.glob("issue-*.md"):
        number, date, text = read_issue_meta(p)
        if number is not None:
            out.append({"number": number, "date": date, "path": p, "text": text})
    return sorted(out, key=lambda x: x["number"])


def api_push_commit(commit: str) -> bool:
    """git push 不通时，用 GitHub Git Data API 把本地 commit 原样推到 main。

    前提：本地 commit 的 parent 已在远端；构造出的 tree/commit 与本地完全一致（SHA 相同）。
    """
    import base64
    import urllib.request

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        tf = Path.home() / ".gh_token"
        if not tf.exists():
            print("API push: 找不到 ~/.gh_token")
            return False
        token = tf.read_text(encoding="utf-8").strip()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = "/repos/lovehin/company-daily"

    def api(path, method="GET", data=None):
        req = urllib.request.Request(
            "https://api.github.com" + base + path,
            data=json.dumps(data).encode() if data is not None else None,
            method=method,
            headers={"Authorization": "token " + token, "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json"},
        )
        with opener.open(req, timeout=60) as resp:
            return json.loads(resp.read().decode())

    def g(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    try:
        parent = g("rev-parse", commit + "^")
        local_tree = g("rev-parse", commit + "^{tree}")
        parent_info = api(f"/git/commits/{parent}")
        entries = []
        for line in g("diff", "--name-status", "--no-renames", parent, commit).splitlines():
            parts = line.split("\t")
            status, path = parts[0][:1], parts[1]
            if status == "D":
                entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})
                continue
            content = (ROOT / path).read_bytes()
            blob = api("/git/blobs", "POST", {"content": base64.b64encode(content).decode(), "encoding": "base64"})
            mode = g("ls-tree", commit, path).split()[0]
            entries.append({"path": path, "mode": mode, "type": "blob", "sha": blob["sha"]})
        tree = api("/git/trees", "POST", {"base_tree": parent_info["tree"]["sha"], "tree": entries})
        if tree["sha"] != local_tree:
            print("API push: tree 不一致，放弃", tree["sha"], local_tree)
            return False
        raw = subprocess.run(["git", "cat-file", "-p", commit], cwd=ROOT, capture_output=True, text=True).stdout
        message = raw.split("\n\n", 1)[1]
        payload = {
            "message": message, "tree": tree["sha"], "parents": [parent],
            "author": {"name": g("show", "-s", "--format=%an", commit),
                       "email": g("show", "-s", "--format=%ae", commit),
                       "date": g("show", "-s", "--format=%aI", commit)},
            "committer": {"name": g("show", "-s", "--format=%cn", commit),
                          "email": g("show", "-s", "--format=%ce", commit),
                          "date": g("show", "-s", "--format=%cI", commit)},
        }
        created = api("/git/commits", "POST", payload)
        if created["sha"] != commit:
            print("API push: commit 不一致，放弃", created["sha"], commit)
            return False
        api("/git/refs/heads/main", "PATCH", {"sha": commit, "force": False})
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", commit], cwd=ROOT)
        print("API push 成功:", commit[:10])
        return True
    except Exception as e:  # noqa: BLE001
        print("API push 出错:", e)
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("draft", help="草稿 Markdown 路径")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--date", help="覆盖今天的日期（YYYY-MM-DD，仅测试/补发用）")
    args = ap.parse_args()

    draft_path = Path(args.draft)
    if not draft_path.exists():
        print(f"FAIL: 草稿不存在 {draft_path}")
        return 2
    text = draft_path.read_text(encoding="utf-8").strip("\n")
    lines = text.splitlines()

    today = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else datetime.now(CST).date()
    today_tuple = (today.year, today.month, today.day)

    issues = existing_issues()
    for it in issues:
        if it["date"] == today_tuple:
            print(f"SKIP 今日已发布过：第 {it['number']} 期（{it['path'].name}）")
            return 0

    expected = (issues[-1]["number"] + 1) if issues else 1

    errors = []
    m = TITLE_RE.match(lines[0].strip()) if lines else None
    if not m:
        errors.append("第一行必须是：# 每日公司速读（第 N 期）：<公司名>（<6位代码>）")
        number, topic = expected, ""
    else:
        number = int(m.group(1))
        topic = m.group(2).strip()
        if number != expected:
            errors.append(f"期号不对：草稿写第 {number} 期，应为第 {expected} 期")
        if not topic or len(topic) > 40:
            errors.append("公司标题应为 1–40 字，形如 浙江东方（600120）")
        if not CODE_RE.search(topic):
            errors.append("标题里的公司名后面必须带 6 位代码，形如 浙江东方（600120）")

    date_val = None
    for line in lines[1:10]:
        dm = DATE_RE.search(line)
        if dm:
            date_val = (int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
            break
    if date_val is None:
        errors.append("前 10 行里找不到日期（形如 2026年12月28日）")
    elif date_val != today_tuple:
        errors.append(f"日期应为今天 {today.isoformat()}，草稿写的是 {date_val}")

    heads = re.findall(r"^##\s+(.+?)\s*$", text, flags=re.M)
    for sec in REQUIRED:
        if not any(sec in h for h in heads):
            errors.append(f"缺少小节：## …{sec}…")

    n_cjk = cjk_count(text)
    if n_cjk < 3000:
        errors.append(f"汉字只有 {n_cjk}，太少（下限 3000）")
    if n_cjk > 25000:
        errors.append(f"汉字 {n_cjk}，太长（上限 25000）")

    if re.search(r"(TODO|TBD|待补|占位|XXX)", text):
        errors.append("草稿里还有占位符")
    if "```mermaid" in text:
        errors.append("不允许 mermaid 代码块，请用业务链路图 PNG")

    img_urls = [u.strip() for u in IMG_MD_RE.findall(text)]
    if len(img_urls) < 1:
        errors.append("至少要有 1 张配图（业务链路图，站点绝对地址）")
    for iu in img_urls:
        if iu.startswith(SITE_URL + "/"):
            rel = iu[len(SITE_URL) + 1:]
            if not (ROOT / "docs" / rel).exists():
                errors.append(f"图片文件不存在：docs/{rel}")
        elif not iu.startswith("http"):
            errors.append(f"图片地址必须是绝对地址：{iu}")

    if errors:
        print("FAIL: 校验没过")
        for e in errors:
            print(" -", e)
        return 1

    # 写入正式 issues/
    target = ISSUES_DIR / f"issue-{number:03d}.md"
    if target.exists():
        print(f"FAIL: {target.name} 已经存在")
        return 1
    target.write_text(text + "\n", encoding="utf-8")

    # 建站
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py")], cwd=ROOT, capture_output=True, text=True)
    print((r.stdout or "").strip())
    if r.returncode != 0:
        print("FAIL: build_site.py 出错：", (r.stderr or "")[-500:])
        return 1

    # git commit + push
    subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
    cp = subprocess.run(
        ["git", "commit", "-m", f"第 {number} 期：{topic}"], cwd=ROOT, capture_output=True, text=True
    )
    if cp.returncode != 0 and "nothing to commit" not in (cp.stdout + cp.stderr):
        print("FAIL: git commit:", (cp.stdout + cp.stderr)[-500:])
        return 1

    pushed = False
    if not args.no_push:
        def _git_push(extra_args, env=None, timeout=60):
            try:
                return subprocess.run(
                    ["git", *extra_args, "push", "origin", "main"],
                    cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env,
                )
            except subprocess.TimeoutExpired:
                return None

        pp = _git_push([])
        if pp is not None and pp.returncode == 0:
            pushed = True
        else:
            err = "timeout" if pp is None else (pp.stderr or "")[-300:]
            print("push 失败：", err)
            # 清掉代理环境变量、强制直连再试一次
            env = os.environ.copy()
            for k in ("https_proxy", "http_proxy", "HTTPS_PROXY", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
                env.pop(k, None)
            pp = _git_push(["-c", "http.proxy=", "-c", "https.proxy="], env=env)
            if pp is not None and pp.returncode == 0:
                pushed = True
                print("push 成功（直连）")
            else:
                err = "timeout" if pp is None else (pp.stderr or "")[-300:]
                print("直连 push 失败：", err)
        if not pushed:
            commit_sha = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout.strip()
            print("改用 GitHub API 推送", commit_sha[:10], "…")
            pushed = api_push_commit(commit_sha)
        if not pushed:
            print("FAIL: git push 与 API 推送都失败（本地已提交）")
            return 1

    # 通知 IndexNow：等 GitHub Pages 部署好（最多 150 秒），失败不影响发布
    if pushed:
        issue_u = f"{SITE_URL}/issue-{number:03d}.html"
        try:
            import requests
            deadline = time.time() + 150
            live = False
            while time.time() < deadline:
                try:
                    if requests.get(issue_u, timeout=10).status_code == 200:
                        live = True
                        break
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(10)
            if live:
                ix = subprocess.run(
                    [sys.executable, str(ROOT / "scripts" / "indexnow.py"), issue_u, f"{SITE_URL}/"],
                    cwd=ROOT, capture_output=True, text=True, timeout=60,
                )
                print("IndexNow:", (ix.stdout or ix.stderr or "").strip()[:200])
            else:
                print("IndexNow: 页面 150 秒内未上线，跳过（可稍后跑 scripts/indexnow.py 补交）")
        except Exception as e:  # noqa: BLE001
            print("IndexNow 提交出错（已忽略）：", e)

    print(json.dumps({
        "published": number,
        "title": f"每日公司速读（第 {number} 期）：{topic}",
        "url": f"{SITE_URL}/issue-{number:03d}.html",
        "chars": n_cjk,
        "images": len(img_urls),
        "pushed": pushed,
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
