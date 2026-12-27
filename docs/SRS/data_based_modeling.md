# Justitia — SRS Section 9: Data-Based Modeling

> **Ground truth:** `docs/Justitia Use Cases.pdf` (20 leveled diagrams, 64 leaf use cases), `docs/Justitia User Stories.docx`, `docs/Justitia Functional and Non-Functional Requirements.docx`, and PostgreSQL migrations `001_legal_library_schema.sql`, `005_case_workspace_schema.sql`, `006_case_extraction_and_graph_schema.sql`, `010_auth_schema.sql`, `011_case_access.sql`, `012_notifications_and_usage.sql`, and `013_research_and_arguments_schema.sql`. `docs/Proposal/GR-20.pdf` is superseded and intentionally excluded.
>
> **Style parity:** Matches the *GenMorphics AI* SRS (SE 2206, Group 10), Section 9 (pages 96–119). All **24** data objects and **31** binary relationships carry exact identical names across Sections 9.2, 9.3, 9.4, and 9.5.

- **Lucidchart document (6 pages — 9.3 Relations + 9.4 Chen ER):** [Justitia — Data-Based Modeling](https://lucid.app/lucidchart/713ca521-7a25-40a2-87bb-ee1814b9b51d/edit?referringApp=other+mcp+clients)

---

## 9.1 Data Object Identification Noun List

The data-based model analyzes **302** nouns extracted from the Justitia user stories, use cases, and functional requirements (`FR-01`–`FR-75`), preserving order of appearance. `P` = Problem space (process, role value, UI concept, or deferred scope); `S` = Solution space (retained entity, attribute, or external collaborator). Six external collaborators (`Mail Service`, `Authenticator App`, `OCR`, `LLM`, `Legal Library Source`, `Backup Storage`) are marked `S` with no independent internal table.

| No. | Noun | P/S | Attributes / retained meaning |
| ---: | :--- | :---: | :--- |
| 1 | Justitia | P |  |
| 2 | User | S | Email address (9), Display name (17), User role (10), Account status (33), Password hash (19), Password changed timestamp (42), TOTP secret (21), TOTP last step (43), Recovery key hash (22), Must re-enroll 2FA flag (44), Failed login count (24), Lockout timestamp (25), Session version (29), Created timestamp (301) |
| 3 | Admin | P | Role value of User |
| 4 | Senior Advocate | P | Role value of User |
| 5 | Junior Advocate | P | Role value of User |
| 6 | Clerk | P | Role value of User |
| 7 | Public sign-up | P |  |
| 8 | Invitation | S | Invitation purpose (35), Email address (9), User role (10), Token hash (13), Expiry window (11), Invitation expiry timestamp (37), Invitation status (36), Emailed timestamp (38), Email error (39), Created timestamp (301) |
| 9 | Email address | S |  |
| 10 | User role | S |  |
| 11 | Expiry window | S |  |
| 12 | Invitation link | P |  |
| 13 | Token hash | S |  |
| 14 | Mail Service | S | External system; no independent internal table. |
| 15 | Resend | P |  |
| 16 | Revocation | P |  |
| 17 | Display name | S |  |
| 18 | Password | P | Hashed as Password hash; plaintext never stored. |
| 19 | Password hash | S |  |
| 20 | Authenticator App | S | External system; no independent internal table. |
| 21 | TOTP secret | S |  |
| 22 | Recovery key hash | S |  |
| 23 | Sign-in | P |  |
| 24 | Failed login count | S |  |
| 25 | Lockout timestamp | S |  |
| 26 | Login-reset link | P |  |
| 27 | Session | S | Session token hash (28), Session version (29), User agent (30), IP address (31), Session expiry timestamp (40), Session revoked timestamp (41), Created timestamp (301) |
| 28 | Session token hash | S |  |
| 29 | Session version | S |  |
| 30 | User agent | S |  |
| 31 | IP address | S |  |
| 32 | Device | P |  |
| 33 | Account status | S |  |
| 34 | Single sign-on | P | Deferred future work (FR-17). |
| 35 | Invitation purpose | S |  |
| 36 | Invitation status | S |  |
| 37 | Invitation expiry timestamp | S |  |
| 38 | Emailed timestamp | S |  |
| 39 | Email error | S |  |
| 40 | Session expiry timestamp | S |  |
| 41 | Session revoked timestamp | S |  |
| 42 | Password changed timestamp | S |  |
| 43 | TOTP last step | S |  |
| 44 | Must re-enroll 2FA flag | S |  |
| 45 | Permission | P | Derived from User role. |
| 46 | Role permissions table | P |  |
| 47 | System | P |  |
| 48 | Interface | P |  |
| 49 | Server | P |  |
| 50 | Case | S | Case name (51), Thana (52), District (53), Court (54), Case numbers (55), Incident date (57), FIR date (58), Charge sheet date (59), Charge framed date (60), Relevant dates (61), Charged sections (62), Jurisdiction (56), Case status (64), Case owner (63), Case data key (69), Created timestamp (301), Updated timestamp (302), Case closed timestamp (65) |
| 51 | Case name | S |  |
| 52 | Thana | S |  |
| 53 | District | S |  |
| 54 | Court | S |  |
| 55 | Case numbers | S |  |
| 56 | Jurisdiction | S |  |
| 57 | Incident date | S |  |
| 58 | FIR date | S |  |
| 59 | Charge sheet date | S |  |
| 60 | Charge framed date | S |  |
| 61 | Relevant dates | S |  |
| 62 | Charged sections | S |  |
| 63 | Case owner | S |  |
| 64 | Case status | S |  |
| 65 | Case closed timestamp | S |  |
| 66 | Case Member | S | User role (10), Case access level (67), Member added timestamp (68) |
| 67 | Case access level | S |  |
| 68 | Member added timestamp | S |  |
| 69 | Case data key | S |  |
| 70 | Case Document | S | Filename (71), MIME type (72), File size (73), SHA-256 digest (74), Storage key (75), Document type (76), Local-only flag (77), Document status (78), Error message (79), Page count (80), OCR average confidence (81), Handwriting flag (82), Low-confidence flag (83), Created timestamp (301), Updated timestamp (302), Processed timestamp (84) |
| 71 | Filename | S |  |
| 72 | MIME type | S |  |
| 73 | File size | S |  |
| 74 | SHA-256 digest | S |  |
| 75 | Storage key | S |  |
| 76 | Document type | S |  |
| 77 | Local-only flag | S |  |
| 78 | Document status | S |  |
| 79 | Error message | S |  |
| 80 | Page count | S |  |
| 81 | OCR average confidence | S |  |
| 82 | Handwriting flag | S |  |
| 83 | Low-confidence flag | S |  |
| 84 | Processed timestamp | S |  |
| 85 | Document Page | S | Page number (86), Page source mode (87), Raw text (88), Corrected text (89), OCR confidence (90), Is handwritten flag (91), Needs review flag (92), Language (93), Word boxes (94), Page image key (95), Corrected timestamp (96) |
| 86 | Page number | S |  |
| 87 | Page source mode | S |  |
| 88 | Raw text | S |  |
| 89 | Corrected text | S |  |
| 90 | OCR confidence | S |  |
| 91 | Is handwritten flag | S |  |
| 92 | Needs review flag | S |  |
| 93 | Language | S |  |
| 94 | Word boxes | S |  |
| 95 | Page image key | S |  |
| 96 | Corrected timestamp | S |  |
| 97 | OCR | S | External system; no independent internal table. |
| 98 | Processing progress | P | Derived from Case Document statuses. |
| 99 | Upload | P |  |
| 100 | Browser | P |  |
| 101 | File format | P |  |
| 102 | Size limit | P |  |
| 103 | Passage | S | Source type (104), Library scope (105), Jurisdiction (56), Authority tier (242), Language (93), Passage text (106), Embed text (107), Source field (108), Character start (109), Character end (110), Text SHA-256 (111), Chunk index (112), Token count estimate (113), Chunk role (114), Authoritative text flag (115), Disposition flag (116), Citation display (117), Citation metadata (118), Canonical section keys (119), Document statute keys (120), Cited cases list (121), Outcome tags (122), Year (123), OCR confidence (90), Local-only flag (77), Embedding vector (124) |
| 104 | Source type | S |  |
| 105 | Library scope | S |  |
| 106 | Passage text | S |  |
| 107 | Embed text | S |  |
| 108 | Source field | S |  |
| 109 | Character start | S |  |
| 110 | Character end | S |  |
| 111 | Text SHA-256 | S |  |
| 112 | Chunk index | S |  |
| 113 | Token count estimate | S |  |
| 114 | Chunk role | S |  |
| 115 | Authoritative text flag | S |  |
| 116 | Disposition flag | S |  |
| 117 | Citation display | S |  |
| 118 | Citation metadata | S |  |
| 119 | Canonical section keys | S |  |
| 120 | Document statute keys | S |  |
| 121 | Cited cases list | S |  |
| 122 | Outcome tags | S |  |
| 123 | Year | S |  |
| 124 | Embedding vector | S |  |
| 125 | LLM | S | External system; no independent internal table. |
| 126 | Extraction | P |  |
| 127 | JSON schema | P |  |
| 128 | Knowledge graph | P | Materialized via entities and graph index tables. |
| 129 | Case Person | S | Canonical name (130), Aliases (131), Person role (132), Party side (133), Designation (134), Source mentions (135), Created timestamp (301) |
| 130 | Canonical name | S |  |
| 131 | Aliases | S |  |
| 132 | Person role | S |  |
| 133 | Party side | S |  |
| 134 | Designation | S |  |
| 135 | Source mentions | S |  |
| 136 | Case Event | S | Event label (137), Event type (138), Raw date text (139), Normalized date (140), Date precision (141), Raw time text (142), Time uncertain flag (143), Location (144), Source mentions (135), Created timestamp (301) |
| 137 | Event label | S |  |
| 138 | Event type | S |  |
| 139 | Raw date text | S |  |
| 140 | Normalized date | S |  |
| 141 | Date precision | S |  |
| 142 | Raw time text | S |  |
| 143 | Time uncertain flag | S |  |
| 144 | Location | S |  |
| 145 | Case Claim | S | Speaker name (146), Claim text (147), Claim polarity (148), Claim basis (149), Claim status (150), Exact quote (151), Character start (109), Character end (110), Citation display (117), Claim comparisons (152), Created timestamp (301) |
| 146 | Speaker name | S |  |
| 147 | Claim text | S |  |
| 148 | Claim polarity | S |  |
| 149 | Claim basis | S |  |
| 150 | Claim status | S |  |
| 151 | Exact quote | S |  |
| 152 | Claim comparisons | S |  |
| 153 | Case Evidence | S | Evidence name (154), Evidence type (155), Referenced-only flag (156), Reference identifier (157), Description (158), Exact quote (151), Character start (109), Character end (110), Citation display (117), Created timestamp (301) |
| 154 | Evidence name | S |  |
| 155 | Evidence type | S |  |
| 156 | Referenced-only flag | S |  |
| 157 | Reference identifier | S |  |
| 158 | Description | S |  |
| 159 | Case Finding | S | Finding category (160), Finding type (161), Finding title (162), Description (158), Charged sections (62), Severity (163), Metric data (164), Source citations (165), Created timestamp (301) |
| 160 | Finding category | S |  |
| 161 | Finding type | S |  |
| 162 | Finding title | S |  |
| 163 | Severity | S |  |
| 164 | Metric data | S |  |
| 165 | Source citations | S |  |
| 166 | Advocate Correction | S | Correction target type (167), Correction target ID (168), Correction action (169), Correction payload (170), Correction note (171), Created timestamp (301), Reverted timestamp (172) |
| 167 | Correction target type | S |  |
| 168 | Correction target ID | S |  |
| 169 | Correction action | S |  |
| 170 | Correction payload | S |  |
| 171 | Correction note | S |  |
| 172 | Reverted timestamp | S |  |
| 173 | Case summary | P | Derived view over case entities. |
| 174 | Timeline | P | Derived view over Case Event. |
| 175 | Contradiction | P | Derived from Claim comparisons. |
| 176 | Legal reference | P | Materialized in case_legal_refs index table. |
| 177 | Procedural point | P | Stored as Case Finding. |
| 178 | Gap | P | Stored as Case Finding. |
| 179 | Mention merge | P |  |
| 180 | Suggestion | P |  |
| 181 | Research Task | S | Research query (182), Task status (183), Current step (184), Steps used (185), Max steps budget (186), Tokens in (187), Tokens out (188), Max tokens budget (189), Cost USD (190), Max cost USD budget (191), Latency ms (192), Stop reason (193), Cancel requested flag (194), Is partial flag (195), Unresolved gaps (196), Checkpoints (197), Error message (79), Created timestamp (301), Updated timestamp (302), Finished timestamp (198) |
| 182 | Research query | S |  |
| 183 | Task status | S |  |
| 184 | Current step | S |  |
| 185 | Steps used | S |  |
| 186 | Max steps budget | S |  |
| 187 | Tokens in | S |  |
| 188 | Tokens out | S |  |
| 189 | Max tokens budget | S |  |
| 190 | Cost USD | S |  |
| 191 | Max cost USD budget | S |  |
| 192 | Latency ms | S |  |
| 193 | Stop reason | S |  |
| 194 | Cancel requested flag | S |  |
| 195 | Is partial flag | S |  |
| 196 | Unresolved gaps | S |  |
| 197 | Checkpoints | S |  |
| 198 | Finished timestamp | S |  |
| 199 | Analysis Version | S | Version number (200), Trigger kind (201), Trigger detail (202), Is partial flag (195), Summary stats (203), Diff from previous (204), Created timestamp (301) |
| 200 | Version number | S |  |
| 201 | Trigger kind | S |  |
| 202 | Trigger detail | S |  |
| 203 | Summary stats | S |  |
| 204 | Diff from previous | S |  |
| 205 | Argument | S | Argument side (206), Argument title (207), Argument summary (208), Charged sections (62), Statute version note (209), Support label (210), Insufficient material flag (211), Impact status (212), Affected premise IDs (213), Is user written flag (214), Decision status (215), Decision reason (216), Decided timestamp (217), Critical review (218), Context snapshot (219), Created timestamp (301), Updated timestamp (302) |
| 206 | Argument side | S |  |
| 207 | Argument title | S |  |
| 208 | Argument summary | S |  |
| 209 | Statute version note | S |  |
| 210 | Support label | S |  |
| 211 | Insufficient material flag | S |  |
| 212 | Impact status | S |  |
| 213 | Affected premise IDs | S |  |
| 214 | Is user written flag | S |  |
| 215 | Decision status | S |  |
| 216 | Decision reason | S |  |
| 217 | Decided timestamp | S |  |
| 218 | Critical review | S |  |
| 219 | Context snapshot | S |  |
| 220 | Argument Premise Link | S | Link relation type (221), Link target type (222), Link target ID (223), Is essential flag (224), Citation binding (225), Created timestamp (301) |
| 221 | Link relation type | S |  |
| 222 | Link target type | S |  |
| 223 | Link target ID | S |  |
| 224 | Is essential flag | S |  |
| 225 | Citation binding | S |  |
| 226 | Semantic search | P |  |
| 227 | Contrary authority | P |  |
| 228 | Cancellation | P |  |
| 229 | Argument map | P | Derived graph view over Argument and Argument Premise Link. |
| 230 | Version comparison | P | Derived view using Diff from previous. |
| 231 | Decision model | P | Deferred future optimization (FR-60). |
| 232 | Highlight | P |  |
| 233 | Premise | P | Role of Claim, Evidence, Document, or Passage. |
| 234 | Weak support flag | P | Stored inside Critical review. |
| 235 | Research budget settings | P | Org/case defaults copied onto Research Task. |
| 236 | Legal Library Source | S | External system; no independent internal table. |
| 237 | Legal Provision | S | Act key (238), Act title (239), Canonical act (240), Canonical section key (241), Jurisdiction (56), Authority tier (242), Provision unit (243), Section number (244), Provision title (245), Chapter (246), Library scope (105) |
| 238 | Act key | S |  |
| 239 | Act title | S |  |
| 240 | Canonical act | S |  |
| 241 | Canonical section key | S |  |
| 242 | Authority tier | S |  |
| 243 | Provision unit | S |  |
| 244 | Section number | S |  |
| 245 | Provision title | S |  |
| 246 | Chapter | S |  |
| 247 | Provision Version | S | Version status (248), Act status (249), Effective from date (250), Effective to date (251), Retrieved timestamp (252), Version note (253), Source URL (254), SHA-256 digest (74), Parse OK flag (255), Has text flag (256), Amendment footnotes (257), Amended text markers (258), Concordance IDs (259), Chunk count (260) |
| 248 | Version status | S |  |
| 249 | Act status | S |  |
| 250 | Effective from date | S |  |
| 251 | Effective to date | S |  |
| 252 | Retrieved timestamp | S |  |
| 253 | Version note | S |  |
| 254 | Source URL | S |  |
| 255 | Parse OK flag | S |  |
| 256 | Has text flag | S |  |
| 257 | Amendment footnotes | S |  |
| 258 | Amended text markers | S |  |
| 259 | Concordance IDs | S |  |
| 260 | Chunk count | S |  |
| 261 | Legal Document | S | Source type (104), Library scope (105), Jurisdiction (56), Authority tier (242), Court (54), Division (262), Case title (263), Case numbers (55), Citation (264), Neutral citation (265), Citation display (117), Judgment date (266), Year (123), Bench (267), Author judge (268), Parties (269), Outcome line (270), Disposition (271), Outcome tags (122), Language (93), Page count (80), OCR confidence (90), Has headnote flag (272), Source URL (254), SHA-256 digest (74), Provenance (273), License (274), Local-only flag (77) |
| 262 | Division | S |  |
| 263 | Case title | S |  |
| 264 | Citation | S |  |
| 265 | Neutral citation | S |  |
| 266 | Judgment date | S |  |
| 267 | Bench | S |  |
| 268 | Author judge | S |  |
| 269 | Parties | S |  |
| 270 | Outcome line | S |  |
| 271 | Disposition | S |  |
| 272 | Has headnote flag | S |  |
| 273 | Provenance | S |  |
| 274 | License | S |  |
| 275 | Shared base library | P | Value of Library scope. |
| 276 | Organization-private document | P | Value of Library scope. |
| 277 | Amendment monitoring | P | Deferred future work (FR-67). |
| 278 | Concordance | P | Materialized in concordance_edges index table. |
| 279 | Notification | S | Notification kind (280), Notification target ID (281), Read timestamp (282), Created timestamp (301) |
| 280 | Notification kind | S |  |
| 281 | Notification target ID | S |  |
| 282 | Read timestamp | S |  |
| 283 | Audit Log | S | Audit timestamp (300), Audit action (284), Audit target type (285), Audit target ID (286), IP address (31), Audit result (287) |
| 284 | Audit action | S |  |
| 285 | Audit target type | S |  |
| 286 | Audit target ID | S |  |
| 287 | Audit result | S |  |
| 288 | What the AI saw | P | Exposed via Context snapshot. |
| 289 | Usage report | P | Derived report over Research Task. |
| 290 | Backup Record | S | Backup operation (295), Backup status (291), Archive key (292), Archive SHA-256 (293), Archive size bytes (294), Error message (79), Created timestamp (301), Finished timestamp (198) |
| 291 | Backup status | S |  |
| 292 | Archive key | S |  |
| 293 | Archive SHA-256 | S |  |
| 294 | Archive size bytes | S |  |
| 295 | Backup operation | S |  |
| 296 | Backup Storage | S | External system; no independent internal table. |
| 297 | Encryption | P |  |
| 298 | Cache | P |  |
| 299 | Vector store | P |  |
| 300 | Audit timestamp | S |  |
| 301 | Created timestamp | S |  |
| 302 | Updated timestamp | S |  |

---

## 9.2 Data Objects

A single `USER` model holds every authenticated account; `Admin`, `Senior Advocate`, `Junior Advocate`, and `Clerk` are role values on `USER.role` rather than separate tables. Six external collaborators (`Mail Service`, `Authenticator App`, `OCR`, `LLM`, `Legal Library Source`, `Backup Storage`) have no internal tables.

| No. | Data Object | Attributes |
| ---: | :--- | :--- |
| 1 | USER | Email address (9), Display name (17), User role (10), Account status (33), Password hash (19), Password changed timestamp (42), TOTP secret (21), TOTP last step (43), Recovery key hash (22), Must re-enroll 2FA flag (44), Failed login count (24), Lockout timestamp (25), Session version (29), Created timestamp (301) |
| 2 | INVITATION | Invitation purpose (35), Email address (9), User role (10), Token hash (13), Expiry window (11), Invitation expiry timestamp (37), Invitation status (36), Emailed timestamp (38), Email error (39), Created timestamp (301) |
| 3 | SESSION | Session token hash (28), Session version (29), User agent (30), IP address (31), Session expiry timestamp (40), Session revoked timestamp (41), Created timestamp (301) |
| 4 | AUDIT LOG | Audit timestamp (300), Audit action (284), Audit target type (285), Audit target ID (286), IP address (31), Audit result (287) |
| 5 | CASE | Case name (51), Thana (52), District (53), Court (54), Case numbers (55), Incident date (57), FIR date (58), Charge sheet date (59), Charge framed date (60), Relevant dates (61), Charged sections (62), Jurisdiction (56), Case status (64), Case owner (63), Case data key (69), Created timestamp (301), Updated timestamp (302), Case closed timestamp (65) |
| 6 | CASE MEMBER | User role (10), Case access level (67), Member added timestamp (68) |
| 7 | CASE DOCUMENT | Filename (71), MIME type (72), File size (73), SHA-256 digest (74), Storage key (75), Document type (76), Local-only flag (77), Document status (78), Error message (79), Page count (80), OCR average confidence (81), Handwriting flag (82), Low-confidence flag (83), Created timestamp (301), Updated timestamp (302), Processed timestamp (84) |
| 8 | DOCUMENT PAGE | Page number (86), Page source mode (87), Raw text (88), Corrected text (89), OCR confidence (90), Is handwritten flag (91), Needs review flag (92), Language (93), Word boxes (94), Page image key (95), Corrected timestamp (96) |
| 9 | PASSAGE | Source type (104), Library scope (105), Jurisdiction (56), Authority tier (242), Language (93), Passage text (106), Embed text (107), Source field (108), Character start (109), Character end (110), Text SHA-256 (111), Chunk index (112), Token count estimate (113), Chunk role (114), Authoritative text flag (115), Disposition flag (116), Citation display (117), Citation metadata (118), Canonical section keys (119), Document statute keys (120), Cited cases list (121), Outcome tags (122), Year (123), OCR confidence (90), Local-only flag (77), Embedding vector (124) |
| 10 | CASE PERSON | Canonical name (130), Aliases (131), Person role (132), Party side (133), Designation (134), Source mentions (135), Created timestamp (301) |
| 11 | CASE EVENT | Event label (137), Event type (138), Raw date text (139), Normalized date (140), Date precision (141), Raw time text (142), Time uncertain flag (143), Location (144), Source mentions (135), Created timestamp (301) |
| 12 | CASE CLAIM | Speaker name (146), Claim text (147), Claim polarity (148), Claim basis (149), Claim status (150), Exact quote (151), Character start (109), Character end (110), Citation display (117), Claim comparisons (152), Created timestamp (301) |
| 13 | CASE EVIDENCE | Evidence name (154), Evidence type (155), Referenced-only flag (156), Reference identifier (157), Description (158), Exact quote (151), Character start (109), Character end (110), Citation display (117), Created timestamp (301) |
| 14 | CASE FINDING | Finding category (160), Finding type (161), Finding title (162), Description (158), Charged sections (62), Severity (163), Metric data (164), Source citations (165), Created timestamp (301) |
| 15 | ADVOCATE CORRECTION | Correction target type (167), Correction target ID (168), Correction action (169), Correction payload (170), Correction note (171), Created timestamp (301), Reverted timestamp (172) |
| 16 | RESEARCH TASK | Research query (182), Task status (183), Current step (184), Steps used (185), Max steps budget (186), Tokens in (187), Tokens out (188), Max tokens budget (189), Cost USD (190), Max cost USD budget (191), Latency ms (192), Stop reason (193), Cancel requested flag (194), Is partial flag (195), Unresolved gaps (196), Checkpoints (197), Error message (79), Created timestamp (301), Updated timestamp (302), Finished timestamp (198) |
| 17 | ANALYSIS VERSION | Version number (200), Trigger kind (201), Trigger detail (202), Is partial flag (195), Summary stats (203), Diff from previous (204), Created timestamp (301) |
| 18 | ARGUMENT | Argument side (206), Argument title (207), Argument summary (208), Charged sections (62), Statute version note (209), Support label (210), Insufficient material flag (211), Impact status (212), Affected premise IDs (213), Is user written flag (214), Decision status (215), Decision reason (216), Decided timestamp (217), Critical review (218), Context snapshot (219), Created timestamp (301), Updated timestamp (302) |
| 19 | ARGUMENT PREMISE LINK | Link relation type (221), Link target type (222), Link target ID (223), Is essential flag (224), Citation binding (225), Created timestamp (301) |
| 20 | LEGAL PROVISION | Act key (238), Act title (239), Canonical act (240), Canonical section key (241), Jurisdiction (56), Authority tier (242), Provision unit (243), Section number (244), Provision title (245), Chapter (246), Library scope (105) |
| 21 | PROVISION VERSION | Version status (248), Act status (249), Effective from date (250), Effective to date (251), Retrieved timestamp (252), Version note (253), Source URL (254), SHA-256 digest (74), Parse OK flag (255), Has text flag (256), Amendment footnotes (257), Amended text markers (258), Concordance IDs (259), Chunk count (260) |
| 22 | LEGAL DOCUMENT | Source type (104), Library scope (105), Jurisdiction (56), Authority tier (242), Court (54), Division (262), Case title (263), Case numbers (55), Citation (264), Neutral citation (265), Citation display (117), Judgment date (266), Year (123), Bench (267), Author judge (268), Parties (269), Outcome line (270), Disposition (271), Outcome tags (122), Language (93), Page count (80), OCR confidence (90), Has headnote flag (272), Source URL (254), SHA-256 digest (74), Provenance (273), License (274), Local-only flag (77) |
| 23 | NOTIFICATION | Notification kind (280), Notification target ID (281), Read timestamp (282), Created timestamp (301) |
| 24 | BACKUP RECORD | Backup operation (295), Backup status (291), Archive key (292), Archive SHA-256 (293), Archive size bytes (294), Error message (79), Created timestamp (301), Finished timestamp (198) |

### Consolidation & Implementation Notes

- **Single `USER` table:** Avoids four redundant actor tables; role-based permissions derive from `USER.role` (`admin`, `senior`, `junior`, `clerk`).
- **`CASE MEMBER` and `ARGUMENT PREMISE LINK`:** Resolve M:N associations (`USER`–`CASE` and `ARGUMENT`–premises/counters) as explicit associative data objects.
- **`CASE FINDING`:** Unifies detected evidence/element gaps (`case_gaps`) and procedural flags (`case_procedural_flags`) into one conceptual object (`category = gap | procedural_flag`).
- **Embedded JSON histories/collections:** `RESEARCH TASK.checkpoints` (`research_checkpoints`), `ANALYSIS VERSION.diff_from_previous` (`case_analysis_diffs`), `CASE CLAIM.comparisons` (`case_claim_comparisons`), and `ARGUMENT.critical_review` (`argument_critical_reviews`) keep the conceptual ER compact while remaining normalized in PostgreSQL.
- **Deterministic graph & concordance index tables:** `case_graph_edges`, `case_legal_refs`, `concordance_edges`, `passage_statute_refs`, `passage_cited_cases`, `provision_relations`, and `research_budget_settings` exist in PostgreSQL migrations (`001`, `006`, `013`) to accelerate hybrid retrieval and deterministic checks; org/case budget defaults are copied onto `RESEARCH TASK` when a task starts.
- **Derived views (no separate table):** Case summary, timeline, contradiction view, argument map view, processing progress, and Admin usage report are computed directly over the 24 data objects.

---

## 9.3 Relations

Cardinalities express maximum participation counts (`1 : N` or `1 : 0..1`). `CASE MEMBER` resolves the `USER`–`CASE` M:N access relationship; `ARGUMENT PREMISE LINK` resolves both `RELIES_ON` and `COUNTERS` links plus citation bindings. Actor audit references such as `uploaded_by`, `corrected_by`, `added_by`, `invited_by`, `created_by`, `decided_by`, and `started_by` appear directly as foreign keys in Section 9.5.

Visual strips (5 pages, 6–7 relations per page): [Justitia — Data-Based Modeling (Pages 1–5)](https://lucid.app/lucidchart/713ca521-7a25-40a2-87bb-ee1814b9b51d/edit?referringApp=other+mcp+clients).

| # | Object A | Relationship | Object B | Cardinality | Modality (A / B) |
| ---: | :--- | :--- | :--- | :---: | :---: |
| 1 | USER | Issues | INVITATION | 1 : N | optional / mandatory |
| 2 | USER | Holds | SESSION | 1 : N | optional / mandatory |
| 3 | USER | Logged in | AUDIT LOG | 1 : N | optional / optional |
| 4 | USER | Receives | NOTIFICATION | 1 : N | optional / mandatory |
| 5 | USER | Starts | BACKUP RECORD | 1 : N | optional / mandatory |
| 6 | USER | Owns | CASE | 1 : N | optional / optional |
| 7 | USER | Assigned via | CASE MEMBER | 1 : N | optional / mandatory |
| 8 | CASE | Has member | CASE MEMBER | 1 : N | optional / mandatory |
| 9 | CASE | Triggers | NOTIFICATION | 1 : N | optional / optional |
| 10 | CASE | Contains | CASE DOCUMENT | 1 : N | optional / mandatory |
| 11 | CASE DOCUMENT | Has page | DOCUMENT PAGE | 1 : N | optional / mandatory |
| 12 | CASE DOCUMENT | Split into | PASSAGE | 1 : N | optional / optional |
| 13 | CASE | Identifies | CASE PERSON | 1 : N | optional / mandatory |
| 14 | CASE | Records | CASE EVENT | 1 : N | optional / mandatory |
| 15 | CASE | Extracts | CASE CLAIM | 1 : N | optional / mandatory |
| 16 | PASSAGE | Sources | CASE CLAIM | 1 : N | optional / mandatory |
| 17 | CASE PERSON | Speaks | CASE CLAIM | 1 : N | optional / optional |
| 18 | CASE EVENT | Subject of | CASE CLAIM | 1 : N | optional / optional |
| 19 | PASSAGE | Cites | CASE EVIDENCE | 1 : N | optional / mandatory |
| 20 | CASE | Detects | CASE FINDING | 1 : N | optional / mandatory |
| 21 | CASE | Retains | ADVOCATE CORRECTION | 1 : N | optional / mandatory |
| 22 | CASE | Runs | RESEARCH TASK | 1 : N | optional / mandatory |
| 23 | CASE | Snapshots | ANALYSIS VERSION | 1 : N | optional / mandatory |
| 24 | RESEARCH TASK | Produces | ANALYSIS VERSION | 1 : N | optional / optional |
| 25 | ANALYSIS VERSION | Contains | ARGUMENT | 1 : N | optional / mandatory |
| 26 | ARGUMENT | Linked via | ARGUMENT PREMISE LINK | 1 : N | optional / mandatory |
| 27 | PASSAGE | Cited in | ARGUMENT PREMISE LINK | 1 : N | optional / optional |
| 28 | LEGAL PROVISION | Has version | PROVISION VERSION | 1 : N | optional / mandatory |
| 29 | PROVISION VERSION | Supersedes | PROVISION VERSION | 1 : 0..1 | optional / optional |
| 30 | PROVISION VERSION | Indexed as | PASSAGE | 1 : N | optional / optional |
| 31 | LEGAL DOCUMENT | Indexed as | PASSAGE | 1 : N | optional / optional |

---

## 9.4 Entity Relationship Diagram

Chen notation: **rectangles** identify the 24 data objects, **diamonds** identify the 31 relationships, and **`1` / `N` / `0..1`** labels show cardinality. The full-size editable diagram lives on **Page 6** of [Justitia — Data-Based Modeling](https://lucid.app/lucidchart/713ca521-7a25-40a2-87bb-ee1814b9b51d/edit?referringApp=other+mcp+clients). Primary keys and retained attributes are detailed in Section 9.5.

- **Left zone:** `1.1 Access Control` & ops (`USER`, `INVITATION`, `SESSION`, `AUDIT LOG`, `BACKUP RECORD`, `NOTIFICATION`, `CASE MEMBER`).
- **Center zone:** `1.2 Case Preparation` (`CASE`, `CASE DOCUMENT`, `DOCUMENT PAGE`, `CASE PERSON`, `CASE EVENT`, `CASE CLAIM`, `CASE EVIDENCE`, `CASE FINDING`, `ADVOCATE CORRECTION`, `PASSAGE`).
- **Bottom-center zone:** `1.4.1 Legal Library` (`LEGAL PROVISION`, recursive `PROVISION VERSION`, `LEGAL DOCUMENT`) indexed into `PASSAGE`.
- **Right zone:** `1.3 Legal Reasoning` (`RESEARCH TASK`, `ANALYSIS VERSION`, `ARGUMENT`, `ARGUMENT PREMISE LINK`).

---

## 9.5 Relational Schema

Each table uses PostgreSQL logical types consistent with migrations `001`–`013` (`UUID`, `VARCHAR(n)`, `TEXT`, `INTEGER`, `BIGINT`, `REAL`, `DECIMAL(12,6)`, `BOOLEAN`, `DATE`, `TIMESTAMP`, `JSON`, `TEXT[]`, `BYTEA`, `VECTOR(1024)`). Forced Row-Level Security (RLS) isolates every case-scoped table by `case_id` and active `CASE MEMBER` membership (`NFR-02`). In the physical migrations, UUID columns are stored as `TEXT` holding UUID strings for cross-module compatibility.

### USER

Single account table for Admin, Senior Advocate, Junior Advocate, and Clerk (`010_auth_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Unique user identifier (stored as TEXT UUID in migrations) |
| `email` | `VARCHAR(255)` | UNIQUE, NOT NULL | Lowercased sign-in email address |
| `name` | `VARCHAR(150)` | NOT NULL | User display name |
| `role` | `VARCHAR(20)` | CHECK (admin/senior/junior/clerk) | Single platform role |
| `status` | `VARCHAR(20)` | NOT NULL | active or deactivated |
| `password_hash` | `TEXT` | NOT NULL | Argon2id password hash (NFR-04) |
| `password_changed_at` | `TIMESTAMP` | NOT NULL | Last password update timestamp |
| `totp_secret_enc` | `BYTEA` | NOT NULL | Encrypted TOTP 2FA secret |
| `totp_last_step` | `BIGINT` | NOT NULL | Last accepted TOTP time step (replay guard) |
| `recovery_key_hash` | `TEXT` | NULL | Hashed single-use 2FA recovery key |
| `must_reenroll_2fa` | `BOOLEAN` | NOT NULL | Forces fresh 2FA setup after recovery |
| `failed_logins` | `INTEGER` | NOT NULL | Consecutive failed sign-in attempts |
| `locked_until` | `TIMESTAMP` | NULL | 15-minute lockout expiry after 5 failures (FR-13) |
| `session_version` | `INTEGER` | NOT NULL | Incremented on deactivation/reset to revoke sessions |
| `created_at` | `TIMESTAMP` | NOT NULL | Account creation timestamp |

### INVITATION

Single-use token links for both onboarding invitations and Admin-issued login resets (`010_auth_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Unique invitation identifier |
| `purpose` | `VARCHAR(20)` | CHECK (invite/login_reset) | Invitation or password/2FA reset link |
| `email` | `VARCHAR(255)` | NOT NULL | Lowercased recipient email |
| `role` | `VARCHAR(20)` | CHECK (admin/senior/junior/clerk) | Assigned role upon acceptance |
| `user_id` | `UUID` | FK → USER, NULL | Existing user for login_reset; NULL for pending invite |
| `token_hash` | `TEXT` | UNIQUE, NOT NULL | SHA-256 hash of single-use link token (FR-04) |
| `case_ids` | `TEXT[]` | NOT NULL | Optional pre-assigned case IDs applied on accept |
| `expiry_hours` | `INTEGER` | CHECK (24/72/168) | Allowed link lifetime in hours (FR-03) |
| `expires_at` | `TIMESTAMP` | NOT NULL | Link expiry timestamp |
| `invited_by` | `UUID` | FK → USER, NULL | Admin who issued the invitation |
| `status` | `VARCHAR(20)` | CHECK (pending/accepted/revoked/expired) | Lifecycle state |
| `emailed_at` | `TIMESTAMP` | NULL | Timestamp handed to Mail Service |
| `email_error` | `TEXT` | NULL | Delivery error detail if sending failed |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### SESSION

Authenticated server-side user sessions (`010_auth_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Unique session identifier |
| `user_id` | `UUID` | FK → USER, NOT NULL | Signed-in user |
| `token_hash` | `TEXT` | UNIQUE, NOT NULL | Hashed session token |
| `session_version` | `INTEGER` | NOT NULL | Snapshot of USER.session_version |
| `user_agent` | `TEXT` | NULL | Browser/client user agent |
| `ip` | `VARCHAR(64)` | NULL | Client IP address |
| `created_at` | `TIMESTAMP` | NOT NULL | Sign-in timestamp |
| `expires_at` | `TIMESTAMP` | NOT NULL | Session expiry timestamp |
| `revoked_at` | `TIMESTAMP` | NULL | Explicit sign-out or deactivation timestamp |

### AUDIT LOG

Append-only log of IDs, counts, and timings — never case text (`010_auth_schema.sql`, NFR-05). `actor_id` and `case_id` are soft references so entries outlive deleted users/cases.

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | PK | Monotonic identity sequence |
| `at` | `TIMESTAMP` | NOT NULL | Event timestamp |
| `actor_id` | `UUID` | FK → USER, NULL | Acting user (logical ref; retained after deletion) |
| `action` | `VARCHAR(100)` | NOT NULL | Event type (sign-in, case access, AI call, etc.) |
| `target_type` | `VARCHAR(60)` | NULL | Target entity class |
| `target_id` | `TEXT` | NULL | Target record identifier |
| `case_id` | `TEXT` | NULL | Optional case identifier (no hard FK for retention) |
| `ip` | `VARCHAR(64)` | NULL | Source IP address |
| `result` | `VARCHAR(20)` | CHECK (ok/failed/locked/refused) | Outcome status |

### CASE

Legal case workspace root isolated by PostgreSQL forced RLS (`005`, `011`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `case_id` | `TEXT` | PK | Unique case identifier |
| `name` | `VARCHAR(255)` | NOT NULL | Case display title |
| `thana` | `VARCHAR(150)` | NULL | Police station / thana |
| `district` | `VARCHAR(150)` | NULL | District jurisdiction |
| `court` | `VARCHAR(200)` | NULL | Trial/appellate court |
| `case_numbers` | `TEXT[]` | NOT NULL | GR/CR/Session case numbers |
| `incident_date` | `DATE` | NULL | Alleged incident date |
| `fir_date` | `DATE` | NULL | FIR registration date |
| `charge_sheet_date` | `DATE` | NULL | Charge sheet filing date |
| `charge_framed_date` | `DATE` | NULL | Charge framing date |
| `relevant_dates` | `JSON` | NOT NULL | Additional dated milestones |
| `charged_sections` | `TEXT[]` | NOT NULL | Charged statutory section keys |
| `jurisdiction` | `VARCHAR(20)` | NOT NULL | Default 'BD' |
| `status` | `VARCHAR(20)` | CHECK (open/closed) | Closed cases are read-only (FR-21) |
| `owner_user_id` | `UUID` | FK → USER, NULL | Senior Advocate owning the case |
| `dek_wrapped` | `BYTEA` | NULL | Per-case encrypted data key destroyed on delete (FR-72) |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |
| `updated_at` | `TIMESTAMP` | NOT NULL | Last update timestamp |
| `closed_at` | `TIMESTAMP` | NULL | Case closure timestamp |

### CASE MEMBER

Resolves `USER`–`CASE` M:N access with DB-trigger-derived `access` level (`005`, `011`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `case_id` | `TEXT` | PK-part, FK → CASE | Assigned case |
| `user_id` | `UUID` | PK-part, FK → USER | Assigned member (non-Admin) |
| `role` | `VARCHAR(30)` | CHECK (senior_advocate/junior_advocate/clerk) | Derived job role |
| `access` | `VARCHAR(20)` | CHECK (owner/edit/upload_only) | Derived RLS permission level |
| `added_by` | `UUID` | FK → USER, NULL | User who granted membership |
| `added_at` | `TIMESTAMP` | NOT NULL | Assignment timestamp |

### CASE DOCUMENT

Uploaded FIR, charge sheet, statements, reports, and depositions (`005_case_workspace_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `TEXT` | PK | Unique document identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `filename` | `VARCHAR(255)` | NOT NULL | Original uploaded filename |
| `mime_type` | `VARCHAR(50)` | CHECK (pdf/jpeg/png) | Allowed MIME type (FR-24) |
| `file_size_bytes` | `BIGINT` | CHECK (> 0) | File size (<= 100 MB enforced) |
| `sha256` | `VARCHAR(64)` | NOT NULL | Content digest |
| `storage_key` | `TEXT` | NOT NULL | Encrypted object storage key |
| `doc_type` | `VARCHAR(40)` | CHECK (fir/charge_sheet/...) | Legal document category |
| `local_only` | `BOOLEAN` | NOT NULL | Excludes document from all LLM calls (FR-29) |
| `status` | `VARCHAR(20)` | CHECK (queued/processing/needs_review/done/failed) | Pipeline state |
| `error_message` | `TEXT` | NULL | Failure explanation if status = failed |
| `page_count` | `INTEGER` | NOT NULL | Number of pages |
| `ocr_avg_confidence` | `REAL` | NULL | Mean OCR confidence across pages |
| `has_handwriting` | `BOOLEAN` | NOT NULL | True if any page flagged handwritten |
| `has_low_confidence_pages` | `BOOLEAN` | NOT NULL | True if any page below threshold |
| `uploaded_by` | `UUID` | FK → USER, NULL | Uploading member |
| `created_at` | `TIMESTAMP` | NOT NULL | Upload timestamp |
| `updated_at` | `TIMESTAMP` | NOT NULL | Last update timestamp |
| `processed_at` | `TIMESTAMP` | NULL | Completion timestamp |

### DOCUMENT PAGE

Per-page extracted/OCR text and human review corrections (`005_case_workspace_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `TEXT` | PK-part, FK → CASE DOCUMENT | Parent document |
| `page_number` | `INTEGER` | PK-part, CHECK (>= 1) | 1-based page number |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Denormalized case key for RLS |
| `source_mode` | `VARCHAR(20)` | CHECK (text_layer/ocr/manual) | Text origin |
| `raw_text` | `TEXT` | NOT NULL | Original extracted or OCR text |
| `corrected_text` | `TEXT` | NULL | Human-corrected text beside scan (FR-28) |
| `ocr_confidence` | `REAL` | NULL | Page OCR confidence score |
| `is_handwritten` | `BOOLEAN` | NOT NULL | Handwritten page flag |
| `needs_review` | `BOOLEAN` | NOT NULL | Requires advocate/clerk review |
| `language` | `VARCHAR(10)` | CHECK (en/bn/mixed) | Detected script/language |
| `word_boxes` | `JSON` | NOT NULL | Word coordinates for highlight overlay |
| `page_image_key` | `TEXT` | NULL | Rendered page image storage key |
| `corrected_by` | `UUID` | FK → USER, NULL | Reviewer who corrected text |
| `corrected_at` | `TIMESTAMP` | NULL | Correction timestamp |

### PASSAGE

Unified retrieval chunk table for statutes, judgments, and case documents (`001`, `005`). Exactly one source FK (`case_doc_id`, `version_id`, or `legal_doc_id`) applies per `source_type`.

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `passage_id` | `TEXT` | PK | Stable passage identifier (FR-31, FR-56) |
| `doc_id` | `TEXT` | NOT NULL | Logical source record identifier |
| `source_type` | `VARCHAR(20)` | CHECK (statute/judgment/case_doc) | Passage source kind |
| `library_scope` | `VARCHAR(20)` | CHECK (shared_base/org_private/case) | Tenant/RLS scope |
| `case_id` | `TEXT` | FK → CASE, NULL | Populated when library_scope = case |
| `case_doc_id` | `TEXT` | FK → CASE DOCUMENT, NULL | Logical ref when source_type = case_doc |
| `legal_doc_id` | `TEXT` | FK → LEGAL DOCUMENT, NULL | Logical ref when source_type = judgment |
| `provision_id` | `TEXT` | FK → LEGAL PROVISION, NULL | Parent statute identity |
| `version_id` | `TEXT` | FK → PROVISION VERSION, NULL | Exact dated statute version |
| `jurisdiction` | `VARCHAR(20)` | NOT NULL | BD / IN |
| `authority_tier` | `VARCHAR(30)` | NOT NULL | bd_ad, bd_hcd, bd_statute, etc. |
| `language` | `VARCHAR(10)` | CHECK (en/bn/mixed) | Passage language |
| `text` | `TEXT` | NOT NULL | Display passage text |
| `embed_text` | `TEXT` | NOT NULL | Indexed text for FTS and embeddings |
| `source_field` | `VARCHAR(20)` | CHECK (text/body/headnote) | Origin section |
| `char_start` | `INTEGER` | NOT NULL | Character start offset |
| `char_end` | `INTEGER` | NOT NULL | Character end offset |
| `text_sha256` | `VARCHAR(64)` | NOT NULL | Passage content digest |
| `chunk_index` | `INTEGER` | NOT NULL | Order within source |
| `token_count_est` | `INTEGER` | NOT NULL | Estimated token length |
| `chunk_role` | `VARCHAR(40)` | NOT NULL | Functional chunk label |
| `is_authoritative_court_text` | `BOOLEAN` | NOT NULL | Excludes editorial notes when filtered |
| `is_disposition` | `BOOLEAN` | NOT NULL | Marks operative order/holding |
| `citation_display` | `TEXT` | NOT NULL | Server-built display citation (FR-56) |
| `citation_meta` | `JSON` | NOT NULL | Structured citation locator metadata |
| `canonical_section_keys` | `TEXT[]` | NOT NULL | Normalized statutory keys |
| `doc_statute_keys` | `TEXT[]` | NOT NULL | Parent document statute keys |
| `cited_cases_chunk` | `TEXT[]` | NOT NULL | Citations appearing inside passage |
| `outcome_tags` | `TEXT[]` | NOT NULL | Judgment outcome labels |
| `year` | `INTEGER` | NULL | Decision or enactment year |
| `ocr_quality` | `REAL` | NULL | OCR quality indicator |
| `is_local_only` | `BOOLEAN` | NOT NULL | Hard filter excluding LLM context (FR-29) |
| `embedding` | `VECTOR(1024)` | NULL | BGE-M3 dense vector (`halfvec(1024)`) |

### CASE PERSON

Merged party/witness/official nodes extracted into the case graph (`006_case_extraction_and_graph_schema.sql`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `person_id` | `TEXT` | PK | Unique person node identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `canonical_name` | `VARCHAR(255)` | NOT NULL | Resolved canonical name (FR-36) |
| `aliases` | `TEXT[]` | NOT NULL | Merged alternate mentions |
| `role` | `VARCHAR(60)` | NOT NULL | Accused, informant, PW, IO, doctor, etc. |
| `party_side` | `VARCHAR(30)` | NOT NULL | prosecution / defence / neutral / unknown |
| `designation` | `VARCHAR(200)` | NULL | Official title if applicable |
| `source_mentions` | `JSON` | NOT NULL | Passage quotes supporting merged mentions |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### CASE EVENT

Extracted chronological events preserving uncertain dates/times (`006`, FR-34).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `event_id` | `TEXT` | PK | Unique event node identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `label` | `VARCHAR(255)` | NOT NULL | Event summary label |
| `event_type` | `VARCHAR(60)` | NOT NULL | Incident, FIR, arrest, exam, etc. |
| `date_raw` | `TEXT` | NULL | Original date wording from passage |
| `date_normalized` | `DATE` | NULL | Parsed date when certain |
| `date_precision` | `VARCHAR(20)` | CHECK (exact/approximate/range/uncertain) | Uncertainty level |
| `time_raw` | `TEXT` | NULL | Original time wording |
| `time_uncertain` | `BOOLEAN` | NOT NULL | True when exact time is unstated |
| `location` | `TEXT` | NULL | Event location |
| `source_mentions` | `JSON` | NOT NULL | Supporting passage mentions |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### CASE CLAIM

Extracted claims retaining speaker, polarity, basis, and embedded pairwise comparisons (`006`, FR-33, FR-37).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `claim_id` | `TEXT` | PK | Unique claim identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `doc_id` | `TEXT` | FK → CASE DOCUMENT, NOT NULL | Source case document |
| `passage_id` | `TEXT` | FK → PASSAGE, NOT NULL | Exact source passage |
| `speaker_person_id` | `TEXT` | FK → CASE PERSON, NULL | Speaker node if resolved |
| `speaker_name` | `VARCHAR(255)` | NULL | Speaker name as extracted |
| `about_event_id` | `TEXT` | FK → CASE EVENT, NULL | Referenced event node |
| `claim_text` | `TEXT` | NOT NULL | Normalized assertion text |
| `polarity` | `VARCHAR(15)` | CHECK (affirms/denies) | Claim polarity |
| `basis` | `VARCHAR(15)` | CHECK (direct/hearsay/belief) | Evidentiary basis (never fact) |
| `claim_status` | `VARCHAR(20)` | CHECK (alleged/disputed/admitted/unresolved) | Review status |
| `quote` | `TEXT` | NOT NULL | Exact verbatim quote from passage |
| `quote_char_start` | `INTEGER` | NOT NULL | Quote start offset |
| `quote_char_end` | `INTEGER` | NOT NULL | Quote end offset |
| `citation_display` | `TEXT` | NOT NULL | Formatted source citation |
| `comparisons` | `JSON` | NOT NULL | Pairwise claim comparisons (materialized in `case_claim_comparisons`) |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### CASE EVIDENCE

Physical, documentary, and medical evidence items mentioned in case passages (`006`).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `evidence_id` | `TEXT` | PK | Unique evidence item identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `doc_id` | `TEXT` | FK → CASE DOCUMENT, NOT NULL | Source document |
| `passage_id` | `TEXT` | FK → PASSAGE, NOT NULL | Exact source passage |
| `name` | `VARCHAR(255)` | NOT NULL | Evidence name |
| `evidence_type` | `VARCHAR(60)` | NOT NULL | Weapon, report, exhibit, etc. |
| `is_referenced_only` | `BOOLEAN` | NOT NULL | True if cited without uploaded file |
| `reference_identifier` | `VARCHAR(150)` | NULL | Memo/seizure/exhibit number |
| `description` | `TEXT` | NULL | Evidence details |
| `quote` | `TEXT` | NOT NULL | Exact verbatim quote |
| `quote_char_start` | `INTEGER` | NOT NULL | Quote start offset |
| `quote_char_end` | `INTEGER` | NOT NULL | Quote end offset |
| `citation_display` | `TEXT` | NOT NULL | Formatted source citation |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### CASE FINDING

Unified case-analysis findings combining missing-document/element gaps (`case_gaps`) and procedural flags (`case_procedural_flags`, FR-39, FR-40).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `finding_id` | `TEXT` | PK | Unique finding identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `category` | `VARCHAR(20)` | CHECK (gap/procedural_flag) | Gap or procedural flag |
| `finding_type` | `VARCHAR(60)` | NOT NULL | missing_document, legal_element_gap, fir_delay, etc. |
| `title` | `VARCHAR(255)` | NOT NULL | Short finding heading |
| `description` | `TEXT` | NOT NULL | Explanation of gap or procedural point |
| `charged_section` | `VARCHAR(100)` | NULL | Related charged section if applicable |
| `target_person_id` | `TEXT` | FK → CASE PERSON, NULL | Related person if applicable |
| `severity` | `VARCHAR(20)` | NOT NULL | low / medium / high |
| `metric_data` | `JSON` | NOT NULL | Computed counts/day deltas |
| `source_citations` | `JSON` | NOT NULL | Linked passage citations |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### ADVOCATE CORRECTION

Human edits to extracted items or graph links stored apart from AI output (`006`, FR-41).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `correction_id` | `TEXT` | PK | Unique correction identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `target_type` | `VARCHAR(40)` | NOT NULL | person, event, claim, evidence, edge |
| `target_id` | `TEXT` | NOT NULL | ID of corrected record |
| `action` | `VARCHAR(25)` | CHECK (edit/merge/split/status_override/link_add/link_remove/dismiss) | Correction operation |
| `payload` | `JSON` | NOT NULL | Structured correction diff |
| `note` | `TEXT` | NULL | Optional advocate explanation |
| `created_by` | `UUID` | FK → USER, NULL | Advocate making correction |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |
| `reverted_at` | `TIMESTAMP` | NULL | Set if correction is undone |

### RESEARCH TASK

Budgeted research execution tracking, checkpoints, and stop reasons (`012`, `013`, FR-42–FR-46, FR-73).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `task_id` | `UUID` | PK | Unique research task identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Target case |
| `started_by` | `UUID` | FK → USER, NULL | Advocate starting research |
| `query` | `TEXT` | NULL | Research question or charged section |
| `status` | `VARCHAR(20)` | CHECK (queued/running/finished/stopped/failed) | Execution state |
| `current_step` | `VARCHAR(50)` | NULL | Active state-machine step |
| `steps_used` | `INTEGER` | NOT NULL | Steps consumed so far |
| `max_steps_budget` | `INTEGER` | NULL | Copied from `research_budget_settings` |
| `tokens_in` | `BIGINT` | NOT NULL | Prompt tokens consumed |
| `tokens_out` | `BIGINT` | NOT NULL | Completion tokens consumed |
| `max_tokens_budget` | `BIGINT` | NULL | Copied from `research_budget_settings` |
| `cost_usd` | `DECIMAL(12,6)` | NOT NULL | Total measured cost |
| `max_cost_usd_budget` | `DECIMAL(12,6)` | NULL | Copied cost ceiling |
| `latency_ms` | `BIGINT` | NOT NULL | Total wall-clock latency |
| `stop_reason` | `VARCHAR(20)` | CHECK (sufficient/step_limit/budget/cancelled) | Explicit stop reason (FR-45) |
| `cancel_requested` | `BOOLEAN` | NOT NULL | Cooperative cancel flag |
| `is_partial` | `BOOLEAN` | NOT NULL | True when stopped before sufficiency |
| `unresolved_gaps` | `JSON` | NOT NULL | Open questions left by early stop |
| `checkpoints` | `JSON` | NOT NULL | Ordered step payloads & context snapshots (materialized in `research_checkpoints`) |
| `error_message` | `TEXT` | NULL | Runtime error detail if failed |
| `created_at` | `TIMESTAMP` | NOT NULL | Start timestamp |
| `updated_at` | `TIMESTAMP` | NOT NULL | Last checkpoint timestamp |
| `finished_at` | `TIMESTAMP` | NULL | Completion/stop timestamp |

### ANALYSIS VERSION

Immutable snapshots of case analysis and diffs from prior versions (`013`, FR-55).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `version_id` | `UUID` | PK | Unique analysis version identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `version_number` | `INTEGER` | CHECK (>= 1) | Sequential per-case version number |
| `task_id` | `UUID` | FK → RESEARCH TASK, NULL | Producing research task if applicable |
| `trigger_kind` | `VARCHAR(30)` | CHECK (full_research/incremental_recheck/premise_change/document_update) | Why version was created |
| `trigger_detail` | `JSON` | NOT NULL | Structured trigger metadata |
| `is_partial` | `BOOLEAN` | NOT NULL | True if derived from partial research |
| `summary_stats` | `JSON` | NOT NULL | Counts of arguments, flags, and links |
| `diff_from_previous` | `JSON` | NOT NULL | Change diff vs prior version (materialized in `case_analysis_diffs`) |
| `created_by` | `UUID` | FK → USER, NULL | Advocate triggering version |
| `created_at` | `TIMESTAMP` | NOT NULL | Version creation timestamp |

### ARGUMENT

Prosecution/defence arguments with critical review, Senior decision, and AI-context snapshot (`013`, FR-47–FR-51, FR-71).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `argument_id` | `UUID` | PK | Unique argument identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `version_id` | `UUID` | FK → ANALYSIS VERSION, NOT NULL | Snapshot version |
| `task_id` | `UUID` | FK → RESEARCH TASK, NULL | Originating research task |
| `side` | `VARCHAR(20)` | CHECK (prosecution/defence) | Argued side |
| `title` | `VARCHAR(255)` | NOT NULL | Argument heading |
| `summary` | `TEXT` | NOT NULL | Argument body text |
| `charged_section` | `VARCHAR(100)` | NULL | Target statutory section |
| `statute_version_note` | `TEXT` | NULL | Dated provision version applied (FR-64) |
| `support_label` | `VARCHAR(25)` | CHECK (supports/partially_supports/does_not_support) | Evidence strength |
| `insufficient_material` | `BOOLEAN` | NOT NULL | True when record lacks support (FR-48) |
| `impact_status` | `VARCHAR(20)` | CHECK (unaffected/weakened/compromised/rechecked) | Premise-dispute impact |
| `affected_by_premise_ids` | `TEXT[]` | NOT NULL | Premises causing flag/recheck |
| `is_user_written` | `BOOLEAN` | NOT NULL | True for advocate-authored arguments (FR-51) |
| `decision_status` | `VARCHAR(20)` | CHECK (pending/accepted/rejected) | Senior Advocate review state (FR-50) |
| `decision_reason` | `TEXT` | NULL | Optional accept/reject reason |
| `decided_by` | `UUID` | FK → USER, NULL | Senior Advocate making decision |
| `decided_at` | `TIMESTAMP` | NULL | Decision timestamp |
| `critical_review` | `JSON` | NULL | Critical-review pass & escalations (materialized in `argument_critical_reviews`) |
| `context_snapshot` | `JSON` | NOT NULL | Exact text sent to LLM ('what the AI saw') |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |
| `updated_at` | `TIMESTAMP` | NOT NULL | Last update timestamp |

### ARGUMENT PREMISE LINK

Resolves `RELIES_ON` and `COUNTERS` edges and verified passage citations (`013`, FR-52, FR-56–FR-59).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `link_id` | `UUID` | PK | Unique link identifier |
| `case_id` | `TEXT` | FK → CASE, NOT NULL | Owning case |
| `version_id` | `UUID` | FK → ANALYSIS VERSION, NOT NULL | Snapshot version |
| `argument_id` | `UUID` | FK → ARGUMENT, NOT NULL | Source argument |
| `rel_type` | `VARCHAR(15)` | CHECK (RELIES_ON/COUNTERS) | Argument map relation |
| `target_type` | `VARCHAR(20)` | CHECK (claim/evidence/document/passage/argument) | Linked premise/counter kind |
| `target_id` | `TEXT` | NOT NULL | Target record identifier |
| `passage_id` | `TEXT` | FK → PASSAGE, NULL | Verified source passage when citing text |
| `is_essential` | `BOOLEAN` | NOT NULL | True if dispute compromises argument |
| `citation_binding` | `JSON` | NOT NULL | Validated quote span & metadata |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### LEGAL PROVISION

Stable statutory identity separate from dated amendment versions (`001_legal_library_schema.sql`, FR-63).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `provision_id` | `TEXT` | PK | Stable provision identifier |
| `act_key` | `VARCHAR(100)` | NOT NULL | Normalized statute identifier |
| `act_title` | `VARCHAR(255)` | NOT NULL | Official Act title |
| `canonical_act` | `VARCHAR(100)` | NOT NULL | Canonical act key |
| `canonical_section_key` | `VARCHAR(120)` | NULL | Cross-jurisdiction canonical key |
| `jurisdiction` | `VARCHAR(20)` | NOT NULL | BD / IN |
| `authority_tier` | `VARCHAR(30)` | NOT NULL | bd_statute / in_statute_2023 |
| `unit` | `VARCHAR(30)` | NOT NULL | Default 'section' |
| `section` | `VARCHAR(60)` | NULL | Section number |
| `title` | `VARCHAR(255)` | NULL | Section heading |
| `chapter` | `VARCHAR(120)` | NULL | Chapter reference |
| `library_scope` | `VARCHAR(20)` | CHECK (shared_base/org_private/case) | Visibility scope (FR-66) |

### PROVISION VERSION

Dated immutable text versions linked by recursive `supersedes_version_id` amendment chain (`001`, FR-63–FR-65).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `version_id` | `TEXT` | PK | Unique version identifier |
| `provision_id` | `TEXT` | FK → LEGAL PROVISION, NOT NULL | Parent provision |
| `status` | `VARCHAR(30)` | NOT NULL | active / amended / repealed |
| `act_status` | `VARCHAR(30)` | NULL | Parent act status |
| `effective_from` | `DATE` | NULL | Date version took effect |
| `effective_to` | `DATE` | NULL | Date superseded/repealed |
| `retrieved_at` | `TIMESTAMP` | NULL | Ingestion retrieval timestamp |
| `version_note` | `TEXT` | NULL | Amendment note |
| `source_url` | `TEXT` | NULL | Official source URL |
| `sha256` | `VARCHAR(64)` | NULL | Content digest |
| `parse_ok` | `BOOLEAN` | NOT NULL | Parsing check flag |
| `has_text` | `BOOLEAN` | NOT NULL | True when body text present |
| `amendment_footnotes` | `JSON` | NOT NULL | Structured statutory footnotes |
| `amended_text_markers` | `JSON` | NOT NULL | Marked amendment spans |
| `concordance_ids` | `TEXT[]` | NOT NULL | IPC↔BNS / CrPC↔BNSS / IEA↔BSA links |
| `chunk_count` | `INTEGER` | NOT NULL | Indexed passages count |
| `supersedes_version_id` | `TEXT` | FK → PROVISION VERSION, NULL | Prior version replaced by this amendment |

### LEGAL DOCUMENT

Shared-base judgments and organization-private legal documents (`001`, FR-61, FR-66).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `doc_id` | `TEXT` | PK | Unique legal document identifier |
| `source_type` | `VARCHAR(20)` | CHECK (judgment/statute/case_doc) | Document kind |
| `library_scope` | `VARCHAR(20)` | CHECK (shared_base/org_private/case) | Shared vs org-private scope |
| `case_id` | `TEXT` | FK → CASE, NULL | Required when library_scope = case |
| `jurisdiction` | `VARCHAR(20)` | NOT NULL | BD / IN |
| `authority_tier` | `VARCHAR(30)` | NOT NULL | bd_ad, bd_hcd, in_sc_persuasive, etc. |
| `court` | `VARCHAR(200)` | NULL | Issuing court |
| `division` | `VARCHAR(120)` | NULL | Appellate / High Court Division |
| `case_title` | `TEXT` | NOT NULL | Full judgment title |
| `case_numbers` | `TEXT[]` | NOT NULL | Reported case numbers |
| `citation` | `TEXT` | NULL | Primary law-report citation |
| `neutral_citation` | `TEXT` | NULL | Neutral citation if published |
| `citation_display` | `TEXT` | NOT NULL | Canonical display citation |
| `judgment_date` | `VARCHAR(40)` | NULL | Source format preserved as text |
| `year` | `INTEGER` | NULL | Decision year |
| `bench` | `TEXT[]` | NOT NULL | Coram / bench judges |
| `author_judge` | `VARCHAR(150)` | NULL | Authoring judge |
| `parties` | `JSON` | NOT NULL | Appellant / respondent metadata |
| `outcome_line` | `TEXT` | NULL | Operative outcome sentence |
| `disposition` | `VARCHAR(100)` | NULL | Allowed / dismissed / modified |
| `outcome_tags` | `TEXT[]` | NOT NULL | Normalized outcome tags |
| `language` | `VARCHAR(10)` | NOT NULL | en / bn / mixed |
| `pages` | `INTEGER` | NULL | Page count |
| `ocr_quality` | `REAL` | NULL | OCR quality if scanned |
| `has_headnote` | `BOOLEAN` | NOT NULL | Headnote present flag |
| `source_url` | `TEXT` | NULL | Source link |
| `sha256` | `VARCHAR(64)` | NULL | Content digest |
| `provenance` | `TEXT` | NULL | Library source provenance |
| `license` | `TEXT` | NULL | Source license |
| `is_local_only` | `BOOLEAN` | NOT NULL | Excludes document from LLM calls |

### NOTIFICATION

In-app alerts generated by DB triggers — IDs only, no case text (`012`, FR-68, NFR-05).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | PK | Monotonic notification ID |
| `user_id` | `UUID` | FK → USER, NOT NULL | Recipient user |
| `case_id` | `TEXT` | FK → CASE, NULL | Associated case (if case-scoped) |
| `kind` | `VARCHAR(40)` | CHECK (document_done/...) | Alert type |
| `target_id` | `TEXT` | NULL | Target document, task, or argument ID |
| `read_at` | `TIMESTAMP` | NULL | Marked-read timestamp |
| `created_at` | `TIMESTAMP` | NOT NULL | Creation timestamp |

### BACKUP RECORD

Admin-initiated encrypted backup and restore jobs (`FR-75`, `NFR-13`; new logical table alongside Backup Storage).

| Attribute | Data Type | Key / Constraint | Description |
| :--- | :--- | :--- | :--- |
| `backup_id` | `UUID` | PK | Unique backup/restore record identifier |
| `initiated_by` | `UUID` | FK → USER, NULL | Admin who started the job |
| `operation` | `VARCHAR(20)` | CHECK (backup/restore) | Job kind |
| `status` | `VARCHAR(20)` | CHECK (running/completed/failed) | Execution state |
| `archive_key` | `TEXT` | NOT NULL | External Backup Storage object key |
| `archive_sha256` | `VARCHAR(64)` | NULL | Encrypted archive integrity digest |
| `size_bytes` | `BIGINT` | NULL | Encrypted archive size |
| `error_message` | `TEXT` | NULL | Failure detail if restore/backup fails |
| `created_at` | `TIMESTAMP` | NOT NULL | Job start timestamp |
| `finished_at` | `TIMESTAMP` | NULL | Job completion timestamp |
