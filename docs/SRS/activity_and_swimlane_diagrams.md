# Justitia — SRS Sections 7 & 8: Activity and Swimlane Diagrams

> **Ground truth:** `docs/Justitia Use Cases.pdf` (20 leveled diagrams, 64 leaf use cases), supplemented by `docs/Justitia User Stories.docx` and `docs/Justitia Functional and Non-Functional Requirements.docx`. `docs/Proposal/GR-20.pdf` is superseded and intentionally excluded.
>
> **Style parity:** Matches the *GenMorphics AI* SRS (SE 2206, Group 10) conventions: strict monochrome academic styling, no Level 0 or Level 1 activity/swimlane diagrams, split-parent routers (`1.1`, `1.2`, `1.3`, `1.4`), no fork/join bars, no merge diamonds, per-branch bullseye end nodes without `"Event"` labels, identical nodes/labels/connectors across Sections 7 and 8, and **no System lane** in Swimlane diagrams.

---

## 7. Activity Diagrams

- **Lucidchart document (18 pages):** [Justitia — Activity Diagrams](https://lucid.app/lucidchart/6378e74c-9055-4cc0-b453-a2a47aeb837b/edit?referringApp=other+mcp+clients)

Activity diagrams show the flow of actions for each subsystem and sub-module of Justitia. The level labels correspond directly to the use case diagrams (`1.1`, `1.1.1`–`1.1.4`, `1.2`, `1.2.1`–`1.2.3`, `1.3`, `1.3.1`–`1.3.4`, `1.4`, `1.4.1`–`1.4.3`; no Level 0 or Level 1 activity diagrams). Labelled connectors continue a strand in another named diagram; the connector reference table below lists every cross-diagram link.

### Reading the diagrams

Every activity box names **one actor and one action** (for example, `"Senior Advocate reviews argument"` or `"Admin starts encrypted backup"`). Steps the software performs are worded **as the result for the actor involved** (for example, `"User's account is locked for 15 minutes"` or `"Case closed and set read-only"`), matching the swimlane diagrams in Section 8.

A labelled circle is a **connector**: an arrow into a circle leaves the current diagram, and the same label begins a strand in the continuing diagram named below. Split-parent diagrams (`1.1`, `1.2`, `1.3`, `1.4`) are routers only (Start → `Who acts?` → `<Actor>'s action?` → connector circles). Every terminal branch ends at its own concentric bullseye node; fork/join bars and merge diamonds are not used.

### Connector Reference Table

| Connector | Leaves from | Continues in |
| :--- | :--- | :--- |
| **ONB** | 1.1 Admin's action? (Onboarding)<br>1.1 User's action? (Accept invite) | 1.1.1 Who acts? |
| **AUTH** | 1.1 User's action? (Sign in or out)<br>1.1.1 User's account is created<br>1.1.3 User saves new recovery key<br>1.1.3 User's lockout is cleared early | 1.1.2 Which session action? |
| **REC** | 1.1 Admin's action? (Account recovery)<br>1.1 User's action? (Recover / pwd)<br>1.1.2 User's account is locked for 15 minutes | 1.1.3 Who acts? |
| **UADM** | 1.1 Admin's action? (User admin) | 1.1.4 Admin's action? |
| **CM** | 1.1.2 User's session starts, role views load<br>1.2 Senior's action? (Case mgmt)<br>1.2 Junior's action? (Case list)<br>1.2 Clerk's action? (Case list)<br>1.2 Who acts? (Admin (transfer)) | 1.2.1 Who acts? |
| **DOC** | 1.2 Senior's action? (Doc intake)<br>1.2 Junior's action? (Doc intake)<br>1.2 Clerk's action? (Doc intake)<br>1.2.1 Case status and progress are shown<br>1.2.1 Case created with Senior as owner<br>1.2.1 Assigned cases and progress are shown | 1.2.2 Which intake action? |
| **AN** | 1.2 Senior's action? (Analysis)<br>1.2 Junior's action? (Analysis)<br>1.2.2 Text extracted in browser, status done<br>1.2.2 Document marked done | 1.2.3 Which analysis action? |
| **RES** | 1.2.3 Case summary and graph are ready<br>1.3 Senior's reasoning task? (Research)<br>1.3 Junior's reasoning task? (Research) | 1.3.1 Which research action? |
| **ARG** | 1.3 Senior's reasoning task? (Arguments)<br>1.3 Junior's reasoning task? (Arguments)<br>1.3.1 Complete research result is saved<br>1.3.1 Partial result and gaps are saved | 1.3.2 Who acts? |
| **AM** | 1.2.2 Passages removed, reliant arguments flagged<br>1.3 Senior's reasoning task? (Arg map)<br>1.3 Junior's reasoning task? (Arg map)<br>1.3.2 Citations verified and premises linked<br>1.3.2 User-written argument is saved<br>1.3.2 User-written counterargument is saved<br>1.4.1 Flagged arguments are listed | 1.3.3 Which map action? |
| **CIT** | 1.3 Senior's reasoning task? (Citations)<br>1.3 Junior's reasoning task? (Citations)<br>1.3.1 Findings, stop reason and gaps shown<br>1.3.2 Review findings attached to arguments<br>1.3.3 Arguments, premises and counters shown | 1.3.4 Which citation action? |
| **LIB** | 1.4 Admin's action? (Library)<br>1.4 Senior's action? (Library)<br>1.4 Junior's action? (Library) | 1.4.1 Who acts? |
| **AUD** | 1.4 Admin's action? (Audit & usage)<br>1.4 Senior's action? (AI / alerts)<br>1.4 Junior's action? (AI / alerts)<br>1.4 Who acts? (Clerk (alerts)) | 1.4.2 Who acts? |
| **DP** | 1.4 Admin's action? (Backup/restore)<br>1.4 Senior's action? (Delete case) | 1.4.3 Who acts? |
| **NTF** | 1.2.2 Document marked failed<br>1.2.2 Pages flagged for review<br>1.4.1 Reliant arguments flagged, old kept | 1.4.2 Advocate views in-app notifications<br>1.4.2 Clerk views in-app notifications |

### Diagram Headers (Section 7)

#### Level 1.1
- **Name:** Access Control
- **Level:** 1.1
- **Reference:** Use Case Level 1.1
- **Connectors:** `ONB`: continues in 1.1.1 Onboarding; `AUTH`: continues in 1.1.2 Authentication; `REC`: continues in 1.1.3 Account Recovery; `UADM`: continues in 1.1.4 User Administration

#### Level 1.1.1
- **Name:** Onboarding
- **Level:** 1.1.1
- **Reference:** Use Case Level 1.1.1
- **Connectors:** `ONB`: comes from 1.1 Access Control; `AUTH`: continues in 1.1.2 Authentication

#### Level 1.1.2
- **Name:** Authentication
- **Level:** 1.1.2
- **Reference:** Use Case Level 1.1.2
- **Connectors:** `AUTH`: comes from 1.1, 1.1.1, or 1.1.3; `REC`: continues in 1.1.3 Account Recovery; `CM`: continues in 1.2.1 Case Management

#### Level 1.1.3
- **Name:** Account Recovery
- **Level:** 1.1.3
- **Reference:** Use Case Level 1.1.3
- **Connectors:** `REC`: comes from 1.1 or 1.1.2; `AUTH`: continues in 1.1.2 Authentication

#### Level 1.1.4
- **Name:** User Administration
- **Level:** 1.1.4
- **Reference:** Use Case Level 1.1.4
- **Connectors:** `UADM`: comes from 1.1 Access Control

#### Level 1.2
- **Name:** Case Preparation
- **Level:** 1.2
- **Reference:** Use Case Level 1.2
- **Connectors:** `CM`: continues in 1.2.1 Case Management; `DOC`: continues in 1.2.2 Document Intake; `AN`: continues in 1.2.3 Case Analysis

#### Level 1.2.1
- **Name:** Case Management
- **Level:** 1.2.1
- **Reference:** Use Case Level 1.2.1
- **Connectors:** `CM`: comes from 1.2 or 1.1.2; `DOC`: continues in 1.2.2 Document Intake

#### Level 1.2.2
- **Name:** Document Intake
- **Level:** 1.2.2
- **Reference:** Use Case Level 1.2.2
- **Connectors:** `DOC`: comes from 1.2 or 1.2.1; `AN`: continues in 1.2.3 Case Analysis; `AM`: continues in 1.3.3 Argument Map; `NTF`: continues in 1.4.2 Audit and Transparency

#### Level 1.2.3
- **Name:** Case Analysis
- **Level:** 1.2.3
- **Reference:** Use Case Level 1.2.3
- **Connectors:** `AN`: comes from 1.2 or 1.2.2; `RES`: continues in 1.3.1 Legal Research

#### Level 1.3
- **Name:** Legal Reasoning
- **Level:** 1.3
- **Reference:** Use Case Level 1.3
- **Connectors:** `RES`: continues in 1.3.1 Legal Research; `ARG`: continues in 1.3.2 Argument Management; `AM`: continues in 1.3.3 Argument Map; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.1
- **Name:** Legal Research
- **Level:** 1.3.1
- **Reference:** Use Case Level 1.3.1
- **Connectors:** `RES`: comes from 1.3 or 1.2.3; `ARG`: continues in 1.3.2 Argument Management; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.2
- **Name:** Argument Management
- **Level:** 1.3.2
- **Reference:** Use Case Level 1.3.2
- **Connectors:** `ARG`: comes from 1.3 or 1.3.1; `AM`: continues in 1.3.3 Argument Map; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.3
- **Name:** Argument Map
- **Level:** 1.3.3
- **Reference:** Use Case Level 1.3.3
- **Connectors:** `AM`: comes from 1.2.2, 1.3, 1.3.2, or 1.4.1; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.4
- **Name:** Citation Verification
- **Level:** 1.3.4
- **Reference:** Use Case Level 1.3.4
- **Connectors:** `CIT`: comes from 1.3, 1.3.1, 1.3.2, or 1.3.3

#### Level 1.4
- **Name:** Organization Administration
- **Level:** 1.4
- **Reference:** Use Case Level 1.4
- **Connectors:** `LIB`: continues in 1.4.1 Legal Library Management; `AUD`: continues in 1.4.2 Audit and Transparency; `DP`: continues in 1.4.3 Data Protection

#### Level 1.4.1
- **Name:** Legal Library Management
- **Level:** 1.4.1
- **Reference:** Use Case Level 1.4.1
- **Connectors:** `LIB`: comes from 1.4 Organization Administration; `AM`: continues in 1.3.3 Argument Map; `NTF`: continues in 1.4.2 Audit and Transparency

#### Level 1.4.2
- **Name:** Audit and Transparency
- **Level:** 1.4.2
- **Reference:** Use Case Level 1.4.2
- **Connectors:** `AUD`: comes from 1.4 Organization Administration; `NTF`: comes from 1.2.2 or 1.4.1

#### Level 1.4.3
- **Name:** Data Protection
- **Level:** 1.4.3
- **Reference:** Use Case Level 1.4.3
- **Connectors:** `DP`: comes from 1.4 Organization Administration

---

## 8. Swimlane Diagrams

- **Lucidchart document (18 pages):** [Justitia — Swimlane Diagrams](https://lucid.app/lucidchart/e2ece398-c091-4d64-8e21-00601358f5f8/edit?referringApp=other+mcp+clients)

Swimlane diagrams organize the exact same actions as Section 7 by the actor responsible for them. They reuse the same level labels, node texts, branch labels, and cross-diagram connectors as the activity diagrams, and **record software results in the lane of the actor who triggered or is affected by them**.

### Reading the diagrams

Each diagram has **one start node** and (on multi-actor levels) a single **`Who acts?` decision** that routes into every lane so all lanes are connected. **There is no System lane**: a step the software does sits in the lane of the actor who triggered or is affected by it, worded as that actor's result (for example, `"User's lockout is cleared early"` in `User`, `"Case closed and set read-only"` in `Senior Advocate`). External system decisions sit in the external system's own lane (for example, `"OCR succeeded?"` in `OCR`, `"Sufficient or limit/cancel?"` and `"Material supports an argument?"` in `LLM`). Before roles are established (onboarding, authentication, recovery), the lane is named `User`.

The **Connectors** legend sits above the swimlane pool at the top-left of each page. All nodes sit strictly inside a single vertical lane.

### Connector Reference Table

Section 8 uses the exact same 15 cross-diagram connectors as Section 7:

| Connector | Leaves from | Continues in |
| :--- | :--- | :--- |
| **ONB** | 1.1 Admin's action? (Onboarding)<br>1.1 User's action? (Accept invite) | 1.1.1 Who acts? |
| **AUTH** | 1.1 User's action? (Sign in or out)<br>1.1.1 User's account is created<br>1.1.3 User saves new recovery key<br>1.1.3 User's lockout is cleared early | 1.1.2 Which session action? |
| **REC** | 1.1 Admin's action? (Account recovery)<br>1.1 User's action? (Recover / pwd)<br>1.1.2 User's account is locked for 15 minutes | 1.1.3 Who acts? |
| **UADM** | 1.1 Admin's action? (User admin) | 1.1.4 Admin's action? |
| **CM** | 1.1.2 User's session starts, role views load<br>1.2 Senior's action? (Case mgmt)<br>1.2 Junior's action? (Case list)<br>1.2 Clerk's action? (Case list)<br>1.2 Who acts? (Admin (transfer)) | 1.2.1 Who acts? |
| **DOC** | 1.2 Senior's action? (Doc intake)<br>1.2 Junior's action? (Doc intake)<br>1.2 Clerk's action? (Doc intake)<br>1.2.1 Case status and progress are shown<br>1.2.1 Case created with Senior as owner<br>1.2.1 Assigned cases and progress are shown | 1.2.2 Which intake action? |
| **AN** | 1.2 Senior's action? (Analysis)<br>1.2 Junior's action? (Analysis)<br>1.2.2 Text extracted in browser, status done<br>1.2.2 Document marked done | 1.2.3 Which analysis action? |
| **RES** | 1.2.3 Case summary and graph are ready<br>1.3 Senior's reasoning task? (Research)<br>1.3 Junior's reasoning task? (Research) | 1.3.1 Which research action? |
| **ARG** | 1.3 Senior's reasoning task? (Arguments)<br>1.3 Junior's reasoning task? (Arguments)<br>1.3.1 Complete research result is saved<br>1.3.1 Partial result and gaps are saved | 1.3.2 Who acts? |
| **AM** | 1.2.2 Passages removed, reliant arguments flagged<br>1.3 Senior's reasoning task? (Arg map)<br>1.3 Junior's reasoning task? (Arg map)<br>1.3.2 Citations verified and premises linked<br>1.3.2 User-written argument is saved<br>1.3.2 User-written counterargument is saved<br>1.4.1 Flagged arguments are listed | 1.3.3 Which map action? |
| **CIT** | 1.3 Senior's reasoning task? (Citations)<br>1.3 Junior's reasoning task? (Citations)<br>1.3.1 Findings, stop reason and gaps shown<br>1.3.2 Review findings attached to arguments<br>1.3.3 Arguments, premises and counters shown | 1.3.4 Which citation action? |
| **LIB** | 1.4 Admin's action? (Library)<br>1.4 Senior's action? (Library)<br>1.4 Junior's action? (Library) | 1.4.1 Who acts? |
| **AUD** | 1.4 Admin's action? (Audit & usage)<br>1.4 Senior's action? (AI / alerts)<br>1.4 Junior's action? (AI / alerts)<br>1.4 Who acts? (Clerk (alerts)) | 1.4.2 Who acts? |
| **DP** | 1.4 Admin's action? (Backup/restore)<br>1.4 Senior's action? (Delete case) | 1.4.3 Who acts? |
| **NTF** | 1.2.2 Document marked failed<br>1.2.2 Pages flagged for review<br>1.4.1 Reliant arguments flagged, old kept | 1.4.2 Advocate views in-app notifications<br>1.4.2 Clerk views in-app notifications |

### Diagram Headers (Section 8)

#### Level 1.1
- **Name:** Access Control
- **Level:** 1.1
- **Reference:** Use Case Level 1.1
- **Lanes:** Admin, User
- **Connectors:** `ONB`: continues in 1.1.1 Onboarding; `AUTH`: continues in 1.1.2 Authentication; `REC`: continues in 1.1.3 Account Recovery; `UADM`: continues in 1.1.4 User Administration

#### Level 1.1.1
- **Name:** Onboarding
- **Level:** 1.1.1
- **Reference:** Use Case Level 1.1.1
- **Lanes:** Admin, Mail Service, User, Authenticator App
- **Connectors:** `ONB`: comes from 1.1 Access Control; `AUTH`: continues in 1.1.2 Authentication

#### Level 1.1.2
- **Name:** Authentication
- **Level:** 1.1.2
- **Reference:** Use Case Level 1.1.2
- **Lanes:** User, Authenticator App
- **Connectors:** `AUTH`: comes from 1.1, 1.1.1, or 1.1.3; `REC`: continues in 1.1.3 Account Recovery; `CM`: continues in 1.2.1 Case Management

#### Level 1.1.3
- **Name:** Account Recovery
- **Level:** 1.1.3
- **Reference:** Use Case Level 1.1.3
- **Lanes:** User, Authenticator App, Admin, Mail Service
- **Connectors:** `REC`: comes from 1.1 or 1.1.2; `AUTH`: continues in 1.1.2 Authentication

#### Level 1.1.4
- **Name:** User Administration
- **Level:** 1.1.4
- **Reference:** Use Case Level 1.1.4
- **Lanes:** Admin
- **Connectors:** `UADM`: comes from 1.1 Access Control

#### Level 1.2
- **Name:** Case Preparation
- **Level:** 1.2
- **Reference:** Use Case Level 1.2
- **Lanes:** Senior Advocate, Junior Advocate, Clerk, Admin
- **Connectors:** `CM`: continues in 1.2.1 Case Management; `DOC`: continues in 1.2.2 Document Intake; `AN`: continues in 1.2.3 Case Analysis

#### Level 1.2.1
- **Name:** Case Management
- **Level:** 1.2.1
- **Reference:** Use Case Level 1.2.1
- **Lanes:** Senior Advocate, Junior Advocate, Clerk, Admin
- **Connectors:** `CM`: comes from 1.2 or 1.1.2; `DOC`: continues in 1.2.2 Document Intake

#### Level 1.2.2
- **Name:** Document Intake
- **Level:** 1.2.2
- **Reference:** Use Case Level 1.2.2
- **Lanes:** Advocate / Clerk, OCR, Senior / Junior Advocate
- **Connectors:** `DOC`: comes from 1.2 or 1.2.1; `AN`: continues in 1.2.3 Case Analysis; `AM`: continues in 1.3.3 Argument Map; `NTF`: continues in 1.4.2 Audit and Transparency

#### Level 1.2.3
- **Name:** Case Analysis
- **Level:** 1.2.3
- **Reference:** Use Case Level 1.2.3
- **Lanes:** Advocate (Senior / Junior), LLM
- **Connectors:** `AN`: comes from 1.2 or 1.2.2; `RES`: continues in 1.3.1 Legal Research

#### Level 1.3
- **Name:** Legal Reasoning
- **Level:** 1.3
- **Reference:** Use Case Level 1.3
- **Lanes:** Senior Advocate, Junior Advocate
- **Connectors:** `RES`: continues in 1.3.1 Legal Research; `ARG`: continues in 1.3.2 Argument Management; `AM`: continues in 1.3.3 Argument Map; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.1
- **Name:** Legal Research
- **Level:** 1.3.1
- **Reference:** Use Case Level 1.3.1
- **Lanes:** Advocate (Senior / Junior), LLM
- **Connectors:** `RES`: comes from 1.3 or 1.2.3; `ARG`: continues in 1.3.2 Argument Management; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.2
- **Name:** Argument Management
- **Level:** 1.3.2
- **Reference:** Use Case Level 1.3.2
- **Lanes:** Senior Advocate, Advocate (Senior / Junior), LLM
- **Connectors:** `ARG`: comes from 1.3 or 1.3.1; `AM`: continues in 1.3.3 Argument Map; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.3
- **Name:** Argument Map
- **Level:** 1.3.3
- **Reference:** Use Case Level 1.3.3
- **Lanes:** Advocate (Senior / Junior)
- **Connectors:** `AM`: comes from 1.2.2, 1.3, 1.3.2, or 1.4.1; `CIT`: continues in 1.3.4 Citation Verification

#### Level 1.3.4
- **Name:** Citation Verification
- **Level:** 1.3.4
- **Reference:** Use Case Level 1.3.4
- **Lanes:** Advocate (Senior / Junior)
- **Connectors:** `CIT`: comes from 1.3, 1.3.1, 1.3.2, or 1.3.3

#### Level 1.4
- **Name:** Organization Administration
- **Level:** 1.4
- **Reference:** Use Case Level 1.4
- **Lanes:** Admin, Senior Advocate, Junior Advocate, Clerk
- **Connectors:** `LIB`: continues in 1.4.1 Legal Library Management; `AUD`: continues in 1.4.2 Audit and Transparency; `DP`: continues in 1.4.3 Data Protection

#### Level 1.4.1
- **Name:** Legal Library Management
- **Level:** 1.4.1
- **Reference:** Use Case Level 1.4.1
- **Lanes:** Admin, Legal Library Source, Advocate (Senior / Junior)
- **Connectors:** `LIB`: comes from 1.4 Organization Administration; `AM`: continues in 1.3.3 Argument Map; `NTF`: continues in 1.4.2 Audit and Transparency

#### Level 1.4.2
- **Name:** Audit and Transparency
- **Level:** 1.4.2
- **Reference:** Use Case Level 1.4.2
- **Lanes:** Admin, Advocate (Senior / Junior), Clerk
- **Connectors:** `AUD`: comes from 1.4 Organization Administration; `NTF`: comes from 1.2.2 or 1.4.1

#### Level 1.4.3
- **Name:** Data Protection
- **Level:** 1.4.3
- **Reference:** Use Case Level 1.4.3
- **Lanes:** Senior Advocate, Admin, Backup Storage
- **Connectors:** `DP`: comes from 1.4 Organization Administration
