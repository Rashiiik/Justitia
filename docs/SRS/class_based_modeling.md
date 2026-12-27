# Justitia — SRS Section 10: Class-Based Modeling

Class-based modeling defines the structure of Justitia by identifying the static structure of objects, their attributes and operations, and the collaborations among classes. It reuses the exact same **302 nouns** and `P`/`S` classifications from Section 9.1 ([data_based_modeling.md](file:///e:/Justitia/docs/SRS/data_based_modeling.md)), grounded in `docs/Justitia Use Cases.pdf`, `docs/Justitia User Stories.docx`, and `FR-01`–`FR-75` (excluding superseded `GR-20.pdf`).

- **Lucidchart document (10.5 Full CRC Diagram):** [Justitia — Class-Based Modeling (CRC)](https://lucid.app/lucidchart/5b54e3da-7846-4717-85fb-bc02fdce4d94/edit?referringApp=other+mcp+clients)

---

## 10.1 Verb Extraction

Extracted **121** domain operations covering all 13 CRC classes.

| No. | Verb |
| ---: | :--- |
| 1 | Invite User |
| 2 | Resend Invitation |
| 3 | Revoke Invitation |
| 4 | Accept Invitation |
| 5 | Sign In |
| 6 | Verify Two Factor |
| 7 | Recover With Key |
| 8 | Issue Login Reset |
| 9 | Unlock Account |
| 10 | Change Password |
| 11 | Sign Out |
| 12 | Sign Out All Devices |
| 13 | Change User Role |
| 14 | Deactivate User |
| 15 | Reactivate User |
| 16 | End User Sessions |
| 17 | Grant Case Access |
| 18 | Remove Case Access |
| 19 | List Assigned Cases |
| 20 | View Notifications |
| 21 | Mark Notification Read |
| 22 | Start Backup |
| 23 | Restore Backup |
| 24 | Create Case |
| 25 | Edit Case Details |
| 26 | Add Member |
| 27 | Remove Member |
| 28 | Transfer Ownership |
| 29 | Close Case |
| 30 | Reopen Case |
| 31 | Delete Case |
| 32 | Destroy Data Key |
| 33 | Run Case Analysis |
| 34 | Build Knowledge Graph |
| 35 | Merge Mentions |
| 36 | Compare Claims |
| 37 | Detect Gaps |
| 38 | Flag Procedural Points |
| 39 | View Case Summary |
| 40 | View Timeline |
| 41 | View Knowledge Graph |
| 42 | Compare Party Claims |
| 43 | Correct Extracted Item |
| 44 | Check Membership |
| 45 | Upload Document |
| 46 | Validate File |
| 47 | Mark Local Only |
| 48 | Extract Text Layer |
| 49 | Queue For Ocr |
| 50 | Retry Ocr |
| 51 | Track Document Status |
| 52 | Flag Low Confidence Pages |
| 53 | Correct Page Text |
| 54 | Split Into Passages |
| 55 | Delete Document |
| 56 | Start Research |
| 57 | Apply Budget Limits |
| 58 | Plan Searches |
| 59 | Hybrid Retrieve |
| 60 | Follow Citations And Graph |
| 61 | Search Contrary Authority |
| 62 | Assess Sufficiency |
| 63 | Checkpoint Step |
| 64 | Track Progress |
| 65 | Cancel Research |
| 66 | Record Stop Reason |
| 67 | Return Partial Result |
| 68 | View Research Result |
| 69 | Get Usage Metrics |
| 70 | Generate Arguments |
| 71 | Report Insufficient Material |
| 72 | Run Critical Review |
| 73 | Add User Argument |
| 74 | Add Counterargument |
| 75 | Accept Argument |
| 76 | Reject Argument |
| 77 | View Unsupported Arguments |
| 78 | Open Argument Map |
| 79 | Dispute Premise |
| 80 | Exclude Premise |
| 81 | Highlight Dependent Arguments |
| 82 | Recheck Affected Arguments |
| 83 | Correct Premise Link |
| 84 | Save Analysis Version |
| 85 | Compare Versions |
| 86 | Verify Citations |
| 87 | Open Cited Source |
| 88 | Label Claim Support |
| 89 | Flag For Recheck |
| 90 | Install Library Update |
| 91 | Add Private Document |
| 92 | Select Applicable Version |
| 93 | View Provision Versions |
| 94 | Link Amendment Version |
| 95 | Index Library Passages |
| 96 | Flag Outdated Arguments |
| 97 | View Outdated Arguments |
| 98 | Retrieve Library Passages |
| 99 | Record Event |
| 100 | Record Ai Context |
| 101 | View Audit Log |
| 102 | Filter Audit Log |
| 103 | View What Ai Saw |
| 104 | Generate Usage Report |
| 105 | Send Invitation Email |
| 106 | Send Login Reset Email |
| 107 | Get Delivery Status |
| 108 | Pair Totp Secret |
| 109 | Supply Totp Code |
| 110 | Extract Bangla English Text |
| 111 | Detect Handwriting |
| 112 | Return Word Boxes |
| 113 | Extract Case Entities |
| 114 | Plan Research Searches |
| 115 | Check Contrary Authority |
| 116 | Draft Dual Side Arguments |
| 117 | Review Arguments Critically |
| 118 | Supply Library Update |
| 119 | Verify Update Checksum |
| 120 | Store Encrypted Backup |
| 121 | Return Encrypted Backup |

---

## 10.2 General Characteristics

GC categories: **1** External entities; **2** Things; **3** Occurrences/events; **4** Organizational units; **5** Roles; **6** Places; **7** Structures. Solution-space (`S`) nouns qualify for Selection Criteria (`To SC? = Yes`) through **tag 1** or **at least 3 tags from 2–7**. Of **302** nouns from Section 9.1, **21** probable classes qualify.

| No. | Noun | P/S | GC tags | Count | To SC? |
| ---: | :--- | :---: | :---: | :---: | :---: |
| 1 | Justitia | P | — | — | No |
| 2 | User | S | 2, 5, 7 | 3 | Yes |
| 3 | Admin | P | — | — | No |
| 4 | Senior Advocate | P | — | — | No |
| 5 | Junior Advocate | P | — | — | No |
| 6 | Clerk | P | — | — | No |
| 7 | Public sign-up | P | — | — | No |
| 8 | Invitation | S | 2, 3, 7 | 3 | Yes |
| 9 | Email address | S | 2 | 1 | No |
| 10 | User role | S | 2 | 1 | No |
| 11 | Expiry window | S | 2 | 1 | No |
| 12 | Invitation link | P | — | — | No |
| 13 | Token hash | S | 2 | 1 | No |
| 14 | Mail Service | S | 1 | 1 | Yes |
| 15 | Resend | P | — | — | No |
| 16 | Revocation | P | — | — | No |
| 17 | Display name | S | 2 | 1 | No |
| 18 | Password | P | — | — | No |
| 19 | Password hash | S | 2 | 1 | No |
| 20 | Authenticator App | S | 1 | 1 | Yes |
| 21 | TOTP secret | S | 2 | 1 | No |
| 22 | Recovery key hash | S | 2 | 1 | No |
| 23 | Sign-in | P | — | — | No |
| 24 | Failed login count | S | 2 | 1 | No |
| 25 | Lockout timestamp | S | 2 | 1 | No |
| 26 | Login-reset link | P | — | — | No |
| 27 | Session | S | 2, 3 | 2 | No |
| 28 | Session token hash | S | 2 | 1 | No |
| 29 | Session version | S | 2 | 1 | No |
| 30 | User agent | S | 2 | 1 | No |
| 31 | IP address | S | 2 | 1 | No |
| 32 | Device | P | — | — | No |
| 33 | Account status | S | 2 | 1 | No |
| 34 | Single sign-on | P | — | — | No |
| 35 | Invitation purpose | S | 2 | 1 | No |
| 36 | Invitation status | S | 2 | 1 | No |
| 37 | Invitation expiry timestamp | S | 2 | 1 | No |
| 38 | Emailed timestamp | S | 2 | 1 | No |
| 39 | Email error | S | 2 | 1 | No |
| 40 | Session expiry timestamp | S | 2 | 1 | No |
| 41 | Session revoked timestamp | S | 2 | 1 | No |
| 42 | Password changed timestamp | S | 2 | 1 | No |
| 43 | TOTP last step | S | 2 | 1 | No |
| 44 | Must re-enroll 2FA flag | S | 2 | 1 | No |
| 45 | Permission | P | — | — | No |
| 46 | Role permissions table | P | — | — | No |
| 47 | System | P | — | — | No |
| 48 | Interface | P | — | — | No |
| 49 | Server | P | — | — | No |
| 50 | Case | S | 2, 3, 4, 7 | 4 | Yes |
| 51 | Case name | S | 2 | 1 | No |
| 52 | Thana | S | 2 | 1 | No |
| 53 | District | S | 2 | 1 | No |
| 54 | Court | S | 2 | 1 | No |
| 55 | Case numbers | S | 2 | 1 | No |
| 56 | Jurisdiction | S | 2 | 1 | No |
| 57 | Incident date | S | 2 | 1 | No |
| 58 | FIR date | S | 2 | 1 | No |
| 59 | Charge sheet date | S | 2 | 1 | No |
| 60 | Charge framed date | S | 2 | 1 | No |
| 61 | Relevant dates | S | 2, 7 | 2 | No |
| 62 | Charged sections | S | 2 | 1 | No |
| 63 | Case owner | S | 2, 5 | 2 | No |
| 64 | Case status | S | 2 | 1 | No |
| 65 | Case closed timestamp | S | 2 | 1 | No |
| 66 | Case Member | S | 2, 5, 7 | 3 | Yes |
| 67 | Case access level | S | 2 | 1 | No |
| 68 | Member added timestamp | S | 2 | 1 | No |
| 69 | Case data key | S | 2 | 1 | No |
| 70 | Case Document | S | 2, 3, 7 | 3 | Yes |
| 71 | Filename | S | 2 | 1 | No |
| 72 | MIME type | S | 2 | 1 | No |
| 73 | File size | S | 2 | 1 | No |
| 74 | SHA-256 digest | S | 2 | 1 | No |
| 75 | Storage key | S | 2 | 1 | No |
| 76 | Document type | S | 2 | 1 | No |
| 77 | Local-only flag | S | 2 | 1 | No |
| 78 | Document status | S | 2 | 1 | No |
| 79 | Error message | S | 2 | 1 | No |
| 80 | Page count | S | 2 | 1 | No |
| 81 | OCR average confidence | S | 2 | 1 | No |
| 82 | Handwriting flag | S | 2 | 1 | No |
| 83 | Low-confidence flag | S | 2 | 1 | No |
| 84 | Processed timestamp | S | 2 | 1 | No |
| 85 | Document Page | S | 2, 7 | 2 | No |
| 86 | Page number | S | 2 | 1 | No |
| 87 | Page source mode | S | 2 | 1 | No |
| 88 | Raw text | S | 2 | 1 | No |
| 89 | Corrected text | S | 2 | 1 | No |
| 90 | OCR confidence | S | 2 | 1 | No |
| 91 | Is handwritten flag | S | 2 | 1 | No |
| 92 | Needs review flag | S | 2 | 1 | No |
| 93 | Language | S | 2 | 1 | No |
| 94 | Word boxes | S | 2, 7 | 2 | No |
| 95 | Page image key | S | 2 | 1 | No |
| 96 | Corrected timestamp | S | 2 | 1 | No |
| 97 | OCR | S | 1 | 1 | Yes |
| 98 | Processing progress | P | — | — | No |
| 99 | Upload | P | — | — | No |
| 100 | Browser | P | — | — | No |
| 101 | File format | P | — | — | No |
| 102 | Size limit | P | — | — | No |
| 103 | Passage | S | 2, 3, 7 | 3 | Yes |
| 104 | Source type | S | 2 | 1 | No |
| 105 | Library scope | S | 2 | 1 | No |
| 106 | Passage text | S | 2 | 1 | No |
| 107 | Embed text | S | 2 | 1 | No |
| 108 | Source field | S | 2 | 1 | No |
| 109 | Character start | S | 2 | 1 | No |
| 110 | Character end | S | 2 | 1 | No |
| 111 | Text SHA-256 | S | 2 | 1 | No |
| 112 | Chunk index | S | 2 | 1 | No |
| 113 | Token count estimate | S | 2 | 1 | No |
| 114 | Chunk role | S | 2 | 1 | No |
| 115 | Authoritative text flag | S | 2 | 1 | No |
| 116 | Disposition flag | S | 2 | 1 | No |
| 117 | Citation display | S | 2 | 1 | No |
| 118 | Citation metadata | S | 2 | 1 | No |
| 119 | Canonical section keys | S | 2 | 1 | No |
| 120 | Document statute keys | S | 2 | 1 | No |
| 121 | Cited cases list | S | 2 | 1 | No |
| 122 | Outcome tags | S | 2 | 1 | No |
| 123 | Year | S | 2 | 1 | No |
| 124 | Embedding vector | S | 2 | 1 | No |
| 125 | LLM | S | 1 | 1 | Yes |
| 126 | Extraction | P | — | — | No |
| 127 | JSON schema | P | — | — | No |
| 128 | Knowledge graph | P | — | — | No |
| 129 | Case Person | S | 2, 5 | 2 | No |
| 130 | Canonical name | S | 2 | 1 | No |
| 131 | Aliases | S | 2 | 1 | No |
| 132 | Person role | S | 2 | 1 | No |
| 133 | Party side | S | 2 | 1 | No |
| 134 | Designation | S | 2 | 1 | No |
| 135 | Source mentions | S | 2, 7 | 2 | No |
| 136 | Case Event | S | 2, 3 | 2 | No |
| 137 | Event label | S | 2 | 1 | No |
| 138 | Event type | S | 2 | 1 | No |
| 139 | Raw date text | S | 2 | 1 | No |
| 140 | Normalized date | S | 2 | 1 | No |
| 141 | Date precision | S | 2 | 1 | No |
| 142 | Raw time text | S | 2 | 1 | No |
| 143 | Time uncertain flag | S | 2 | 1 | No |
| 144 | Location | S | 2 | 1 | No |
| 145 | Case Claim | S | 2, 3, 7 | 3 | Yes |
| 146 | Speaker name | S | 2, 5 | 2 | No |
| 147 | Claim text | S | 2 | 1 | No |
| 148 | Claim polarity | S | 2 | 1 | No |
| 149 | Claim basis | S | 2 | 1 | No |
| 150 | Claim status | S | 2 | 1 | No |
| 151 | Exact quote | S | 2 | 1 | No |
| 152 | Claim comparisons | S | 2, 7 | 2 | No |
| 153 | Case Evidence | S | 2, 7 | 2 | No |
| 154 | Evidence name | S | 2 | 1 | No |
| 155 | Evidence type | S | 2 | 1 | No |
| 156 | Referenced-only flag | S | 2 | 1 | No |
| 157 | Reference identifier | S | 2 | 1 | No |
| 158 | Description | S | 2 | 1 | No |
| 159 | Case Finding | S | 2, 3 | 2 | No |
| 160 | Finding category | S | 2 | 1 | No |
| 161 | Finding type | S | 2 | 1 | No |
| 162 | Finding title | S | 2 | 1 | No |
| 163 | Severity | S | 2 | 1 | No |
| 164 | Metric data | S | 2 | 1 | No |
| 165 | Source citations | S | 2 | 1 | No |
| 166 | Advocate Correction | S | 2, 3, 7 | 3 | Yes |
| 167 | Correction target type | S | 2 | 1 | No |
| 168 | Correction target ID | S | 2 | 1 | No |
| 169 | Correction action | S | 2 | 1 | No |
| 170 | Correction payload | S | 2 | 1 | No |
| 171 | Correction note | S | 2 | 1 | No |
| 172 | Reverted timestamp | S | 2 | 1 | No |
| 173 | Case summary | P | — | — | No |
| 174 | Timeline | P | — | — | No |
| 175 | Contradiction | P | — | — | No |
| 176 | Legal reference | P | — | — | No |
| 177 | Procedural point | P | — | — | No |
| 178 | Gap | P | — | — | No |
| 179 | Mention merge | P | — | — | No |
| 180 | Suggestion | P | — | — | No |
| 181 | Research Task | S | 2, 3, 7 | 3 | Yes |
| 182 | Research query | S | 2 | 1 | No |
| 183 | Task status | S | 2 | 1 | No |
| 184 | Current step | S | 2 | 1 | No |
| 185 | Steps used | S | 2 | 1 | No |
| 186 | Max steps budget | S | 2 | 1 | No |
| 187 | Tokens in | S | 2 | 1 | No |
| 188 | Tokens out | S | 2 | 1 | No |
| 189 | Max tokens budget | S | 2 | 1 | No |
| 190 | Cost USD | S | 2 | 1 | No |
| 191 | Max cost USD budget | S | 2 | 1 | No |
| 192 | Latency ms | S | 2 | 1 | No |
| 193 | Stop reason | S | 2 | 1 | No |
| 194 | Cancel requested flag | S | 2 | 1 | No |
| 195 | Is partial flag | S | 2 | 1 | No |
| 196 | Unresolved gaps | S | 2 | 1 | No |
| 197 | Checkpoints | S | 2, 7 | 2 | No |
| 198 | Finished timestamp | S | 2 | 1 | No |
| 199 | Analysis Version | S | 2, 3, 7 | 3 | Yes |
| 200 | Version number | S | 2 | 1 | No |
| 201 | Trigger kind | S | 2 | 1 | No |
| 202 | Trigger detail | S | 2 | 1 | No |
| 203 | Summary stats | S | 2 | 1 | No |
| 204 | Diff from previous | S | 2, 7 | 2 | No |
| 205 | Argument | S | 2, 3, 7 | 3 | Yes |
| 206 | Argument side | S | 2 | 1 | No |
| 207 | Argument title | S | 2 | 1 | No |
| 208 | Argument summary | S | 2 | 1 | No |
| 209 | Statute version note | S | 2 | 1 | No |
| 210 | Support label | S | 2 | 1 | No |
| 211 | Insufficient material flag | S | 2 | 1 | No |
| 212 | Impact status | S | 2 | 1 | No |
| 213 | Affected premise IDs | S | 2 | 1 | No |
| 214 | Is user written flag | S | 2 | 1 | No |
| 215 | Decision status | S | 2 | 1 | No |
| 216 | Decision reason | S | 2 | 1 | No |
| 217 | Decided timestamp | S | 2 | 1 | No |
| 218 | Critical review | S | 2, 3 | 2 | No |
| 219 | Context snapshot | S | 2, 7 | 2 | No |
| 220 | Argument Premise Link | S | 2, 7 | 2 | No |
| 221 | Link relation type | S | 2 | 1 | No |
| 222 | Link target type | S | 2 | 1 | No |
| 223 | Link target ID | S | 2 | 1 | No |
| 224 | Is essential flag | S | 2 | 1 | No |
| 225 | Citation binding | S | 2, 7 | 2 | No |
| 226 | Semantic search | P | — | — | No |
| 227 | Contrary authority | P | — | — | No |
| 228 | Cancellation | P | — | — | No |
| 229 | Argument map | P | — | — | No |
| 230 | Version comparison | P | — | — | No |
| 231 | Decision model | P | — | — | No |
| 232 | Highlight | P | — | — | No |
| 233 | Premise | P | — | — | No |
| 234 | Weak support flag | P | — | — | No |
| 235 | Research budget settings | P | — | — | No |
| 236 | Legal Library Source | S | 1 | 1 | Yes |
| 237 | Legal Provision | S | 2, 4, 7 | 3 | Yes |
| 238 | Act key | S | 2 | 1 | No |
| 239 | Act title | S | 2 | 1 | No |
| 240 | Canonical act | S | 2 | 1 | No |
| 241 | Canonical section key | S | 2 | 1 | No |
| 242 | Authority tier | S | 2 | 1 | No |
| 243 | Provision unit | S | 2 | 1 | No |
| 244 | Section number | S | 2 | 1 | No |
| 245 | Provision title | S | 2 | 1 | No |
| 246 | Chapter | S | 2 | 1 | No |
| 247 | Provision Version | S | 2, 3, 7 | 3 | Yes |
| 248 | Version status | S | 2 | 1 | No |
| 249 | Act status | S | 2 | 1 | No |
| 250 | Effective from date | S | 2 | 1 | No |
| 251 | Effective to date | S | 2 | 1 | No |
| 252 | Retrieved timestamp | S | 2 | 1 | No |
| 253 | Version note | S | 2 | 1 | No |
| 254 | Source URL | S | 2 | 1 | No |
| 255 | Parse OK flag | S | 2 | 1 | No |
| 256 | Has text flag | S | 2 | 1 | No |
| 257 | Amendment footnotes | S | 2 | 1 | No |
| 258 | Amended text markers | S | 2 | 1 | No |
| 259 | Concordance IDs | S | 2 | 1 | No |
| 260 | Chunk count | S | 2 | 1 | No |
| 261 | Legal Document | S | 2, 7 | 2 | No |
| 262 | Division | S | 2 | 1 | No |
| 263 | Case title | S | 2 | 1 | No |
| 264 | Citation | S | 2 | 1 | No |
| 265 | Neutral citation | S | 2 | 1 | No |
| 266 | Judgment date | S | 2 | 1 | No |
| 267 | Bench | S | 2, 5 | 2 | No |
| 268 | Author judge | S | 2, 5 | 2 | No |
| 269 | Parties | S | 2, 5 | 2 | No |
| 270 | Outcome line | S | 2 | 1 | No |
| 271 | Disposition | S | 2 | 1 | No |
| 272 | Has headnote flag | S | 2 | 1 | No |
| 273 | Provenance | S | 2 | 1 | No |
| 274 | License | S | 2 | 1 | No |
| 275 | Shared base library | P | — | — | No |
| 276 | Organization-private document | P | — | — | No |
| 277 | Amendment monitoring | P | — | — | No |
| 278 | Concordance | P | — | — | No |
| 279 | Notification | S | 2, 3 | 2 | No |
| 280 | Notification kind | S | 2 | 1 | No |
| 281 | Notification target ID | S | 2 | 1 | No |
| 282 | Read timestamp | S | 2 | 1 | No |
| 283 | Audit Log | S | 2, 3, 7 | 3 | Yes |
| 284 | Audit action | S | 2 | 1 | No |
| 285 | Audit target type | S | 2 | 1 | No |
| 286 | Audit target ID | S | 2 | 1 | No |
| 287 | Audit result | S | 2 | 1 | No |
| 288 | What the AI saw | P | — | — | No |
| 289 | Usage report | P | — | — | No |
| 290 | Backup Record | S | 2, 3, 7 | 3 | Yes |
| 291 | Backup status | S | 2 | 1 | No |
| 292 | Archive key | S | 2 | 1 | No |
| 293 | Archive SHA-256 | S | 2 | 1 | No |
| 294 | Archive size bytes | S | 2 | 1 | No |
| 295 | Backup operation | S | 2 | 1 | No |
| 296 | Backup Storage | S | 1 | 1 | Yes |
| 297 | Encryption | P | — | — | No |
| 298 | Cache | P | — | — | No |
| 299 | Vector store | P | — | — | No |
| 300 | Audit timestamp | S | 2 | 1 | No |
| 301 | Created timestamp | S | 2 | 1 | No |
| 302 | Updated timestamp | S | 2 | 1 | No |

---

## 10.3 Selection Criteria (SC) & Analysis

SC criteria: **1** Retained information; **2** Needed service; **3** Multiple attributes; **4** Common operation; **5** Common attributes; **6** Essential requirement. Select through **criterion 6** or **at least 3 of criteria 1–5**. Thirteen of the twenty-one probable classes remain selected (7 internal + 6 external collaborators).

| No. | Candidate | SC | Selected | Responsibility placement |
| ---: | :--- | :---: | :---: | :--- |
| 1 | User | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 2 | Case | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 3 | Case Document | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 4 | Research Task | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 5 | Argument | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 6 | Legal Provision | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 7 | Audit Log | 1, 2, 3, 4, 5 | Yes | Independent CRC class |
| 8 | Mail Service | 2, 6 | Yes | Independent CRC class |
| 9 | Authenticator App | 2, 6 | Yes | Independent CRC class |
| 10 | OCR | 2, 6 | Yes | Independent CRC class |
| 11 | LLM | 2, 6 | Yes | Independent CRC class |
| 12 | Legal Library Source | 2, 6 | Yes | Independent CRC class |
| 13 | Backup Storage | 2, 6 | Yes | Independent CRC class |
| 14 | Invitation | 1, 3 | No | User.invitations[] |
| 15 | Case Member | 1, 3 | No | Case.members[] |
| 16 | Passage | 1, 3 | No | Case Document.passages[] / Legal Provision.passages[] |
| 17 | Case Claim | 1, 3 | No | Case.claims[] |
| 18 | Advocate Correction | 1, 3 | No | Case.advocateCorrections[] |
| 19 | Analysis Version | 1, 3 | No | Argument.analysisVersions[] |
| 20 | Provision Version | 1, 3 | No | Legal Provision.versions[] |
| 21 | Backup Record | 1, 3 | No | User.backupRecords[] / Backup Storage |

### Selection Criteria — Analysis

- **`User`** retains identity, password hash, TOTP 2FA state, recovery key, sessions, notifications, and Admin user/backup orchestration. **`Invitation`** and **`Backup Record`** supply retained records under `User` rather than independent CRC classes.
- **`Case`** retains workspace metadata, owner/team **`Case Member`** access, knowledge-graph nodes (`Case Person`, `Case Event`, **`Case Claim`**, `Case Evidence`, `Case Finding`), and **`Advocate Correction`** entries kept separate from AI suggestions.
- **`Case Document`** retains file metadata, `local_only` guard, `Document Page` corrections, and split **`Passage`** chunks. It collaborates with `OCR`, `Case`, `Argument` (deletion flagging), and `User` (notifications).
- **`Research Task`** encapsulates the budgeted research state machine, checkpoints, stop reasons, partial-result gaps, and per-task usage metrics.
- **`Argument`** encapsulates dual-side and user-written arguments, the `RELIES_ON`/`COUNTERS` map, citation validation, critical review, Senior accept/reject decisions, <1s dispute highlighting, and **`Analysis Version`** snapshots/diffs.
- **`Legal Provision`** retains curated shared-base and org-private library identity, immutable **`Provision Version`** amendment chains, and `Legal Document` judgments, indexing library `Passage`s and flagging reliant arguments on updates.
- **`Audit Log`** enforces append-only ID/count/timing logging (never case text) and aggregates per-task and monthly usage reports from `Research Task`.
- **External collaborators (`Mail Service`, `Authenticator App`, `OCR`, `LLM`, `Legal Library Source`, `Backup Storage`)** pass via SC 2, 6 and have no outgoing collaborations.

---

## 10.4 CRC Cards

### 1. User

| Attributes | Methods |
| :--- | :--- |
| `-userId` | `+inviteUser()` |
| `-email` | `+resendInvitation()` |
| `-name` | `+revokeInvitation()` |
| `-role` | `+acceptInvitation()` |
| `-status` | `+signIn()` |
| `-passwordHash` | `+verifyTwoFactor()` |
| `-passwordChangedAt` | `+recoverWithKey()` |
| `-totpSecretEnc` | `+issueLoginReset()` |
| `-totpLastStep` | `+unlockAccount()` |
| `-recoveryKeyHash` | `+changePassword()` |
| `-mustReenroll2fa` | `+signOut()` |
| `-failedLogins` | `+signOutAllDevices()` |
| `-lockedUntil` | `+changeUserRole()` |
| `-sessionVersion` | `+deactivateUser()` |
| `-createdAt` | `+reactivateUser()` |
| `-invitations[]` | `+endUserSessions()` |
| `-sessions[]` | `+grantCaseAccess()` |
| `-notifications[]` | `+removeCaseAccess()` |
| `-backupRecords[]` | `+listAssignedCases()` |
|  | `+viewNotifications()` |
|  | `+markNotificationRead()` |
|  | `+startBackup()` |
|  | `+restoreBackup()` |

| Responsibility | Collaborator |
| :--- | :--- |
| Creates single-use hashed invitations, resends or revokes them, and sends login-reset links. | Mail Service |
| Pairs TOTP secrets during onboarding/recovery and verifies 6-digit codes on sign-in and password change. | Authenticator App |
| Locks accounts for 15 min after 5 failures, manages sessions, protects the last active Admin, and changes roles. | Audit Log |
| Creates cases, manages Junior/Clerk team access, transfers ownership, and triggers confirmed case deletion. | Case |
| Views and marks in-app notifications read; inspects filtered audit logs and usage reports (Admin). | Audit Log |
| Initiates encrypted backups and restores the installation from Backup Storage (Admin). | Backup Storage |

### 2. Case

| Attributes | Methods |
| :--- | :--- |
| `-caseId` | `+createCase()` |
| `-name` | `+editCaseDetails()` |
| `-thana` | `+addMember()` |
| `-district` | `+removeMember()` |
| `-court` | `+transferOwnership()` |
| `-caseNumbers[]` | `+closeCase()` |
| `-incidentDate` | `+reopenCase()` |
| `-firDate` | `+deleteCase()` |
| `-chargeSheetDate` | `+destroyDataKey()` |
| `-chargeFramedDate` | `+runCaseAnalysis()` |
| `-relevantDates` | `+buildKnowledgeGraph()` |
| `-chargedSections[]` | `+mergeMentions()` |
| `-jurisdiction` | `+compareClaims()` |
| `-status` | `+detectGaps()` |
| `-ownerUserId` | `+flagProceduralPoints()` |
| `-dekWrapped` | `+viewCaseSummary()` |
| `-members[]` | `+viewTimeline()` |
| `-documents[]` | `+viewKnowledgeGraph()` |
| `-persons[]` | `+comparePartyClaims()` |
| `-events[]` | `+correctExtractedItem()` |
| `-claims[]` | `+checkMembership()` |
| `-evidenceItems[]` |  |
| `-findings[]` |  |
| `-advocateCorrections[]` |  |
| `-createdAt` |  |
| `-updatedAt` |  |
| `-closedAt` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Maintains jurisdiction, dates, charged sections, open/closed lock, owner, and member RLS access. | User |
| Stores uploaded case documents and reads non-local-only passages for analysis and source viewing. | Case Document |
| Sends non-local-only passages to extract persons, events, claims, evidence items, and legal refs with exact quotes. | LLM |
| Builds the case knowledge graph in code, merges mentions, compares claims, detects gaps, and keeps advocate corrections separate. | — |
| Starts budgeted legal research tasks scoped strictly to this case. | Research Task |
| Logs case access events and AI-model context records without exposing case text in audit logs. | Audit Log |
| Deletes all case stores and destroys the per-case data key upon owner name-confirmation. | Case Document |

### 3. Case Document

| Attributes | Methods |
| :--- | :--- |
| `-docId` | `+uploadDocument()` |
| `-caseId` | `+validateFile()` |
| `-filename` | `+markLocalOnly()` |
| `-mimeType` | `+extractTextLayer()` |
| `-fileSizeBytes` | `+queueForOcr()` |
| `-sha256` | `+retryOcr()` |
| `-storageKey` | `+trackDocumentStatus()` |
| `-docType` | `+flagLowConfidencePages()` |
| `-localOnly` | `+correctPageText()` |
| `-status` | `+splitIntoPassages()` |
| `-errorMessage` | `+deleteDocument()` |
| `-pageCount` |  |
| `-ocrAvgConfidence` |  |
| `-hasHandwriting` |  |
| `-hasLowConfidencePages` |  |
| `-pages[]` |  |
| `-passages[]` |  |
| `-uploadedBy` |  |
| `-createdAt` |  |
| `-updatedAt` |  |
| `-processedAt` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Validates PDF/JPEG/PNG and <= 100 MB limit, extracts text layers in browser, and enforces local-only LLM exclusion. | — |
| Queues scanned pages for Bangla/English OCR, retries failed documents, and preserves page/word positions. | OCR |
| Flags handwritten or low-confidence pages for side-by-side correction and splits ready text into stable Passage IDs. | Case |
| Removes document passages on deletion and flags reliant arguments for re-check. | Argument |
| Emits status notifications when processing finishes, fails, or needs OCR review. | User |

### 4. Research Task

| Attributes | Methods |
| :--- | :--- |
| `-taskId` | `+startResearch()` |
| `-caseId` | `+applyBudgetLimits()` |
| `-startedBy` | `+planSearches()` |
| `-query` | `+hybridRetrieve()` |
| `-status` | `+followCitationsAndGraph()` |
| `-currentStep` | `+searchContraryAuthority()` |
| `-stepsUsed` | `+assessSufficiency()` |
| `-maxStepsBudget` | `+checkpointStep()` |
| `-tokensIn` | `+trackProgress()` |
| `-tokensOut` | `+cancelResearch()` |
| `-maxTokensBudget` | `+recordStopReason()` |
| `-costUsd` | `+returnPartialResult()` |
| `-maxCostUsdBudget` | `+viewResearchResult()` |
| `-latencyMs` | `+getUsageMetrics()` |
| `-stopReason` |  |
| `-cancelRequested` |  |
| `-isPartial` |  |
| `-unresolvedGaps[]` |  |
| `-checkpoints[]` |  |
| `-errorMessage` |  |
| `-createdAt` |  |
| `-updatedAt` |  |
| `-finishedAt` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Reads scoped non-local-only case passages and knowledge graph links under RLS. | Case |
| Selects dated provision versions for case dates and retrieves shared-base/org-private legal passages. | Legal Provision |
| Plans searches, follows citations, and checks contrary authority inside step, token, and cost budgets. | LLM |
| Checkpoints each step, handles cancellation, records explicit stop reason, and marks early stops partial with gaps. | User |
| Hands retrieved findings and context snapshots off for dual-side argument drafting. | Argument |
| Logs per-task token counts, cost, latency, stop reasons, and AI-context snapshots without case text in logs. | Audit Log |

### 5. Argument

| Attributes | Methods |
| :--- | :--- |
| `-argumentId` | `+generateArguments()` |
| `-caseId` | `+reportInsufficientMaterial()` |
| `-versionId` | `+runCriticalReview()` |
| `-taskId` | `+addUserArgument()` |
| `-side` | `+addCounterargument()` |
| `-title` | `+acceptArgument()` |
| `-summary` | `+rejectArgument()` |
| `-chargedSection` | `+viewUnsupportedArguments()` |
| `-statuteVersionNote` | `+openArgumentMap()` |
| `-supportLabel` | `+disputePremise()` |
| `-insufficientMaterial` | `+excludePremise()` |
| `-impactStatus` | `+highlightDependentArguments()` |
| `-affectedByPremiseIds[]` | `+recheckAffectedArguments()` |
| `-isUserWritten` | `+correctPremiseLink()` |
| `-decisionStatus` | `+saveAnalysisVersion()` |
| `-decisionReason` | `+compareVersions()` |
| `-decidedBy` | `+verifyCitations()` |
| `-decidedAt` | `+openCitedSource()` |
| `-criticalReview` | `+labelClaimSupport()` |
| `-contextSnapshot` | `+flagForRecheck()` |
| `-premiseLinks[]` |  |
| `-analysisVersions[]` |  |
| `-diffs[]` |  |
| `-createdAt` |  |
| `-updatedAt` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Requests dual-side argument drafting and one critical-review pass, flagging weak support and assumptions. | LLM |
| Reads linked claims/evidence, opens cited case passages highlighted at the exact page, and keeps rejected history. | Case |
| Verifies statute version notes and renders citations strictly from stored library metadata (rejecting bad IDs/quotes). | Legal Provision |
| Maintains RELIES_ON/COUNTERS map, highlights dependent args within 1 s on premise dispute, and versions diffs. | — |
| Records Senior Advocate accept/reject decisions with reasons and notifies members when arguments are flagged. | User |
| Records exact text sent to AI models ('what the AI saw') for transparent inspection. | Audit Log |

### 6. Legal Provision

| Attributes | Methods |
| :--- | :--- |
| `-provisionId` | `+installLibraryUpdate()` |
| `-actKey` | `+addPrivateDocument()` |
| `-actTitle` | `+selectApplicableVersion()` |
| `-canonicalAct` | `+viewProvisionVersions()` |
| `-canonicalSectionKey` | `+linkAmendmentVersion()` |
| `-jurisdiction` | `+indexLibraryPassages()` |
| `-authorityTier` | `+flagOutdatedArguments()` |
| `-unit` | `+viewOutdatedArguments()` |
| `-section` | `+retrieveLibraryPassages()` |
| `-title` |  |
| `-chapter` |  |
| `-libraryScope` |  |
| `-versions[]` |  |
| `-legalDocuments[]` |  |
| `-passages[]` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Fetches shared base-library updates (Penal Code, CrPC, Evidence Act, judgments) supplied by Legal Library Source. | Legal Library Source |
| Keeps provision identity separate from dated immutable versions linked by amendment chains and stores org-private docs separately. | — |
| Flags reliant arguments for review when a provision receives a new version, while preserving earlier analyses. | Argument |
| Notifies case members when reliant arguments are flagged after a provision update. | User |

### 7. Audit Log

| Attributes | Methods |
| :--- | :--- |
| `-id` | `+recordEvent()` |
| `-at` | `+recordAiContext()` |
| `-actorId` | `+viewAuditLog()` |
| `-action` | `+filterAuditLog()` |
| `-targetType` | `+viewWhatAiSaw()` |
| `-targetId` | `+generateUsageReport()` |
| `-caseId` |  |
| `-ip` |  |
| `-result` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Appends immutable records of sign-ins, failed logins, case access, and AI calls (IDs, counts, timings only — never case text). | — |
| Retains entries after case/user deletion and serves Admin filters by user, case, event type, and date. | — |
| Aggregates per-task and monthly token, cost, latency, and stop-reason metrics for Admin usage reports. | Research Task |

### 8. Mail Service

| Attributes | Methods |
| :--- | :--- |
| `-mailId` | `+sendInvitationEmail()` |
| `-recipientAddress` | `+sendLoginResetEmail()` |
| `-messageType` | `+getDeliveryStatus()` |
| `-content` |  |
| `-sentAt` |  |
| `-deliveryStatus` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Delivers single-use onboarding invitation links and Admin-issued login-reset links. | — |

### 9. Authenticator App

| Attributes | Methods |
| :--- | :--- |
| `-issuerName` | `+pairTotpSecret()` |
| `-accountEmail` | `+supplyTotpCode()` |
| `-totpSecretRef` |  |
| `-timeStepSeconds` |  |
| `-lastVerifiedStep` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Pairs a user's TOTP secret and supplies 6-digit 2FA verification codes. | — |

### 10. OCR

| Attributes | Methods |
| :--- | :--- |
| `-engineName` | `+extractBanglaEnglishText()` |
| `-pageImageKey` | `+detectHandwriting()` |
| `-languageHint` | `+returnWordBoxes()` |
| `-extractedText` |  |
| `-confidenceScore` |  |
| `-wordBoxes[]` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Extracts Bangla/English text, word positions, confidence scores, and handwriting flags from scanned pages. | — |

### 11. LLM

| Attributes | Methods |
| :--- | :--- |
| `-modelName` | `+extractCaseEntities()` |
| `-providerMode` | `+planResearchSearches()` |
| `-promptVersion` | `+checkContraryAuthority()` |
| `-contextPassages[]` | `+draftDualSideArguments()` |
| `-tokensUsed` | `+reviewArgumentsCritically()` |
| `-latencyMs` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Extracts structured entities/claims from passages, plans research checks, and drafts/critically reviews arguments. | — |

### 12. Legal Library Source

| Attributes | Methods |
| :--- | :--- |
| `-sourceName` | `+supplyLibraryUpdate()` |
| `-releaseVersion` | `+verifyUpdateChecksum()` |
| `-jurisdiction` |  |
| `-manifestUrl` |  |
| `-checksumSha256` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Supplies versioned shared base-library updates (statutes, amendments, judgments) for Admin installation. | — |

### 13. Backup Storage

| Attributes | Methods |
| :--- | :--- |
| `-storageLocation` | `+storeEncryptedBackup()` |
| `-archiveKey` | `+returnEncryptedBackup()` |
| `-archiveSha256` |  |
| `-sizeBytes` |  |
| `-encryptedAt` |  |

| Responsibility | Collaborator |
| :--- | :--- |
| Stores and returns encrypted installation backup archives. | — |

---

## 10.5 CRC Diagram

The consolidated CRC diagram shows all **13** final classes (7 internal + 6 external) and **29** directed one-way collaborations matching Section 10.4 one-to-one. Editable Lucidchart diagram: [Justitia — Class-Based Modeling (CRC)](https://lucid.app/lucidchart/5b54e3da-7846-4717-85fb-bc02fdce4d94/edit?referringApp=other+mcp+clients).

| # | From | To | Interaction label |
| ---: | :--- | :--- | :--- |
| 1 | User | Mail Service | Send invite & reset link |
| 2 | User | Authenticator App | Pair 2FA & verify code |
| 3 | User | Backup Storage | Start backup & restore |
| 4 | User | Audit Log | Log auth & query audit/usage |
| 5 | User | Case | Create, manage team, transfer & delete |
| 6 | Case | User | Check membership & notify |
| 7 | Case | Case Document | Contain docs & read passages |
| 8 | Case | LLM | Extract persons, events & claims |
| 9 | Case | Research Task | Launch budgeted research |
| 10 | Case | Audit Log | Log case access & AI text |
| 11 | Case Document | OCR | OCR scanned pages |
| 12 | Case Document | Case | Supply passages & doc progress |
| 13 | Case Document | Argument | Flag args on doc delete |
| 14 | Case Document | User | Notify doc done, failed or review |
| 15 | Research Task | Case | Read case graph & passages |
| 16 | Research Task | Legal Provision | Retrieve dated statutes & judgments |
| 17 | Research Task | LLM | Plan searches & check contrary law |
| 18 | Research Task | Argument | Hand off findings for drafting |
| 19 | Research Task | User | Report progress & notify stop |
| 20 | Research Task | Audit Log | Record usage, latency & AI text |
| 21 | Argument | LLM | Draft dual-side args & critical review |
| 22 | Argument | Case | Read claims, evidence & open source |
| 23 | Argument | Legal Provision | Verify statute version & cite library |
| 24 | Argument | User | Record Senior decision & notify flags |
| 25 | Argument | Audit Log | Record AI context snapshot |
| 26 | Legal Provision | Legal Library Source | Fetch shared library updates |
| 27 | Legal Provision | Argument | Flag args on provision update |
| 28 | Legal Provision | User | Notify flagged arguments |
| 29 | Audit Log | Research Task | Aggregate token, cost & stop metrics |
