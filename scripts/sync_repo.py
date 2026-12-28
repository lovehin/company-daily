#!/usr/bin/env python3
"""对齐 company-daily 本地仓库与 GitHub 远端。

先读 GitHub API 的 main SHA（直连 API 稳定，不走 git 网络）：
- 与本地 HEAD 相同 → 直接 OK（不用 fetch）
- 不同 → 走 git pull --rebase（可能因网络抖动失败，失败就报 SYNC_FAILED）

用法：python3 scripts/sync_repo.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "lovehin/company-daily"


def local_head() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def remote_head() -> str:
    token = ""
    tf = Path.home() / ".gh_token"
    if tf.exists():
        token = tf.read_text(encoding="utf-8").strip()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "company-daily-sync"}
    if token:
        headers["Authorization"] = "token " + token
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/commits/main", headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=30) as resp:
        return json.loads(resp.read().decode())["sha"]


def main() -> int:
    try:
        remote = remote_head()
    except Exception as e:  # noqa: BLE001
        print("SYNC_WARN: 读不到远端 main（", e, "），按本地继续")
        return 0
    local = local_head()
    if remote == local:
        print("SYNC_OK: 已与远端一致", local[:10])
        return 0
    r = subprocess.run(["git", "pull", "--rebase"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode == 0:
        print("SYNC_OK: 已拉取远端更新 →", local_head()[:10])
        return 0
    print("SYNC_FAILED:", (r.stderr or r.stdout or "")[-300:])
    return 1


if __name__ == "__main__":
    sys.exit(main())
