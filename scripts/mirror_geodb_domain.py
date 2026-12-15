#!/usr/bin/env python3
"""
Universal 1-to-1 GeoDB -> Local SQLite Mirror Builder.

Automatically uses Geo Relay MCP (`https://relay.geobrowser.io/v1/mcp`) when a valid
`~/.config/geo/agent-token` (or `GEO_AGENT_TOKEN`) is available, and seamlessly falls back
to Geo's public unauthenticated Tables Fast Store (`https://browser.geobrowser.io/tables/*?store=fast`)
when no token is configured or when a token has been revoked (`401`).

Mirrors:
  - `spaces`       (space_id, name, parent_id, tier, head_seq, synced_at)
  - `properties`   (property_id, name, value_type)
  - `space_types`  (space_id, type_id, type_name, reported_count, mirrored_count, is_capped)
  - `statements`   (1-to-1 graph triples keyed by (space_id, statement_id))
  - `entity_types` (1-to-1 Types edges keyed by (space_id, statement_id))
  - `backlinks`    (1-to-1 incoming cross-space edges keyed by (space_id, target_entity_id, statement_id))
  - `entities`     (fast denormalized SQL audit view keyed by (space_id, entity_id))
  - `staged_edits` (audit-logged edit staging table)

Examples:
  python3 mirror_geodb_domain.py --list "music"
  python3 mirror_geodb_domain.py --space "Music" --out ./mirrors/music_mirror.db
  python3 mirror_geodb_domain.py --space "Music" --extra-space "MusicBrainz Notable Music" --out ./mirrors/music_mirror.db
"""

import argparse
import concurrent.futures
import datetime
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN_PATH = os.path.expanduser("~/.config/geo/agent-token")
RELAY_MCP_URL = "https://relay.geobrowser.io/v1/mcp"
BASE_FAST_URL = "https://browser.geobrowser.io"
SPACES_FAST_URL = f"{BASE_FAST_URL}/tables/spaces?store=fast"
WIKI_VIEWS_PROP = "b42138d068d74bd7ad166f3a0b728076"
BROWSER_HDRS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

MASSIVE_SKIP_SCHEMA_SPACES = {"a6a2dd0c88854c279b43b10f33cd37de"}  # Wikidata

KNOWN_PROPS = {
    "a126ca530c8e48d5b88882c734c38935": ("Name", "Text"),
    "9b1f76ff9711404c861e59dc3fa7d037": ("Description", "Text"),
    "8f151ba4de204e3c9cb499ddf96f48f1": ("Types", "Reference"),
    "24e759ec32cf4e728fd8b7e4612a7b75": ("Embedding", "Embedding"),
    "3014f454aedc410aa116f29fa6da6eeb": ("Image", "Text"),
    "8a743832c0944a62b6650c3cc2f9c7bc": ("Image URL", "Text"),
    "e1acdf1a931e469c9727094af7fdf177": ("Logo", "Text"),
    "1155befffad549b7a2e0da4777b8792c": ("Avatar", "Reference"),
    "5af9706643624415bdd852060c412657": ("Cover", "Reference"),
    "34f535072e6b42c5a84443981a77cfa2": ("Cover Image", "Reference"),
    "b42138d068d74bd7ad166f3a0b728076": ("Wikipedia views (12m)", "Integer"),
    "316b1b97372b4976a96c829878220531": ("Views (secondary)", "Integer"),
    "a6481869674e4fa6ae5b0fc4574ca90c": ("Wikidata ID", "Text"),
    "8f5266df11e34c89a0a7b42aecf2bb9c": ("Wikipedia", "Text"),
    "eed38e74e67946bf8a42ea3e4f8fb5fb": ("Official website", "Text"),
    "6d8cd471f7af415f941118b1ef106434": ("Country", "Reference"),
    "91016e1675ea4399bfe9a4fe926d41ba": ("Country of origin", "Reference"),
    "424a695b97af4f65a603080efab4be90": ("Located in", "Reference"),
    "064aaf5bff6b4ca0bc9bc7111344f02c": ("Location", "Reference"),
    "e6dca3cf37e64f05bfc678362d32e816": ("Coordinates", "Point"),
    "8957203d32314b7481a526f145f198b6": ("Capacity", "Integer"),
    "4d3b244baef04d7fa3113fef57f369c3": ("Inception", "Date"),
    "7436f68e6d0448ebb530e74b71bb3b44": ("Sport", "Reference"),
    "87757624ba084a7db7805b1e3bad6751": ("League", "Reference"),
    "ba68c1f21c2d485f9f0fa673b8e7ecaf": ("Genre", "Reference"),
    "0c334e436c5a48dcb48e88188bc93d3b": ("Genres", "Reference"),
    "a579a2c83f5f4f0bb8a0fb35cc5321f3": ("Performer", "Reference"),
    "20609be79b4e42db8620ca9630e92df6": ("Primary artists", "Reference"),
    "8873d10da6e9401980e274172fb46d08": ("Record label", "Reference"),
    "d8b6ea5f57c44b0ba2e8813c336446e9": ("Album", "Reference"),
    "75b7b59da72c4d1ab98277b85adac393": ("Plays for", "Reference"),
    "350621837d1b4dc194f4434100856491": ("Home venue", "Reference"),
    "e8b1750fcde84d8f91fb0c0ee8bf5965": ("Origin / Parent Space", "Reference"),
}

KNOWN_TYPES = {
    "7ed45f2bc48b419e8e4664d5ff680b0d": "Person",
    "270419667326405782885454d02ad7b6": "Scientist",
    "9547f4fb78744de0a9a9fdd7b4c01c0c": "Organization",
    "4bc3786b2d094e42aaa3917b35c8abfe": "Agent",
    "783bc688e65f4e54b67fa5643d78345e": "Place",
    "467be16c911f4efd9526505895a6c172": "Building",
    "4d876b81787e41fcab5d075d4da66a3f": "Event",
    "15a50b23a3564df6bbff5c6f1ef473a4": "Athlete",
    "d18524d00db9401f9a6ce78d06709c50": "Sports Team",
    "87e6a1d4fd924169be72ffc8ff923553": "Sports League",
    "ad2dd979519a40af9f4341ac88adebdf": "Sport League",
    "63d696b617db49c3812140a39c49ba66": "Sports Venue",
    "2cd034c96d2d4591b689ce623e12105f": "Tournament",
    "8b48820c03154935aad0b41b9fbbccdc": "Album",
    "0f17c6fbecf34a3fb9953d82858153af": "Musician",
    "8345062bccab48148bb864c3013d28f2": "Song",
    "be024d3ac90a413e9e2cc4eafac68f54": "Record Label",
    "5c9841a5657642009eadcda861df2e4b": "Artist",
    "6a4eb3fe8e864ee3bddcff90375ffed0": "Concert Venue",
    "73ab0cefde6c484ba6fa7ecb179a909a": "Genre",
    "e731e07f2ae547f291e87943823abdfb": "Music Festival",
    "11287908531d48c7a4d4658b2de79fe0": "Musical group",
}

SKIP_TYPES = {"Embedding Recipe", "Embedding Space", "Property definitions", "Type definitions"}


def norm_id(val) -> str:
    return str(val or "").strip().replace("-", "").lower()


def get_public_json(url: str, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=BROWSER_HDRS)
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404, 422):
                raise
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (2 ** attempt))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (2 ** attempt))
    return {}


def fetch_all_spaces() -> list:
    return get_public_json(SPACES_FAST_URL).get("spaces", [])


def probe_valid_token() -> str:
    tok = os.environ.get("GEO_AGENT_TOKEN", "").strip()
    if not tok and os.path.exists(TOKEN_PATH):
        try:
            tok = open(TOKEN_PATH, "r", encoding="utf-8").read().strip()
        except Exception:
            tok = ""
    if not tok:
        return ""
    try:
        req = urllib.request.Request(
            "https://relay.geobrowser.io/v1/auth/session",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json", "User-Agent": "HermesGeoMirror/2.1"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status == 200:
                return tok
    except Exception:
        return ""
    return ""


def relay_mcp(token: str, tool_name: str, arguments: dict, retries: int = 4) -> dict:
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments},
    }).encode("utf-8")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                RELAY_MCP_URL,
                data=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                    "User-Agent": "HermesGeoMirror/2.1",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=40) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                for line in raw.splitlines():
                    if line.startswith("data:"):
                        raw = line[5:].strip()
                        break
                msg = json.loads(raw)
                if "error" in msg:
                    raise RuntimeError(f"RPC error on {tool_name}: {msg['error']}")
                content = msg.get("result", {}).get("content", [])
                txt = content[0].get("text", "{}") if content else "{}"
                return json.loads(txt)
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(0.6 * (2 ** attempt))
    return {}


def resolve_space_query(query: str, spaces: list) -> dict:
    q_id = norm_id(query)
    for s in spaces:
        if norm_id(s.get("id")) == q_id:
            return s
    exact = [s for s in spaces if (s.get("name") or "").strip().lower() == query.strip().lower()]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return sorted(exact, key=lambda x: len(x.get("id", "")))[0]
    sub = [s for s in spaces if query.strip().lower() in (s.get("name") or "").lower()]
    if len(sub) == 1:
        return sub[0]
    raise SystemExit(
        f"Ambiguous or unknown space '{query}'. Matches: "
        + ", ".join(f"{s.get('name')} ({s.get('id')})" for s in (exact or sub)[:12])
    )


def collect_subtree(root_id: str, spaces: list, include_descendants: bool = True, tier_root: str = "umbrella") -> list:
    by_id = {norm_id(s["id"]): s for s in spaces if s.get("id")}
    children = {}
    for s in spaces:
        sid = norm_id(s.get("id"))
        pid = norm_id(s.get("parentId"))
        if pid:
            children.setdefault(pid, []).append(sid)

    out = []
    seen = set()

    def walk(sid: str, depth: int):
        if sid in seen or sid not in by_id or sid in MASSIVE_SKIP_SCHEMA_SPACES:
            return
        seen.add(sid)
        s = by_id[sid]
        tier = tier_root if depth == 0 else ("curated_hub" if depth == 1 else "sub_space")
        out.append((sid, s.get("name") or sid[:8], norm_id(s.get("parentId")) or None, tier))
        if include_descendants:
            for cid in sorted(children.get(sid, []), key=lambda x: (by_id[x].get("name") or "").lower()):
                walk(cid, depth + 1)

    walk(norm_id(root_id), 0)
    return out


def list_type_ids_relay(token: str, space_id: str, type_id: str, cap: int = None) -> list:
    ids = []
    cursor = None
    while True:
        page_size = 50 if cap is None else min(50, cap - len(ids))
        if page_size <= 0:
            break
        args = {"spaceId": space_id, "typeId": type_id, "limit": page_size}
        if cursor:
            args["cursor"] = cursor
        data = relay_mcp(token, "query_rows", args)
        rows = data.get("rows") or []
        for r in rows:
            eid = norm_id(r.get("id") or r.get("entityId"))
            if eid:
                ids.append(eid)
        cursor = data.get("nextCursor") if data.get("hasMore") else None
        if not cursor or not rows or (cap is not None and len(ids) >= cap):
            break
    return ids


def list_type_ids_public(space_id: str, type_id: str, cap: int = None, order: dict = None) -> list:
    ids, seen = [], set()
    cursor = reading = None
    while True:
        ps = 50 if cap is None else min(50, cap - len(ids))
        if ps <= 0:
            break
        props = f"a126ca530c8e48d5b88882c734c38935,{WIKI_VIEWS_PROP}" if order else "a126ca530c8e48d5b88882c734c38935"
        params = {"store": "fast", "type": type_id, "pageSize": str(ps), "properties": props}
        if cursor:
            params["cursor"] = cursor
        if reading:
            params["reading"] = reading
        if order:
            params["order"] = json.dumps(order)
        qs = urllib.parse.urlencode(params)
        try:
            res = get_public_json(f"{BASE_FAST_URL}/tables/spaces/{space_id}/rows?{qs}")
        except urllib.error.HTTPError as e:
            if e.code == 422 and ids:
                break
            if order:
                return list_type_ids_public(space_id, type_id, cap=cap, order=None)
            raise
        rows = res.get("rows") or []
        for r in rows:
            eid = norm_id(r.get("entityId"))
            if eid and eid not in seen:
                seen.add(eid)
                ids.append(eid)
        reading = res.get("reading") or reading
        cursor = res.get("cursor")
        if res.get("complete") or not cursor or not rows or (cap is not None and len(ids) >= cap):
            break
    return ids


def init_db(conn: sqlite3.Connection):
    conn.executescript("""
    PRAGMA journal_mode = WAL;
    PRAGMA synchronous = NORMAL;

    DROP TABLE IF EXISTS spaces;
    DROP TABLE IF EXISTS properties;
    DROP TABLE IF EXISTS space_types;
    DROP TABLE IF EXISTS entities;
    DROP TABLE IF EXISTS entity_types;
    DROP TABLE IF EXISTS statements;
    DROP TABLE IF EXISTS backlinks;

    CREATE TABLE spaces (
        space_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        parent_id TEXT,
        tier TEXT NOT NULL,
        app_alias TEXT,
        scope_pill TEXT,
        head_seq INTEGER,
        synced_at TEXT NOT NULL
    );

    CREATE TABLE properties (
        property_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        value_type TEXT
    );

    CREATE TABLE space_types (
        space_id TEXT NOT NULL,
        type_id TEXT NOT NULL,
        type_name TEXT NOT NULL,
        reported_count INTEGER,
        mirrored_count INTEGER,
        is_capped INTEGER DEFAULT 0,
        PRIMARY KEY (space_id, type_id)
    );

    CREATE TABLE entities (
        space_id TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        name TEXT,
        description TEXT,
        primary_types TEXT,
        wikidata_id TEXT,
        wikipedia TEXT,
        wikipedia_views INTEGER,
        image_url TEXT,
        logo_url TEXT,
        coordinates TEXT,
        capacity INTEGER,
        domain_rel_1_id TEXT,
        domain_rel_1_name TEXT,
        domain_rel_2_id TEXT,
        domain_rel_2_name TEXT,
        country_id TEXT,
        country_name TEXT,
        venue_id TEXT,
        venue_name TEXT,
        affiliation_id TEXT,
        affiliation_name TEXT,
        has_embedding INTEGER DEFAULT 0,
        statement_count INTEGER DEFAULT 0,
        backlink_count INTEGER DEFAULT 0,
        PRIMARY KEY (space_id, entity_id)
    );

    CREATE TABLE entity_types (
        space_id TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        statement_id TEXT NOT NULL,
        type_id TEXT NOT NULL,
        type_name TEXT,
        PRIMARY KEY (space_id, statement_id)
    );

    CREATE TABLE statements (
        space_id TEXT NOT NULL,
        statement_id TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        property_id TEXT NOT NULL,
        property_name TEXT,
        value_type TEXT,
        value_text TEXT,
        value_num REAL,
        target_id TEXT,
        target_name TEXT,
        PRIMARY KEY (space_id, statement_id)
    );

    CREATE TABLE backlinks (
        space_id TEXT NOT NULL,
        target_entity_id TEXT NOT NULL,
        statement_id TEXT NOT NULL,
        source_space_id TEXT,
        source_entity_id TEXT,
        source_name TEXT,
        property_id TEXT,
        property_name TEXT,
        PRIMARY KEY (space_id, target_entity_id, statement_id)
    );

    CREATE TABLE IF NOT EXISTS staged_edits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_name TEXT NOT NULL,
        space_id TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        entity_name TEXT,
        op TEXT NOT NULL,
        property_id TEXT,
        property_name TEXT,
        value_type TEXT,
        new_value TEXT,
        statement_id_to_remove TEXT,
        rationale TEXT,
        status TEXT DEFAULT 'staged',
        created_at TEXT NOT NULL
    );
    """)


def map_denorm_fields(pid, vtext, vnum, tid, tname, state):
    if pid == "a126ca530c8e48d5b88882c734c38935" and vtext and not state["ename"]:
        state["ename"] = vtext
    elif pid == "9b1f76ff9711404c861e59dc3fa7d037" and vtext and not state["edesc"]:
        state["edesc"] = vtext
    elif pid == "a6481869674e4fa6ae5b0fc4574ca90c" and vtext and not state["wikid"]:
        state["wikid"] = vtext
    elif pid == "8f5266df11e34c89a0a7b42aecf2bb9c" and vtext and not state["wikip"]:
        state["wikip"] = vtext
    elif pid in ("b42138d068d74bd7ad166f3a0b728076", "316b1b97372b4976a96c829878220531") and vnum is not None and state["wviews"] is None:
        state["wviews"] = int(vnum)
    elif pid in ("3014f454aedc410aa116f29fa6da6eeb", "8a743832c0944a62b6650c3cc2f9c7bc") and vtext and not state["img"]:
        state["img"] = vtext
    elif pid == "e1acdf1a931e469c9727094af7fdf177" and vtext and not state["logo"]:
        state["logo"] = vtext
    elif pid == "e6dca3cf37e64f05bfc678362d32e816" and vtext and not state["coords"]:
        state["coords"] = vtext
    elif pid == "8957203d32314b7481a526f145f198b6" and vnum is not None and state["cap_val"] is None:
        state["cap_val"] = int(vnum)
    elif pid in ("7436f68e6d0448ebb530e74b71bb3b44", "ba68c1f21c2d485f9f0fa673b8e7ecaf", "0c334e436c5a48dcb48e88188bc93d3b") and tid and not state["rel1_id"]:
        state["rel1_id"], state["rel1_name"] = tid, tname
    elif pid in ("87757624ba084a7db7805b1e3bad6751", "a579a2c83f5f4f0bb8a0fb35cc5321f3", "20609be79b4e42db8620ca9630e92df6", "8873d10da6e9401980e274172fb46d08") and tid and not state["rel2_id"]:
        state["rel2_id"], state["rel2_name"] = tid, tname
    elif pid in ("6d8cd471f7af415f941118b1ef106434", "91016e1675ea4399bfe9a4fe926d41ba", "424a695b97af4f65a603080efab4be90") and tid and not state["country_id"]:
        state["country_id"], state["country_name"] = tid, tname
    elif pid in ("350621837d1b4dc194f4434100856491", "064aaf5bff6b4ca0bc9bc7111344f02c") and tid and not state["venue_id"]:
        state["venue_id"], state["venue_name"] = tid, tname
    elif pid in ("75b7b59da72c4d1ab98277b85adac393", "d8b6ea5f57c44b0ba2e8813c336446e9") and tid and not state["aff_id"]:
        state["aff_id"], state["aff_name"] = tid, tname


def empty_state(ename=None):
    return {
        "ename": ename, "edesc": None, "wikid": None, "wikip": None, "wviews": None,
        "img": None, "logo": None, "coords": None, "cap_val": None,
        "rel1_id": None, "rel1_name": None, "rel2_id": None, "rel2_name": None,
        "country_id": None, "country_name": None, "venue_id": None, "venue_name": None,
        "aff_id": None, "aff_name": None,
    }


def main():
    ap = argparse.ArgumentParser(description="Mirror any GeoDB domain tree 1-to-1 into local SQLite.")
    ap.add_argument("--list", default=None, help="Search available GeoDB spaces by substring and exit")
    ap.add_argument("--space", default=None, help="Root space name or 32-hex ID (e.g. 'Music', 'Books', 'Cities')")
    ap.add_argument("--extra-space", action="append", default=[], help="Additional dataset/feed space name or ID (repeatable)")
    ap.add_argument("--no-descendants", action="store_true", help="Mirror only the named space(s), not child subspaces")
    ap.add_argument("--cap-threshold", type=int, default=3000, help="Auto-cap single types exceeding N rows (default 3000; 0 = never cap)")
    ap.add_argument("--cap-sample", type=int, default=200, help="Sample rows to mirror when a massive tail type exceeds --cap-threshold")
    ap.add_argument("--workers", type=int, default=16, help="Concurrent HTTP workers (default 16)")
    ap.add_argument("--public-only", action="store_true", help="Force public unauthenticated Tables Fast Store mode")
    ap.add_argument("--out", default=None, help="Output SQLite DB path")
    ap.add_argument("--dry-run", action="store_true", help="Discover space tree without writing DB")
    args = ap.parse_args()

    all_spaces = fetch_all_spaces()
    by_id = {norm_id(s["id"]): s for s in all_spaces if s.get("id")}

    if args.list is not None:
        q = args.list.strip().lower()
        hits = [s for s in all_spaces if q in (s.get("name") or "").lower() or q in norm_id(s.get("id"))]
        print(f"Found {len(hits)} matching spaces (out of {len(all_spaces)} total):")
        for s in sorted(hits, key=lambda x: (x.get("name") or "").lower()):
            p = by_id.get(norm_id(s.get("parentId")), {}).get("name", "ROOT")
            print(f"  {norm_id(s['id'])} | {s.get('name','?'):36s} | parent={p}")
        return

    if not args.space:
        ap.error("--space is required (or pass --list <query> to browse spaces)")

    root = resolve_space_query(args.space, all_spaces)
    root_id = norm_id(root["id"])
    has_children = any(norm_id(s.get("parentId")) == root_id for s in all_spaces)
    plan = collect_subtree(root_id, all_spaces, include_descendants=not args.no_descendants, tier_root="umbrella" if has_children else "curated_hub")
    seen_ids = {x[0] for x in plan}
    for ex in args.extra_space:
        es = resolve_space_query(ex, all_spaces)
        for row in collect_subtree(es["id"], all_spaces, include_descendants=not args.no_descendants, tier_root="dataset"):
            if row[0] not in seen_ids:
                plan.append(row)
                seen_ids.add(row[0])

    slug = re.sub(r"[^a-z0-9]+", "_", (root.get("name") or "domain").lower()).strip("_")
    db_path = args.out or os.path.abspath(os.path.join(".", "mirrors", f"{slug}_mirror.db"))

    print(f"Target root: {root.get('name')} ({root_id}) -> {len(plan)} space(s) planned")
    for sid, sname, pid, tier in plan:
        print(f"  [{tier:11s}] {sid} | {sname}")
    if args.dry_run:
        return

    t0 = time.time()
    token = "" if args.public_only else probe_valid_token()
    mode = "relay_mcp (authenticated batch 50/RTT)" if token else "public_fast_store (tokenless browser.geobrowser.io/tables)"
    print(f"Mirror transport: {mode}")

    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    init_db(conn)

    prop_map = dict(KNOWN_PROPS)
    type_map = dict(KNOWN_TYPES)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    space_queue = {}
    ent_rows, etype_rows, stmt_rows, blink_rows = [], [], [], []

    if token:
        print(f"\n[1/3] Fetching schemas & headSeq via Relay MCP for {len(plan)} space(s)...")
        for sid, sname, pid, tier in plan:
            sch = relay_mcp(token, "get_space_schema", {"spaceId": sid, "full": True})
            vers = relay_mcp(token, "list_versions", {"spaceId": sid, "limit": 1})
            head_seq = vers.get("headSeq")
            conn.execute("INSERT INTO spaces VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (sid, sname, pid, tier, None, None, head_seq, now_iso))
            for p in sch.get("properties", []):
                pr_id = norm_id(p.get("id"))
                if pr_id and pr_id not in prop_map and p.get("name"):
                    prop_map[pr_id] = (p["name"], p.get("valueType"))
            for t in sch.get("types", []):
                ty_id = norm_id(t.get("id"))
                if ty_id and t.get("name"):
                    type_map[ty_id] = t["name"]
            eids = set()
            for t in sch.get("types", []):
                ty_id = norm_id(t.get("id"))
                ty_name = t.get("name") or type_map.get(ty_id, ty_id)
                if ty_name in SKIP_TYPES:
                    continue
                rep_cnt = int(t.get("entityCount") or 0)
                cap = args.cap_sample if (args.cap_threshold > 0 and rep_cnt > args.cap_threshold) else None
                fetched = list_type_ids_relay(token, sid, ty_id, cap=cap)
                eids.update(fetched)
                conn.execute("INSERT OR REPLACE INTO space_types VALUES (?, ?, ?, ?, ?, ?)", (sid, ty_id, ty_name, rep_cnt, len(fetched), 1 if cap else 0))
            space_queue[sid] = sorted(eids)
            print(f"  {sname:38s} ({tier:11s}): headSeq={str(head_seq):4s} | entities={len(eids):,}")

        batches = [(sid, eids[i : i + 50]) for sid, eids in space_queue.items() for i in range(0, len(eids), 50)]
        total_ents = sum(len(v) for v in space_queue.values())
        print(f"\n[2/3] Hydrating {total_ents:,} space-entities across {len(batches)} batches (50/RTT)...")

        def fetch_batch(item):
            sid, chunk = item
            res = relay_mcp(token, "fetch_entities_batch", {"spaceId": sid, "entityIds": chunk})
            return sid, res.get("entities", [])

        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.workers, 10)) as pool:
            for sid, entities in pool.map(fetch_batch, batches):
                done += 1
                if done % 40 == 0 or done == len(batches):
                    print(f"  Progress: {done}/{len(batches)} batches ({time.time() - t0:.1f}s)")
                for ent in entities:
                    eid = norm_id(ent.get("id"))
                    st_map = empty_state(ent.get("name"))
                    has_emb, non_emb_count, types_here = 0, 0, []
                    for st in ent.get("statements") or []:
                        stid = norm_id(st.get("statementId"))
                        pid = norm_id(st.get("propertyId"))
                        vtype = st.get("valueType") or ""
                        if vtype == "embedding" or pid == "24e759ec32cf4e728fd8b7e4612a7b75":
                            has_emb = 1
                            continue
                        non_emb_count += 1
                        pname = st.get("propertyName") or prop_map.get(pid, (None,))[0]
                        val, tname = st.get("value"), st.get("targetName")
                        vtext = vnum = tid = None
                        if vtype == "reference":
                            tid = norm_id(val) if val is not None else None
                            if not tname and tid in type_map:
                                tname = type_map[tid]
                        elif vtype in ("integer", "number", "float", "decimal"):
                            try:
                                vnum = float(val); vtext = str(val)
                            except Exception:
                                vtext = str(val) if val is not None else None
                        elif isinstance(val, (dict, list)):
                            vtext = json.dumps(val, ensure_ascii=False)
                        else:
                            vtext = str(val) if val is not None else None
                        stmt_rows.append((sid, stid, eid, pid, pname, vtype, vtext, vnum, tid, tname))
                        if pid == "8f151ba4de204e3c9cb499ddf96f48f1" and tid:
                            rt = tname or type_map.get(tid, tid)
                            types_here.append(rt)
                            etype_rows.append((sid, eid, stid, tid, rt))
                        else:
                            map_denorm_fields(pid, vtext, vnum, tid, tname, st_map)
                    blinks = ent.get("backlinks") or []
                    for bl in blinks:
                        bl_stid = norm_id(bl.get("statementId"))
                        if not bl_stid:
                            continue
                        bl_pid = norm_id(bl.get("propertyId"))
                        blink_rows.append((sid, eid, bl_stid, norm_id(bl.get("spaceId")), norm_id(bl.get("sourceEntityId") or bl.get("entityId")), bl.get("sourceName") or bl.get("name"), bl_pid, bl.get("propertyName") or prop_map.get(bl_pid, (None,))[0]))
                    ent_rows.append((
                        sid, eid, st_map["ename"], st_map["edesc"], ", ".join(sorted(set(types_here))),
                        st_map["wikid"], st_map["wikip"], st_map["wviews"], st_map["img"], st_map["logo"], st_map["coords"], st_map["cap_val"],
                        st_map["rel1_id"], st_map["rel1_name"], st_map["rel2_id"], st_map["rel2_name"],
                        st_map["country_id"], st_map["country_name"], st_map["venue_id"], st_map["venue_name"],
                        st_map["aff_id"], st_map["aff_name"], has_emb, non_emb_count, len(blinks),
                    ))
    else:
        print(f"\n[1/3] Discovering schemas & entity IDs via public Tables Fast Store for {len(plan)} space(s)...")
        for sid, sname, pid, tier in plan:
            sc = get_public_json(f"{BASE_FAST_URL}/tables/spaces/{sid}/screen?store=fast")
            schema = sc.get("schema", {})
            versions = sc.get("versions") or schema.get("versions") or {}
            head_seq = versions.get(sid) if isinstance(versions, dict) else None
            conn.execute("INSERT INTO spaces VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (sid, sname, pid, tier, None, None, head_seq, now_iso))
            for p in schema.get("properties") or []:
                pr_id = norm_id(p.get("id"))
                if pr_id and pr_id not in prop_map and p.get("name"):
                    prop_map[pr_id] = (p["name"], p.get("valueType"))
            eids = set()
            is_umbrella = (tier == "umbrella")
            for t in schema.get("types") or []:
                tname = t.get("name") or ""
                if tname in SKIP_TYPES:
                    continue
                tid = norm_id(t.get("id"))
                if is_umbrella:
                    src_spaces = [norm_id(x) for x in (t.get("sourceSpaces") or [])]
                    if src_spaces and sid not in src_spaces:
                        continue
                    if isinstance(t.get("sourceTypeIds"), dict) and sid in t["sourceTypeIds"]:
                        tid = norm_id(t["sourceTypeIds"][sid])
                if tid and tname and tid not in type_map:
                    type_map[tid] = tname
                rep_cnt = int(t.get("members") or 0)
                if is_umbrella:
                    cap = args.cap_sample if (args.cap_threshold > 0 and rep_cnt > args.cap_threshold and not has_children) else 1500
                    fetched = list_type_ids_public(sid, tid, cap=cap)
                    rep_cnt = len(fetched)
                    is_capped = 0
                elif args.cap_threshold > 0 and rep_cnt > args.cap_threshold:
                    half = max(25, args.cap_sample // 2)
                    top_ids = list_type_ids_public(sid, tid, cap=half, order={"field": WIKI_VIEWS_PROP, "direction": "desc"})
                    def_ids = list_type_ids_public(sid, tid, cap=args.cap_sample - len(top_ids))
                    fetched = list(dict.fromkeys(top_ids + def_ids))
                    is_capped = 1
                else:
                    fetched = list_type_ids_public(sid, tid, cap=None)
                    is_capped = 0
                eids.update(fetched)
                conn.execute("INSERT OR REPLACE INTO space_types VALUES (?, ?, ?, ?, ?, ?)", (sid, tid, tname, rep_cnt, len(fetched), is_capped))
            space_queue[sid] = sorted(eids)
            print(f"  {sname:38s} ({tier:11s}): entities={len(eids):,}")

        tasks = [(sid, eid) for sid, eids in space_queue.items() for eid in eids]
        print(f"\n[2/3] Hydrating {len(tasks):,} space-entities via public Fast Store ({args.workers} workers)...")

        def fetch_public_ent(item):
            sid, eid = item
            try:
                return sid, eid, get_public_json(f"{BASE_FAST_URL}/tables/spaces/{sid}/entity?store=fast&id={eid}&detail=1")
            except Exception as exc:
                return sid, eid, {"_error": str(exc)}

        done, errs = 0, 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for sid, eid, data in pool.map(fetch_public_ent, tasks):
                done += 1
                if done % 500 == 0 or done == len(tasks):
                    print(f"  Progress: {done:,}/{len(tasks):,} ({time.time() - t0:.1f}s, errors={errs})")
                if "_error" in data:
                    errs += 1
                    continue
                pnames_local = data.get("propertyNames") or {}
                for k, v in pnames_local.items():
                    kn = norm_id(k)
                    if kn and kn not in prop_map and v:
                        prop_map[kn] = (v, None)
                st_map = empty_state()
                has_emb, non_emb_count, types_here = 0, 0, []
                for row in data.get("rows") or []:
                    for raw_pid, cell in (row.get("cells") or {}).items():
                        pid = norm_id(raw_pid)
                        stid = norm_id(cell.get("statementId"))
                        if not stid:
                            continue
                        ctype = cell.get("type")
                        vtype = cell.get("valueType") or ("reference" if ctype == "entity" else "")
                        if vtype == "embedding" or pid == "24e759ec32cf4e728fd8b7e4612a7b75":
                            has_emb = 1
                            continue
                        non_emb_count += 1
                        pname = pnames_local.get(raw_pid) or prop_map.get(pid, (None,))[0]
                        vtext = vnum = tid = tname = None
                        if ctype == "entity":
                            vtype = "reference"
                            tid = norm_id(cell.get("id"))
                            tname = cell.get("name") or type_map.get(tid)
                        elif vtype in ("integer", "number", "float", "decimal"):
                            raw_val = cell.get("value")
                            try:
                                vnum = float(raw_val); vtext = str(raw_val)
                            except Exception:
                                vtext = str(raw_val) if raw_val is not None else None
                        elif vtype == "instant":
                            vtext = str(cell.get("seconds") or "")
                        else:
                            raw_val = cell.get("value")
                            if isinstance(raw_val, (dict, list)):
                                vtext = json.dumps(raw_val, ensure_ascii=False)
                            elif raw_val is not None:
                                vtext = str(raw_val)
                        stmt_rows.append((sid, stid, eid, pid, pname, vtype, vtext, vnum, tid, tname))
                        if pid == "8f151ba4de204e3c9cb499ddf96f48f1" and tid:
                            rt = tname or type_map.get(tid, tid)
                            types_here.append(rt)
                            etype_rows.append((sid, eid, stid, tid, rt))
                        else:
                            map_denorm_fields(pid, vtext, vnum, tid, tname, st_map)
                blinks = data.get("backlinks") or []
                for idx_bl, bl in enumerate(blinks):
                    src_eid = norm_id(bl.get("entityId") or bl.get("sourceEntityId"))
                    bl_pid = norm_id(bl.get("property") or bl.get("propertyId"))
                    bl_stid = norm_id(bl.get("statementId")) or f"bl_{src_eid[:12]}_{bl_pid[:12]}_{idx_bl}"
                    blink_rows.append((sid, eid, bl_stid, norm_id(bl.get("spaceId")) or sid, src_eid, bl.get("name") or bl.get("sourceName"), bl_pid, bl.get("propertyName") or prop_map.get(bl_pid, (None,))[0]))
                ent_rows.append((
                    sid, eid, st_map["ename"], st_map["edesc"], ", ".join(sorted(set(types_here))),
                    st_map["wikid"], st_map["wikip"], st_map["wviews"], st_map["img"], st_map["logo"], st_map["coords"], st_map["cap_val"],
                    st_map["rel1_id"], st_map["rel1_name"], st_map["rel2_id"], st_map["rel2_name"],
                    st_map["country_id"], st_map["country_name"], st_map["venue_id"], st_map["venue_name"],
                    st_map["aff_id"], st_map["aff_name"], has_emb, non_emb_count, len(blinks),
                ))

    for pid, (pname, pvtype) in prop_map.items():
        conn.execute("INSERT OR REPLACE INTO properties VALUES (?, ?, ?)", (pid, pname, pvtype))

    print(f"\n[3/3] Writing {len(ent_rows):,} entities, {len(stmt_rows):,} statements, {len(etype_rows):,} types, {len(blink_rows):,} backlinks...")
    conn.executemany("INSERT OR REPLACE INTO entities VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ent_rows)
    conn.executemany("INSERT OR REPLACE INTO entity_types VALUES (?,?,?,?,?)", etype_rows)
    conn.executemany("INSERT OR REPLACE INTO statements VALUES (?,?,?,?,?,?,?,?,?,?)", stmt_rows)
    conn.executemany("INSERT OR REPLACE INTO backlinks VALUES (?,?,?,?,?,?,?,?)", blink_rows)
    conn.executescript("""
    CREATE INDEX idx_entities_eid ON entities(entity_id);
    CREATE INDEX idx_entities_name ON entities(LOWER(name));
    CREATE INDEX idx_entities_wikidata ON entities(wikidata_id);
    CREATE INDEX idx_etypes_type ON entity_types(space_id, type_id);
    CREATE INDEX idx_etypes_tname ON entity_types(type_name, space_id);
    CREATE INDEX idx_stmts_entity ON statements(space_id, entity_id);
    CREATE INDEX idx_stmts_prop ON statements(space_id, property_id);
    CREATE INDEX idx_stmts_target ON statements(target_id);
    CREATE INDEX idx_blinks_target ON backlinks(target_entity_id);
    """)
    conn.commit()
    mb = os.path.getsize(db_path) / (1024 * 1024)
    conn.close()
    print(f"DONE in {time.time() - t0:.1f}s -> {db_path} ({mb:.2f} MB)")


if __name__ == "__main__":
    main()
