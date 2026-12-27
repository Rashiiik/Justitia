# 12. Data Flow Modeling

Data flow modeling shows how data enters **Justitia**, how it is transformed by processes, where it is stored, and how it leaves the system. The model is drawn as a hierarchy of **20 leveled data flow diagrams (DFDs)** matching the 20-level hierarchy of the Use Case Diagrams one-to-one: Level 0 presents the entire system as a single context bubble with zero internal stores; Level 1 partitions Justitia into its four core modules (`1.1`–`1.4`) plus the shared `Database` store; Levels `1.1`–`1.4` decompose each module into its 14 sub-processes; and Levels `1.1.1`–`1.4.3` refine every sub-process into concrete leaf functional processes grounded in **FR-01 to FR-75**.

To construct and verify the data flow model:
- Identify all boundary inputs and outputs from the user stories, functional requirements, and use cases.
- Draw the Level 0 context diagram with a single process bubble (`0`) and all ten external entities/systems.
- Partition Level 0 into four Level 1 modules (`1.1`–`1.4`), adding the `Database` store and inter-module flows.
- Refine each module (`1.n`) and sub-process (`1.n.m`) into lower-level DFDs using globally numbered data-noun flows `(1)`–`(195)`.
- Audit strict parent-child balancing at every level (zero black holes, zero miracles, zero verb-headed labels, zero illegal direct store/entity links).

**Editable Lucidchart document (20 pages):** [Justitia — Data Flow Diagrams](https://lucid.app/lucidchart/e24b352f-2fc8-49e2-a4b9-c3dae2800785/edit?referringApp=other+mcp+clients)

## 12.1 Diagram Hierarchy & Balancing Summary

| Page | Level | Diagram Title | Processes | Boundary In | Boundary Out | Internal / DB Flows |
| ---: | :--- | :--- | ---: | ---: | ---: | ---: |
| 1 | 0 | Level 0 - Justitia | 1 | 55 | 55 | 0 |
| 2 | 1 | Level 1 - Justitia | 4 | 55 | 55 | 67 |
| 3 | 1.1 | Level 1.1 - Access Control | 4 | 19 | 23 | 15 |
| 4 | 1.2 | Level 1.2 - Case Preparation | 3 | 16 | 17 | 15 |
| 5 | 1.3 | Level 1.3 - Legal Reasoning | 4 | 17 | 16 | 15 |
| 6 | 1.4 | Level 1.4 - Organization Administration | 3 | 19 | 15 | 12 |
| 7 | 1.1.1 | Level 1.1.1 - Onboarding | 3 | 5 | 5 | 4 |
| 8 | 1.1.2 | Level 1.1.2 - Authentication | 3 | 7 | 9 | 5 |
| 9 | 1.1.3 | Level 1.1.3 - Account Recovery | 2 | 4 | 4 | 3 |
| 10 | 1.1.4 | Level 1.1.4 - User Administration | 3 | 3 | 5 | 4 |
| 11 | 1.2.1 | Level 1.2.1 - Case Management | 3 | 6 | 7 | 4 |
| 12 | 1.2.2 | Level 1.2.2 - Document Intake | 4 | 7 | 6 | 7 |
| 13 | 1.2.3 | Level 1.2.3 - Case Analysis | 4 | 4 | 5 | 8 |
| 14 | 1.3.1 | Level 1.3.1 - Legal Research | 4 | 7 | 7 | 7 |
| 15 | 1.3.2 | Level 1.3.2 - Argument Management | 3 | 5 | 6 | 4 |
| 16 | 1.3.3 | Level 1.3.3 - Argument Map | 2 | 5 | 4 | 3 |
| 17 | 1.3.4 | Level 1.3.4 - Citation Verification | 2 | 3 | 2 | 4 |
| 18 | 1.4.1 | Level 1.4.1 - Legal Library Management | 3 | 4 | 6 | 3 |
| 19 | 1.4.2 | Level 1.4.2 - Audit and Transparency | 3 | 14 | 7 | 4 |
| 20 | 1.4.3 | Level 1.4.3 - Data Protection | 2 | 3 | 4 | 3 |

## 12.2 Master Numbered Data Flow Dictionary

All **195** atomic data flows are numbered once and projected strictly onto every parent level:

| # | Data Flow (Noun Phrase) | From | To |
| ---: | :--- | :--- | :--- |
| (1) | Invitation email, role, expiry, case IDs | Admin | 1.1.1.1 Invitation Issuance |
| (2) | Invitation token hash and metadata | 1.1.1.1 Invitation Issuance | Database |
| (3) | Single-use invitation link email | 1.1.1.1 Invitation Issuance | Mail Service |
| (4) | Invitation email delivery status | Mail Service | 1.1.1.2 Invitation Lifecycle |
| (5) | Invitation resend or revocation request | Admin | 1.1.1.2 Invitation Lifecycle |
| (6) | Revoked or refreshed invitation record | 1.1.1.2 Invitation Lifecycle | Database |
| (7) | Replacement invitation link email | 1.1.1.2 Invitation Lifecycle | Mail Service |
| (8) | Invitation status confirmation | 1.1.1.2 Invitation Lifecycle | Admin |
| (9) | Invitation token, name, password, recovery confirmation | Clerk | 1.1.1.3 Account Activation & 2FA Setup |
| (10) | Pending invitation record | Database | 1.1.1.3 Account Activation & 2FA Setup |
| (11) | TOTP secret setup parameters | 1.1.1.3 Account Activation & 2FA Setup | Authenticator App |
| (12) | TOTP pairing verification code | Authenticator App | 1.1.1.3 Account Activation & 2FA Setup |
| (13) | New user account, password hash, TOTP secret | 1.1.1.3 Account Activation & 2FA Setup | Database |
| (14) | Account activation result and recovery key | 1.1.1.3 Account Activation & 2FA Setup | Clerk |
| (15) | Sign-in email, password, 6-digit 2FA code | Senior Advocate | 1.1.2.1 Credential & 2FA Sign-In |
| (16) | Sign-in email, password, 6-digit 2FA code | Junior Advocate | 1.1.2.1 Credential & 2FA Sign-In |
| (17) | Sign-in email, password, 6-digit 2FA code | Clerk | 1.1.2.1 Credential & 2FA Sign-In |
| (18) | Sign-in email, password, 6-digit 2FA code | Admin | 1.1.2.1 Credential & 2FA Sign-In |
| (19) | User credentials, role, lock state | Database | 1.1.2.1 Credential & 2FA Sign-In |
| (20) | 2FA verification challenge | 1.1.2.1 Credential & 2FA Sign-In | Authenticator App |
| (21) | 6-digit TOTP response code | Authenticator App | 1.1.2.1 Credential & 2FA Sign-In |
| (22) | Sign-in outcome and attempt count | 1.1.2.1 Credential & 2FA Sign-In | 1.1.2.2 Lockout & Session Control |
| (23) | Authentication attempt audit record | 1.1.2.1 Credential & 2FA Sign-In | 1.4.2.1 Audit Event Recording |
| (24) | Session token and 15-minute lock record | 1.1.2.2 Lockout & Session Control | Database |
| (25) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Senior Advocate |
| (26) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Junior Advocate |
| (27) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Clerk |
| (28) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Admin |
| (29) | Sign-out or all-device sign-out request | Junior Advocate | 1.1.2.2 Lockout & Session Control |
| (30) | Verified user identity and role scope | 1.1.2.2 Lockout & Session Control | 1.2.1.3 Case Listing & Lifecycle |
| (31) | Authorized advocate role context | 1.1.2.2 Lockout & Session Control | 1.3.1.1 Research Task Configuration |
| (32) | Current password, new password, 2FA code | Senior Advocate | 1.1.2.3 Password Change |
| (33) | Stored password hash and TOTP secret | Database | 1.1.2.3 Password Change |
| (34) | Updated Argon2id password hash | 1.1.2.3 Password Change | Database |
| (35) | Password change confirmation | 1.1.2.3 Password Change | Senior Advocate |
| (36) | Recovery key and new TOTP pairing request | Junior Advocate | 1.1.3.1 Recovery-Key 2FA Reset |
| (37) | Stored recovery key hash | Database | 1.1.3.1 Recovery-Key 2FA Reset |
| (38) | Replacement TOTP secret payload | 1.1.3.1 Recovery-Key 2FA Reset | Authenticator App |
| (39) | Replacement TOTP confirmation code | Authenticator App | 1.1.3.1 Recovery-Key 2FA Reset |
| (40) | New TOTP secret and rotated recovery key | 1.1.3.1 Recovery-Key 2FA Reset | Database |
| (41) | 2FA recovery confirmation and new key | 1.1.3.1 Recovery-Key 2FA Reset | Junior Advocate |
| (42) | Target user identifier for login reset | Admin | 1.1.3.2 Admin Login-Reset Issuance |
| (43) | Single-use login-reset token hash | 1.1.3.2 Admin Login-Reset Issuance | Database |
| (44) | Login-reset link email | 1.1.3.2 Admin Login-Reset Issuance | Mail Service |
| (45) | Login-reset email delivery status | Mail Service | 1.1.3.2 Admin Login-Reset Issuance |
| (46) | Login-reset dispatch status | 1.1.3.2 Admin Login-Reset Issuance | Admin |
| (47) | User ID, role change, deactivation or reactivation data | Admin | 1.1.4.1 Role & Status Management |
| (48) | Active Admin count and user record | Database | 1.1.4.1 Role & Status Management |
| (49) | Updated role, account status, revoked sessions | 1.1.4.1 Role & Status Management | Database |
| (50) | User administration outcome | 1.1.4.1 Role & Status Management | Admin |
| (51) | Role or status change audit record | 1.1.4.1 Role & Status Management | 1.4.2.1 Audit Event Recording |
| (52) | User ID and case access assignment change | Admin | 1.1.4.2 Case Access Assignment |
| (53) | Case membership grant or removal record | 1.1.4.2 Case Access Assignment | Database |
| (54) | Updated user case-access permissions | 1.1.4.2 Case Access Assignment | 1.2.1.2 Case Team & Ownership |
| (55) | Case access confirmation | 1.1.4.2 Case Access Assignment | Admin |
| (56) | Locked user identifier | Admin | 1.1.4.3 Account Unlock |
| (57) | Cleared lockout record | 1.1.4.3 Account Unlock | Database |
| (58) | Account unlock confirmation | 1.1.4.3 Account Unlock | Admin |
| (59) | Case jurisdiction, dates, charged sections | Senior Advocate | 1.2.1.1 Case Creation & Editing |
| (60) | Case record and owner assignment | 1.2.1.1 Case Creation & Editing | Database |
| (61) | Saved case identifier and details | 1.2.1.1 Case Creation & Editing | Senior Advocate |
| (62) | Case team member additions or removals | Senior Advocate | 1.2.1.2 Case Team & Ownership |
| (63) | Case ownership transfer details | Admin | 1.2.1.2 Case Team & Ownership |
| (64) | Updated case members and owner record | 1.2.1.2 Case Team & Ownership | Database |
| (65) | Ownership transfer confirmation | 1.2.1.2 Case Team & Ownership | Admin |
| (66) | Updated case team roster | 1.2.1.2 Case Team & Ownership | Senior Advocate |
| (67) | Case close or reopen status instruction | Senior Advocate | 1.2.1.3 Case Listing & Lifecycle |
| (68) | Assigned cases and processing statuses | Database | 1.2.1.3 Case Listing & Lifecycle |
| (69) | Updated case open or closed status | 1.2.1.3 Case Listing & Lifecycle | Database |
| (70) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Senior Advocate |
| (71) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Junior Advocate |
| (72) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Clerk |
| (73) | Case access audit record | 1.2.1.3 Case Listing & Lifecycle | 1.4.2.1 Audit Event Recording |
| (74) | Case PDF/image file, document type, local-only flag | Senior Advocate | 1.2.2.1 File Upload & Validation |
| (75) | Case PDF/image file, document type, local-only flag | Junior Advocate | 1.2.2.1 File Upload & Validation |
| (76) | Case PDF/image file, document type, local-only flag | Clerk | 1.2.2.1 File Upload & Validation |
| (77) | Validated document metadata and storage reference | 1.2.2.1 File Upload & Validation | Database |
| (78) | Validated PDF or scanned image file | 1.2.2.1 File Upload & Validation | 1.2.2.2 Text Layer & OCR Processing |
| (79) | File validation acceptance or rejection reason | 1.2.2.1 File Upload & Validation | Clerk |
| (80) | Scanned page images for Bangla/English OCR | 1.2.2.2 Text Layer & OCR Processing | OCR |
| (81) | OCR text, confidence scores, word bounding boxes | OCR | 1.2.2.2 Text Layer & OCR Processing |
| (82) | Extracted page text and OCR confidence metadata | 1.2.2.2 Text Layer & OCR Processing | Database |
| (83) | Raw text layer and low-confidence page flags | 1.2.2.2 Text Layer & OCR Processing | 1.2.2.3 OCR Review & Passage Splitting |
| (84) | Corrected OCR page text | Clerk | 1.2.2.3 OCR Review & Passage Splitting |
| (85) | Corrected OCR page text | Junior Advocate | 1.2.2.3 OCR Review & Passage Splitting |
| (86) | Reviewed text and stable-ID passage chunks | 1.2.2.3 OCR Review & Passage Splitting | Database |
| (87) | Non-local-only passage chunks with IDs | 1.2.2.3 OCR Review & Passage Splitting | 1.2.3.1 Entity & Claim Extraction |
| (88) | OCR review and document-ready alert payload | 1.2.2.3 OCR Review & Passage Splitting | 1.4.2.3 Notifications & Usage Reporting |
| (89) | OCR retry or document deletion instruction | Senior Advocate | 1.2.2.4 Document Status & Deletion |
| (90) | Document processing status records | Database | 1.2.2.4 Document Status & Deletion |
| (91) | Purged document, passage, and extracted item records | 1.2.2.4 Document Status & Deletion | Database |
| (92) | Deleted document reference for premise recheck | 1.2.2.4 Document Status & Deletion | 1.3.3.1 Map Display & Premise Dispute |
| (93) | Document status or deletion confirmation | 1.2.2.4 Document Status & Deletion | Senior Advocate |
| (94) | Non-local-only passage batch and extraction schema | 1.2.3.1 Entity & Claim Extraction | LLM |
| (95) | Extracted entities, events, claims, evidence, quotes JSON | LLM | 1.2.3.1 Entity & Claim Extraction |
| (96) | Exact extraction prompt and passage context | 1.2.3.1 Entity & Claim Extraction | 1.4.2.2 AI Context Snapshot & Inspection |
| (97) | Extracted items with quotes and claim attributes | 1.2.3.1 Entity & Claim Extraction | Database |
| (98) | Structured extracted item references | 1.2.3.1 Entity & Claim Extraction | 1.2.3.2 Knowledge Graph Construction |
| (99) | Knowledge graph nodes, edges, merged mentions | 1.2.3.2 Knowledge Graph Construction | Database |
| (100) | Merged event and person graph links | 1.2.3.2 Knowledge Graph Construction | 1.2.3.3 Claim Comparison & Gap Detection |
| (101) | Case graph links for multi-hop lookup | 1.2.3.2 Knowledge Graph Construction | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (102) | Claim comparison statuses, gaps, procedural flags | 1.2.3.3 Claim Comparison & Gap Detection | Database |
| (103) | Contradictions, gaps, and procedural warnings | 1.2.3.3 Claim Comparison & Gap Detection | 1.2.3.4 Summary View & Item Correction |
| (104) | Case summary graph, timeline, and claims | Database | 1.2.3.4 Summary View & Item Correction |
| (105) | Manual item or graph link correction | Senior Advocate | 1.2.3.4 Summary View & Item Correction |
| (106) | Manual item or graph link correction | Junior Advocate | 1.2.3.4 Summary View & Item Correction |
| (107) | Separate user-correction record | 1.2.3.4 Summary View & Item Correction | Database |
| (108) | Case summary, timeline, contradictions, gaps | 1.2.3.4 Summary View & Item Correction | Senior Advocate |
| (109) | Case summary, timeline, contradictions, gaps | 1.2.3.4 Summary View & Item Correction | Junior Advocate |
| (110) | Research question or charged section, budget choice | Senior Advocate | 1.3.1.1 Research Task Configuration |
| (111) | Research question or charged section, budget choice | Junior Advocate | 1.3.1.1 Research Task Configuration |
| (112) | Admin-configured step and token limits | Database | 1.3.1.1 Research Task Configuration |
| (113) | Research task record | 1.3.1.1 Research Task Configuration | Database |
| (114) | Scoped query, case dates, budget parameters | 1.3.1.1 Research Task Configuration | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (115) | Case date and cited provision lookup criteria | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.4.1.3 Provision Version Selection |
| (116) | Applicable dated provision version passages | 1.4.1.3 Provision Version Selection | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (117) | Research query and retrieved passage hits | 1.3.1.2 Hybrid Retrieval & Graph Search | LLM |
| (118) | Planned search queries and contrary-authority terms | LLM | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (119) | Exact research prompt and passage context | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.4.2.2 AI Context Snapshot & Inspection |
| (120) | Step results, citations, token usage metrics | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.3.1.3 Checkpoint & Cancellation |
| (121) | Task cancellation request | Junior Advocate | 1.3.1.3 Checkpoint & Cancellation |
| (122) | Step checkpoint and stop-reason state | 1.3.1.3 Checkpoint & Cancellation | Database |
| (123) | Research completion or stop alert and usage metrics | 1.3.1.3 Checkpoint & Cancellation | 1.4.2.3 Notifications & Usage Reporting |
| (124) | Accumulated findings and stop reason | 1.3.1.3 Checkpoint & Cancellation | 1.3.1.4 Research Result Finalization |
| (125) | Final complete or partial research result | 1.3.1.4 Research Result Finalization | Database |
| (126) | Research findings and open-gap summary | 1.3.1.4 Research Result Finalization | 1.3.2.1 Dual-Side Argument Drafting |
| (127) | Research result, open gaps, progress metrics | 1.3.1.4 Research Result Finalization | Senior Advocate |
| (128) | Research result, open gaps, progress metrics | 1.3.1.4 Research Result Finalization | Junior Advocate |
| (129) | Research findings and dual-side drafting prompt | 1.3.2.1 Dual-Side Argument Drafting | LLM |
| (130) | Proposed dual-side arguments with passage IDs | LLM | 1.3.2.1 Dual-Side Argument Drafting |
| (131) | Exact argument-drafting AI context | 1.3.2.1 Dual-Side Argument Drafting | 1.4.2.2 AI Context Snapshot & Inspection |
| (132) | Proposed arguments and insufficient-material flags | 1.3.2.1 Dual-Side Argument Drafting | 1.3.2.2 Critical Review Pass |
| (133) | Proposed arguments for critical-review pass | 1.3.2.2 Critical Review Pass | LLM |
| (134) | Weak-support and assumption findings | LLM | 1.3.2.2 Critical Review Pass |
| (135) | Candidate citations and exact quotes | 1.3.2.2 Critical Review Pass | 1.3.4.1 Citation ID & Quote Validation |
| (136) | Drafted arguments and critical-review notes | 1.3.2.2 Critical Review Pass | Database |
| (137) | User-written argument or counterargument | Junior Advocate | 1.3.2.3 User Argument & Senior Decision |
| (138) | Argument accept or reject decision and reason | Senior Advocate | 1.3.2.3 User Argument & Senior Decision |
| (139) | Proposed arguments awaiting review | Database | 1.3.2.3 User Argument & Senior Decision |
| (140) | Accepted, rejected, and user-written arguments | 1.3.2.3 User Argument & Senior Decision | Database |
| (141) | Arguments and premise links for map view | 1.3.2.3 User Argument & Senior Decision | 1.3.3.1 Map Display & Premise Dispute |
| (142) | Argument list, review notes, decision history | 1.3.2.3 User Argument & Senior Decision | Senior Advocate |
| (143) | Premise dispute, exclusion, or link-correction data | Senior Advocate | 1.3.3.1 Map Display & Premise Dispute |
| (144) | Premise dispute, exclusion, or link-correction data | Junior Advocate | 1.3.3.1 Map Display & Premise Dispute |
| (145) | Argument map nodes and RELIES_ON/COUNTERS edges | Database | 1.3.3.1 Map Display & Premise Dispute |
| (146) | Disputed premise and dependent argument IDs | 1.3.3.1 Map Display & Premise Dispute | 1.3.3.2 Dependent Recheck & Versioning |
| (147) | Highlighted dependent argument map | 1.3.3.1 Map Display & Premise Dispute | Senior Advocate |
| (148) | Highlighted dependent argument map | 1.3.3.1 Map Display & Premise Dispute | Junior Advocate |
| (149) | Rechecked argument flags and version snapshot | 1.3.3.2 Dependent Recheck & Versioning | Database |
| (150) | Analysis version history and diff comparison | 1.3.3.2 Dependent Recheck & Versioning | Senior Advocate |
| (151) | Analysis version history and diff comparison | 1.3.3.2 Dependent Recheck & Versioning | Junior Advocate |
| (152) | Stored passage metadata and canonical quotes | Database | 1.3.4.1 Citation ID & Quote Validation |
| (153) | Validated citation records and rejected ID flags | 1.3.4.1 Citation ID & Quote Validation | Database |
| (154) | Verified claim-passage pairs | 1.3.4.1 Citation ID & Quote Validation | 1.3.4.2 Support Labelling & Source View |
| (155) | Support strength labels and weak-support flags | 1.3.4.2 Support Labelling & Source View | Database |
| (156) | Citation click reference | Senior Advocate | 1.3.4.2 Support Labelling & Source View |
| (157) | Citation click reference | Junior Advocate | 1.3.4.2 Support Labelling & Source View |
| (158) | Source page view with highlighted passage | 1.3.4.2 Support Labelling & Source View | Senior Advocate |
| (159) | Source page view with highlighted passage | 1.3.4.2 Support Labelling & Source View | Junior Advocate |
| (160) | Shared library update installation instruction | Admin | 1.4.1.1 Shared Library Update Intake |
| (161) | Library update package request metadata | 1.4.1.1 Shared Library Update Intake | Legal Library Source |
| (162) | Curated statute and judgment update package | Legal Library Source | 1.4.1.1 Shared Library Update Intake |
| (163) | New dated provision version and amendment links | 1.4.1.1 Shared Library Update Intake | Database |
| (164) | Superseded provision ID for argument recheck | 1.4.1.1 Shared Library Update Intake | 1.3.3.1 Map Display & Premise Dispute |
| (165) | Outdated-argument alert payload | 1.4.1.1 Shared Library Update Intake | 1.4.2.3 Notifications & Usage Reporting |
| (166) | Organization-private legal document file | Admin | 1.4.1.2 Private Document Intake |
| (167) | Isolated private library passage records | 1.4.1.2 Private Document Intake | Database |
| (168) | Private document indexing confirmation | 1.4.1.2 Private Document Intake | Admin |
| (169) | Dated provision versions and amendment history | Database | 1.4.1.3 Provision Version Selection |
| (170) | Provision version history display | 1.4.1.3 Provision Version Selection | Senior Advocate |
| (171) | Append-only ID-only audit log entries | 1.4.2.1 Audit Event Recording | Database |
| (172) | Audit log user, case, event, date filters | Admin | 1.4.2.1 Audit Event Recording |
| (173) | Filtered audit log records | Database | 1.4.2.1 Audit Event Recording |
| (174) | Filtered audit log report | 1.4.2.1 Audit Event Recording | Admin |
| (175) | Stored exact AI prompt/context snapshot | 1.4.2.2 AI Context Snapshot & Inspection | Database |
| (176) | AI transparency snapshot lookup ID | Senior Advocate | 1.4.2.2 AI Context Snapshot & Inspection |
| (177) | AI transparency snapshot lookup ID | Junior Advocate | 1.4.2.2 AI Context Snapshot & Inspection |
| (178) | Exact text sent to AI model record | 1.4.2.2 AI Context Snapshot & Inspection | Senior Advocate |
| (179) | Exact text sent to AI model record | 1.4.2.2 AI Context Snapshot & Inspection | Junior Advocate |
| (180) | In-app notification and task usage metric records | 1.4.2.3 Notifications & Usage Reporting | Database |
| (181) | Usage report period parameters | Admin | 1.4.2.3 Notifications & Usage Reporting |
| (182) | Per-task and monthly token/cost/latency report | 1.4.2.3 Notifications & Usage Reporting | Admin |
| (183) | In-app case alerts | 1.4.2.3 Notifications & Usage Reporting | Senior Advocate |
| (184) | In-app case alerts | 1.4.2.3 Notifications & Usage Reporting | Junior Advocate |
| (185) | In-app document processing alerts | 1.4.2.3 Notifications & Usage Reporting | Clerk |
| (186) | Case deletion confirmation name | Senior Advocate | 1.4.3.1 Case Deletion & Key Destruction |
| (187) | Wiped case records, vectors, graph, destroyed data key | 1.4.3.1 Case Deletion & Key Destruction | Database |
| (188) | Case deletion audit record (IDs only) | 1.4.3.1 Case Deletion & Key Destruction | 1.4.2.1 Audit Event Recording |
| (189) | Case erasure confirmation | 1.4.3.1 Case Deletion & Key Destruction | Senior Advocate |
| (190) | Backup or restore passphrase and archive selection | Admin | 1.4.3.2 Encrypted Backup & Restore |
| (191) | Installation database snapshot for backup | Database | 1.4.3.2 Encrypted Backup & Restore |
| (192) | Encrypted backup archive | 1.4.3.2 Encrypted Backup & Restore | Backup Storage |
| (193) | Encrypted backup archive for restore | Backup Storage | 1.4.3.2 Encrypted Backup & Restore |
| (194) | Restored installation records | 1.4.3.2 Encrypted Backup & Restore | Database |
| (195) | Backup or restore status confirmation | 1.4.3.2 Encrypted Backup & Restore | Admin |

## 12.3 Level-by-Level Flow Tables

### Level 0 - Justitia
*Context Diagram — Legal Case Research & Analysis System*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (1) | Invitation email, role, expiry, case IDs | Admin | 0 Justitia |
| (3) | Single-use invitation link email | 0 Justitia | Mail Service |
| (4) | Invitation email delivery status | Mail Service | 0 Justitia |
| (5) | Invitation resend or revocation request | Admin | 0 Justitia |
| (7) | Replacement invitation link email | 0 Justitia | Mail Service |
| (8) | Invitation status confirmation | 0 Justitia | Admin |
| (9) | Invitation token, name, password, recovery confirmation | Clerk | 0 Justitia |
| (11) | TOTP secret setup parameters | 0 Justitia | Authenticator App |
| (12) | TOTP pairing verification code | Authenticator App | 0 Justitia |
| (14) | Account activation result and recovery key | 0 Justitia | Clerk |
| (15) | Sign-in email, password, 6-digit 2FA code | Senior Advocate | 0 Justitia |
| (16) | Sign-in email, password, 6-digit 2FA code | Junior Advocate | 0 Justitia |
| (17) | Sign-in email, password, 6-digit 2FA code | Clerk | 0 Justitia |
| (18) | Sign-in email, password, 6-digit 2FA code | Admin | 0 Justitia |
| (20) | 2FA verification challenge | 0 Justitia | Authenticator App |
| (21) | 6-digit TOTP response code | Authenticator App | 0 Justitia |
| (25) | Authenticated session or lock notice | 0 Justitia | Senior Advocate |
| (26) | Authenticated session or lock notice | 0 Justitia | Junior Advocate |
| (27) | Authenticated session or lock notice | 0 Justitia | Clerk |
| (28) | Authenticated session or lock notice | 0 Justitia | Admin |
| (29) | Sign-out or all-device sign-out request | Junior Advocate | 0 Justitia |
| (32) | Current password, new password, 2FA code | Senior Advocate | 0 Justitia |
| (35) | Password change confirmation | 0 Justitia | Senior Advocate |
| (36) | Recovery key and new TOTP pairing request | Junior Advocate | 0 Justitia |
| (38) | Replacement TOTP secret payload | 0 Justitia | Authenticator App |
| (39) | Replacement TOTP confirmation code | Authenticator App | 0 Justitia |
| (41) | 2FA recovery confirmation and new key | 0 Justitia | Junior Advocate |
| (42) | Target user identifier for login reset | Admin | 0 Justitia |
| (44) | Login-reset link email | 0 Justitia | Mail Service |
| (45) | Login-reset email delivery status | Mail Service | 0 Justitia |
| (46) | Login-reset dispatch status | 0 Justitia | Admin |
| (47) | User ID, role change, deactivation or reactivation data | Admin | 0 Justitia |
| (50) | User administration outcome | 0 Justitia | Admin |
| (52) | User ID and case access assignment change | Admin | 0 Justitia |
| (55) | Case access confirmation | 0 Justitia | Admin |
| (56) | Locked user identifier | Admin | 0 Justitia |
| (58) | Account unlock confirmation | 0 Justitia | Admin |
| (59) | Case jurisdiction, dates, charged sections | Senior Advocate | 0 Justitia |
| (61) | Saved case identifier and details | 0 Justitia | Senior Advocate |
| (62) | Case team member additions or removals | Senior Advocate | 0 Justitia |
| (63) | Case ownership transfer details | Admin | 0 Justitia |
| (65) | Ownership transfer confirmation | 0 Justitia | Admin |
| (66) | Updated case team roster | 0 Justitia | Senior Advocate |
| (67) | Case close or reopen status instruction | Senior Advocate | 0 Justitia |
| (70) | Assigned case list and status | 0 Justitia | Senior Advocate |
| (71) | Assigned case list and status | 0 Justitia | Junior Advocate |
| (72) | Assigned case list and status | 0 Justitia | Clerk |
| (74) | Case PDF/image file, document type, local-only flag | Senior Advocate | 0 Justitia |
| (75) | Case PDF/image file, document type, local-only flag | Junior Advocate | 0 Justitia |
| (76) | Case PDF/image file, document type, local-only flag | Clerk | 0 Justitia |
| (79) | File validation acceptance or rejection reason | 0 Justitia | Clerk |
| (80) | Scanned page images for Bangla/English OCR | 0 Justitia | OCR |
| (81) | OCR text, confidence scores, word bounding boxes | OCR | 0 Justitia |
| (84) | Corrected OCR page text | Clerk | 0 Justitia |
| (85) | Corrected OCR page text | Junior Advocate | 0 Justitia |
| (89) | OCR retry or document deletion instruction | Senior Advocate | 0 Justitia |
| (93) | Document status or deletion confirmation | 0 Justitia | Senior Advocate |
| (94) | Non-local-only passage batch and extraction schema | 0 Justitia | LLM |
| (95) | Extracted entities, events, claims, evidence, quotes JSON | LLM | 0 Justitia |
| (105) | Manual item or graph link correction | Senior Advocate | 0 Justitia |
| (106) | Manual item or graph link correction | Junior Advocate | 0 Justitia |
| (108) | Case summary, timeline, contradictions, gaps | 0 Justitia | Senior Advocate |
| (109) | Case summary, timeline, contradictions, gaps | 0 Justitia | Junior Advocate |
| (110) | Research question or charged section, budget choice | Senior Advocate | 0 Justitia |
| (111) | Research question or charged section, budget choice | Junior Advocate | 0 Justitia |
| (117) | Research query and retrieved passage hits | 0 Justitia | LLM |
| (118) | Planned search queries and contrary-authority terms | LLM | 0 Justitia |
| (121) | Task cancellation request | Junior Advocate | 0 Justitia |
| (127) | Research result, open gaps, progress metrics | 0 Justitia | Senior Advocate |
| (128) | Research result, open gaps, progress metrics | 0 Justitia | Junior Advocate |
| (129) | Research findings and dual-side drafting prompt | 0 Justitia | LLM |
| (130) | Proposed dual-side arguments with passage IDs | LLM | 0 Justitia |
| (133) | Proposed arguments for critical-review pass | 0 Justitia | LLM |
| (134) | Weak-support and assumption findings | LLM | 0 Justitia |
| (137) | User-written argument or counterargument | Junior Advocate | 0 Justitia |
| (138) | Argument accept or reject decision and reason | Senior Advocate | 0 Justitia |
| (142) | Argument list, review notes, decision history | 0 Justitia | Senior Advocate |
| (143) | Premise dispute, exclusion, or link-correction data | Senior Advocate | 0 Justitia |
| (144) | Premise dispute, exclusion, or link-correction data | Junior Advocate | 0 Justitia |
| (147) | Highlighted dependent argument map | 0 Justitia | Senior Advocate |
| (148) | Highlighted dependent argument map | 0 Justitia | Junior Advocate |
| (150) | Analysis version history and diff comparison | 0 Justitia | Senior Advocate |
| (151) | Analysis version history and diff comparison | 0 Justitia | Junior Advocate |
| (156) | Citation click reference | Senior Advocate | 0 Justitia |
| (157) | Citation click reference | Junior Advocate | 0 Justitia |
| (158) | Source page view with highlighted passage | 0 Justitia | Senior Advocate |
| (159) | Source page view with highlighted passage | 0 Justitia | Junior Advocate |
| (160) | Shared library update installation instruction | Admin | 0 Justitia |
| (161) | Library update package request metadata | 0 Justitia | Legal Library Source |
| (162) | Curated statute and judgment update package | Legal Library Source | 0 Justitia |
| (166) | Organization-private legal document file | Admin | 0 Justitia |
| (168) | Private document indexing confirmation | 0 Justitia | Admin |
| (170) | Provision version history display | 0 Justitia | Senior Advocate |
| (172) | Audit log user, case, event, date filters | Admin | 0 Justitia |
| (174) | Filtered audit log report | 0 Justitia | Admin |
| (176) | AI transparency snapshot lookup ID | Senior Advocate | 0 Justitia |
| (177) | AI transparency snapshot lookup ID | Junior Advocate | 0 Justitia |
| (178) | Exact text sent to AI model record | 0 Justitia | Senior Advocate |
| (179) | Exact text sent to AI model record | 0 Justitia | Junior Advocate |
| (181) | Usage report period parameters | Admin | 0 Justitia |
| (182) | Per-task and monthly token/cost/latency report | 0 Justitia | Admin |
| (183) | In-app case alerts | 0 Justitia | Senior Advocate |
| (184) | In-app case alerts | 0 Justitia | Junior Advocate |
| (185) | In-app document processing alerts | 0 Justitia | Clerk |
| (186) | Case deletion confirmation name | Senior Advocate | 0 Justitia |
| (189) | Case erasure confirmation | 0 Justitia | Senior Advocate |
| (190) | Backup or restore passphrase and archive selection | Admin | 0 Justitia |
| (192) | Encrypted backup archive | 0 Justitia | Backup Storage |
| (193) | Encrypted backup archive for restore | Backup Storage | 0 Justitia |
| (195) | Backup or restore status confirmation | 0 Justitia | Admin |

### Level 1 - Justitia
*Subsystem Overview (4 Core Modules)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (1) | Invitation email, role, expiry, case IDs | Admin | 1.1 Access Control |
| (2) | Invitation token hash and metadata | 1.1 Access Control | Database |
| (3) | Single-use invitation link email | 1.1 Access Control | Mail Service |
| (4) | Invitation email delivery status | Mail Service | 1.1 Access Control |
| (5) | Invitation resend or revocation request | Admin | 1.1 Access Control |
| (6) | Revoked or refreshed invitation record | 1.1 Access Control | Database |
| (7) | Replacement invitation link email | 1.1 Access Control | Mail Service |
| (8) | Invitation status confirmation | 1.1 Access Control | Admin |
| (9) | Invitation token, name, password, recovery confirmation | Clerk | 1.1 Access Control |
| (10) | Pending invitation record | Database | 1.1 Access Control |
| (11) | TOTP secret setup parameters | 1.1 Access Control | Authenticator App |
| (12) | TOTP pairing verification code | Authenticator App | 1.1 Access Control |
| (13) | New user account, password hash, TOTP secret | 1.1 Access Control | Database |
| (14) | Account activation result and recovery key | 1.1 Access Control | Clerk |
| (15) | Sign-in email, password, 6-digit 2FA code | Senior Advocate | 1.1 Access Control |
| (16) | Sign-in email, password, 6-digit 2FA code | Junior Advocate | 1.1 Access Control |
| (17) | Sign-in email, password, 6-digit 2FA code | Clerk | 1.1 Access Control |
| (18) | Sign-in email, password, 6-digit 2FA code | Admin | 1.1 Access Control |
| (19) | User credentials, role, lock state | Database | 1.1 Access Control |
| (20) | 2FA verification challenge | 1.1 Access Control | Authenticator App |
| (21) | 6-digit TOTP response code | Authenticator App | 1.1 Access Control |
| (23) | Authentication attempt audit record | 1.1 Access Control | 1.4 Organization Administration |
| (24) | Session token and 15-minute lock record | 1.1 Access Control | Database |
| (25) | Authenticated session or lock notice | 1.1 Access Control | Senior Advocate |
| (26) | Authenticated session or lock notice | 1.1 Access Control | Junior Advocate |
| (27) | Authenticated session or lock notice | 1.1 Access Control | Clerk |
| (28) | Authenticated session or lock notice | 1.1 Access Control | Admin |
| (29) | Sign-out or all-device sign-out request | Junior Advocate | 1.1 Access Control |
| (30) | Verified user identity and role scope | 1.1 Access Control | 1.2 Case Preparation |
| (31) | Authorized advocate role context | 1.1 Access Control | 1.3 Legal Reasoning |
| (32) | Current password, new password, 2FA code | Senior Advocate | 1.1 Access Control |
| (33) | Stored password hash and TOTP secret | Database | 1.1 Access Control |
| (34) | Updated Argon2id password hash | 1.1 Access Control | Database |
| (35) | Password change confirmation | 1.1 Access Control | Senior Advocate |
| (36) | Recovery key and new TOTP pairing request | Junior Advocate | 1.1 Access Control |
| (37) | Stored recovery key hash | Database | 1.1 Access Control |
| (38) | Replacement TOTP secret payload | 1.1 Access Control | Authenticator App |
| (39) | Replacement TOTP confirmation code | Authenticator App | 1.1 Access Control |
| (40) | New TOTP secret and rotated recovery key | 1.1 Access Control | Database |
| (41) | 2FA recovery confirmation and new key | 1.1 Access Control | Junior Advocate |
| (42) | Target user identifier for login reset | Admin | 1.1 Access Control |
| (43) | Single-use login-reset token hash | 1.1 Access Control | Database |
| (44) | Login-reset link email | 1.1 Access Control | Mail Service |
| (45) | Login-reset email delivery status | Mail Service | 1.1 Access Control |
| (46) | Login-reset dispatch status | 1.1 Access Control | Admin |
| (47) | User ID, role change, deactivation or reactivation data | Admin | 1.1 Access Control |
| (48) | Active Admin count and user record | Database | 1.1 Access Control |
| (49) | Updated role, account status, revoked sessions | 1.1 Access Control | Database |
| (50) | User administration outcome | 1.1 Access Control | Admin |
| (51) | Role or status change audit record | 1.1 Access Control | 1.4 Organization Administration |
| (52) | User ID and case access assignment change | Admin | 1.1 Access Control |
| (53) | Case membership grant or removal record | 1.1 Access Control | Database |
| (54) | Updated user case-access permissions | 1.1 Access Control | 1.2 Case Preparation |
| (55) | Case access confirmation | 1.1 Access Control | Admin |
| (56) | Locked user identifier | Admin | 1.1 Access Control |
| (57) | Cleared lockout record | 1.1 Access Control | Database |
| (58) | Account unlock confirmation | 1.1 Access Control | Admin |
| (59) | Case jurisdiction, dates, charged sections | Senior Advocate | 1.2 Case Preparation |
| (60) | Case record and owner assignment | 1.2 Case Preparation | Database |
| (61) | Saved case identifier and details | 1.2 Case Preparation | Senior Advocate |
| (62) | Case team member additions or removals | Senior Advocate | 1.2 Case Preparation |
| (63) | Case ownership transfer details | Admin | 1.2 Case Preparation |
| (64) | Updated case members and owner record | 1.2 Case Preparation | Database |
| (65) | Ownership transfer confirmation | 1.2 Case Preparation | Admin |
| (66) | Updated case team roster | 1.2 Case Preparation | Senior Advocate |
| (67) | Case close or reopen status instruction | Senior Advocate | 1.2 Case Preparation |
| (68) | Assigned cases and processing statuses | Database | 1.2 Case Preparation |
| (69) | Updated case open or closed status | 1.2 Case Preparation | Database |
| (70) | Assigned case list and status | 1.2 Case Preparation | Senior Advocate |
| (71) | Assigned case list and status | 1.2 Case Preparation | Junior Advocate |
| (72) | Assigned case list and status | 1.2 Case Preparation | Clerk |
| (73) | Case access audit record | 1.2 Case Preparation | 1.4 Organization Administration |
| (74) | Case PDF/image file, document type, local-only flag | Senior Advocate | 1.2 Case Preparation |
| (75) | Case PDF/image file, document type, local-only flag | Junior Advocate | 1.2 Case Preparation |
| (76) | Case PDF/image file, document type, local-only flag | Clerk | 1.2 Case Preparation |
| (77) | Validated document metadata and storage reference | 1.2 Case Preparation | Database |
| (79) | File validation acceptance or rejection reason | 1.2 Case Preparation | Clerk |
| (80) | Scanned page images for Bangla/English OCR | 1.2 Case Preparation | OCR |
| (81) | OCR text, confidence scores, word bounding boxes | OCR | 1.2 Case Preparation |
| (82) | Extracted page text and OCR confidence metadata | 1.2 Case Preparation | Database |
| (84) | Corrected OCR page text | Clerk | 1.2 Case Preparation |
| (85) | Corrected OCR page text | Junior Advocate | 1.2 Case Preparation |
| (86) | Reviewed text and stable-ID passage chunks | 1.2 Case Preparation | Database |
| (88) | OCR review and document-ready alert payload | 1.2 Case Preparation | 1.4 Organization Administration |
| (89) | OCR retry or document deletion instruction | Senior Advocate | 1.2 Case Preparation |
| (90) | Document processing status records | Database | 1.2 Case Preparation |
| (91) | Purged document, passage, and extracted item records | 1.2 Case Preparation | Database |
| (92) | Deleted document reference for premise recheck | 1.2 Case Preparation | 1.3 Legal Reasoning |
| (93) | Document status or deletion confirmation | 1.2 Case Preparation | Senior Advocate |
| (94) | Non-local-only passage batch and extraction schema | 1.2 Case Preparation | LLM |
| (95) | Extracted entities, events, claims, evidence, quotes JSON | LLM | 1.2 Case Preparation |
| (96) | Exact extraction prompt and passage context | 1.2 Case Preparation | 1.4 Organization Administration |
| (97) | Extracted items with quotes and claim attributes | 1.2 Case Preparation | Database |
| (99) | Knowledge graph nodes, edges, merged mentions | 1.2 Case Preparation | Database |
| (101) | Case graph links for multi-hop lookup | 1.2 Case Preparation | 1.3 Legal Reasoning |
| (102) | Claim comparison statuses, gaps, procedural flags | 1.2 Case Preparation | Database |
| (104) | Case summary graph, timeline, and claims | Database | 1.2 Case Preparation |
| (105) | Manual item or graph link correction | Senior Advocate | 1.2 Case Preparation |
| (106) | Manual item or graph link correction | Junior Advocate | 1.2 Case Preparation |
| (107) | Separate user-correction record | 1.2 Case Preparation | Database |
| (108) | Case summary, timeline, contradictions, gaps | 1.2 Case Preparation | Senior Advocate |
| (109) | Case summary, timeline, contradictions, gaps | 1.2 Case Preparation | Junior Advocate |
| (110) | Research question or charged section, budget choice | Senior Advocate | 1.3 Legal Reasoning |
| (111) | Research question or charged section, budget choice | Junior Advocate | 1.3 Legal Reasoning |
| (112) | Admin-configured step and token limits | Database | 1.3 Legal Reasoning |
| (113) | Research task record | 1.3 Legal Reasoning | Database |
| (115) | Case date and cited provision lookup criteria | 1.3 Legal Reasoning | 1.4 Organization Administration |
| (116) | Applicable dated provision version passages | 1.4 Organization Administration | 1.3 Legal Reasoning |
| (117) | Research query and retrieved passage hits | 1.3 Legal Reasoning | LLM |
| (118) | Planned search queries and contrary-authority terms | LLM | 1.3 Legal Reasoning |
| (119) | Exact research prompt and passage context | 1.3 Legal Reasoning | 1.4 Organization Administration |
| (121) | Task cancellation request | Junior Advocate | 1.3 Legal Reasoning |
| (122) | Step checkpoint and stop-reason state | 1.3 Legal Reasoning | Database |
| (123) | Research completion or stop alert and usage metrics | 1.3 Legal Reasoning | 1.4 Organization Administration |
| (125) | Final complete or partial research result | 1.3 Legal Reasoning | Database |
| (127) | Research result, open gaps, progress metrics | 1.3 Legal Reasoning | Senior Advocate |
| (128) | Research result, open gaps, progress metrics | 1.3 Legal Reasoning | Junior Advocate |
| (129) | Research findings and dual-side drafting prompt | 1.3 Legal Reasoning | LLM |
| (130) | Proposed dual-side arguments with passage IDs | LLM | 1.3 Legal Reasoning |
| (131) | Exact argument-drafting AI context | 1.3 Legal Reasoning | 1.4 Organization Administration |
| (133) | Proposed arguments for critical-review pass | 1.3 Legal Reasoning | LLM |
| (134) | Weak-support and assumption findings | LLM | 1.3 Legal Reasoning |
| (136) | Drafted arguments and critical-review notes | 1.3 Legal Reasoning | Database |
| (137) | User-written argument or counterargument | Junior Advocate | 1.3 Legal Reasoning |
| (138) | Argument accept or reject decision and reason | Senior Advocate | 1.3 Legal Reasoning |
| (139) | Proposed arguments awaiting review | Database | 1.3 Legal Reasoning |
| (140) | Accepted, rejected, and user-written arguments | 1.3 Legal Reasoning | Database |
| (142) | Argument list, review notes, decision history | 1.3 Legal Reasoning | Senior Advocate |
| (143) | Premise dispute, exclusion, or link-correction data | Senior Advocate | 1.3 Legal Reasoning |
| (144) | Premise dispute, exclusion, or link-correction data | Junior Advocate | 1.3 Legal Reasoning |
| (145) | Argument map nodes and RELIES_ON/COUNTERS edges | Database | 1.3 Legal Reasoning |
| (147) | Highlighted dependent argument map | 1.3 Legal Reasoning | Senior Advocate |
| (148) | Highlighted dependent argument map | 1.3 Legal Reasoning | Junior Advocate |
| (149) | Rechecked argument flags and version snapshot | 1.3 Legal Reasoning | Database |
| (150) | Analysis version history and diff comparison | 1.3 Legal Reasoning | Senior Advocate |
| (151) | Analysis version history and diff comparison | 1.3 Legal Reasoning | Junior Advocate |
| (152) | Stored passage metadata and canonical quotes | Database | 1.3 Legal Reasoning |
| (153) | Validated citation records and rejected ID flags | 1.3 Legal Reasoning | Database |
| (155) | Support strength labels and weak-support flags | 1.3 Legal Reasoning | Database |
| (156) | Citation click reference | Senior Advocate | 1.3 Legal Reasoning |
| (157) | Citation click reference | Junior Advocate | 1.3 Legal Reasoning |
| (158) | Source page view with highlighted passage | 1.3 Legal Reasoning | Senior Advocate |
| (159) | Source page view with highlighted passage | 1.3 Legal Reasoning | Junior Advocate |
| (160) | Shared library update installation instruction | Admin | 1.4 Organization Administration |
| (161) | Library update package request metadata | 1.4 Organization Administration | Legal Library Source |
| (162) | Curated statute and judgment update package | Legal Library Source | 1.4 Organization Administration |
| (163) | New dated provision version and amendment links | 1.4 Organization Administration | Database |
| (164) | Superseded provision ID for argument recheck | 1.4 Organization Administration | 1.3 Legal Reasoning |
| (166) | Organization-private legal document file | Admin | 1.4 Organization Administration |
| (167) | Isolated private library passage records | 1.4 Organization Administration | Database |
| (168) | Private document indexing confirmation | 1.4 Organization Administration | Admin |
| (169) | Dated provision versions and amendment history | Database | 1.4 Organization Administration |
| (170) | Provision version history display | 1.4 Organization Administration | Senior Advocate |
| (171) | Append-only ID-only audit log entries | 1.4 Organization Administration | Database |
| (172) | Audit log user, case, event, date filters | Admin | 1.4 Organization Administration |
| (173) | Filtered audit log records | Database | 1.4 Organization Administration |
| (174) | Filtered audit log report | 1.4 Organization Administration | Admin |
| (175) | Stored exact AI prompt/context snapshot | 1.4 Organization Administration | Database |
| (176) | AI transparency snapshot lookup ID | Senior Advocate | 1.4 Organization Administration |
| (177) | AI transparency snapshot lookup ID | Junior Advocate | 1.4 Organization Administration |
| (178) | Exact text sent to AI model record | 1.4 Organization Administration | Senior Advocate |
| (179) | Exact text sent to AI model record | 1.4 Organization Administration | Junior Advocate |
| (180) | In-app notification and task usage metric records | 1.4 Organization Administration | Database |
| (181) | Usage report period parameters | Admin | 1.4 Organization Administration |
| (182) | Per-task and monthly token/cost/latency report | 1.4 Organization Administration | Admin |
| (183) | In-app case alerts | 1.4 Organization Administration | Senior Advocate |
| (184) | In-app case alerts | 1.4 Organization Administration | Junior Advocate |
| (185) | In-app document processing alerts | 1.4 Organization Administration | Clerk |
| (186) | Case deletion confirmation name | Senior Advocate | 1.4 Organization Administration |
| (187) | Wiped case records, vectors, graph, destroyed data key | 1.4 Organization Administration | Database |
| (189) | Case erasure confirmation | 1.4 Organization Administration | Senior Advocate |
| (190) | Backup or restore passphrase and archive selection | Admin | 1.4 Organization Administration |
| (191) | Installation database snapshot for backup | Database | 1.4 Organization Administration |
| (192) | Encrypted backup archive | 1.4 Organization Administration | Backup Storage |
| (193) | Encrypted backup archive for restore | Backup Storage | 1.4 Organization Administration |
| (194) | Restored installation records | 1.4 Organization Administration | Database |
| (195) | Backup or restore status confirmation | 1.4 Organization Administration | Admin |

### Level 1.1 - Access Control
*Decomposition of Process 1.1 (Access Control)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (1) | Invitation email, role, expiry, case IDs | Admin | 1.1.1 Onboarding |
| (2) | Invitation token hash and metadata | 1.1.1 Onboarding | Database |
| (3) | Single-use invitation link email | 1.1.1 Onboarding | Mail Service |
| (4) | Invitation email delivery status | Mail Service | 1.1.1 Onboarding |
| (5) | Invitation resend or revocation request | Admin | 1.1.1 Onboarding |
| (6) | Revoked or refreshed invitation record | 1.1.1 Onboarding | Database |
| (7) | Replacement invitation link email | 1.1.1 Onboarding | Mail Service |
| (8) | Invitation status confirmation | 1.1.1 Onboarding | Admin |
| (9) | Invitation token, name, password, recovery confirmation | Clerk | 1.1.1 Onboarding |
| (10) | Pending invitation record | Database | 1.1.1 Onboarding |
| (11) | TOTP secret setup parameters | 1.1.1 Onboarding | Authenticator App |
| (12) | TOTP pairing verification code | Authenticator App | 1.1.1 Onboarding |
| (13) | New user account, password hash, TOTP secret | 1.1.1 Onboarding | Database |
| (14) | Account activation result and recovery key | 1.1.1 Onboarding | Clerk |
| (15) | Sign-in email, password, 6-digit 2FA code | Senior Advocate | 1.1.2 Authentication |
| (16) | Sign-in email, password, 6-digit 2FA code | Junior Advocate | 1.1.2 Authentication |
| (17) | Sign-in email, password, 6-digit 2FA code | Clerk | 1.1.2 Authentication |
| (18) | Sign-in email, password, 6-digit 2FA code | Admin | 1.1.2 Authentication |
| (19) | User credentials, role, lock state | Database | 1.1.2 Authentication |
| (20) | 2FA verification challenge | 1.1.2 Authentication | Authenticator App |
| (21) | 6-digit TOTP response code | Authenticator App | 1.1.2 Authentication |
| (23) | Authentication attempt audit record | 1.1.2 Authentication | 1.4 Organization Administration |
| (24) | Session token and 15-minute lock record | 1.1.2 Authentication | Database |
| (25) | Authenticated session or lock notice | 1.1.2 Authentication | Senior Advocate |
| (26) | Authenticated session or lock notice | 1.1.2 Authentication | Junior Advocate |
| (27) | Authenticated session or lock notice | 1.1.2 Authentication | Clerk |
| (28) | Authenticated session or lock notice | 1.1.2 Authentication | Admin |
| (29) | Sign-out or all-device sign-out request | Junior Advocate | 1.1.2 Authentication |
| (30) | Verified user identity and role scope | 1.1.2 Authentication | 1.2 Case Preparation |
| (31) | Authorized advocate role context | 1.1.2 Authentication | 1.3 Legal Reasoning |
| (32) | Current password, new password, 2FA code | Senior Advocate | 1.1.2 Authentication |
| (33) | Stored password hash and TOTP secret | Database | 1.1.2 Authentication |
| (34) | Updated Argon2id password hash | 1.1.2 Authentication | Database |
| (35) | Password change confirmation | 1.1.2 Authentication | Senior Advocate |
| (36) | Recovery key and new TOTP pairing request | Junior Advocate | 1.1.3 Account Recovery |
| (37) | Stored recovery key hash | Database | 1.1.3 Account Recovery |
| (38) | Replacement TOTP secret payload | 1.1.3 Account Recovery | Authenticator App |
| (39) | Replacement TOTP confirmation code | Authenticator App | 1.1.3 Account Recovery |
| (40) | New TOTP secret and rotated recovery key | 1.1.3 Account Recovery | Database |
| (41) | 2FA recovery confirmation and new key | 1.1.3 Account Recovery | Junior Advocate |
| (42) | Target user identifier for login reset | Admin | 1.1.3 Account Recovery |
| (43) | Single-use login-reset token hash | 1.1.3 Account Recovery | Database |
| (44) | Login-reset link email | 1.1.3 Account Recovery | Mail Service |
| (45) | Login-reset email delivery status | Mail Service | 1.1.3 Account Recovery |
| (46) | Login-reset dispatch status | 1.1.3 Account Recovery | Admin |
| (47) | User ID, role change, deactivation or reactivation data | Admin | 1.1.4 User Administration |
| (48) | Active Admin count and user record | Database | 1.1.4 User Administration |
| (49) | Updated role, account status, revoked sessions | 1.1.4 User Administration | Database |
| (50) | User administration outcome | 1.1.4 User Administration | Admin |
| (51) | Role or status change audit record | 1.1.4 User Administration | 1.4 Organization Administration |
| (52) | User ID and case access assignment change | Admin | 1.1.4 User Administration |
| (53) | Case membership grant or removal record | 1.1.4 User Administration | Database |
| (54) | Updated user case-access permissions | 1.1.4 User Administration | 1.2 Case Preparation |
| (55) | Case access confirmation | 1.1.4 User Administration | Admin |
| (56) | Locked user identifier | Admin | 1.1.4 User Administration |
| (57) | Cleared lockout record | 1.1.4 User Administration | Database |
| (58) | Account unlock confirmation | 1.1.4 User Administration | Admin |

### Level 1.2 - Case Preparation
*Decomposition of Process 1.2 (Case Preparation)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (30) | Verified user identity and role scope | 1.1 Access Control | 1.2.1 Case Management |
| (54) | Updated user case-access permissions | 1.1 Access Control | 1.2.1 Case Management |
| (59) | Case jurisdiction, dates, charged sections | Senior Advocate | 1.2.1 Case Management |
| (60) | Case record and owner assignment | 1.2.1 Case Management | Database |
| (61) | Saved case identifier and details | 1.2.1 Case Management | Senior Advocate |
| (62) | Case team member additions or removals | Senior Advocate | 1.2.1 Case Management |
| (63) | Case ownership transfer details | Admin | 1.2.1 Case Management |
| (64) | Updated case members and owner record | 1.2.1 Case Management | Database |
| (65) | Ownership transfer confirmation | 1.2.1 Case Management | Admin |
| (66) | Updated case team roster | 1.2.1 Case Management | Senior Advocate |
| (67) | Case close or reopen status instruction | Senior Advocate | 1.2.1 Case Management |
| (68) | Assigned cases and processing statuses | Database | 1.2.1 Case Management |
| (69) | Updated case open or closed status | 1.2.1 Case Management | Database |
| (70) | Assigned case list and status | 1.2.1 Case Management | Senior Advocate |
| (71) | Assigned case list and status | 1.2.1 Case Management | Junior Advocate |
| (72) | Assigned case list and status | 1.2.1 Case Management | Clerk |
| (73) | Case access audit record | 1.2.1 Case Management | 1.4 Organization Administration |
| (74) | Case PDF/image file, document type, local-only flag | Senior Advocate | 1.2.2 Document Intake |
| (75) | Case PDF/image file, document type, local-only flag | Junior Advocate | 1.2.2 Document Intake |
| (76) | Case PDF/image file, document type, local-only flag | Clerk | 1.2.2 Document Intake |
| (77) | Validated document metadata and storage reference | 1.2.2 Document Intake | Database |
| (79) | File validation acceptance or rejection reason | 1.2.2 Document Intake | Clerk |
| (80) | Scanned page images for Bangla/English OCR | 1.2.2 Document Intake | OCR |
| (81) | OCR text, confidence scores, word bounding boxes | OCR | 1.2.2 Document Intake |
| (82) | Extracted page text and OCR confidence metadata | 1.2.2 Document Intake | Database |
| (84) | Corrected OCR page text | Clerk | 1.2.2 Document Intake |
| (85) | Corrected OCR page text | Junior Advocate | 1.2.2 Document Intake |
| (86) | Reviewed text and stable-ID passage chunks | 1.2.2 Document Intake | Database |
| (87) | Non-local-only passage chunks with IDs | 1.2.2 Document Intake | 1.2.3 Case Analysis |
| (88) | OCR review and document-ready alert payload | 1.2.2 Document Intake | 1.4 Organization Administration |
| (89) | OCR retry or document deletion instruction | Senior Advocate | 1.2.2 Document Intake |
| (90) | Document processing status records | Database | 1.2.2 Document Intake |
| (91) | Purged document, passage, and extracted item records | 1.2.2 Document Intake | Database |
| (92) | Deleted document reference for premise recheck | 1.2.2 Document Intake | 1.3 Legal Reasoning |
| (93) | Document status or deletion confirmation | 1.2.2 Document Intake | Senior Advocate |
| (94) | Non-local-only passage batch and extraction schema | 1.2.3 Case Analysis | LLM |
| (95) | Extracted entities, events, claims, evidence, quotes JSON | LLM | 1.2.3 Case Analysis |
| (96) | Exact extraction prompt and passage context | 1.2.3 Case Analysis | 1.4 Organization Administration |
| (97) | Extracted items with quotes and claim attributes | 1.2.3 Case Analysis | Database |
| (99) | Knowledge graph nodes, edges, merged mentions | 1.2.3 Case Analysis | Database |
| (101) | Case graph links for multi-hop lookup | 1.2.3 Case Analysis | 1.3 Legal Reasoning |
| (102) | Claim comparison statuses, gaps, procedural flags | 1.2.3 Case Analysis | Database |
| (104) | Case summary graph, timeline, and claims | Database | 1.2.3 Case Analysis |
| (105) | Manual item or graph link correction | Senior Advocate | 1.2.3 Case Analysis |
| (106) | Manual item or graph link correction | Junior Advocate | 1.2.3 Case Analysis |
| (107) | Separate user-correction record | 1.2.3 Case Analysis | Database |
| (108) | Case summary, timeline, contradictions, gaps | 1.2.3 Case Analysis | Senior Advocate |
| (109) | Case summary, timeline, contradictions, gaps | 1.2.3 Case Analysis | Junior Advocate |

### Level 1.3 - Legal Reasoning
*Decomposition of Process 1.3 (Legal Reasoning)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (31) | Authorized advocate role context | 1.1 Access Control | 1.3.1 Legal Research |
| (92) | Deleted document reference for premise recheck | 1.2 Case Preparation | 1.3.3 Argument Map |
| (101) | Case graph links for multi-hop lookup | 1.2 Case Preparation | 1.3.1 Legal Research |
| (110) | Research question or charged section, budget choice | Senior Advocate | 1.3.1 Legal Research |
| (111) | Research question or charged section, budget choice | Junior Advocate | 1.3.1 Legal Research |
| (112) | Admin-configured step and token limits | Database | 1.3.1 Legal Research |
| (113) | Research task record | 1.3.1 Legal Research | Database |
| (115) | Case date and cited provision lookup criteria | 1.3.1 Legal Research | 1.4 Organization Administration |
| (116) | Applicable dated provision version passages | 1.4 Organization Administration | 1.3.1 Legal Research |
| (117) | Research query and retrieved passage hits | 1.3.1 Legal Research | LLM |
| (118) | Planned search queries and contrary-authority terms | LLM | 1.3.1 Legal Research |
| (119) | Exact research prompt and passage context | 1.3.1 Legal Research | 1.4 Organization Administration |
| (121) | Task cancellation request | Junior Advocate | 1.3.1 Legal Research |
| (122) | Step checkpoint and stop-reason state | 1.3.1 Legal Research | Database |
| (123) | Research completion or stop alert and usage metrics | 1.3.1 Legal Research | 1.4 Organization Administration |
| (125) | Final complete or partial research result | 1.3.1 Legal Research | Database |
| (126) | Research findings and open-gap summary | 1.3.1 Legal Research | 1.3.2 Argument Management |
| (127) | Research result, open gaps, progress metrics | 1.3.1 Legal Research | Senior Advocate |
| (128) | Research result, open gaps, progress metrics | 1.3.1 Legal Research | Junior Advocate |
| (129) | Research findings and dual-side drafting prompt | 1.3.2 Argument Management | LLM |
| (130) | Proposed dual-side arguments with passage IDs | LLM | 1.3.2 Argument Management |
| (131) | Exact argument-drafting AI context | 1.3.2 Argument Management | 1.4 Organization Administration |
| (133) | Proposed arguments for critical-review pass | 1.3.2 Argument Management | LLM |
| (134) | Weak-support and assumption findings | LLM | 1.3.2 Argument Management |
| (135) | Candidate citations and exact quotes | 1.3.2 Argument Management | 1.3.4 Citation Verification |
| (136) | Drafted arguments and critical-review notes | 1.3.2 Argument Management | Database |
| (137) | User-written argument or counterargument | Junior Advocate | 1.3.2 Argument Management |
| (138) | Argument accept or reject decision and reason | Senior Advocate | 1.3.2 Argument Management |
| (139) | Proposed arguments awaiting review | Database | 1.3.2 Argument Management |
| (140) | Accepted, rejected, and user-written arguments | 1.3.2 Argument Management | Database |
| (141) | Arguments and premise links for map view | 1.3.2 Argument Management | 1.3.3 Argument Map |
| (142) | Argument list, review notes, decision history | 1.3.2 Argument Management | Senior Advocate |
| (143) | Premise dispute, exclusion, or link-correction data | Senior Advocate | 1.3.3 Argument Map |
| (144) | Premise dispute, exclusion, or link-correction data | Junior Advocate | 1.3.3 Argument Map |
| (145) | Argument map nodes and RELIES_ON/COUNTERS edges | Database | 1.3.3 Argument Map |
| (147) | Highlighted dependent argument map | 1.3.3 Argument Map | Senior Advocate |
| (148) | Highlighted dependent argument map | 1.3.3 Argument Map | Junior Advocate |
| (149) | Rechecked argument flags and version snapshot | 1.3.3 Argument Map | Database |
| (150) | Analysis version history and diff comparison | 1.3.3 Argument Map | Senior Advocate |
| (151) | Analysis version history and diff comparison | 1.3.3 Argument Map | Junior Advocate |
| (152) | Stored passage metadata and canonical quotes | Database | 1.3.4 Citation Verification |
| (153) | Validated citation records and rejected ID flags | 1.3.4 Citation Verification | Database |
| (155) | Support strength labels and weak-support flags | 1.3.4 Citation Verification | Database |
| (156) | Citation click reference | Senior Advocate | 1.3.4 Citation Verification |
| (157) | Citation click reference | Junior Advocate | 1.3.4 Citation Verification |
| (158) | Source page view with highlighted passage | 1.3.4 Citation Verification | Senior Advocate |
| (159) | Source page view with highlighted passage | 1.3.4 Citation Verification | Junior Advocate |
| (164) | Superseded provision ID for argument recheck | 1.4 Organization Administration | 1.3.3 Argument Map |

### Level 1.4 - Organization Administration
*Decomposition of Process 1.4 (Organization Administration)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (23) | Authentication attempt audit record | 1.1 Access Control | 1.4.2 Audit and Transparency |
| (51) | Role or status change audit record | 1.1 Access Control | 1.4.2 Audit and Transparency |
| (73) | Case access audit record | 1.2 Case Preparation | 1.4.2 Audit and Transparency |
| (88) | OCR review and document-ready alert payload | 1.2 Case Preparation | 1.4.2 Audit and Transparency |
| (96) | Exact extraction prompt and passage context | 1.2 Case Preparation | 1.4.2 Audit and Transparency |
| (115) | Case date and cited provision lookup criteria | 1.3 Legal Reasoning | 1.4.1 Legal Library Management |
| (116) | Applicable dated provision version passages | 1.4.1 Legal Library Management | 1.3 Legal Reasoning |
| (119) | Exact research prompt and passage context | 1.3 Legal Reasoning | 1.4.2 Audit and Transparency |
| (123) | Research completion or stop alert and usage metrics | 1.3 Legal Reasoning | 1.4.2 Audit and Transparency |
| (131) | Exact argument-drafting AI context | 1.3 Legal Reasoning | 1.4.2 Audit and Transparency |
| (160) | Shared library update installation instruction | Admin | 1.4.1 Legal Library Management |
| (161) | Library update package request metadata | 1.4.1 Legal Library Management | Legal Library Source |
| (162) | Curated statute and judgment update package | Legal Library Source | 1.4.1 Legal Library Management |
| (163) | New dated provision version and amendment links | 1.4.1 Legal Library Management | Database |
| (164) | Superseded provision ID for argument recheck | 1.4.1 Legal Library Management | 1.3 Legal Reasoning |
| (165) | Outdated-argument alert payload | 1.4.1 Legal Library Management | 1.4.2 Audit and Transparency |
| (166) | Organization-private legal document file | Admin | 1.4.1 Legal Library Management |
| (167) | Isolated private library passage records | 1.4.1 Legal Library Management | Database |
| (168) | Private document indexing confirmation | 1.4.1 Legal Library Management | Admin |
| (169) | Dated provision versions and amendment history | Database | 1.4.1 Legal Library Management |
| (170) | Provision version history display | 1.4.1 Legal Library Management | Senior Advocate |
| (171) | Append-only ID-only audit log entries | 1.4.2 Audit and Transparency | Database |
| (172) | Audit log user, case, event, date filters | Admin | 1.4.2 Audit and Transparency |
| (173) | Filtered audit log records | Database | 1.4.2 Audit and Transparency |
| (174) | Filtered audit log report | 1.4.2 Audit and Transparency | Admin |
| (175) | Stored exact AI prompt/context snapshot | 1.4.2 Audit and Transparency | Database |
| (176) | AI transparency snapshot lookup ID | Senior Advocate | 1.4.2 Audit and Transparency |
| (177) | AI transparency snapshot lookup ID | Junior Advocate | 1.4.2 Audit and Transparency |
| (178) | Exact text sent to AI model record | 1.4.2 Audit and Transparency | Senior Advocate |
| (179) | Exact text sent to AI model record | 1.4.2 Audit and Transparency | Junior Advocate |
| (180) | In-app notification and task usage metric records | 1.4.2 Audit and Transparency | Database |
| (181) | Usage report period parameters | Admin | 1.4.2 Audit and Transparency |
| (182) | Per-task and monthly token/cost/latency report | 1.4.2 Audit and Transparency | Admin |
| (183) | In-app case alerts | 1.4.2 Audit and Transparency | Senior Advocate |
| (184) | In-app case alerts | 1.4.2 Audit and Transparency | Junior Advocate |
| (185) | In-app document processing alerts | 1.4.2 Audit and Transparency | Clerk |
| (186) | Case deletion confirmation name | Senior Advocate | 1.4.3 Data Protection |
| (187) | Wiped case records, vectors, graph, destroyed data key | 1.4.3 Data Protection | Database |
| (188) | Case deletion audit record (IDs only) | 1.4.3 Data Protection | 1.4.2 Audit and Transparency |
| (189) | Case erasure confirmation | 1.4.3 Data Protection | Senior Advocate |
| (190) | Backup or restore passphrase and archive selection | Admin | 1.4.3 Data Protection |
| (191) | Installation database snapshot for backup | Database | 1.4.3 Data Protection |
| (192) | Encrypted backup archive | 1.4.3 Data Protection | Backup Storage |
| (193) | Encrypted backup archive for restore | Backup Storage | 1.4.3 Data Protection |
| (194) | Restored installation records | 1.4.3 Data Protection | Database |
| (195) | Backup or restore status confirmation | 1.4.3 Data Protection | Admin |

### Level 1.1.1 - Onboarding
*Decomposition of Sub-Process 1.1.1 (Onboarding)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (1) | Invitation email, role, expiry, case IDs | Admin | 1.1.1.1 Invitation Issuance |
| (2) | Invitation token hash and metadata | 1.1.1.1 Invitation Issuance | Database |
| (3) | Single-use invitation link email | 1.1.1.1 Invitation Issuance | Mail Service |
| (4) | Invitation email delivery status | Mail Service | 1.1.1.2 Invitation Lifecycle |
| (5) | Invitation resend or revocation request | Admin | 1.1.1.2 Invitation Lifecycle |
| (6) | Revoked or refreshed invitation record | 1.1.1.2 Invitation Lifecycle | Database |
| (7) | Replacement invitation link email | 1.1.1.2 Invitation Lifecycle | Mail Service |
| (8) | Invitation status confirmation | 1.1.1.2 Invitation Lifecycle | Admin |
| (9) | Invitation token, name, password, recovery confirmation | Clerk | 1.1.1.3 Account Activation & 2FA Setup |
| (10) | Pending invitation record | Database | 1.1.1.3 Account Activation & 2FA Setup |
| (11) | TOTP secret setup parameters | 1.1.1.3 Account Activation & 2FA Setup | Authenticator App |
| (12) | TOTP pairing verification code | Authenticator App | 1.1.1.3 Account Activation & 2FA Setup |
| (13) | New user account, password hash, TOTP secret | 1.1.1.3 Account Activation & 2FA Setup | Database |
| (14) | Account activation result and recovery key | 1.1.1.3 Account Activation & 2FA Setup | Clerk |

### Level 1.1.2 - Authentication
*Decomposition of Sub-Process 1.1.2 (Authentication)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (15) | Sign-in email, password, 6-digit 2FA code | Senior Advocate | 1.1.2.1 Credential & 2FA Sign-In |
| (16) | Sign-in email, password, 6-digit 2FA code | Junior Advocate | 1.1.2.1 Credential & 2FA Sign-In |
| (17) | Sign-in email, password, 6-digit 2FA code | Clerk | 1.1.2.1 Credential & 2FA Sign-In |
| (18) | Sign-in email, password, 6-digit 2FA code | Admin | 1.1.2.1 Credential & 2FA Sign-In |
| (19) | User credentials, role, lock state | Database | 1.1.2.1 Credential & 2FA Sign-In |
| (20) | 2FA verification challenge | 1.1.2.1 Credential & 2FA Sign-In | Authenticator App |
| (21) | 6-digit TOTP response code | Authenticator App | 1.1.2.1 Credential & 2FA Sign-In |
| (22) | Sign-in outcome and attempt count | 1.1.2.1 Credential & 2FA Sign-In | 1.1.2.2 Lockout & Session Control |
| (23) | Authentication attempt audit record | 1.1.2.1 Credential & 2FA Sign-In | 1.4.2 Audit and Transparency |
| (24) | Session token and 15-minute lock record | 1.1.2.2 Lockout & Session Control | Database |
| (25) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Senior Advocate |
| (26) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Junior Advocate |
| (27) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Clerk |
| (28) | Authenticated session or lock notice | 1.1.2.2 Lockout & Session Control | Admin |
| (29) | Sign-out or all-device sign-out request | Junior Advocate | 1.1.2.2 Lockout & Session Control |
| (30) | Verified user identity and role scope | 1.1.2.2 Lockout & Session Control | 1.2.1 Case Management |
| (31) | Authorized advocate role context | 1.1.2.2 Lockout & Session Control | 1.3.1 Legal Research |
| (32) | Current password, new password, 2FA code | Senior Advocate | 1.1.2.3 Password Change |
| (33) | Stored password hash and TOTP secret | Database | 1.1.2.3 Password Change |
| (34) | Updated Argon2id password hash | 1.1.2.3 Password Change | Database |
| (35) | Password change confirmation | 1.1.2.3 Password Change | Senior Advocate |

### Level 1.1.3 - Account Recovery
*Decomposition of Sub-Process 1.1.3 (Account Recovery)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (36) | Recovery key and new TOTP pairing request | Junior Advocate | 1.1.3.1 Recovery-Key 2FA Reset |
| (37) | Stored recovery key hash | Database | 1.1.3.1 Recovery-Key 2FA Reset |
| (38) | Replacement TOTP secret payload | 1.1.3.1 Recovery-Key 2FA Reset | Authenticator App |
| (39) | Replacement TOTP confirmation code | Authenticator App | 1.1.3.1 Recovery-Key 2FA Reset |
| (40) | New TOTP secret and rotated recovery key | 1.1.3.1 Recovery-Key 2FA Reset | Database |
| (41) | 2FA recovery confirmation and new key | 1.1.3.1 Recovery-Key 2FA Reset | Junior Advocate |
| (42) | Target user identifier for login reset | Admin | 1.1.3.2 Admin Login-Reset Issuance |
| (43) | Single-use login-reset token hash | 1.1.3.2 Admin Login-Reset Issuance | Database |
| (44) | Login-reset link email | 1.1.3.2 Admin Login-Reset Issuance | Mail Service |
| (45) | Login-reset email delivery status | Mail Service | 1.1.3.2 Admin Login-Reset Issuance |
| (46) | Login-reset dispatch status | 1.1.3.2 Admin Login-Reset Issuance | Admin |

### Level 1.1.4 - User Administration
*Decomposition of Sub-Process 1.1.4 (User Administration)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (47) | User ID, role change, deactivation or reactivation data | Admin | 1.1.4.1 Role & Status Management |
| (48) | Active Admin count and user record | Database | 1.1.4.1 Role & Status Management |
| (49) | Updated role, account status, revoked sessions | 1.1.4.1 Role & Status Management | Database |
| (50) | User administration outcome | 1.1.4.1 Role & Status Management | Admin |
| (51) | Role or status change audit record | 1.1.4.1 Role & Status Management | 1.4.2 Audit and Transparency |
| (52) | User ID and case access assignment change | Admin | 1.1.4.2 Case Access Assignment |
| (53) | Case membership grant or removal record | 1.1.4.2 Case Access Assignment | Database |
| (54) | Updated user case-access permissions | 1.1.4.2 Case Access Assignment | 1.2.1 Case Management |
| (55) | Case access confirmation | 1.1.4.2 Case Access Assignment | Admin |
| (56) | Locked user identifier | Admin | 1.1.4.3 Account Unlock |
| (57) | Cleared lockout record | 1.1.4.3 Account Unlock | Database |
| (58) | Account unlock confirmation | 1.1.4.3 Account Unlock | Admin |

### Level 1.2.1 - Case Management
*Decomposition of Sub-Process 1.2.1 (Case Management)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (30) | Verified user identity and role scope | 1.1.2 Authentication | 1.2.1.3 Case Listing & Lifecycle |
| (54) | Updated user case-access permissions | 1.1.4 User Administration | 1.2.1.2 Case Team & Ownership |
| (59) | Case jurisdiction, dates, charged sections | Senior Advocate | 1.2.1.1 Case Creation & Editing |
| (60) | Case record and owner assignment | 1.2.1.1 Case Creation & Editing | Database |
| (61) | Saved case identifier and details | 1.2.1.1 Case Creation & Editing | Senior Advocate |
| (62) | Case team member additions or removals | Senior Advocate | 1.2.1.2 Case Team & Ownership |
| (63) | Case ownership transfer details | Admin | 1.2.1.2 Case Team & Ownership |
| (64) | Updated case members and owner record | 1.2.1.2 Case Team & Ownership | Database |
| (65) | Ownership transfer confirmation | 1.2.1.2 Case Team & Ownership | Admin |
| (66) | Updated case team roster | 1.2.1.2 Case Team & Ownership | Senior Advocate |
| (67) | Case close or reopen status instruction | Senior Advocate | 1.2.1.3 Case Listing & Lifecycle |
| (68) | Assigned cases and processing statuses | Database | 1.2.1.3 Case Listing & Lifecycle |
| (69) | Updated case open or closed status | 1.2.1.3 Case Listing & Lifecycle | Database |
| (70) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Senior Advocate |
| (71) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Junior Advocate |
| (72) | Assigned case list and status | 1.2.1.3 Case Listing & Lifecycle | Clerk |
| (73) | Case access audit record | 1.2.1.3 Case Listing & Lifecycle | 1.4.2 Audit and Transparency |

### Level 1.2.2 - Document Intake
*Decomposition of Sub-Process 1.2.2 (Document Intake)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (74) | Case PDF/image file, document type, local-only flag | Senior Advocate | 1.2.2.1 File Upload & Validation |
| (75) | Case PDF/image file, document type, local-only flag | Junior Advocate | 1.2.2.1 File Upload & Validation |
| (76) | Case PDF/image file, document type, local-only flag | Clerk | 1.2.2.1 File Upload & Validation |
| (77) | Validated document metadata and storage reference | 1.2.2.1 File Upload & Validation | Database |
| (78) | Validated PDF or scanned image file | 1.2.2.1 File Upload & Validation | 1.2.2.2 Text Layer & OCR Processing |
| (79) | File validation acceptance or rejection reason | 1.2.2.1 File Upload & Validation | Clerk |
| (80) | Scanned page images for Bangla/English OCR | 1.2.2.2 Text Layer & OCR Processing | OCR |
| (81) | OCR text, confidence scores, word bounding boxes | OCR | 1.2.2.2 Text Layer & OCR Processing |
| (82) | Extracted page text and OCR confidence metadata | 1.2.2.2 Text Layer & OCR Processing | Database |
| (83) | Raw text layer and low-confidence page flags | 1.2.2.2 Text Layer & OCR Processing | 1.2.2.3 OCR Review & Passage Splitting |
| (84) | Corrected OCR page text | Clerk | 1.2.2.3 OCR Review & Passage Splitting |
| (85) | Corrected OCR page text | Junior Advocate | 1.2.2.3 OCR Review & Passage Splitting |
| (86) | Reviewed text and stable-ID passage chunks | 1.2.2.3 OCR Review & Passage Splitting | Database |
| (87) | Non-local-only passage chunks with IDs | 1.2.2.3 OCR Review & Passage Splitting | 1.2.3 Case Analysis |
| (88) | OCR review and document-ready alert payload | 1.2.2.3 OCR Review & Passage Splitting | 1.4.2 Audit and Transparency |
| (89) | OCR retry or document deletion instruction | Senior Advocate | 1.2.2.4 Document Status & Deletion |
| (90) | Document processing status records | Database | 1.2.2.4 Document Status & Deletion |
| (91) | Purged document, passage, and extracted item records | 1.2.2.4 Document Status & Deletion | Database |
| (92) | Deleted document reference for premise recheck | 1.2.2.4 Document Status & Deletion | 1.3.3 Argument Map |
| (93) | Document status or deletion confirmation | 1.2.2.4 Document Status & Deletion | Senior Advocate |

### Level 1.2.3 - Case Analysis
*Decomposition of Sub-Process 1.2.3 (Case Analysis)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (87) | Non-local-only passage chunks with IDs | 1.2.2 Document Intake | 1.2.3.1 Entity & Claim Extraction |
| (94) | Non-local-only passage batch and extraction schema | 1.2.3.1 Entity & Claim Extraction | LLM |
| (95) | Extracted entities, events, claims, evidence, quotes JSON | LLM | 1.2.3.1 Entity & Claim Extraction |
| (96) | Exact extraction prompt and passage context | 1.2.3.1 Entity & Claim Extraction | 1.4.2 Audit and Transparency |
| (97) | Extracted items with quotes and claim attributes | 1.2.3.1 Entity & Claim Extraction | Database |
| (98) | Structured extracted item references | 1.2.3.1 Entity & Claim Extraction | 1.2.3.2 Knowledge Graph Construction |
| (99) | Knowledge graph nodes, edges, merged mentions | 1.2.3.2 Knowledge Graph Construction | Database |
| (100) | Merged event and person graph links | 1.2.3.2 Knowledge Graph Construction | 1.2.3.3 Claim Comparison & Gap Detection |
| (101) | Case graph links for multi-hop lookup | 1.2.3.2 Knowledge Graph Construction | 1.3.1 Legal Research |
| (102) | Claim comparison statuses, gaps, procedural flags | 1.2.3.3 Claim Comparison & Gap Detection | Database |
| (103) | Contradictions, gaps, and procedural warnings | 1.2.3.3 Claim Comparison & Gap Detection | 1.2.3.4 Summary View & Item Correction |
| (104) | Case summary graph, timeline, and claims | Database | 1.2.3.4 Summary View & Item Correction |
| (105) | Manual item or graph link correction | Senior Advocate | 1.2.3.4 Summary View & Item Correction |
| (106) | Manual item or graph link correction | Junior Advocate | 1.2.3.4 Summary View & Item Correction |
| (107) | Separate user-correction record | 1.2.3.4 Summary View & Item Correction | Database |
| (108) | Case summary, timeline, contradictions, gaps | 1.2.3.4 Summary View & Item Correction | Senior Advocate |
| (109) | Case summary, timeline, contradictions, gaps | 1.2.3.4 Summary View & Item Correction | Junior Advocate |

### Level 1.3.1 - Legal Research
*Decomposition of Sub-Process 1.3.1 (Legal Research)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (31) | Authorized advocate role context | 1.1.2 Authentication | 1.3.1.1 Research Task Configuration |
| (101) | Case graph links for multi-hop lookup | 1.2.3 Case Analysis | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (110) | Research question or charged section, budget choice | Senior Advocate | 1.3.1.1 Research Task Configuration |
| (111) | Research question or charged section, budget choice | Junior Advocate | 1.3.1.1 Research Task Configuration |
| (112) | Admin-configured step and token limits | Database | 1.3.1.1 Research Task Configuration |
| (113) | Research task record | 1.3.1.1 Research Task Configuration | Database |
| (114) | Scoped query, case dates, budget parameters | 1.3.1.1 Research Task Configuration | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (115) | Case date and cited provision lookup criteria | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.4.1 Legal Library Management |
| (116) | Applicable dated provision version passages | 1.4.1 Legal Library Management | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (117) | Research query and retrieved passage hits | 1.3.1.2 Hybrid Retrieval & Graph Search | LLM |
| (118) | Planned search queries and contrary-authority terms | LLM | 1.3.1.2 Hybrid Retrieval & Graph Search |
| (119) | Exact research prompt and passage context | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.4.2 Audit and Transparency |
| (120) | Step results, citations, token usage metrics | 1.3.1.2 Hybrid Retrieval & Graph Search | 1.3.1.3 Checkpoint & Cancellation |
| (121) | Task cancellation request | Junior Advocate | 1.3.1.3 Checkpoint & Cancellation |
| (122) | Step checkpoint and stop-reason state | 1.3.1.3 Checkpoint & Cancellation | Database |
| (123) | Research completion or stop alert and usage metrics | 1.3.1.3 Checkpoint & Cancellation | 1.4.2 Audit and Transparency |
| (124) | Accumulated findings and stop reason | 1.3.1.3 Checkpoint & Cancellation | 1.3.1.4 Research Result Finalization |
| (125) | Final complete or partial research result | 1.3.1.4 Research Result Finalization | Database |
| (126) | Research findings and open-gap summary | 1.3.1.4 Research Result Finalization | 1.3.2 Argument Management |
| (127) | Research result, open gaps, progress metrics | 1.3.1.4 Research Result Finalization | Senior Advocate |
| (128) | Research result, open gaps, progress metrics | 1.3.1.4 Research Result Finalization | Junior Advocate |

### Level 1.3.2 - Argument Management
*Decomposition of Sub-Process 1.3.2 (Argument Management)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (126) | Research findings and open-gap summary | 1.3.1 Legal Research | 1.3.2.1 Dual-Side Argument Drafting |
| (129) | Research findings and dual-side drafting prompt | 1.3.2.1 Dual-Side Argument Drafting | LLM |
| (130) | Proposed dual-side arguments with passage IDs | LLM | 1.3.2.1 Dual-Side Argument Drafting |
| (131) | Exact argument-drafting AI context | 1.3.2.1 Dual-Side Argument Drafting | 1.4.2 Audit and Transparency |
| (132) | Proposed arguments and insufficient-material flags | 1.3.2.1 Dual-Side Argument Drafting | 1.3.2.2 Critical Review Pass |
| (133) | Proposed arguments for critical-review pass | 1.3.2.2 Critical Review Pass | LLM |
| (134) | Weak-support and assumption findings | LLM | 1.3.2.2 Critical Review Pass |
| (135) | Candidate citations and exact quotes | 1.3.2.2 Critical Review Pass | 1.3.4 Citation Verification |
| (136) | Drafted arguments and critical-review notes | 1.3.2.2 Critical Review Pass | Database |
| (137) | User-written argument or counterargument | Junior Advocate | 1.3.2.3 User Argument & Senior Decision |
| (138) | Argument accept or reject decision and reason | Senior Advocate | 1.3.2.3 User Argument & Senior Decision |
| (139) | Proposed arguments awaiting review | Database | 1.3.2.3 User Argument & Senior Decision |
| (140) | Accepted, rejected, and user-written arguments | 1.3.2.3 User Argument & Senior Decision | Database |
| (141) | Arguments and premise links for map view | 1.3.2.3 User Argument & Senior Decision | 1.3.3 Argument Map |
| (142) | Argument list, review notes, decision history | 1.3.2.3 User Argument & Senior Decision | Senior Advocate |

### Level 1.3.3 - Argument Map
*Decomposition of Sub-Process 1.3.3 (Argument Map)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (92) | Deleted document reference for premise recheck | 1.2.2 Document Intake | 1.3.3.1 Map Display & Premise Dispute |
| (141) | Arguments and premise links for map view | 1.3.2 Argument Management | 1.3.3.1 Map Display & Premise Dispute |
| (143) | Premise dispute, exclusion, or link-correction data | Senior Advocate | 1.3.3.1 Map Display & Premise Dispute |
| (144) | Premise dispute, exclusion, or link-correction data | Junior Advocate | 1.3.3.1 Map Display & Premise Dispute |
| (145) | Argument map nodes and RELIES_ON/COUNTERS edges | Database | 1.3.3.1 Map Display & Premise Dispute |
| (146) | Disputed premise and dependent argument IDs | 1.3.3.1 Map Display & Premise Dispute | 1.3.3.2 Dependent Recheck & Versioning |
| (147) | Highlighted dependent argument map | 1.3.3.1 Map Display & Premise Dispute | Senior Advocate |
| (148) | Highlighted dependent argument map | 1.3.3.1 Map Display & Premise Dispute | Junior Advocate |
| (149) | Rechecked argument flags and version snapshot | 1.3.3.2 Dependent Recheck & Versioning | Database |
| (150) | Analysis version history and diff comparison | 1.3.3.2 Dependent Recheck & Versioning | Senior Advocate |
| (151) | Analysis version history and diff comparison | 1.3.3.2 Dependent Recheck & Versioning | Junior Advocate |
| (164) | Superseded provision ID for argument recheck | 1.4.1 Legal Library Management | 1.3.3.1 Map Display & Premise Dispute |

### Level 1.3.4 - Citation Verification
*Decomposition of Sub-Process 1.3.4 (Citation Verification)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (135) | Candidate citations and exact quotes | 1.3.2 Argument Management | 1.3.4.1 Citation ID & Quote Validation |
| (152) | Stored passage metadata and canonical quotes | Database | 1.3.4.1 Citation ID & Quote Validation |
| (153) | Validated citation records and rejected ID flags | 1.3.4.1 Citation ID & Quote Validation | Database |
| (154) | Verified claim-passage pairs | 1.3.4.1 Citation ID & Quote Validation | 1.3.4.2 Support Labelling & Source View |
| (155) | Support strength labels and weak-support flags | 1.3.4.2 Support Labelling & Source View | Database |
| (156) | Citation click reference | Senior Advocate | 1.3.4.2 Support Labelling & Source View |
| (157) | Citation click reference | Junior Advocate | 1.3.4.2 Support Labelling & Source View |
| (158) | Source page view with highlighted passage | 1.3.4.2 Support Labelling & Source View | Senior Advocate |
| (159) | Source page view with highlighted passage | 1.3.4.2 Support Labelling & Source View | Junior Advocate |

### Level 1.4.1 - Legal Library Management
*Decomposition of Sub-Process 1.4.1 (Legal Library Management)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (115) | Case date and cited provision lookup criteria | 1.3.1 Legal Research | 1.4.1.3 Provision Version Selection |
| (116) | Applicable dated provision version passages | 1.4.1.3 Provision Version Selection | 1.3.1 Legal Research |
| (160) | Shared library update installation instruction | Admin | 1.4.1.1 Shared Library Update Intake |
| (161) | Library update package request metadata | 1.4.1.1 Shared Library Update Intake | Legal Library Source |
| (162) | Curated statute and judgment update package | Legal Library Source | 1.4.1.1 Shared Library Update Intake |
| (163) | New dated provision version and amendment links | 1.4.1.1 Shared Library Update Intake | Database |
| (164) | Superseded provision ID for argument recheck | 1.4.1.1 Shared Library Update Intake | 1.3.3 Argument Map |
| (165) | Outdated-argument alert payload | 1.4.1.1 Shared Library Update Intake | 1.4.2 Audit and Transparency |
| (166) | Organization-private legal document file | Admin | 1.4.1.2 Private Document Intake |
| (167) | Isolated private library passage records | 1.4.1.2 Private Document Intake | Database |
| (168) | Private document indexing confirmation | 1.4.1.2 Private Document Intake | Admin |
| (169) | Dated provision versions and amendment history | Database | 1.4.1.3 Provision Version Selection |
| (170) | Provision version history display | 1.4.1.3 Provision Version Selection | Senior Advocate |

### Level 1.4.2 - Audit and Transparency
*Decomposition of Sub-Process 1.4.2 (Audit and Transparency)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (23) | Authentication attempt audit record | 1.1.2 Authentication | 1.4.2.1 Audit Event Recording |
| (51) | Role or status change audit record | 1.1.4 User Administration | 1.4.2.1 Audit Event Recording |
| (73) | Case access audit record | 1.2.1 Case Management | 1.4.2.1 Audit Event Recording |
| (88) | OCR review and document-ready alert payload | 1.2.2 Document Intake | 1.4.2.3 Notifications & Usage Reporting |
| (96) | Exact extraction prompt and passage context | 1.2.3 Case Analysis | 1.4.2.2 AI Context Snapshot & Inspection |
| (119) | Exact research prompt and passage context | 1.3.1 Legal Research | 1.4.2.2 AI Context Snapshot & Inspection |
| (123) | Research completion or stop alert and usage metrics | 1.3.1 Legal Research | 1.4.2.3 Notifications & Usage Reporting |
| (131) | Exact argument-drafting AI context | 1.3.2 Argument Management | 1.4.2.2 AI Context Snapshot & Inspection |
| (165) | Outdated-argument alert payload | 1.4.1 Legal Library Management | 1.4.2.3 Notifications & Usage Reporting |
| (171) | Append-only ID-only audit log entries | 1.4.2.1 Audit Event Recording | Database |
| (172) | Audit log user, case, event, date filters | Admin | 1.4.2.1 Audit Event Recording |
| (173) | Filtered audit log records | Database | 1.4.2.1 Audit Event Recording |
| (174) | Filtered audit log report | 1.4.2.1 Audit Event Recording | Admin |
| (175) | Stored exact AI prompt/context snapshot | 1.4.2.2 AI Context Snapshot & Inspection | Database |
| (176) | AI transparency snapshot lookup ID | Senior Advocate | 1.4.2.2 AI Context Snapshot & Inspection |
| (177) | AI transparency snapshot lookup ID | Junior Advocate | 1.4.2.2 AI Context Snapshot & Inspection |
| (178) | Exact text sent to AI model record | 1.4.2.2 AI Context Snapshot & Inspection | Senior Advocate |
| (179) | Exact text sent to AI model record | 1.4.2.2 AI Context Snapshot & Inspection | Junior Advocate |
| (180) | In-app notification and task usage metric records | 1.4.2.3 Notifications & Usage Reporting | Database |
| (181) | Usage report period parameters | Admin | 1.4.2.3 Notifications & Usage Reporting |
| (182) | Per-task and monthly token/cost/latency report | 1.4.2.3 Notifications & Usage Reporting | Admin |
| (183) | In-app case alerts | 1.4.2.3 Notifications & Usage Reporting | Senior Advocate |
| (184) | In-app case alerts | 1.4.2.3 Notifications & Usage Reporting | Junior Advocate |
| (185) | In-app document processing alerts | 1.4.2.3 Notifications & Usage Reporting | Clerk |
| (188) | Case deletion audit record (IDs only) | 1.4.3 Data Protection | 1.4.2.1 Audit Event Recording |

### Level 1.4.3 - Data Protection
*Decomposition of Sub-Process 1.4.3 (Data Protection)*

| # | Data Flow | From | To |
| ---: | :--- | :--- | :--- |
| (186) | Case deletion confirmation name | Senior Advocate | 1.4.3.1 Case Deletion & Key Destruction |
| (187) | Wiped case records, vectors, graph, destroyed data key | 1.4.3.1 Case Deletion & Key Destruction | Database |
| (188) | Case deletion audit record (IDs only) | 1.4.3.1 Case Deletion & Key Destruction | 1.4.2 Audit and Transparency |
| (189) | Case erasure confirmation | 1.4.3.1 Case Deletion & Key Destruction | Senior Advocate |
| (190) | Backup or restore passphrase and archive selection | Admin | 1.4.3.2 Encrypted Backup & Restore |
| (191) | Installation database snapshot for backup | Database | 1.4.3.2 Encrypted Backup & Restore |
| (192) | Encrypted backup archive | 1.4.3.2 Encrypted Backup & Restore | Backup Storage |
| (193) | Encrypted backup archive for restore | Backup Storage | 1.4.3.2 Encrypted Backup & Restore |
| (194) | Restored installation records | 1.4.3.2 Encrypted Backup & Restore | Database |
| (195) | Backup or restore status confirmation | 1.4.3.2 Encrypted Backup & Restore | Admin |

