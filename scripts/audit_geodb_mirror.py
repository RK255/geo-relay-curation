#!/usr/bin/env python3
"""
Deterministic 7-Pattern SQL Audit Scanner for any GeoDB SQLite Mirror (`*_mirror.db`).

Scans across all 7 Geo-wide graph repair categories:
  1. Mis-Nested / Space Census (+ suspicious generic leaks)
  2. Wrong / Doubled / Raw-Hex Entity Types
  3. Duplicate Entities (distinct UUIDs sharing normalized Name in the same space, with backlinks)
  4. Broken / Corrupted / Missing Descriptions (period-abbreviation cutoffs, disambiguations, wiki markup)
  5. Missing Relation, Coordinate & Media Wiring (Image, Country, historical Country drift, missing GPS coords)
  6. Split IDs Across Spaces / Datasets (same Name or Wikidata ID split across distinct UUIDs)
  7. Hardcoded Placeholder & Skewed Wikipedia Views (repeated constants >=3x, NULL-view rates, top homonym outliers)

Usage:
  python3 audit_geodb_mirror.py ./mirrors/music_mirror.db
"""

import os
import re
import sqlite3
import sys


ABBREV_ENDINGS = (" No.", " St.", " Jr.", " Sr.", " Dr.", " Mr.", " Mrs.", " Ms.", " Prof.", " U.S.", " ft.", " vol.", " op.", " ca.", " vs.", " Co.")
PLACE_TYPE_KEYWORDS = ("venue", "stadium", "arena", "restaurant", "museum", "hotel", "cafe", "bar", "attraction", "airport", "building", "park", "place", "circuit")


def main():
    if len(sys.argv) < 2 or not os.path.exists(sys.argv[1]):
        raise SystemExit("Usage: python3 audit_geodb_mirror.py <path_to_mirror.db>")

    db_path = sys.argv[1]
    conn = sqlite3.connect(db_path)
    print(f"=== GEODB 7-PATTERN AUDIT: {db_path} ===\n")

    # 0. Mirror Completeness Reconciliation (reported_count vs mirrored_count)
    print("## 0. Mirror Completeness Reconciliation (reported_count vs mirrored_count)")
    rec_rows = conn.execute("""
        SELECT s.name, st.type_name, st.reported_count, st.mirrored_count, st.is_capped
        FROM space_types st JOIN spaces s ON s.space_id = st.space_id
        ORDER BY st.is_capped ASC, ABS(COALESCE(st.reported_count,0) - COALESCE(st.mirrored_count,0)) DESC
    """).fetchall()
    uncapped = [r for r in rec_rows if not r[4]]
    capped = [r for r in rec_rows if r[4]]
    exact = [r for r in uncapped if r[2] == r[3]]
    mismatches = [r for r in uncapped if r[2] != r[3]]
    print(f"  Uncapped (space, type) pairs: {len(uncapped)} | exact match: {len(exact)} | diffs: {len(mismatches)} | intentionally capped tail tables: {len(capped)}")
    for sname, tname, rep, mir, _ in mismatches[:10]:
        print(f"    [diff] {sname:30s} | {tname:24s} | reported={rep} vs mirrored={mir}")
    for sname, tname, rep, mir, _ in capped[:6]:
        print(f"    [capped] {sname:28s} | {tname:24s} | reported={rep} (sampled {mir})")
    print()

    # 1 & 2. Space Census + Wrong / Doubled / Raw-Hex Entity Types
    print("## 1 & 2. Space Inventory + Entity Type Hygiene (Wrong / Generic / Doubled / Raw-Hex Types)")
    for sid, sname, tier, hseq in conn.execute("SELECT space_id, name, tier, head_seq FROM spaces ORDER BY tier, name"):
        ecnt = conn.execute("SELECT COUNT(*) FROM entities WHERE space_id=?", (sid,)).fetchone()[0]
        trows = conn.execute(
            "SELECT type_name, COUNT(DISTINCT entity_id), COUNT(*) FROM entity_types WHERE space_id=? GROUP BY type_name ORDER BY COUNT(DISTINCT entity_id) DESC",
            (sid,),
        ).fetchall()
        t_summary = ", ".join(
            f"{tn}:{u}" + (f"(dup_edges={tot})" if tot > u else "")
            for tn, u, tot in trows[:8]
        )
        print(f"  [{tier:11s}] {sname:34s} ({sid[:8]}.. head={hseq}) | entities={ecnt:,} | {t_summary}")

    hex_types = conn.execute(
        "SELECT s.name, et.type_id, COUNT(DISTINCT et.entity_id) FROM entity_types et JOIN spaces s ON s.space_id=et.space_id WHERE et.type_name GLOB '[0-9a-f][0-9a-f][0-9a-f][0-9a-f]*' GROUP BY s.name, et.type_id"
    ).fetchall()
    if hex_types:
        print("  [!] Unnamed raw-hex Types:", hex_types[:10])

    # 3. Duplicate Entities (Same Space, Same Lowercase Name, Distinct UUIDs)
    print("\n## 3. Duplicate Entities (Same Space + Name, Distinct UUIDs)")
    dups = conn.execute("""
        SELECT s.name, LOWER(TRIM(e.name)) AS nm, COUNT(*) AS cnt,
               GROUP_CONCAT(substr(e.entity_id,1,8) || '(bl=' || e.backlink_count || ',img=' || (e.image_url IS NOT NULL) || ')', ', ')
        FROM entities e JOIN spaces s ON s.space_id=e.space_id
        WHERE e.name IS NOT NULL AND TRIM(e.name) != ''
        GROUP BY e.space_id, LOWER(TRIM(e.name))
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC, s.name, nm
        LIMIT 25
    """).fetchall()
    print(f"  Sample duplicate groups shown: {len(dups)}")
    for sname, nm, cnt, detail in dups[:15]:
        print(f"    {sname:28s} | {nm:30s} (x{cnt}) -> {detail}")

    # 4. Broken / Corrupted / Missing Descriptions
    print("\n## 4. Broken Descriptions (Blank, Period-Truncated, Disambiguation, Wiki Markup)")
    blank_bios = conn.execute("SELECT COUNT(*) FROM entities WHERE description IS NULL OR TRIM(description)=''").fetchone()[0]
    total_ents = conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
    print(f"  Blank descriptions: {blank_bios:,} / {total_ents:,}")

    trunc_hits, disambig_hits, markup_hits, stub_hits = [], [], [], []
    for sname, eid, nm, desc in conn.execute(
        "SELECT s.name, e.entity_id, e.name, e.description FROM entities e JOIN spaces s ON s.space_id=e.space_id WHERE e.description IS NOT NULL"
    ):
        d = desc.strip()
        if d.endswith(ABBREV_ENDINGS):
            trunc_hits.append((sname, nm, d[-55:]))
        if "may refer to:" in d.lower() or (" is a " in d.lower() and "given name" in d.lower()):
            disambig_hits.append((sname, nm, d[:75]))
        if "[[" in d or "%5B%5B" in d or "]];" in d:
            markup_hits.append((sname, nm, d[:75]))
        if re.match(r"^Iconic .+ \(.+\)\.$", d):
            stub_hits.append((sname, nm, d))

    print(f"  Period-abbreviation cutoffs: {len(trunc_hits)} | Disambiguation/given-name: {len(disambig_hits)} | Raw wiki/IPA markup: {len(markup_hits)} | Synthetic placeholders: {len(stub_hits)}")
    for label, arr in [("Truncated", trunc_hits), ("Disambig", disambig_hits), ("Markup", markup_hits), ("Placeholder", stub_hits)]:
        for sname, nm, snip in arr[:5]:
            print(f"    [{label:11s}] {sname:22s} | {str(nm):26s} | {snip}")

    # 5. Missing Relation, Coordinate & Media Wiring
    print("\n## 5. Missing Relation, Coordinate & Media Wiring")
    for sid, sname in conn.execute("SELECT space_id, name FROM spaces ORDER BY name"):
        tot, no_img, no_ctry, null_views = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN image_url IS NULL AND logo_url IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN country_id IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN wikipedia_views IS NULL THEN 1 ELSE 0 END) FROM entities WHERE space_id=?",
            (sid,),
        ).fetchone()
        if tot == 0:
            continue
        place_tot, place_nocoord = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN coordinates IS NULL OR coordinates='' THEN 1 ELSE 0 END) FROM entities WHERE space_id=? AND ("
            + " OR ".join(f"LOWER(primary_types) LIKE '%{kw}%'" for kw in PLACE_TYPE_KEYWORDS)
            + ")",
            (sid,),
        ).fetchone()
        coord_note = f" | place_missing_gps={place_nocoord or 0}/{place_tot}" if place_tot else ""
        print(f"  {sname:34s}: total={tot:5d} | missing_media={no_img or 0:5d} | missing_country={no_ctry or 0:5d} | null_views={null_views or 0:5d}{coord_note}")

    countries = conn.execute(
        "SELECT country_name, COUNT(*) FROM entities WHERE country_name IS NOT NULL GROUP BY country_name ORDER BY COUNT(*) DESC LIMIT 25"
    ).fetchall()
    print("  Top Country targets (check for historical/defunct state drift):", countries[:15])

    # 6. Split IDs Across Spaces (Same Name or Wikidata ID, Different Entity UUIDs)
    print("\n## 6. Split IDs Across Curated & Dataset Spaces")
    splits = conn.execute("""
        SELECT LOWER(TRIM(e.name)) AS nm, COUNT(DISTINCT e.entity_id) AS uids,
               GROUP_CONCAT(s.name || ':' || substr(e.entity_id,1,8) || '(bl=' || e.backlink_count || ')', ' | ')
        FROM entities e JOIN spaces s ON s.space_id=e.space_id
        WHERE e.name IS NOT NULL AND TRIM(e.name) != '' AND COALESCE(e.primary_types, '') != 'Space'
        GROUP BY LOWER(TRIM(e.name))
        HAVING COUNT(DISTINCT e.entity_id) > 1 AND COUNT(DISTINCT e.space_id) > 1
        ORDER BY MAX(e.backlink_count) DESC, uids DESC
        LIMIT 15
    """).fetchall()
    for nm, uids, detail in splits:
        print(f"  {nm:30s} ({uids} UUIDs) -> {detail[:130]}")

    # 7. Hardcoded Placeholder & Skewed Wikipedia Views
    print("\n## 7. Hardcoded Placeholder & Skewed Wikipedia Views (>=3 Identical Rows & Top Outliers)")
    constants = conn.execute("""
        SELECT s.name, e.wikipedia_views, COUNT(*) AS cnt, GROUP_CONCAT(e.name, ', ')
        FROM entities e JOIN spaces s ON s.space_id=e.space_id
        WHERE e.wikipedia_views IS NOT NULL AND e.wikipedia_views > 0
        GROUP BY e.space_id, e.wikipedia_views
        HAVING COUNT(*) >= 3
        ORDER BY cnt DESC
        LIMIT 15
    """).fetchall()
    for sname, vw, cnt, ex in constants:
        print(f"  [placeholder] {sname:24s} | views={vw:10,d} | count={cnt:4d} | examples={str(ex)[:90]}")
    top_views = conn.execute("""
        SELECT s.name, e.name, e.primary_types, e.wikipedia_views
        FROM entities e JOIN spaces s ON s.space_id=e.space_id
        WHERE e.wikipedia_views IS NOT NULL
        ORDER BY e.wikipedia_views DESC LIMIT 12
    """).fetchall()
    for sname, nm, ptypes, vw in top_views:
        print(f"    top_views: {sname:24s} | {str(nm):26s} | {str(ptypes):22s} | views={vw:,}")


if __name__ == "__main__":
    main()
