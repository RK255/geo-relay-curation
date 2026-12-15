#!/usr/bin/env python3
"""
Native Geo Relay Lean-Projection 7-Pattern Audit Scanner — ZERO Local SQLite DB Required!

Fetches lean 6-column projections (`n` UUID, `Name`, `Description`, `Wikipedia views (12m)`,
`Country`, `Image`) via `query_gql` (with `ORDER BY views DESC` slicing on massive >5k types
so Relay never hits `413` / `ResourceExhausted`), then runs all 7 defect checks (including
exact entity UUIDs, live Geo URLs, and cross-space Split IDs) directly in Python RAM in
~3-8 seconds with 0 MB on disk and $0 LLM tokens.

Usage:
  python3 audit_geodb_native.py --space "Music"
  python3 audit_geodb_native.py --space "Sports"
  python3 audit_geodb_native.py --space "Music" --extra-space "MusicBrainz Notable Music"
"""

import argparse
import collections
import concurrent.futures
import json
import os
import time
import urllib.error
import urllib.request

TOKEN_PATH = os.path.expanduser("~/.config/geo/agent-token")
RELAY_MCP_URL = "https://relay.geobrowser.io/v1/mcp"
SPACES_FAST_URL = "https://browser.geobrowser.io/tables/spaces?store=fast"
SKIP_TYPES = {"Embedding Recipe", "Embedding Space", "Property definitions", "Type definitions", "Space"}
ABBREV_ENDINGS = (" No.", " St.", " Jr.", " Sr.", " Dr.", " Mr.", " Mrs.", " Ms.", " Prof.", " U.S.", " ft.", " vol.", " op.", " ca.", " vs.", " Co.")


def norm_id(val) -> str:
    return str(val or "").strip().replace("-", "").lower()


def load_token() -> str:
    tok = os.environ.get("GEO_AGENT_TOKEN", "").strip()
    if not tok and os.path.exists(TOKEN_PATH):
        tok = open(TOKEN_PATH, "r", encoding="utf-8").read().strip()
    if not tok:
        raise SystemExit("No Geo Relay token found (~/.config/geo/agent-token or GEO_AGENT_TOKEN). Follow https://browser.geobrowser.io/join.txt first.")
    return tok


def fetch_all_spaces() -> list:
    req = urllib.request.Request(SPACES_FAST_URL, headers={"User-Agent": "Mozilla/5.0 HermesGeoNativeAudit/3.1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8")).get("spaces", [])


def resolve_space(query: str, spaces: list) -> dict:
    qid = norm_id(query)
    for s in spaces:
        if norm_id(s.get("id")) == qid:
            return s
    exact = [s for s in spaces if (s.get("name") or "").strip().lower() == query.strip().lower()]
    if exact:
        return sorted(exact, key=lambda x: len(x.get("id", "")))[0]
    sub = [s for s in spaces if query.strip().lower() in (s.get("name") or "").lower()]
    if len(sub) == 1:
        return sub[0]
    raise SystemExit("Ambiguous or unknown space: " + query)


def collect_subtree(root_id: str, spaces: list, include_descendants: bool = True, tier_root: str = "umbrella") -> list:
    by_id = {norm_id(s["id"]): s for s in spaces if s.get("id")}
    children = {}
    for s in spaces:
        pid = norm_id(s.get("parentId"))
        if pid:
            children.setdefault(pid, []).append(norm_id(s["id"]))
    out, seen = [], set()

    def walk(sid: str, depth: int):
        if sid in seen or sid not in by_id:
            return
        seen.add(sid)
        s = by_id[sid]
        tier = tier_root if depth == 0 else ("curated_hub" if depth == 1 else "sub_space")
        out.append((sid, s.get("name") or sid[:8], tier))
        if include_descendants:
            for cid in sorted(children.get(sid, []), key=lambda x: (by_id[x].get("name") or "").lower()):
                walk(cid, depth + 1)

    walk(norm_id(root_id), 0)
    return out


def relay_mcp(token: str, tool_name: str, arguments: dict):
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }).encode("utf-8")
    req = urllib.request.Request(
        RELAY_MCP_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "HermesGeoNativeAudit/3.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read().decode("utf-8", errors="replace")
            for ln in raw.splitlines():
                if ln.startswith("data:"):
                    raw = ln[5:].strip()
                    break
            msg = json.loads(raw)
            res = msg.get("result", {})
            txt = (res.get("content") or [{}])[0].get("text", "{}")
            return (not bool(res.get("isError"))), json.loads(txt)
    except urllib.error.HTTPError as e:
        return False, {"http": e.code, "body": e.read().decode("utf-8", "ignore")[:200]}
    except Exception as exc:
        return False, {"error": str(exc)}


def fetch_lean_rows(token: str, sid: str, tname: str, rep_cnt: int, space_props: set, page_limit: int = 200) -> tuple:
    bt = tname.replace("`", "")
    proj = ["n"]
    if "Name" in space_props: proj.append("n.Name AS nm")
    if "Description" in space_props: proj.append("n.Description AS d")
    if "Wikipedia views (12m)" in space_props: proj.append("n.`Wikipedia views (12m)` AS v")
    if "Country" in space_props: proj.append("n.Country AS c")
    if "Image" in space_props: proj.append("n.Image AS img")
    ret = ", ".join(proj)
    if rep_cnt > 5000 and "Wikipedia views (12m)" in space_props:
        q = f"MATCH (n:`{bt}`) WHERE n.`Wikipedia views (12m)` IS NOT NULL RETURN {ret} ORDER BY v DESC LIMIT {page_limit}"
    else:
        q = f"MATCH (n:`{bt}`) RETURN {ret} LIMIT {page_limit}"
    ok, data = relay_mcp(token, "query_gql", {"spaceId": sid, "query": q, "limit": page_limit})
    if not ok and rep_cnt > 5000:
        q2 = f"MATCH (n:`{bt}`) RETURN {ret} LIMIT {page_limit}"
        ok, data = relay_mcp(token, "query_gql", {"spaceId": sid, "query": q2, "limit": page_limit})
    if not ok:
        return False, data
    return True, data.get("rows") or []


def audit_one_space(token: str, sid: str, sname: str, tier: str, page_limit: int) -> dict:
    ok_s, sch = relay_mcp(token, "get_space_schema", {"spaceId": sid, "full": True})
    if not ok_s:
        return {"sid": sid, "name": sname, "tier": tier, "error": sch, "rows": []}

    space_props = {p.get("name") for p in (sch.get("properties") or []) if p.get("name")}
    types = [t for t in (sch.get("types") or []) if (t.get("name") or "") not in SKIP_TYPES]
    types_sorted = sorted(types, key=lambda x: int(x.get("entityCount") or 0), reverse=True)
    scan_types = [(t["name"], int(t.get("entityCount") or 0)) for t in types_sorted if int(t.get("entityCount") or 0) > 0][:6]

    rows_by_eid = {}
    errors = 0
    for tname, rep_cnt in scan_types:
        ok, rows = fetch_lean_rows(token, sid, tname, rep_cnt, space_props, page_limit=page_limit)
        if not ok:
            errors += 1
            continue
        for r in rows:
            node = r.get("n")
            eid = norm_id(node.get("id") if isinstance(node, dict) else node)
            if not eid:
                continue
            ent = rows_by_eid.get(eid)
            if ent is None:
                v_raw = r.get("v")
                try:
                    v_int = int(float(v_raw)) if v_raw is not None else None
                except Exception:
                    v_int = None
                rows_by_eid[eid] = {
                    "sid": sid,
                    "sname": sname,
                    "eid": eid,
                    "name": r.get("nm"),
                    "desc": r.get("d"),
                    "views": v_int,
                    "country": r.get("c"),
                    "img": r.get("img"),
                    "types": [tname],
                }
            else:
                if tname not in ent["types"]:
                    ent["types"].append(tname)

    return {
        "sid": sid,
        "name": sname,
        "tier": tier,
        "types": [(t.get("name"), int(t.get("entityCount") or 0)) for t in types_sorted[:8]],
        "rows": list(rows_by_eid.values()),
        "errors": errors,
    }


def main():
    ap = argparse.ArgumentParser(description="Native Geo Relay lean-projection 7-pattern audit (0 MB local DB).")
    ap.add_argument("--space", required=True, help="Root space name or 32-hex ID (e.g. 'Music', 'Sports')")
    ap.add_argument("--extra-space", action="append", default=[], help="Optional dataset space for Split ID cross-checks")
    ap.add_argument("--no-descendants", action="store_true", help="Scan only the named space")
    ap.add_argument("--limit", type=int, default=200, help="Max rows projected per type (default 200)")
    ap.add_argument("--workers", type=int, default=8, help="Concurrent space workers (default 8)")
    args = ap.parse_args()

    t0 = time.time()
    token = load_token()
    all_spaces = fetch_all_spaces()
    root = resolve_space(args.space, all_spaces)
    plan = collect_subtree(root["id"], all_spaces, include_descendants=not args.no_descendants, tier_root="umbrella")
    seen_ids = {x[0] for x in plan}
    for ex in args.extra_space:
        es = resolve_space(ex, all_spaces)
        for row in collect_subtree(es["id"], all_spaces, include_descendants=not args.no_descendants, tier_root="dataset"):
            if row[0] not in seen_ids:
                plan.append(row)
                seen_ids.add(row[0])

    print(f"=== NATIVE GEO RELAY LEAN-PROJECTION AUDIT: {root.get('name')} ({len(plan)} space(s), 0 MB local DB) ===\n")

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.workers, len(plan) or 1)) as pool:
        futs = [pool.submit(audit_one_space, token, sid, sname, tier, args.limit) for sid, sname, tier in plan]
        for f in futs:
            results.append(f.result())

    all_rows = [row for r in results for row in r.get("rows", [])]
    tot_errs = sum(r.get("errors", 0) for r in results)

    print(f"## 1 & 2. Space Census & Type Breakdown (scanned={len(all_rows):,} rows in RAM, query_errors={tot_errs})")
    for r in results:
        if "error" in r:
            print(f"  [{r['tier']:11s}] {r['name']:34s} | ERROR: {r['error']}")
            continue
        ts = ", ".join(f"{tn}:{cnt:,}" for tn, cnt in r["types"])
        err_s = f" [errs={r['errors']}]" if r.get("errors") else ""
        print(f"  [{r['tier']:11s}] {r['name']:34s} ({r['sid'][:8]}..) | scanned={len(r['rows']):4d} | {ts}{err_s}")

    # 3. Duplicates (same space + normalized name, distinct entity_id)
    print("\n## 3. Duplicate Entities (Same Space + Name, Distinct UUIDs)")
    by_sp_nm = collections.defaultdict(list)
    for row in all_rows:
        nm = (row.get("name") or "").strip().lower()
        if nm:
            by_sp_nm[(row["sname"], nm)].append(row)
    dups = sorted([(k, v) for k, v in by_sp_nm.items() if len(v) > 1], key=lambda x: -len(x[1]))
    print(f"  Duplicate groups found: {len(dups)}")
    for (sname, nm), grp in dups[:15]:
        ids = ", ".join(f"{g['eid'][:8]}" for g in grp[:4])
        print(f"    {sname:28s} | {nm:30s} (x{len(grp)}) -> {ids}")

    # 4. Broken Descriptions (corrupted/wrong text ONLY — never blank!)
    print("\n## 4. Broken Descriptions (Period-Truncated, Disambiguation, Wiki Markup, Synthetic Placeholders)")
    trunc, disambig, markup, synth = [], [], [], []
    for row in all_rows:
        d = (row.get("desc") or "").strip()
        if not d:
            continue
        if d.endswith(ABBREV_ENDINGS):
            trunc.append((row["sname"], row["name"], row["eid"][:8], d[-60:]))
        if "may refer to:" in d.lower() or (" is a " in d.lower() and "given name" in d.lower()):
            disambig.append((row["sname"], row["name"], row["eid"][:8], d[:75]))
        if "[[" in d or "%5B%5B" in d or "]];" in d:
            markup.append((row["sname"], row["name"], row["eid"][:8], d[:75]))
        if d.startswith("Iconic ") and len(d) < 120:
            synth.append((row["sname"], row["name"], row["eid"][:8], d))
    print(f"  Period-cutoffs: {len(trunc)} | Disambiguation/given-name: {len(disambig)} | Raw wiki markup: {len(markup)} | Synthetic 'Iconic': {len(synth)}")
    for lbl, lst in [("Truncated", trunc[:8]), ("Disambig", disambig[:5]), ("Markup", markup[:5]), ("Synthetic", synth[:5])]:
        for sname, nm, eid8, snippet in lst:
            print(f"    [{lbl:9s}] {sname:24s} | {str(nm):26s} ({eid8}) | {snippet}")

    # 5. Missing Wiring
    print("\n## 5. Missing Relation & Image Wiring")
    for r in results:
        rows = r.get("rows", [])
        if not rows:
            continue
        no_img = sum(1 for x in rows if not x.get("img"))
        no_cty = sum(1 for x in rows if not x.get("country"))
        null_v = sum(1 for x in rows if x.get("views") is None)
        print(f"  {r['name']:32s} | scanned={len(rows):4d} | no_image={no_img:4d} | no_country={no_cty:4d} | null_views={null_v:4d}")

    # 6. Split IDs across spaces
    print("\n## 6. Split IDs Across Spaces (Same Name, Distinct UUIDs)")
    by_nm = collections.defaultdict(list)
    for row in all_rows:
        nm = (row.get("name") or "").strip().lower()
        if nm:
            by_nm[nm].append(row)
    splits = []
    for nm, grp in by_nm.items():
        eids = {g["eid"] for g in grp}
        sps = {g["sid"] for g in grp}
        if len(eids) > 1 and len(sps) > 1:
            splits.append((nm, grp))
    print(f"  Split-ID groups found: {len(splits)}")
    for nm, grp in sorted(splits, key=lambda x: -len(x[1]))[:15]:
        detail = " | ".join(f"{g['sname']}:{g['eid'][:8]}" for g in grp[:4])
        print(f"    {nm:30s} -> {detail}")

    # 7. Hardcoded Placeholder Wikipedia Views
    print("\n## 7. Hardcoded Placeholder Wikipedia Views (>=3 Identical Rows in Same Space)")
    by_sp_v = collections.defaultdict(list)
    for row in all_rows:
        if row.get("views") is not None:
            by_sp_v[(row["sname"], row["views"])].append(row["name"])
    pviews = sorted([(k, v) for k, v in by_sp_v.items() if len(v) >= 3], key=lambda x: -len(x[1]))
    for (sname, v), nms in pviews[:15]:
        print(f"  [placeholder] {sname:26s} | views={v:10,d} | x{len(nms):3d} | {', '.join(str(x) for x in nms[:4])}")

    print(f"\nDONE in {time.time() - t0:.1f}s via native Geo Relay API (0 MB local SQLite mirror, 0 LLM tokens).")


if __name__ == "__main__":
    main()
