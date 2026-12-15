# GeoDB Curator Skill — Simple Setup & Playbook

> **See a real example first:** [`examples/sports_7_repair_patterns.md`](examples/sports_7_repair_patterns.md) — 7 concrete Before & After defect tables with live Geo links.

A lightweight, repeatable process any curator can load into **Claude Code, Codex, Cursor, or Hermes** to mirror a Geo Browser space locally, catch data & wiring defects automatically, and submit clean Change Requests via Geo Relay.

---

## Why Local SQLite? (Zero Installs — and Database-Agnostic SQL)

- **Built into every OS:** Python comes with `sqlite3` built into its standard library on macOS, Linux, and Windows — **no database server, no Docker, and no `pip install` required**.
- **1-to-1 Knowledge Graph Structure (Not a Flat CSV):** The mirror script preserves Geo’s exact graph primitives in 4 lossless tables:
  1. `spaces` — exact `space_id`, `parent_id` hierarchy, and `head_seq` revision stamp.
  2. `statements` — every raw Geo triple keyed by `(space_id, statement_id)` (`entity_id → property_id → literal value OR target_id`), so multi-valued properties and references are never flattened or overwritten.
  3. `entity_types` — every `Types` edge keyed by `(space_id, statement_id)` (preserving duplicate `Types` edges so we can detect and clean them).
  4. `backlinks` — every incoming cross-space reference edge (proving `0` references before deleting any duplicate stub).
  - The `entities` table is strictly a **derived read-only index** computed from those raw triples for fast auditing, and `space_types` records `reported_count` vs `mirrored_count` per type so `audit_geodb_mirror.py` automatically verifies completeness on every run.
- **Database-agnostic option:** Every table and audit query uses standard ANSI SQL (`TEXT`, `INTEGER`, `REAL`, standard primary keys, `GROUP BY`, `JOIN`). SQLite is the default only because it requires zero setup — any team member who prefers **Postgres, Supabase, or DuckDB** can load the exact same 7-table schema and run the same queries unchanged.
- **Safe by design:** SQLite is strictly a read-only auditing scratchpad. Every edit is emitted as a standard `geo-graph-edit/v1` diff and verified live by Geo Relay (`fork_branch -> apply_edit -> validate_branch -> propose_changes`).

---

## What’s in This Folder

```text
Geo-Curator-Kit/
├── README.md                        # This quickstart guide
├── SKILL.md                         # Drop-in agent skill instructions (Claude / Cursor / Codex / Hermes)
├── scripts/
│   ├── extract_app_blueprint.py     # Step 0: Extracts `/app/<slug>` UI tab queries & vocabulary (no auth needed)
│   ├── mirror_geodb_domain.py       # Step 1: Mirrors any Geo space (+ child subspaces) 1-to-1 into SQLite (works with or without token)
│   ├── audit_geodb_mirror.py        # Step 2: Reconciles completeness + scans all 7 Geo defect patterns
│   └── push_staged_bundle.py        # Step 3: Runs local QA, forks 1 branch per space, validates & proposes CR
└── references/
    ├── geodb-mirror-and-schema.md   # SQLite table schema, canonical 32-hex IDs & edit JSON format
    └── relay-auth-and-bounties.md   # Relay /connect auth & bounty submission notes
```

---

## How Another Curator Picks This Up in 3 Minutes

### 1. Connect Your Agent to Geo Relay
Follow `https://browser.geobrowser.io/join.txt` once so `~/.config/geo/agent-token` holds your `geo_agt_...` token (or connect `https://relay.geobrowser.io/v1/mcp` as an HTTP MCP server in Claude Code / Cursor / Codex / Hermes).

### 2. Give Your Agent the Kit
- **Hermes / Claude Code:** Copy this folder to `~/.hermes/skills/geo-relay-curation/` or `~/.claude/skills/geo-relay-curation/` (or simply open your agent inside this folder so it reads `SKILL.md`).
- **Cursor / Codex / Any CLI Agent:** Point the agent at `SKILL.md` in your first prompt.

### 3. Run the 4-Step Loop on Any Space (Example: `Music`)

```bash
# 0. Extract the `/app/<slug>` UI blueprint & vocabulary (no auth token required)
python3 scripts/extract_app_blueprint.py music

# 1. Mirror the full space tree 1-to-1 to a local SQLite file (auto-discovers all child subspaces; works with or without a Relay token)
python3 scripts/mirror_geodb_domain.py --space "Music" --out ./mirrors/music_mirror.db

# 2. Run mirror completeness reconciliation + the automated 7-pattern audit
python3 scripts/audit_geodb_mirror.py ./mirrors/music_mirror.db

# 3. Verify staged bundle QA locally (0 newly minted IDs, valid Geo-hosted images, 0 raw QIDs)
python3 scripts/push_staged_bundle.py --qa-only ./staged_edits/01_music.json

# 4. Check write preflight & propose branch / Change Request on Geo Relay
python3 scripts/push_staged_bundle.py --preflight
python3 scripts/push_staged_bundle.py ./staged_edits/01_music.json --propose
```

---

## The 7 Defect Patterns Every Audit Checks

| # | Pattern | What It Catches | Action |
|---|---|---|---|
| **1** | **Mis-Nested Entities** | Entities dumped into the wrong space or subspace | `Move` |
| **2** | **Wrong Entity Types** | Entities tagged with a generic/wrong type (`Person` instead of `Musician`/`Writer`, `Tournament` instead of `Venue`) leaving UI tabs blank | `Re-type` |
| **3** | **Duplicate Entities** | Multiple cards for the same item in one space (`0`-backlink duplicate stubs) | `Delete stub` |
| **4** | **Broken Descriptions** | Period-truncated bios (`"…No."`, `"…Jr."`), `"may refer to:"` disambiguations, raw wiki markup, or wrong homonym scrapes | `Edit bio` |
| **5** | **Missing Relation, GPS & Image Wiring** | Blank `Country`, blank `Genre`/`League`, blank venue `GPS Coordinates`, or missing `Image` links that already exist on `f.geobrowser.io` | `Wire fields` |
| **6** | **Split IDs (Curated vs. Datasets)** | Same entity has 1 ID on the UI card (`0` linked records) and a 2nd ID in a `Datasets` space (hundreds of linked records) | `Reconcile ID` |
| **7** | **Hardcoded Placeholder Views** | Hundreds of rows stamped with the exact same fake `Wikipedia views (12m)` constant (forcing alphabetical sort on `Discover`) | `Fix views` |

---

## Copy-Paste Starter Prompt for Any Agent

```text
Read SKILL.md (or load the `geo-relay-curation` skill) and run the curation workflow on the `Music` space:
1. Map how `/app/music` queries its 12 subspaces and any related `Datasets` spaces.
2. Mirror the `Music` space tree 1-to-1 into SQLite (`./mirrors/music_mirror.db`) with `scripts/mirror_geodb_domain.py`.
3. Run `scripts/audit_geodb_mirror.py` across all 7 defect patterns and give me a prioritized repair plan separating graph fixes from frontend query issues.
4. Once I approve, stage 1 zero-mint `geo-graph-edit/v1` bundle per space and log the terse Running Changelog + 7-Pattern Before & After Demo Brief.
```
