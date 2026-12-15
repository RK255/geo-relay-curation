---
name: geo-relay-curation
description: Use when repairing GeoDB spaces. Mirror, audit & propose.
version: 2.1.0
author: RK255
license: MIT
tags: [geo, geodb, relay, sqlite, curation, wiring, notion]
metadata:
  version: "2.1.0"
  author: RK255
  hermes:
    tags: [geo, geodb, relay, sqlite, curation, wiring, notion]
    related_skills: [app-beta-qa, notion-operations]
---

# GeoDB & Relay Domain Curation Playbook (`geo-relay-curation` v2.1)

> **Concrete Example Output:** See [`examples/sports_7_repair_patterns.md`](examples/sports_7_repair_patterns.md) for a real Before & After 7-pattern audit report with live Geo links.
> **Default Output Contract (No Extra Prompting Needed):** Whenever a user simply says *"scan `<Space>`"* (e.g., *"scan the Music space"*), automatically run: (1) `extract_app_blueprint.py <slug>`, (2) **native zero-DB scan** `audit_geodb_native.py --space "<Space>"` (falling back to `mirror_geodb_domain.py` + `audit_geodb_mirror.py` ONLY if a massive space flags `[413_scratch]` or if no Relay token is configured), and return: (a) Space census & scan coverage, (b) a **7-Pattern Before & After** report in `./reports/<slug>_7_repair_patterns.md` matching [`examples/sports_7_repair_patterns.md`](examples/sports_7_repair_patterns.md) with live Geo links, and (c) a prioritized repair plan separating graph fixes from frontend query issues — without waiting for the user to spell out those deliverables.

Repeatable end-to-end workflow to mirror **any** GeoDB vertical (`Music`, `Books`, `Film`, `Cities`, `Science`, `Companies`, `Sports`, etc.) 1-to-1 into local SQLite, audit all **7 Geo-wide defect patterns**, compile zero-mint `geo-graph-edit/v1` repair bundles (1 per space), publish the vertical's Notion Running Changelog + Before & After Demo Brief, and propose branches via `geo-relay`.

> **Target stack:** `https://browser.geobrowser.io` (`/app/*`, `/spaces/*`, `/tables/spaces/*?store=fast`) + `https://relay.geobrowser.io/v1/mcp`. Not for legacy `api-testnet.geobrowser.io` GRC-20 scripts.
> **Portable zero-dependency kit:** All bundled scripts use only Python's standard library (`sqlite3` + `urllib`) and work identically in Claude Code, Cursor, Codex, or Hermes. Keep each vertical in its own clean working folder (`./mirrors/`, `./staged_edits/`, `./reports/`), never mixed into another vertical's directory.

## Bundled Scripts (Run Instead of Rewriting Boilerplate)

Located inside `<skill_dir>/scripts/` (relative to this `SKILL.md`):

0. **`scripts/extract_app_blueprint.py`** — 1-command UI blueprint & vocabulary extractor (no auth token needed; fetches `https://browser.geobrowser.io/app/<slug>` -> `/runtime-<hash>.js` directly):
   - `python3 <skill_dir>/scripts/extract_app_blueprint.py <slug>` (e.g. `music`, `sports`, `books`, `cities`)
1. **`scripts/audit_geodb_native.py`** *(PRIMARY — zero local SQLite DB required!)* — Runs all 7 Geo defect checks natively against Geo Relay's ISO GQL (`query_gql`) + `get_space_schema` in ~3–10s with `0 MB` disk. Explicitly prints `[413_scratch=N]` if any massive/polluted space exceeds Relay's scratch cap:
   - `python3 <skill_dir>/scripts/audit_geodb_native.py --space "<Space Name or 32-hex>"`
2. **`scripts/mirror_geodb_domain.py` + `scripts/audit_geodb_mirror.py`** *(OPTIONAL FALLBACK — use only when a space flags `[413_scratch]`, for deep cross-space Split ID joins, or when running without a Relay token)*:
   - Browse spaces: `python3 <skill_dir>/scripts/mirror_geodb_domain.py --list "<keyword>"`
   - Mirror full subtree + associated dataset space(s):
     `python3 <skill_dir>/scripts/mirror_geodb_domain.py --space "<Space Name or 32-hex>" [--extra-space "<Dataset Space>"] --out ./mirrors/<slug>_mirror.db`
   - Reconcile & scan locally: `python3 <skill_dir>/scripts/audit_geodb_mirror.py ./mirrors/<slug>_mirror.db`
3. **`scripts/push_staged_bundle.py`** — Write-gate preflight, local QA (`0` mints, pinned `f.geobrowser.io` media, no QID/hex leaks), chunked `apply_edit` (`<=500` removals/call), `validate_branch`, and `propose_changes`:
   - Preflight: `python3 <skill_dir>/scripts/push_staged_bundle.py --preflight`
   - Local QA only: `python3 <skill_dir>/scripts/push_staged_bundle.py --qa-only <bundle.json>`
   - Branch & propose: `python3 <skill_dir>/scripts/push_staged_bundle.py <bundle.json> [--propose] [--bounty-id <32-hex>]`

---

## End-to-End 5-Step Operating Procedure

### Step 1 — Preflight Auth & Map the Frontend Blueprint

1. **Check Relay connection & write gate first:** Run `python3 <skill_dir>/scripts/push_staged_bundle.py --preflight` (and `mcp__geo_relay__whoami` if an MCP connector is attached).
   - Public spaces never take direct writes; all changes go through `fork_branch` -> `apply_edit` -> `validate_branch` -> `propose_changes`.
   - If the token is missing/revoked (`401`) or `apply_edit` returns `{"error": "forbidden_action", "field": "identity_link"}`, **do not** spam `/connect` codes or rewrite mirror scripts — `scripts/mirror_geodb_domain.py` automatically mirrors via Geo's public Fast Store with **zero token required**, so continue seamlessly through Steps 2–5 and pre-stage QA-clean bundles (`references/relay-auth-and-bounties.md`). Note: trust `PREFLIGHT WRITE GATE: UNLOCKED!` as authoritative (Relay accepts `onchainSession.personalSpaceId` even when `/v1/auth/session.person` is `null`).
   - **Terse status reporting:** Whenever reporting auth, preflight, or upstream blocker checks to the user, format strictly as short 1-line bullets under `What Worked` / `What's New` / `What the Blocker Still Is` — avoid multi-paragraph explanations.
2. **Extract the UI app blueprint in 1 command:** Run `python3 <skill_dir>/scripts/extract_app_blueprint.py <slug>` (note: always fetch `/app/<slug>`, never root `/`, which serves Next.js marketing chunks rather than `/runtime-<hash>.js`). Inspect `scopes`, `data.spaces`, tab `source` `@Type` queries, `where` filters, `order` sort properties, and `controls` filter pills.
   - Distinguish UI `scope.label` shortcuts from the underlying space ontology before proposing new spaces.
   - Check whether `runtime-<hash>.js` has a clean production `gatewayOrigin` (a dev deploy hardcoding `http://127.0.0.1:8788` breaks browser fetches even when `/tables/spaces/*` and `/plan/frame` are healthy).
   - Separate **Track A (Graph Repairs via Relay CRs)** from **Track B (Frontend App Blueprint Changes)**.

### Step 2 — Mirror the Space Tree 1-to-1 Into Local SQLite

Run `scripts/mirror_geodb_domain.py --space "<Target>"` (adding `--extra-space` for any sibling `Datasets` spaces powering that vertical):

- **Why 1-to-1 lossless:** Stores raw GeoDB triples in `spaces` (`parent_id` + `head_seq`), `statements` (`(space_id, statement_id)` PK), `entity_types` (`(space_id, statement_id)` PK), and cross-space `backlinks`, alongside the derived `entities` read view (`references/geodb-mirror-and-schema.md` §1).
- **Completeness check:** Query `space_types` (`reported_count` vs `mirrored_count`) so 100% of curated spaces and structural types are mirrored, with `is_capped = 1` set transparently only on `>3,000`-row feed tails.

### Step 3 — Audit All 7 Core-Team-Blessed Defect Patterns

Run `scripts/audit_geodb_mirror.py <slug>_mirror.db` and follow up with targeted SQL queries across all **7 Geo-wide repair categories** (always keep `Duplicate Entities` separate from `Broken Descriptions`):

1. **Mis-Nested / Off-Space Entities:** Off-domain dumps from legacy space renames, leaf items stranded in the root umbrella, or coordinate-complete venues trapped in a sibling space while maps elsewhere sit empty.
2. **Wrong or Near-Miss Entity Types:** Compare `entity_types` in every subspace against the app blueprint's exact `@Type` UUIDs — catch generic/template leaks (`Person` instead of `Writer`/`Musician`/`Athlete`, `Scientist`, `Tournament` on leagues/venues/awards, singular `Sport League` vs `Sports League`, raw 32-hex types, and doubled `Types` edges). Re-type in place rather than deleting valid domain entities.
3. **Duplicate Entities:** Retract `0`-backlink duplicate stubs (checking **both** the child space and the parent umbrella space when `All` rolls up `subspaces: true`), while preserving intentional non-colliding catalog lattices (`[keep]`).
4. **Broken / Corrupted Descriptions** *(corrupted/wrong text ONLY — never flag blank/missing descriptions here, since missing bios are enrichment, not broken data)*: Fix `.split('. ')` abbreviation cutoffs (`" No."`, `" St."`, `" Jr."`, `" Dr."`, `" vol."`), `"may refer to:"` disambiguations, `"is a <Language> given name"` mononym collisions, wrong homonym scrapes, raw/URL-encoded wiki banners (`[[`, `%5B%5B`, `]];`), and synthetic `"Iconic ..."` placeholders.
5. **Missing Relation, Coordinate & Media Wiring:** Fill blank `Country` (normalizing historical states like `Kingdom of Italy` -> `Italy`), domain grouping edges (`League`/`Genre`/etc.), missing WGS84 `Coordinates` (`{"lat": ..., "lon": ...}`) on venues/places, and missing `Image`/`Logo` links by harvesting existing `https://f.geobrowser.io/<64-hex>` URLs via **exact** `entity_id`, `wikidata_id`, or full-name + matching `Type` (never substring matches).
6. **Split IDs Between Curated Spaces & `Datasets` Spaces:** `LEFT JOIN` curated hubs against `Datasets` spaces on `entity_id`, `wikidata_id`, and `LOWER(name)`. Always keep the **backlink-bearing UUID** (`backlink_count > 0`), transfer curated bios/media/coordinates onto it, and retract the `0`-backlink duplicate (`minted_new == 0`).
7. **Hardcoded Placeholder & Skewed `Wikipedia Views` (Sort Order):** Detect repeated exact-integer view constants (`GROUP BY space_id, wikipedia_views HAVING COUNT(*) >= 3`), `NULL` views on marquee entities, and bare-name homonym pageview collisions (`wikidata_id IS NULL`). Fix deterministically by wiring the disambiguated `Wikipedia` URL (`8f5266df11e34c89a0a7b42aecf2bb9c`) and summing 12 monthly buckets from Wikimedia's public REST API (`https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/<Article_Title>/monthly/<YYYYMMDD00>/<YYYYMMDD00>`).

### Step 4 — Compile & QA 1 Bundle Per Space (`minted_new == 0`)

1. Write standalone `geo-graph-edit/v1` JSON bundles to `./staged_edits/` (`01_<subspace>.json`, `02_<subspace>.json`, ... — **1 bundle = 1 `targetSpaceId` = 1 Branch/CR**).
2. Assert **0 errors** via `scripts/push_staged_bundle.py --qa-only <bundle.json>` on every bundle (`minted_new == 0`, all media pinned on `f.geobrowser.io/<64-hex>`, zero protected system properties `24e759ec…`/`e8b1750f…`/`a6481869…`, `<=280`-char `bountyPrompt`).
3. Populate destination spaces *before* retracting moved entities from polluted source spaces. When `apply_edit` is unlocked and approved by the user, push via `scripts/push_staged_bundle.py <bundle.json> --propose`.

### Step 5 — Publish Local Markdown/HTML Deliverables (+ Optional Notion Hub Page)

Always write local Markdown + HTML deliverables into `./reports/` (`./reports/<slug>_running_changelog.md` + `./reports/<slug>_7_repair_patterns.md` + `./reports/<slug>_7_repair_patterns.html`). If Notion is connected and requested, load `skill_view(name="notion-operations")` (if installed) and publish under the user's dedicated vertical Notion page (creating a dedicated top-level `<Domain> Space — GeoDB Mirror & Curation` hub page rather than mixing into another vertical's page; verify every Notion write via `get_block_children`):

1. **Terse Running Changelog + Raw Bundle Subpages (`Geo <Domain> Repair — Running Changelog`):**
   - Terse Git-style `### <NN> · <Space> — \`<bundle.json>\`` sections with single-clause tagged bullets (`[add]`, `[del]`, `[move]`, `[type]`, `[fix]`, `[wire]`, `[dedupe]`, `[keep]`) — zero paragraphs, zero raw 32-hex dumps; wrap filenames and `<word>.<tld>` names in backticks.
   - Create **1 child subpage per bundle** holding (a) Exact Entity Changes table, (b) Exact Statement Removals table, and (c) complete `geo-graph-edit/v1` `json` code block(s) (`<140 KB` per chunk if `>380 KB`), then hyperlink each parent `heading_3` in place via `PATCH /v1/blocks/{heading_id}` (never `replace_content` on a parent holding `child_page` blocks; use backticks `` `...` `` instead of HTML `<code>`/`<b>` inside Notion table cells).
2. **Core-Team Before & After Demo Brief (`Geo <Domain> — 7 Graph Repair Patterns (Before & After)`):**
   - Render **7 separate, uniform 5-column single-entity demo tables** (`Entity | Now | Action | After | Live Broken Entity`) — never combine distinct defect types (keep `Duplicate Entities` separate from `Broken Descriptions`, and put wiring/split-ID/views patterns in the exact same 5-column table format rather than prose bullets):
     1. `1 · Mis-Nested Entities` (`Action: Move`)
     2. `2 · Wrong Entity Types` (`Action: Re-type`)
     3. `3 · Duplicate Entities` (`Action: Delete stub`, multiple duplicate pairs with `[Entity 1](…) · [Stub 2](…)` links)
     4. `4 · Broken Descriptions` (`Action: Edit bio`, multiple distinct text-corruption flavors: wrong homonym, period truncation, `"may refer to:"`, raw wiki markup, mononym `"given name"`)
     5. `5 · Missing Relation, Coordinate & Image Wiring` (`Action: Wire fields` / `Wire GPS` / `Wire image` / `Fix target`)
     6. `6 · Split IDs Across Curated & Dataset Spaces` (`Action: Reconcile ID`, with `[Curated](…) · [Dataset](…)` links)
     7. `7 · Hardcoded Placeholder Wikipedia Views` (`Action: Fix views` — always pick **visceral repeated exact-integer batch placeholder constants** shared across multiple entities rather than single-entity homonym pageview counts, which look like minor staleness without prose explanation)
   - Each row is **one DB-verified entity**, `Now` and `After` hold only structured field tags (zero prose sentences or `->` arrows inside cells), and **Bottom (`Visual Overview`)** embeds a matching `#0b0e14` dark-card PNG rendered & framed evenly (`16 px` `#0b0e14` border) and uploaded natively via `/v1/file_uploads`.

---

## Reference Files

- `references/geodb-mirror-and-schema.md` — SQLite mirror DDL, canonical 32-hex property/type IDs, `geo-graph-edit/v1` payload shapes, and `f.geobrowser.io` media pinning.
- `references/relay-auth-and-bounties.md` — `identity_link` / `/v1/auth/session` diagnostics, RFC 8628 `/device/exchange` approval, and `+ Request data` / `bountyId` mechanics.
