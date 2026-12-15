#!/usr/bin/env python3
"""
Validate and push a locally staged `geo-graph-edit/v1` bundle to a Geo Relay draft branch,
run `validate_branch` + `get_branch_diff`, and optionally submit via `propose_changes`.

Bundle JSON envelope:
{
  "targetSpaceId": "<32-hex>",
  "targetSpaceName": "<Human Space Name>",
  "branchName": "<kebab-branch-name>",
  "proposalTitle": "<Concise CR title>",
  "proposalDescription": "<Summary of changes>",
  "bountyPrompt": "<<=280 char Request Data prompt>",
  "edit": {
    "schema": "geo-graph-edit/v1",
    "name": "<Edit summary>",
    "entities": [ ... ],
    "statements": [ {"id": "<32-hex-statement-id>", "remove": true}, ... ]
  }
}

Usage:
  python3 push_staged_bundle.py --preflight
  python3 push_staged_bundle.py --qa-only <bundle.json>
  python3 push_staged_bundle.py <bundle.json> [--propose] [--bounty-id <32-hex>]
"""

import argparse
import json
import os
import re
import sys
import urllib.request
import uuid

TOKEN_PATH = os.path.expanduser("~/.config/geo/agent-token")
RELAY_MCP_URL = "https://relay.geobrowser.io/v1/mcp"
SESSION_URL = "https://relay.geobrowser.io/v1/auth/session"
PROTECTED_SYSTEM_PROPS = {
    "24e759ec32cf4e728fd8b7e4612a7b75",  # Embedding
    "e8b1750fcde84d8f91fb0c0ee8bf5965",  # Origin / Parent Space
    "a6481869674e4fa6ae5b0fc4574ca90c",  # Wikidata ID
}
MEDIA_KEYS = {"Image", "Image URL", "Logo", "3014f454aedc410aa116f29fa6da6eeb", "8a743832c0944a62b6650c3cc2f9c7bc", "e1acdf1a931e469c9727094af7fdf177"}


def load_token() -> str:
    env_tok = os.environ.get("GEO_AGENT_TOKEN", "").strip()
    if env_tok:
        return env_tok
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        return f.read().strip()


def run_local_qa(bundle: dict) -> list:
    errors = []
    edit = bundle.get("edit") or {}
    for ent in edit.get("entities") or []:
        if "ref" in ent and str(ent["ref"]).startswith("$"):
            errors.append(f"Minted entity ref '{ent['ref']}' detected (zero-mint repair policy violated)")
        eid = ent.get("id", "?")
        smap = ent.get("set") or {}
        for k, v in smap.items():
            if k in PROTECTED_SYSTEM_PROPS:
                errors.append(f"{eid}: writes protected system property {k}")
            if k in ("Name", "Description", "a126ca530c8e48d5b88882c734c38935", "9b1f76ff9711404c861e59dc3fa7d037") and isinstance(v, str):
                if re.search(r"\bQ\d{2,}\b", v) or re.search(r"\b[0-9a-f]{32}\b", v):
                    errors.append(f"{eid}: raw QID or 32-hex leaked into {k}")
            if k in MEDIA_KEYS and isinstance(v, str):
                if not re.match(r"^https://f\.geobrowser\.io/[0-9a-f]{64}$", v):
                    errors.append(f"{eid}: unpinned media URL on {k}: {v}")
    bp = bundle.get("bountyPrompt") or ""
    if len(bp) > 280:
        errors.append(f"bountyPrompt is {len(bp)} chars (>280 limit)")
    return errors


def relay_mcp(token: str, tool_name: str, arguments: dict) -> tuple:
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
            "User-Agent": "HermesGeoCurator/2.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        for line in raw.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                break
        msg = json.loads(raw)
        if "error" in msg:
            return False, msg["error"]
        res = msg.get("result", {})
        is_err = bool(res.get("isError"))
        txt = (res.get("content") or [{}])[0].get("text", "{}")
        return (not is_err), json.loads(txt)


def check_preflight(token: str, probe_space: str = "c9b6e5f436f849d69bd518c45aab156f") -> bool:
    req = urllib.request.Request(
        SESSION_URL,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "HermesGeoCurator/2.0"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        sess = json.loads(r.read().decode("utf-8"))
    _, who = relay_mcp(token, "whoami", {})
    print("Session status:", json.dumps({
        "agentLabel": who.get("agentLabel"),
        "effectiveActor": who.get("effectiveActor"),
        "actions": sess.get("actions"),
        "person": sess.get("person"),
        "onchainSession": who.get("onchainSession"),
    }, indent=2))

    ok_f, fb = relay_mcp(token, "fork_branch", {"spaceId": probe_space, "name": "preflight-write-probe", "key": str(uuid.uuid4())})
    if not ok_f:
        print("Preflight fork_branch FAILED:", fb)
        return False
    bid = fb["id"]
    ok_a, ae = relay_mcp(token, "apply_edit", {
        "branchId": bid,
        "key": str(uuid.uuid4()),
        "edit": {"format": "geo-graph-edit/v1", "entities": {}},
    })
    relay_mcp(token, "delete_branch", {"branchId": bid})
    if ok_a or (isinstance(ae, dict) and ae.get("error") not in ("forbidden_action", "unauthorized")):
        print("PREFLIGHT WRITE GATE: UNLOCKED! apply_edit is READY!")
        return True
        return True
    print("PREFLIGHT WRITE GATE: BLOCKED ->", json.dumps(ae))
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", nargs="?", help="Path to staged geo-graph-edit/v1 bundle JSON")
    ap.add_argument("--preflight", action="store_true", help="Probe Relay session & apply_edit write gate")
    ap.add_argument("--qa-only", action="store_true", help="Run local deterministic QA checks on bundle and exit")
    ap.add_argument("--propose", action="store_true", help="Call propose_changes once validate_branch passes with 0 errors")
    ap.add_argument("--bounty-id", default=None, help="Optional 32-hex bountyId for propose_changes")
    args = ap.parse_args()

    if args.qa_only:
        if not args.bundle:
            ap.error("--qa-only requires a bundle JSON path")
        b = json.load(open(args.bundle, "r", encoding="utf-8"))
        errs = run_local_qa(b)
        print(f"QA {args.bundle}: entities={len(b.get('edit',{}).get('entities',[]))} removals={len(b.get('edit',{}).get('statements',[]))} errors={len(errs)}")
        for e in errs:
            print("  ERROR:", e)
        sys.exit(1 if errs else 0)

    token = load_token()
    if args.preflight or not args.bundle:
        sys.exit(0 if check_preflight(token) else 2)

    bundle = json.load(open(args.bundle, "r", encoding="utf-8"))
    qa_errs = run_local_qa(bundle)
    if qa_errs:
        print("Local QA failed before branch fork:")
        for e in qa_errs:
            print("  ERROR:", e)
        sys.exit(1)

    space_id = bundle["targetSpaceId"]
    bname = bundle["branchName"]
    edit = bundle["edit"]

    print(f"[1/4] Forking branch '{bname}' on {bundle['targetSpaceName']} ({space_id})...")
    ok_f, fb = relay_mcp(token, "fork_branch", {"spaceId": space_id, "name": bname, "key": str(uuid.uuid4())})
    if not ok_f:
        print("fork_branch failed:", fb)
        sys.exit(1)
    branch_id = fb["id"]
    print(f"  branchId = {branch_id} (baseVersionSeq={fb.get('baseVersionSeq')})")

    entities = edit.get("entities", [])
    stmts = edit.get("statements", [])
    print(f"[2/4] Applying {len(entities)} entity updates and {len(stmts)} statement removals...")

    if entities:
        ok_e, res_e = relay_mcp(token, "apply_edit", {
            "branchId": branch_id,
            "key": str(uuid.uuid4()),
            "edit": {"schema": "geo-graph-edit/v1", "name": f"{edit.get('name', bname)} (entities)", "entities": entities},
        })
        if not ok_e:
            print("apply_edit (entities) failed:", res_e)
            sys.exit(1)

    for idx in range(0, len(stmts), 500):
        chunk = stmts[idx : idx + 500]
        ok_s, res_s = relay_mcp(token, "apply_edit", {
            "branchId": branch_id,
            "key": str(uuid.uuid4()),
            "edit": {"schema": "geo-graph-edit/v1", "name": f"{edit.get('name', bname)} (cleanup {idx // 500 + 1})", "statements": chunk},
        })
        if not ok_s:
            print(f"apply_edit (statements chunk {idx}) failed:", res_s)
            sys.exit(1)

    relay_mcp(token, "save_branch", {"branchId": branch_id, "label": "staged-bundle-complete"})

    print("[3/4] Running validate_branch + get_branch_diff...")
    _, val = relay_mcp(token, "validate_branch", {"branchId": branch_id})
    _, diff = relay_mcp(token, "get_branch_diff", {"branchId": branch_id, "limit": 25})
    print("  validate_branch:", json.dumps(val.get("summary"), indent=2))
    if val.get("issues"):
        print("  issues:", json.dumps(val["issues"][:10], indent=2))
    print("  diff summary:", json.dumps(diff.get("summary"), indent=2))

    if args.propose:
        if val.get("summary", {}).get("errors", 0) > 0:
            print("Refusing to propose_changes because validate_branch reported errors!")
            sys.exit(1)
        p_args = {
            "branchId": branch_id,
            "name": bundle["proposalTitle"],
            "description": bundle["proposalDescription"],
            "key": str(uuid.uuid4()),
        }
        if args.bounty_id:
            p_args["bountyId"] = args.bounty_id
        print("[4/4] Calling propose_changes...")
        _, prop = relay_mcp(token, "propose_changes", p_args)
        print("  propose_changes:", json.dumps(prop, indent=2))


if __name__ == "__main__":
    main()
