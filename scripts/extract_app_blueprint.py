#!/usr/bin/env python3
"""
Extract any Geo Browser `/app/<slug>` UI blueprint + domain vocabulary directly from
`https://browser.geobrowser.io/app/<slug>` -> `/runtime-<hash>.js` (no auth token required).

Usage:
  python3 extract_app_blueprint.py music
  python3 extract_app_blueprint.py sports
  python3 extract_app_blueprint.py books
"""

import re
import sys
import urllib.request

BASE = "https://browser.geobrowser.io"
HDRS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/javascript,*/*",
}


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers=HDRS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def extract_balanced_brace(text: str, open_brace_idx: int, max_len: int = 40000) -> str:
    depth = 0
    in_tick = in_sq = in_dq = esc = False
    end = min(len(text), open_brace_idx + max_len)
    for i in range(open_brace_idx, end):
        ch = text[i]
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if in_tick:
            if ch == "`":
                in_tick = False
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
            continue
        if in_dq:
            if ch == '"':
                in_dq = False
            continue
        if ch == "`":
            in_tick = True
        elif ch == "'":
            in_sq = True
        elif ch == '"':
            in_dq = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx : i + 1]
    return text[open_brace_idx:end]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python3 extract_app_blueprint.py <app_slug>  (e.g. music, sports, books, cities)")
    slug = sys.argv[1].strip().strip("/").lower()
    if slug.startswith("app/"):
        slug = slug[4:]

    # IMPORTANT: fetch /app/<slug>, NOT / (root / serves Next.js marketing chunks, not the GeoDB app shell!)
    html = fetch_text(f"{BASE}/app/{slug}")
    m_rt = re.search(r'(?:\./|/)runtime-[A-Za-z0-9_-]+\.js', html)
    if not m_rt:
        raise SystemExit(f"Could not locate runtime-*.js in {BASE}/app/{slug}")
    rt_path = "/" + m_rt.group(0).lstrip("./")
    rt = fetch_text(BASE + rt_path)

    bad_gw = "http://127.0.0.1:8788" in rt
    print(f"Runtime bundle: {BASE}{rt_path} ({len(rt):,} chars) | hardcoded_127.0.0.1_bug={bad_gw}")

    # 1. Domain vocabulary block `{id:`<slug>`,extends:[...],types:{...},properties:{...}}`
    for m in re.finditer(rf'\{{id:`{re.escape(slug)}`,extends:\[', rt):
        print(f"\n=== DOMAIN VOCABULARY ({slug}) ===")
        print(extract_balanced_brace(rt, m.start(), max_len=12000))

    # 2. Canonical space aliases table (around `spaces:{...}`)
    m_sp = re.search(r'spaces:\{[A-Za-z0-9_]+:`[0-9a-f]{32}`', rt)
    if m_sp:
        brace_idx = rt.find("{", m_sp.start())
        print("\n=== CANONICAL SPACE ALIASES ===")
        print(extract_balanced_brace(rt, brace_idx, max_len=8000))

    # 3. Full `/app/<slug>` blueprint `{id:`<slug>`,version:...,label:`...`}`
    found_app = False
    for m in re.finditer(rf'\{{id:`{re.escape(slug)}`,(?:version:|label:|name:)', rt):
        blk = extract_balanced_brace(rt, m.start(), max_len=45000)
        if any(k in blk for k in ("tabs:", "data:", "vocabulary:", "views:", "scopes:")):
            found_app = True
            print(f"\n=== APP BLUEPRINT (/app/{slug}) ===")
            print(blk)
    if not found_app:
        print(f"\nNo `/app/{slug}` blueprint block matched id=`{slug}` in {rt_path}.")


if __name__ == "__main__":
    main()
