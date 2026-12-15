# Example Output: Geo — 7 Graph Repair Patterns (Before & After)

> Concrete Sports-vertical example showing the exact 7 defect classes detected by `scripts/audit_geodb_mirror.py` and the recommended 5-column Before & After table format (`Entity | Now | Action | After | Live Broken Entity`).

---

## 1 · Mis-Nested Entities

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **Dallas Cowboys** | Space: `Basketball` · Type: `Sports Team` | Move | Space: `American Football` · Type: `Sports Team` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/53cb3785062c40a593a46700807d7842) |
| **Premier League** | Space: `Basketball` · Type: `Sports League` | Move | Space: `Soccer` · Type: `Sports League` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/8d7d95b2336d40ffa0de5aa0aea5c22e) |
| **Lambeau Field** | Space: `Basketball` · Type: `Sports Venue` | Move | Space: `American Football` · Type: `Sports Venue` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/fa9c4c6c756c45e886940a2cb9cc471d) |

---

## 2 · Wrong Entity Types

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **National Football League** | Space: `American Football` · Type: `Tournament` | Re-type | Space: `American Football` · Type: `Sports League` | [View in Geo](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/a91f9be2605f42f68d753ef302608fea) |
| **Arthur Ashe Stadium** | Space: `Tennis` · Type: `Tournament` | Re-type | Space: `Tennis` · Type: `Sports Venue` | [View in Geo](https://browser.geobrowser.io/spaces/c9b6e5f436f849d69bd518c45aab156f/4173a9467bfd4d36ac6ca2f0cce28ce4) |
| **Tiger Woods** | Space: `Golf` · Type: `Scientist` | Re-type | Space: `Golf` · Type: `Athlete` | [View in Geo](https://browser.geobrowser.io/spaces/277e0a4bf6604faaa4db102082c36a39/9903117249ab4f07a39d6620b7dd2b7c) |
| **Magic Johnson** | Space: `Basketball` · Type: `Sports Team` | Re-type | Space: `Basketball` · Type: `Athlete` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/24785eaf8a114a308114372f771c1c4d) |

---

## 3 · Duplicate Entities

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **Philadelphia Eagles** | `2 entities` in `American Football` | Delete stub | `1 entity` in `American Football` | [Entity 1](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/b3cf8827d3b042428624f0fb77aa054a) · [Stub 2](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/ba6fdae2b1fc4ad4baf50b45cfedbb2c) |
| **Kansas City Chiefs** | `2 entities` in `American Football` | Delete stub | `1 entity` in `American Football` | [Entity 1](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/d5dd0e1b34344c87aca5645e0ba8725f) · [Stub 2](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/b35394d504ca423c8e5ed46b63204d5b) |
| **Los Angeles Dodgers** | `2 entities` in `Baseball` | Delete stub | `1 entity` in `Baseball` | [Entity 1](https://browser.geobrowser.io/spaces/7570a0ba7552e6806e0751c2ad105754/92beaae8bc734194a3f89e785f8de45f) · [Stub 2](https://browser.geobrowser.io/spaces/7570a0ba7552e6806e0751c2ad105754/3b4229859d2142fb9e263c39271b5ef6) |
| **Denver Nuggets** | `2 entities` in `Basketball` | Delete stub | `1 entity` in `Basketball` | [Entity 1](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/2574aca160f24da6b522d9029a28e783) · [Stub 2](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/9c410a35eeb54b658d3ddec099625b10) |

---

## 4 · Broken Descriptions

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **Jordan** | Bio: `"Hashemite Kingdom of Jordan…"` | Edit bio | Bio: `"Formula One constructor (1991–2005)…"` | [View in Geo](https://browser.geobrowser.io/spaces/2fff1a949bb24a78bcb0d354ae66c8a8/3a1cb779128e48dd8e2493f15b310e74) |
| **Serena Williams** | Bio: `"…ranked as the world No."` | Edit bio | Bio: `"23-time Grand Slam singles champion…"` | [View in Geo](https://browser.geobrowser.io/spaces/c9b6e5f436f849d69bd518c45aab156f/fa6da5bed88045518a275899453d6703) |
| **Footwork** | Bio: `"Footwork may refer to: Footwork (dance)…"` | Edit bio | Bio: `"British Formula One constructor (1991–1996)…"` | [View in Geo](https://browser.geobrowser.io/spaces/2fff1a949bb24a78bcb0d354ae66c8a8/14f0770e66074d749c3a4a8f020dfe2b) |
| **World Baseball Classic** | Bio: `"%5B%5BWikipedia%3ATemplates+for+discussion…"` | Edit bio | Bio: `"International national-team baseball tournament…"` | [View in Geo](https://browser.geobrowser.io/spaces/7570a0ba7552e6806e0751c2ad105754/5a91cfdbd6924d61af782839fc42a3d2) |
| **Xavi** | Bio: `"Xavi is a Catalan given name…"` | Edit bio | Bio: `"Spanish midfielder & World Cup champion…"` | [View in Geo](https://browser.geobrowser.io/spaces/6ff4d2b0d4684a8c94615d707191b1cd/7bff2bdcab5548b8845c3644e7bf285b) |

---

## 5 · Missing Relation, Coordinate & Image Wiring

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **Serena Williams** | Country: `blank` · Sport: `blank` | Wire fields | Country: `United States` · Sport: `Tennis` | [View in Geo](https://browser.geobrowser.io/spaces/c9b6e5f436f849d69bd518c45aab156f/fa6da5bed88045518a275899453d6703) |
| **Levi's Stadium** | Coordinates: `blank` | Wire GPS | Coordinates: `37.403, -121.970` | [View in Geo](https://browser.geobrowser.io/spaces/cdfb276214f24c72ab12231ec3a0beca/0f4c8a0fc7d24f678c64a6705dca9a71) |
| **Dallas Mavericks** | Image: `blank` | Wire image | Image: `f.geobrowser.io` logo | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/f019358479cf4475b0260b5468561ad7) |
| **Juventus FC** | Country: `Kingdom of Italy` | Fix target | Country: `Italy` | [View in Geo](https://browser.geobrowser.io/spaces/6ff4d2b0d4684a8c94615d707191b1cd/674265062d5d41779dfe686d62ed9bd4) |

---

## 6 · Split IDs Across Curated & Dataset Spaces

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **New York Yankees** | `Baseball` ID (`0` links) · `Lahman` ID (`50+` seasons) | Reconcile ID | Shared `Lahman` ID (`50+` seasons linked) | [Curated](https://browser.geobrowser.io/spaces/7570a0ba7552e6806e0751c2ad105754/f478128dd5b54e1c90580461c18979d9) · [Dataset](https://browser.geobrowser.io/spaces/36a0f0a7de404520b8a370c5f4a274d2/baa6610a2e97480bbfd83f1322ce3dcd) |
| **Arsenal** | `Soccer` ID (`0` links) · `StatsBomb` ID (`50+` matches) | Reconcile ID | Shared `StatsBomb` ID (`50+` matches linked) | [Curated](https://browser.geobrowser.io/spaces/6ff4d2b0d4684a8c94615d707191b1cd/3473af00cd8241c18ada2fae8e8a00d0) · [Dataset](https://browser.geobrowser.io/spaces/eeaaffad8a3a4a05b13ef0a27b612448/995eeea6894c4711866e11473404a6d5) |
| **Mumbai Indians** | `Cricket` ID (`0` links) · `Cricsheet` ID (`50+` matches) | Reconcile ID | Shared `Cricsheet` ID (`50+` matches linked) | [Curated](https://browser.geobrowser.io/spaces/d037f9cb206044da964fcdacd9509c05/1fe4448a2a9f4a5f8b8d37c046e8b043) · [Dataset](https://browser.geobrowser.io/spaces/81ade1b764424dc59d324a57778f969e/d6d9365ce6c0433ab51b6f2fe8a30157) |

---

## 7 · Hardcoded Placeholder Wikipedia Views

| Entity | Now | Action | After | Live Broken Entity |
| :--- | :--- | :--- | :--- | :--- |
| **Charlotte Hornets** | Views: `8,200,000` *(same number on 165 teams)* | Fix views | Views: `actual 12m pageviews` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/69f4073a80254a81b2c2c54ee8b93bcd) |
| **Patrick Mahomes** | Views: `9,200,000` *(same number on 56 players)* | Fix views | Views: `actual 12m pageviews` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/5f2fa7c23ab24f639e9b7473b2a0928a) |
| **TD Garden** | Views: `8,400,000` *(same number on 52 venues)* | Fix views | Views: `actual 12m pageviews` | [View in Geo](https://browser.geobrowser.io/spaces/c4b9293da25047878ccf003999068cca/06478f31a316415da10cf53326e41549) |
| **Cowboys & Bengals** | Views: `888,750` *(same number on 5 NFL teams)* | Fix views | Views: `actual 12m pageviews` | [Cowboys](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/53cb3785062c40a593a46700807d7842) · [Bengals](https://browser.geobrowser.io/spaces/8c20414b27f240278ba49493b8aaaae6/94907eb5fab848138822cf10715f4831) |
