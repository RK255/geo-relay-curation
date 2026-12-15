# GeoDB Local SQLite Mirror Schema & Canonical IDs

## 1. Recommended SQLite Schema (`*_mirror.db`)

Store both normalized `statements` / `entity_types` / `backlinks` tables and denormalized UI columns on `entities` so cross-space completeness scorecards run without 8-way self-joins:

```sql
CREATE TABLE spaces (
    space_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    parent_id TEXT,
    tier TEXT NOT NULL,        -- 'umbrella' | 'curated_hub' | 'sub_space' | 'feed_root' | 'dataset'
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
    sport_id TEXT,
    sport_name TEXT,
    league_id TEXT,
    league_name TEXT,
    country_id TEXT,
    country_name TEXT,
    home_venue_id TEXT,
    home_venue_name TEXT,
    plays_for_id TEXT,
    plays_for_name TEXT,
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
    op TEXT NOT NULL,          -- 'set' | 'unset' | 'create_entity' | 'delete_statement'
    property_id TEXT,
    property_name TEXT,
    value_type TEXT,
    new_value TEXT,
    statement_id_to_remove TEXT,
    rationale TEXT,
    status TEXT DEFAULT 'staged',
    created_at TEXT NOT NULL
);
```

## 2. Canonical GeoDB System & Domain Property IDs (`browser.geobrowser.io` Vocabulary)

`fetch_entities_batch` often returns `propertyName: null` on system properties — always resolve against this table during ingestion:

| Vocabulary Alias | Name | 32-hex ID | Value Type |
|---|---|---|---|
| `X.NAME` | `Name` | `a126ca530c8e48d5b88882c734c38935` | `Text` |
| `X.DESCRIPTION` | `Description` | `9b1f76ff9711404c861e59dc3fa7d037` | `Text` |
| `X.TYPES` | `Types` | `8f151ba4de204e3c9cb499ddf96f48f1` | `Reference` |
| *(system)* | `Embedding` | `24e759ec32cf4e728fd8b7e4612a7b75` | `Embedding` *(skip blob)* |
| `X.IMAGE` | `Image` | `3014f454aedc410aa116f29fa6da6eeb` | `Text` |
| `X.IMAGE_URL` | `Image URL` | `8a743832c0944a62b6650c3cc2f9c7bc` | `Text` |
| `X.LOGO` | `Logo` | `e1acdf1a931e469c9727094af7fdf177` | `Text` |
| `X.AVATAR` | `Avatar` | `1155befffad549b7a2e0da4777b8792c` | `Reference` |
| `X.COVER` | `Cover` | `5af9706643624415bdd852060c412657` | `Reference` |
| `X.COVER_ALT` | `Cover Image` | `34f535072e6b42c5a84443981a77cfa2` | `Reference` |
| `@wikipediaViews` | `Wikipedia views (12m)` | `b42138d068d74bd7ad166f3a0b728076` | `Integer` |
| `@wikidataId` | `Wikidata ID` | `a6481869674e4fa6ae5b0fc4574ca90c` | `Text` |
| `@wikipedia` | `Wikipedia` | `8f5266df11e34c89a0a7b42aecf2bb9c` | `Text` |
| `@officialWebsite` | `Official website` | `eed38e74e67946bf8a42ea3e4f8fb5fb` | `Text` |
| `@country` | `Country` | `6d8cd471f7af415f941118b1ef106434` | `Reference` |
| `@locatedIn` | `Located in` | `424a695b97af4f65a603080efab4be90` | `Reference` |
| `@location` | `Location` | `064aaf5bff6b4ca0bc9bc7111344f02c` | `Reference` |
| `@coordinates` | `Coordinates` | `e6dca3cf37e64f05bfc678362d32e816` | `Point` (WGS84) |
| `@capacity` | `Capacity` | `8957203d32314b7481a526f145f198b6` | `Integer` |
| `@foundedAt` / `@inception` | `Inception` | `4d3b244baef04d7fa3113fef57f369c3` | `Date` |
| `@sport` | `Sport` | `7436f68e6d0448ebb530e74b71bb3b44` | `Reference` |
| `@league` | `League` | `87757624ba084a7db7805b1e3bad6751` | `Reference` |
| `@playsFor` | `Plays for` | `75b7b59da72c4d1ab98277b85adac393` | `Reference` |
| `@position` | `Position` | `4db035c5df424b7d8dd8d2020ae18040` | `Text` |
| `@homeVenue` | `Home venue` | `350621837d1b4dc194f4434100856491` | `Reference` |
| `@homeTeam` | `Home team` | `4cc1b15e311f49d88349a2b785dcbb1f` | `Reference` |
| `@awayTeam` | `Away team` | `05c6b21be17e483891e7e9d8a9abd700` | `Reference` |
| `@homeScore` | `Home score` | `79d422d9a8de4604881c1d205f0d6ea1` | `Integer` |
| `@awayScore` | `Away score` | `3e36c289ad3f4c1b8c442f215a102cee` | `Integer` |
| `@winner` | `Winner` | `d59f3dc032a947f0a304627cb206ea1c` | `Reference` |
| `@f1Winner` | `F1 Winner` | `68e80f23b8854503bb107f3f73d67180` | `Reference` |
| `@winningConstructor` | `Winning constructor` | `6b5df9cb528941d5a96ee868ba83f5bf` | `Reference` |
| `@playedAt` | `Played at` | `dda7d2b2908f487fadd9afa3cf8708fa` | `Reference` |
| `@circuit` | `Circuit` | `4d078c2aa778431db62aefd28fd098ab` | `Reference` |
| `@pointInTime` | `Point in time` | `bb66398215884e5f9716397a6787bf09` | `Date` |
| `@season` | `Season` | `826544c69d7c4263b870a821129290ea` | `Integer` |
| `@stageFormat` | `Stage / Format` | `a5256d7a826b4491919e8af0d6a8c326` | `Text` |
| *(Sports)* | `Team code` | `01b6fffb4af8410da73611e573659cf5` | `Text` |
| *(Sports)* | `Year` *(founded)* | `d3aad9f6c54f43e0a5d357d47914cc7a` | `Integer` |
| *(Sports)* | `Division` | `8033cb3b2fb4457d913ab54bb082d0cd` | `Reference` |
| *(system)* | `Origin / Parent Space` *(inline `null` name on stubs)* | `e8b1750fcde84d8f91fb0c0ee8bf5965` | `Reference` |

## 3. Common Domain Type IDs

| Vocabulary Alias | Name | 32-hex ID |
|---|---|---|
| `@Athlete` | `Athlete` | `15a50b23a3564df6bbff5c6f1ef473a4` |
| `@SportsTeam` | `Sports Team` | `d18524d00db9401f9a6ce78d06709c50` |
| `@SportsLeague` | `Sports League` | `87e6a1d4fd924169be72ffc8ff923553` |
| `@SportsVenue` | `Sports Venue` | `63d696b617db49c3812140a39c49ba66` |
| `@SportsMatch` | `Sports Match` | `754e5c6a702844a38bba770e7dc04382` |
| `@Tournament` | `Tournament` | `2cd034c96d2d4591b689ce623e12105f` |
| `@Circuit` | `Circuit` | `3e710c20d1c04e09b7bc34b8920bc41c` |
| *(Sports)* | `Sport` | `1be7342dde854c0c85fc440638ec7d61` |
| *(Sports)* | `Sports Award` | `d062e396d92a470d9b7740118494bae1` |
| `X.PERSON_TYPE` | `Person` | `7ed45f2bc48b419e8e4664d5ff680b0d` |
| *(non-sports template leak)* | `Scientist` *(often mis-applied to athletes)* | `270419667326405782885454d02ad7b6` |
| *(singular typo type)* | `Sport League` *(invisible to `@SportsLeague` UI tabs!)* | `ad2dd979519a40af9f4341ac88adebdf` |
| `@Building` | `Building` | `467be16c911f4efd9526505895a6c172` |
| *(Places)* | `Place` | `783bc688e65f4e54b67fa5643d78345e` |

## 4. `geo-graph-edit/v1` Declarative Edit & Media Pinning Reference

`apply_edit(branchId, edit, key)` accepts readable Type/Property names or 32-hex IDs. Multiple `apply_edit` calls accumulate onto the same open draft `branchId` before `save_branch` or `propose_changes`.

### Media Pinning (`f.geobrowser.io`)
`validate_branch` rejects raw third-party/Wikimedia image URLs and `data:` URIs. Before referencing a new image or logo:
- **Direct upload (<= 10 MiB):** `POST https://relay.geobrowser.io/v1/media/upload` with `Authorization: Bearer <token>`, `Content-Type: <mime>`, and raw image bytes → returns `https://f.geobrowser.io/<64-hex-blake3>`.
- **Large files (> 10 MiB up to 100 MiB):** Compute BLAKE3-256 hex + byte size, call MCP `presign_media(blake3, size, contentType)`, `PUT` raw bytes to the returned R2 URL, then reference `https://f.geobrowser.io/<blake3>`.

### `apply_edit` Payload Shapes (`geo-graph-edit/v1`)
Relay's canonical `join.txt` map-keyed `"format": "geo-graph-edit/v1"` shape (use `{"format": "geo-graph-edit/v1", "entities": {}}` for zero-op write-readiness probes):
```json
{
  "format": "geo-graph-edit/v1",
  "entities": {
    "$new_item": {
      "types": ["Sports Venue"],
      "name": "Silverstone Circuit",
      "description": "Motor racing circuit in Northamptonshire, England that hosts the British Grand Prix.",
      "statements": [
        { "property": "Coordinates", "value": { "lat": 52.0786, "lon": -1.0169 }, "valueType": "point" },
        { "property": "Country", "target": "985caf4bc8e94ca1b5f97e5c558e7421" }
      ]
    },
    "<32-hex existing EntityId>": {
      "statements": [
        { "property": "<Property name or 32-hex ID>", "remove": true }
      ]
    }
  }
}
```
Batch array `"schema": "geo-graph-edit/v1"` variant with explicit statement-ID retractions:
```json
{
  "schema": "geo-graph-edit/v1",
  "name": "Concise human-readable edit summary",
  "when": { "expectedHead": 0 },
  "entities": [
    {
      "id": "existing_32hex_entity_id",
      "types": ["Sports Team"],
      "set": {
        "Name": "Jordan Grand Prix",
        "Description": "Irish Formula One constructor founded by Eddie Jordan that competed from 1991 to 2005.",
        "Sport": { "ref": "32hex_sport_entity_id" },
        "Country": { "ref": "32hex_country_entity_id" },
        "Logo": "https://f.geobrowser.io/<64-hex-blake3>"
      },
      "unset": ["Property Name Or 32hex To Clear"]
    },
    {
      "ref": "$new_local_entity",
      "types": ["Sports Venue"],
      "set": {
        "Name": "Silverstone Circuit",
        "Description": "Motor racing circuit in Northamptonshire, England that hosts the British Grand Prix.",
        "Coordinates": { "lat": 52.0786, "lon": -1.0169 }
      }
    }
  ],
  "statements": [
    {
      "id": "existing_32hex_statement_id",
      "remove": true
    }
  ]
}
```
- **Exact `geo-graph-edit/v1` key names & value shapes (`join.txt`):**
  - Use `"id"` on `entities[]` for existing 32-hex entity IDs and `"ref": "$..."` for newly minted local entities; inside `statements[]`, pass the statement ID under `"id"` (`{"id": "<statementId>", "remove": true}`), **not** `"statementId"`.
  - Pass `Point` (`Coordinates` `e6dca3cf37e64f05bfc678362d32e816`) values as `{"lat": <float>, "lon": <float>}` (exact keys `"lat"` and `"lon"`), reference values as `{"ref": "<32-hex>"}`, and `Integer` values as JSON numbers.
- **Exclude system-managed properties from bulk user edits & chunk large removals:** Do not write or retract system-managed statements (`Embedding` `24e759ec32cf4e728fd8b7e4612a7b75`, `Origin / Parent Space` `e8b1750fcde84d8f91fb0c0ee8bf5965`, `Wikidata ID` `a6481869674e4fa6ae5b0fc4574ca90c`) in standard user retraction batches; retract user-authored statements (`Name`, `Description`, `Types`, `Image`, domain relations) and split large `statements` removal arrays into `<=500`-item `apply_edit` chunks on the same `branchId`.
- **Quality gates enforced by `validate_branch`:** Every touched entity needs `Name` + non-trivial `Description` + at least one Type (`8f151ba4de204e3c9cb499ddf96f48f1`); never leak raw Wikidata QIDs (`Q12345`), hex UUIDs, or placeholder strings (`TODO`, `TBD`) into `Name` or `Description`.
- **Change Request status filter note:** `list_proposals` supports `status: "open"` or `"closed"` (passing `"accepted"`, `"merged"`, or `"pending"` errors or returns empty); inspect `get_change_request(crId)` for `mergeable` and `behindBy` (run `rebase_branch` if `behindBy > 0` makes a branch non-mergeable).
