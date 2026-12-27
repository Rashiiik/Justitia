# Justitia — Software Requirements Specification (Sections 1–6)

**Document Version:** 1.0  
**Baseline Date:** 2026-12-08  
**Project:** Justitia — Legal Case Research & Analysis System  
**Primary Ground Truth:** *Justitia Use Cases* (20 leveled diagrams), *Justitia User Stories* (8 stories), *Justitia Functional and Non-Functional Requirements* (`FR-01`–`FR-75`, `NFR-01`–`NFR-23`, Role Permissions Matrix).

---

## 1. Introduction

Justitia supports legal chambers and law offices in preparing criminal and litigation case files through structured document intake, bilingual Bangla/English OCR, claim extraction, deterministic knowledge-graph construction, bounded legal research, dual-side argument drafting, premise-level argument mapping, citation verification, and versioned statutory reference management. Legal files contain heterogeneous sources — FIRs, charge sheets, section 161 and 164 statements, seizure lists, medical and post-mortem reports, and witness depositions — where conflicting claims, missing evidentiary elements, and procedural delays must be traced carefully to exact passages without delegating legal judgment to software.

Justitia supplies reliable workspace records, verification controls, and research assistance without replacing advocates or making determinations of guilt, innocence, or case outcome. Every extracted item, claim comparison, research finding, and proposed argument remains anchored to immutable passage IDs and exact source quotes, and every model invocation is auditable and strictly scoped to the current case.

### 1.1 Purpose

This report establishes the software requirements baseline for **Justitia**. It communicates the agreed scope to chamber stakeholders, reviewing legal counsel, and the development team, and connects the eight user stories directly to leveled use case diagrams, activity diagrams, swimlane diagrams, data-based models (ER and relational schema), class-based models (CRC cards and diagram), behavioral models (event table, state transition diagrams, and sequence diagrams), and leveled data flow diagrams. All twelve sections describe the same domain rules, role boundaries, and external collaborators.

### 1.2 Intended Audience

| Audience | Use of This Report |
| --- | --- |
| **Admin** | Verify invite-only onboarding, account lifecycle controls, role assignments, case-access management, legal library updates, audit logs, usage reports, and encrypted backup/restore workflows. |
| **Senior Advocate** | Review case ownership, team management, case summaries, contradiction and gap views, research tasks, dual-side argument acceptance/rejection, premise disputes, citation inspection, and permanent case deletion. |
| **Junior Advocate** | Confirm document intake, OCR review, item corrections, research execution, user-written arguments, premise disputes, analysis version comparisons, and transparency inspection boundaries. |
| **Clerk** | Confirm assigned-case visibility, PDF/image upload rules, file-type and 100 MB size validation, local-only tagging, and side-by-side OCR text correction. |
| **Developers and Testers** | Derive implementation contracts, enforce row-level security and deterministic citation validation, trace requirements to all analysis models, and verify system behavior against acceptance targets. |
| **Reviewing Lawyer / Legal Counsel** | Review alignment with Bangladesh's PDPO 2025, lawyer-client confidentiality under Evidence Act s.126, non-verdict safeguards, and immutable analysis/version/audit preservation. |
| **External Service Operators** | Understand interfaces with the Mail Service, Authenticator App, OCR engine (`PaddleOCR-VL 1.6`), LLM runtime (local `vLLM` or demo OpenRouter zero-data-retention), Legal Library Source, and Backup Storage. |

---

## 2. Inception

Inception defines the organizational boundary, stakeholder agreements, deferred capabilities, manual baseline, proposed architecture, and strict role-based authorization rules governing Justitia.

### 2.1 Stakeholder Identification

- **Primary Operational Stakeholders:** Admin, Senior Advocate (Case Owner), Junior Advocate, and Clerk.
- **Advisory and Oversight Stakeholders:** Reviewing Lawyer / Legal Counsel (PDPO 2025 and Evidence Act s.126 compliance) and Clients (indirectly represented through confidentiality guarantees on their case files).
- **Technical Stakeholders:** Development Team (orchestration, security, bilingual retrieval, evaluation) and External System Providers/Operators (Mail Service, Authenticator App, OCR service, LLM runtime, Legal Library Source, and Backup Storage).

### 2.2 Account and Organizational Structure

Justitia is deployed **single-tenant per organization** via Docker Compose, self-hosted or managed on a server inside Bangladesh, with **no database shared across organizations** (`NFR-18`). Because each installation belongs strictly to one chamber or legal office:

- There is **no public sign-up** (`FR-02`). Every user enters through a single-use, hashed invitation link issued by an Admin (`FR-03`, `FR-04`).
- Each user holds **exactly one role** from four fixed roles: `Admin`, `Senior advocate`, `Junior advocate`, or `Clerk` (`FR-11`).
- Case visibility is strictly assigned per user: Admins see case names and members across all cases for governance and ownership transfer, while operational staff (Senior Advocates, Junior Advocates, Clerks) see only cases assigned to them.
- The **last active Admin** cannot be deactivated or demoted from the Admin role (`FR-09`).
- A **Senior Advocate** who creates a case becomes its **Case Owner**, controlling edits, team roster changes, close/reopen lifecycle, and permanent deletion (`FR-18`, `FR-19`, `FR-21`, `FR-72`). Admins may transfer ownership to another Senior Advocate when needed (`FR-22`).

### 2.3 Working towards Collaboration

#### 2.3.1 Conflicts and Negotiated Outcomes

| Topic | Tension / Conflict | Negotiated Outcome |
| --- | --- | --- |
| **AI Hosting vs. Confidentiality** | Cloud LLMs simplify demo deployment, whereas chambers prohibit sending confidential case text outside their control. | Dual configurable backend (`NFR-01`, `NFR-21`): organization installations run **all models locally on-premise** via `vLLM` (no cloud AI calls); the demo uses **OpenRouter with zero data retention**, sending only minimal required passages with no web search or plugins. A per-document `local only` flag (`FR-29`) blocks LLM transmission even in demo mode. |
| **Automation vs. Legal Responsibility** | Advocates want faster claim analysis and argument drafting, but software must not issue verdicts or hallucinate authority. | Justitia surfaces **suggestions only**, never verdicts, guilt predictions, or outcome probabilities (`NFR-08`). Code—not the model—constructs the knowledge graph, merges mentions, validates citation IDs/quotes, and enforces access checks (`FR-35`, `FR-56`, `FR-57`, `NFR-17`). |
| **Redaction vs. Evidentiary Fidelity** | Multi-tenant SaaS tools typically require automated PII redaction before processing; advocates need exact names, dates, and quotes. | Because each installation is single-tenant and encrypted on-premise (`LUKS2` + per-case data keys), documents are processed **as uploaded with no redaction step**, preserving evidentiary accuracy. |
| **Audit Visibility vs. Case Privacy** | Admins need audit logs and cost/latency telemetry to operate the installation without reading confidential case contents. | Operational logs and usage reports store **IDs, counts, timings, and stop reasons only**—never case text (`FR-73`, `NFR-05`). Exact AI prompt snapshots ("what the AI saw") are restricted to assigned Senior and Junior Advocates (`FR-71`). |
| **Account Recovery vs. Security** | Locked-out users want fast self-service recovery, while legal files require strong protection against account takeover. | Mandatory TOTP 2FA on every account (`FR-01`), 15-minute lockout after 5 consecutive failures (`FR-13`), single-use recovery key for lost authenticator (`FR-14`), and **Admin-only login-reset links** via Mail Service—no self-service password reset (`FR-15`). |
| **Dynamic Research vs. Cost Control** | Multi-hop legal research can consume unbounded steps and tokens if left open-ended. | Every research task runs inside Admin-configured step and token limits, checkpoints every step, allows cancellation, records stop reasons (`sufficient`, `step limit`, `budget`, `cancelled`), and returns clearly labelled **partial** results when stopped early (`FR-42`, `FR-45`, `FR-46`, `NFR-11`, `NFR-12`). |

#### 2.3.2 Withdrawn or Deferred Requirements

The following items are explicitly **deferred as future work (`Could`) or excluded from current scope**:

- **`FR-17` (Could):** Single sign-on (SSO) with an organization's Google or Microsoft account.
- **`FR-60` (Could):** Using a small decision model (`pplx-decider 1.3`) for cheap claim-passage label decisions, escalating low-confidence cases to a larger model.
- **`FR-67` (Could):** Automatic monitoring of official legislative and judicial sources for statutory amendments.
- **Public Self-Registration:** Excluded by design (`FR-02`); onboarding is strictly invite-only.
- **Automated Document Redaction:** Excluded because Justitia runs as a single-tenant per-organization installation.
- **Self-Service Password Reset:** Excluded (`FR-15`); requires Admin issuance of a single-use login-reset link.
- **Automated Guilt Prediction / Verdict Scoring:** Permanently excluded (`NFR-08`).

### 2.4 Manual System and Existing System

In typical chamber practice before Justitia, case files arrive as mixed paper bundles, photocopied FIRs, handwritten Bangla s.161/164 statements, medical reports, and printed judgments. Clerks file folders manually or keep unindexed scans on shared drives, Junior Advocates read page-by-page to compile chronologies and spot contradictions in word processors, and Senior Advocates cross-check Penal Code, CrPC, and Evidence Act provisions from printed books or static PDFs.

#### 2.4.1 Existing System Workflow

1. **Manual Intake & Filing:** Physical documents are scanned or photocopied without uniform type classification, processing status, or searchable Bangla/English text layers.
2. **Sequential Reading & Note-Taking:** Advocates transcribe facts, witness statements, and dates manually into spreadsheets or notebooks, risking missed mentions or unrecorded uncertainty.
3. **Ad-Hoc Contradiction & Gap Checking:** Comparing claims across FIR, charge sheet, and witness depositions relies entirely on human memory and manual cross-referencing; missing elements of charged sections or unuploaded referenced documents are found late.
4. **Disconnected Legal Research:** Statutory sections and precedent paragraphs are searched separately from case facts, with no automated check for which dated provision version applied on the incident date.
5. **Untracked Revisions & Dispersed Copies:** Disputed facts or new amendments force manual re-reading of entire briefs without a versioned dependency map or cryptographic erasure trail when a file is closed or deleted.

### 2.5 Proposed System

Justitia replaces fragmented manual tracking with four cohesive Level 1 modules backed by PostgreSQL (with row-level security), vector search, a deterministic knowledge graph, local or ZDR-configured models, and per-case encryption keys.

#### 2.5.1 Access Control (`1.1`)

Enforces invite-only onboarding (`1.1.1`), mandatory email/password/TOTP sign-in with 5-attempt lockout and session revocation (`1.1.2`), single-use recovery-key 2FA reset and Admin-issued login-reset links (`1.1.3`), and Admin user governance—role changes, deactivation, reactivation, case-access grants, and account unlock—while protecting the last active Admin (`1.1.4`).

#### 2.5.2 Case Preparation (`1.2`)

Covers case creation, metadata editing, team assignment, ownership transfer, close/reopen lifecycle (`1.2.1`); file upload validation (PDF/JPEG/PNG, max 100 MB), `local only` tagging, client-side PDF text extraction (`pdf.js`), server-side Bangla/English OCR (`PaddleOCR-VL 1.6`), side-by-side low-confidence/handwriting review, retries, and deletion (`1.2.2`); and passage chunking with stable IDs, structured JSON extraction with exact quotes, deterministic knowledge-graph construction and mention merging, claim comparison, gap and procedural-point detection, summary view, and separated user corrections (`1.2.3`).

#### 2.5.3 Legal Reasoning (`1.3`)

Provides bounded hybrid semantic + exact-citation + graph-link research with step checkpointing, progress display, cancellation, and explicit stop reasons (`1.3.1`); dual-side argument drafting, insufficient-material reporting, single critical-review pass, user-written arguments, and Senior Advocate accept/reject decisions (`1.3.2`); interactive argument maps (`RELIES_ON`, `COUNTERS`) with premise dispute/exclusion, 1-second dependent-argument highlighting, selective re-checking, and version diffs (`1.3.3`); and code-enforced citation ID/quote validation, support-strength labelling, and click-to-highlight source viewing (`1.3.4`).

#### 2.5.4 Organization Administration (`1.4`)

Manages the curated shared legal library (Penal Code, CrPC, Evidence Act, selected Bangladeshi/Indian judgments), dated provision versions, amendment links, outdated-argument flagging, and isolated organization-private documents (`1.4.1`); append-only ID-only audit logs, "what the AI saw" transparency snapshots, in-app notifications, and per-task/monthly usage reports (`1.4.2`); and permanent case deletion (all stores + data-key destruction) plus encrypted backup and restore to external Backup Storage (`1.4.3`).

#### 2.5.5 Proposed Workflow

1. Admin invites chamber staff and assigns roles and case access; users activate accounts with strong passwords (≥ 12 chars), TOTP 2FA, and saved recovery keys.
2. Senior Advocate creates a case (jurisdiction, dates, charged sections) and assigns Junior Advocates and Clerks.
3. Team members upload case documents, classify types, optionally mark files `local only`, extract text layers in-browser or run background OCR, and correct flagged handwritten/low-confidence pages.
4. System splits ready text into stable-ID passages, extracts structured items with exact quotes, builds the knowledge graph in code, compares claims, detects missing evidentiary elements/documents and procedural delays, and presents the case summary.
5. Advocates launch bounded research tasks, review progress/partial results, draft dual-side arguments (or write their own), inspect critical-review notes, validate citations directly against highlighted source pages, and dispute premises on the argument map to re-check only affected arguments across versioned analyses.
6. Admins maintain dated shared/private legal libraries, inspect filtered audit logs and usage reports, and manage encrypted backups; Senior Advocates permanently erase cases with name confirmation when required.

### 2.6 Capabilities by Actor

Each user holds one role. The server refuses any action not permitted in the matrix below, and the user interface hides disallowed actions (`FR-11`).

| Action | Admin | Senior advocate | Junior advocate | Clerk |
| --- | :---: | :---: | :---: | :---: |
| Invite users, change roles, deactivate, unlock, issue login-reset links | Yes | — | — | — |
| Grant or remove case access on any case; transfer case ownership | Yes | — | — | — |
| See case names and members | All cases | Assigned | Assigned | Assigned |
| Create a case (becomes its owner) | — | Yes | — | — |
| Edit case details, manage its Juniors and Clerks, close, reopen, delete the case | — | Own cases | — | — |
| Upload documents, set document type, mark local only, correct OCR text | — | Yes | Yes | Yes |
| Delete a document | — | Yes | Yes | — |
| View case summary, argument map, analysis versions, "what the AI saw" | — | Yes | Yes | — |
| Correct extracted items, start research, dispute premises, add arguments | — | Yes | Yes | — |
| Accept or reject arguments | — | Yes | — | — |
| View audit log and usage reports | Yes | — | — | — |
| Manage legal library and backups | Yes | — | — | — |

### 2.7 Constraints and Assumptions

- **Deployment & Residency:** Single-tenant Docker Compose installation per organization, hosted on-premise or on a server in Bangladesh (`NFR-18`).
- **GPU Sizing Target:** Local serving requires approximately 28 GB GPU VRAM for the two language models — `Inkling 2 Mini` (8-bit, ~22.8 GB) and `pplx-decider 1.3 Flash` (~5.16 GB) — plus the `BGE-M3` bilingual embedder and `PaddleOCR-VL 1.6`, all served via `vLLM` with interactive requests prioritized ahead of background ingestion (`NFR-19`).
- **Cryptography & Transport:** `LUKS2` disk encryption with preserved header and recovery passphrase, per-case data keys, `Argon2id` password hashing, HTTPS via Caddy, and WireGuard between nodes (`NFR-03`, `NFR-04`, `NFR-13`).
- **Case Isolation & Prompt Safety:** PostgreSQL row-level security (RLS) plus mandatory case filter on every vector and graph query (0 cross-case leaks target); document text treated strictly as data, never as instructions (`NFR-02`, `NFR-06`).
- **Compliance & Development Data:** Alignment with Bangladesh's PDPO 2025 and Evidence Act s.126 (to be confirmed with the reviewing lawyer); development and evaluation use only closed, anonymized cases shared with consent (`NFR-22`, `NFR-23`).
- **Performance Targets (to confirm in evaluation):** Page loads within 2 seconds; premise-dispute highlighting within 1 second (`NFR-09`).
- **Orchestration & Configurability:** Custom Python state machine with explicit steps, budgets, and stop reasons; models and prompts pinned per experiment; local vs. OpenRouter selection configurable without code changes (`NFR-20`, `NFR-21`).

### 2.8 Questions Carried Forward and Current Decisions

| Item | Open Question | Current Baseline Decision |
| --- | --- | --- |
| **OCR Threshold Tuning** | Exact confidence score cutoff for flagging low-confidence Bangla handwritten scans. | Kept configurable by deployment (`FR-28`), calibrated during evaluation on anonymized chamber scans. |
| **PDPO 2025 / s.126 Sign-off** | Final legal review of encryption, key destruction, and audit retention wording. | Baseline aligns with local residency, `LUKS2`, per-case keys, and ID-only logs; pending reviewing lawyer confirmation (`NFR-22`). |
| **Decision Model Adoption** | When to enable `pplx-decider 1.3` for cheap citation-support labelling (`FR-60`). | Deferred to post-MVP (`Could`); current baseline runs verification via main configured model + deterministic code checks. |
| **Amendment Monitoring** | Whether official Bangladesh legislative feeds allow reliable automated polling (`FR-67`). | Deferred (`Could`); current baseline uses curated updates supplied via `Legal Library Source` and installed by Admin (`FR-62`). |
| **Demo vs. Local LLM Parity** | Ensuring prompt and schema equivalence between OpenRouter ZDR demo calls and local `vLLM` models. | Fixed JSON extraction schema, exact citation-ID checks, and configurable model registry without code edits (`FR-32`, `NFR-20`, `NFR-21`). |

### 2.9 Inception Exit Criteria

1. All primary and secondary actors agreed and reflected consistently across all 20 leveled use case diagrams.
2. Complete `FR-01`–`FR-75` and `NFR-01`–`NFR-23` catalog prioritized (`Must`, `Should`, `Could`) and mapped to user stories.
3. Role permissions matrix ratified with server-side enforcement and UI hiding rules.
4. Deferred (`Could`) and excluded capabilities explicitly separated from baseline scope.
5. Legal, privacy, security, and hardware constraints documented for design and evaluation verification.

### 2.10 Authority and Role Assignment

Authority rests with two distinct governance tracks that never overlap in day-to-day legal decisions: **Technical/Operational Governance (Admin)** controls accounts, roles, case-access grants, ownership transfers, shared/private legal libraries, audit inspection, usage reporting, and backups, but **cannot** create cases, upload/edit case files, run research, or accept/reject arguments. **Legal/Case Governance (Senior Advocate, Junior Advocate, Clerk)** handles case content strictly within assigned cases, with only the Case Owner able to close, reopen, or permanently delete a case and only a Senior Advocate able to accept or reject proposed arguments.

---

## 3. Stakeholders and Their Viewpoints

### 3.1 List of Stakeholders

- Admin
- Senior Advocate (Case Owner)
- Junior Advocate
- Clerk
- Reviewing Lawyer / Legal Counsel
- Clients (confidentiality beneficiaries)
- Development Team
- External System Providers (Mail Service, Authenticator App, OCR, LLM, Legal Library Source, Backup Storage)

### 3.2 Viewpoints of Stakeholders

#### Admin
Focuses on zero unauthorized access, reliable invite-only onboarding, protecting the last active Admin, smooth ownership transfers when advocates depart, controlling research step/token budgets, maintaining up-to-date shared and private legal libraries, auditing activity without reading case text, monitoring monthly cost/latency, and ensuring encrypted backups restore cleanly.

#### Senior Advocate
Focuses on owning and scoping cases accurately, managing team rosters, receiving trustworthy summaries with side-by-side contradictions and evidentiary gaps, directing legal research within budget, accepting or rejecting arguments with recorded rationale, inspecting exact cited source passages, disputing premises without losing prior analysis versions, and permanently erasing sensitive closed files.

#### Junior Advocate
Focuses on fast document upload and OCR correction, correcting extracted items/links separately from system suggestions, running and monitoring bounded research tasks (including cancelling cleanly), drafting user-written counterarguments, inspecting "what the AI saw", and checking argument dependencies when premises change.

#### Clerk
Focuses on seeing only assigned cases, receiving clear rejection reasons for invalid file formats or files exceeding 100 MB, tagging documents accurately (including `local only`), tracking processing statuses, retrying failed jobs, and correcting Bangla/English OCR pages side-by-side with the scan.

#### Reviewing Lawyer / Legal Counsel
Focuses on compliance with PDPO 2025 and Evidence Act s.126, verification that the software never presents claims as established fact or outputs guilt verdicts, confirmation that dated provision versions match incident dates, and auditable key destruction on case deletion.

#### Clients
Expect strict lawyer-client confidentiality, isolation between different cases, local data residency inside Bangladesh, and reliable handling of documents without accidental retention by external cloud providers.

#### Development Team
Needs unambiguous contracts between document ingestion, deterministic graph/citation code, custom Python orchestration state machine, database RLS, vector/graph filtering, and the single-tenant Docker Compose GPU deployment.

#### External System Providers
Define clean interface boundaries: SMTP/API delivery for Mail Service, TOTP standards for Authenticator Apps, page-image/text-coordinate payloads for `PaddleOCR-VL 1.6`, strict JSON-schema prompts/responses for the LLM runtime, versioned statute/judgment packages from Legal Library Source, and encrypted archive storage for Backup Storage.

### 3.3 Inception Findings and Scope

Inception confirms a four-module MVP boundary (`1.1 Access Control`, `1.2 Case Preparation`, `1.3 Legal Reasoning`, `1.4 Organization Administration`) encompassing **75 functional requirements** (`FR-01`–`FR-75`), **23 non-functional requirements** (`NFR-01`–`NFR-23`), **8 user stories**, **4 primary human actors**, **6 external secondary actors**, and **20 leveled use case diagrams**.

---

## 4. QFD (Quality Function Deployment)

Priorities follow the baseline specification: **Must** = required for the first version and final demo; **Should** = planned if time allows; **Could** = future work.

### 4.1 Normal Requirements

Normal requirements capture the explicit functional capabilities requested for each domain area (`FR-01`–`FR-75`).

#### Authentication and User Management (`FR-01`–`FR-17`)

People join by invitation only; there is no public sign-up.

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-01 | The system shall let users sign in with email, password and a 6-digit authenticator code (2FA). | Must |
| FR-02 | The system shall not offer public sign-up; accounts are created only through Admin invitations. | Must |
| FR-03 | The Admin shall be able to invite a user by entering their email address and choosing a role (Admin, Senior advocate, Junior advocate, Clerk), an expiry (24 h, 72 h or 7 days) and optional case access. | Must |
| FR-04 | The system shall generate a single-use invitation link with a random token, store only its hash, and send the link to the invited user via the Mail Service. | Must |
| FR-05 | The invited user shall be able to open the link, set their name and password (minimum 12 characters), set up 2FA and save a recovery key; the account is created only when all of these steps are done. | Must |
| FR-06 | When an invitation link is expired, already used or revoked, the system shall say so and create no account. | Must |
| FR-07 | The Admin shall be able to resend (new link emailed via the Mail Service, old one revoked) or revoke pending invitations. | Must |
| FR-08 | The Admin shall be able to change a user's role, deactivate or reactivate a user, and issue a login-reset link (sent via the Mail Service); deactivating a user shall end all of that user's sessions at once. | Must |
| FR-09 | The system shall prevent deactivating, or removing the Admin role from, the last active Admin. | Must |
| FR-10 | The Admin shall be able to grant or remove a user's access to any case. | Must |
| FR-11 | The system shall restrict each user to the cases they are assigned to and to the actions their role allows in the role permissions table; other actions shall be hidden in the interface and refused by the server. | Must |
| FR-12 | Users shall be able to sign out of their current session or sign out of all devices. | Must |
| FR-13 | The system shall lock an account for 15 minutes after 5 failed sign-in attempts in a row (wrong password or wrong 2FA code), and the Admin shall be able to unlock it sooner. | Must |
| FR-14 | A user who has lost their authenticator shall be able to sign in once with their recovery key, then set up 2FA again and save a new recovery key. | Must |
| FR-15 | A user who forgets their password, or loses both the authenticator and the recovery key, shall regain access only through a login-reset link issued by the Admin and delivered via the Mail Service; there is no self-service reset. | Must |
| FR-16 | Users shall be able to change their own password after entering the current password and a 2FA code. | Should |
| FR-17 | The system shall support single sign-on with the organization's Google or Microsoft account. | Could |

#### Cases, Document Intake and OCR (`FR-18`–`FR-30`)

Each organization has its own installation, so documents are processed as uploaded, with no redaction step.

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-18 | A Senior advocate shall be able to create a case with its jurisdiction (thana, district, court), relevant dates and charged sections, and becomes its owner. | Must |
| FR-19 | The case owner shall be able to edit the case details and add or remove Junior advocates and Clerks on the case. | Must |
| FR-20 | The system shall show each user the cases they are assigned to, with each case's status and document-processing progress. | Must |
| FR-21 | The case owner shall be able to close a case, which makes it read-only, and reopen it. | Should |
| FR-22 | The Admin shall be able to transfer a case to another Senior advocate, for example when the owner is deactivated. | Should |
| FR-23 | Senior advocates, Junior advocates and Clerks shall be able to upload PDFs and images (FIR, charge sheet, s.161/164 statements, seizure list, medical and post-mortem reports, depositions) and set each document's type. | Must |
| FR-24 | The system shall reject a file that is not PDF, JPEG or PNG, or that exceeds the size limit (default 100 MB), and say why. | Must |
| FR-25 | The system shall extract text from PDFs with a text layer directly (pdf.js), in the browser. | Must |
| FR-26 | The system shall OCR scanned pages on the server with PaddleOCR-VL 1.6, specialized for Bangla legal documents, keeping word positions and page numbers. | Must |
| FR-27 | The system shall show each document's processing status (queued, processing, needs review, done, failed) and let the user retry a failed document. | Must |
| FR-28 | The system shall flag handwritten pages and pages below the OCR confidence threshold (configurable), and let Senior advocates, Junior advocates and Clerks correct the text next to the scan. | Must |
| FR-29 | Senior advocates, Junior advocates and Clerks shall be able to mark a document "local only" so it is never sent to the LLM. | Should |
| FR-30 | Senior and Junior advocates shall be able to delete a document; the system shall remove its passages and extracted items and flag the arguments that relied on them for re-check. | Must |

#### Extraction, Knowledge Graph and Case Analysis (`FR-31`–`FR-41`)

The model extracts what each chunk says; code builds the graph and decides anything that needs more than one chunk.

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-31 | When a document's text is ready, the system shall automatically split it into passages with stable IDs and metadata (document, page, paragraph, position, language). | Must |
| FR-32 | The system shall extract persons, events, claims, evidence items and legal references from each passage into a fixed JSON schema, each with an exact quote. | Must |
| FR-33 | The system shall record each claim's speaker, polarity (affirms/denies) and basis (direct, hearsay, belief), and never present a claim as established fact. | Must |
| FR-34 | The system shall preserve uncertain dates and times as uncertain rather than guessing. | Must |
| FR-35 | The system shall build graph nodes and edges (MAKES, DESCRIBES, ASSERTS, ALLEGED_TO_HAVE_PERFORMED) from the extracted references, using code. | Must |
| FR-36 | The system shall merge mentions of the same person or event across passages. | Must |
| FR-37 | The system shall compare claims about the same event and mark them consistent, contradictory or different detail, and set claim status (alleged, disputed, admitted, unresolved). | Must |
| FR-38 | The system shall show Senior and Junior advocates a case summary: parties, witnesses, a timeline of events, claims, contradictions (shown side by side with both sources) and gaps. | Must |
| FR-39 | The system shall detect gaps: legal elements of a charged section with no supporting evidence, and documents referred to but not uploaded. | Must |
| FR-40 | The system shall flag procedural points such as delay between incident and FIR. | Should |
| FR-41 | Senior and Junior advocates shall be able to correct any extracted item or link; corrections shall be kept separate from system suggestions. | Must |

#### Legal Research and Arguments (`FR-42`–`FR-51`)

Research runs only when a Senior or Junior advocate starts it, and always within step and token limits.

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-42 | A Senior or Junior advocate shall be able to start a research task on a case by entering a question or choosing a charged section, within the step and token limits set by the Admin. | Must |
| FR-43 | The system shall retrieve relevant passages using semantic search combined with exact section and citation lookup. | Must |
| FR-44 | The research step shall plan searches, follow citations and graph links, and look for contrary authority, within limits on steps and tokens. | Must |
| FR-45 | The research step shall record why it stopped (sufficient, step limit, budget, cancelled) and report unresolved gaps, never claiming completeness. | Must |
| FR-46 | The system shall show a running research task's progress (current step, steps used, tokens used) and let the advocate cancel it; a cancelled task returns a result clearly marked as partial. | Must |
| FR-47 | When research finishes, the system shall propose arguments for each side, each listing the claims, evidence, provision versions and judgments it relies on. | Must |
| FR-48 | The system shall be able to report that the available material does not support an argument. | Must |
| FR-49 | The system shall run one critical-review pass that flags unsupported assumptions and weak support. | Should |
| FR-50 | The Senior advocate shall be able to accept or reject an argument, with an optional reason; rejected arguments stay in the version history. | Must |
| FR-51 | Senior and Junior advocates shall be able to add their own argument or counterargument and link its premises; it is marked as user-written. | Should |

#### Argument Map (`FR-52`–`FR-55`)

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-52 | The system shall show an argument map: arguments linked to their premises (RELIES_ON) and to counterarguments (COUNTERS). | Must |
| FR-53 | Senior and Junior advocates shall be able to dispute or exclude premises (claims, evidence, legal premises) and correct links; arguments themselves are countered, accepted or rejected, not disputed. | Must |
| FR-54 | When a premise is disputed, the system shall highlight all dependent arguments and re-check only those. | Must |
| FR-55 | The system shall keep each version of the analysis and show what changed and why; Senior and Junior advocates shall be able to open an earlier version and compare any two. | Must |

#### Citations (`FR-56`–`FR-60`)

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-56 | Every suggestion shall cite passages by ID; the visible citation shall be built from stored metadata, not written by the model. | Must |
| FR-57 | The system shall reject citations whose ID was not in the model's context or whose quote does not match the passage. | Must |
| FR-58 | The system shall label each claim-passage pair as supports, partially supports or does not support, and flag weak support. | Must |
| FR-59 | Clicking a citation shall open the source document at the cited page with the passage highlighted. | Must |
| FR-60 | The system shall use a decision model (pplx-decider 1.3) for cheap label decisions, with low-confidence cases escalated. | Could |

#### Legal Library and Provision Versions (`FR-61`–`FR-67`)

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-61 | The system shall hold a curated legal collection (key sections of the Penal Code, CrPC and Evidence Act, plus selected Bangladeshi and Indian judgments) with Act, section, version and judgment paragraph metadata. | Must |
| FR-62 | The Admin shall be able to install updates to the shared base library supplied by the Justitia team via Legal Library Source. | Should |
| FR-63 | The system shall store each provision's identity separately from its versioned text, with effective dates and amendment links. | Must |
| FR-64 | The system shall determine the applicable provision version from the case's dates. | Should |
| FR-65 | When a provision version changes, the system shall flag arguments that rely on the old version for review, keeping the earlier analysis. | Should |
| FR-66 | The Admin shall be able to add organization-private documents to the legal library, kept separate from the shared base library. | Should |
| FR-67 | The system shall automatically monitor official sources for amendments. | Could |

#### Notifications, Audit and Administration (`FR-68`–`FR-75`)

| ID | Requirement | Priority |
| --- | --- | :---: |
| FR-68 | The system shall notify case members in the app when a document finishes or fails processing, pages need OCR review, a research task finishes or stops, or arguments are flagged after a provision change. | Should |
| FR-69 | The system shall keep an audit log of sign-ins, failed attempts, case access and the text sent to AI models. | Must |
| FR-70 | The Admin shall be able to view the audit log and filter it by user, case, event type and date. | Must |
| FR-71 | Senior and Junior advocates shall be able to view exactly what text was sent for any result ("what the AI saw"). | Should |
| FR-72 | The case owner shall be able to delete a case after typing its name to confirm; deletion shall remove it from all stores (files, database, vectors, graph, caches) and destroy its data key. | Must |
| FR-73 | The system shall record token usage, latency and stop reasons per research task, without storing case text in logs. | Must |
| FR-74 | The Admin shall be able to view a usage report per research task and per month (tokens, cost, latency, stop reasons). | Should |
| FR-75 | The Admin shall be able to start an encrypted backup to Backup Storage and restore the installation from one. | Should |

### 4.2 Expected Requirements

Expected requirements represent implicit quality, security, privacy, reliability, performance, deployment, and compliance guarantees (`NFR-01`–`NFR-23`). Numeric values are design targets to confirm during evaluation, not measured results.

| ID | Category | Requirement | Priority |
| --- | --- | --- | :---: |
| NFR-01 | Privacy | In an organization's installation, all models shall run on the organization's own server and no case data shall go to a cloud AI provider. In the demo, AI calls shall use OpenRouter with zero data retention and no data collection, send only the passages a task needs, and use no web search or plugins. | Must |
| NFR-02 | Security | Each case shall be isolated: database row-level security and a case filter on every vector and graph query; cross-case access tests shall find 0 leaks. | Must |
| NFR-03 | Security | Data at rest shall be encrypted (LUKS2 disk encryption, per-case data keys); traffic shall use HTTPS (Caddy) and WireGuard between nodes. | Must |
| NFR-04 | Security | Passwords shall be processed with a memory-hard KDF (Argon2id). | Must |
| NFR-05 | Security | Case text shall not appear in logs; logs hold only IDs, counts and timings. | Must |
| NFR-06 | Security | Document text shall be treated as data, never as instructions; tools used by the AI shall be limited to the current case. | Must |
| NFR-07 | Correctness | Every displayed citation shall exist and its quote shall match the source; citation validation shall be enforced by code. | Must |
| NFR-08 | Correctness | The system shall present suggestions, never verdicts, predictions of guilt or outcome probabilities. | Must |
| NFR-09 | Performance | Pages shall load within 2 s on a typical office connection; a dispute shall highlight affected arguments within 1 s. | Should |
| NFR-10 | Performance | Ingestion shall run in the background and not block the interface; OCR shall run as a background job on the server. | Must |
| NFR-11 | Reliability | Research tasks shall checkpoint after each step and resume after failure; API errors shall be retried with backoff a bounded number of times. | Must |
| NFR-12 | Reliability | When a budget or limit is reached, the system shall return a clearly marked partial result, not an error or a false claim of completeness. | Must |
| NFR-13 | Reliability | Backups shall be encrypted and restorable; the LUKS header and a recovery passphrase shall be kept. | Should |
| NFR-14 | Usability | The interface shall be in English and display Bangla and English text correctly. | Must |
| NFR-15 | Usability | Forms shall work with keyboard and screen readers (labels, focus states, error messages tied to fields). | Should |
| NFR-16 | Efficiency | Token usage and cost per completed research task shall be measured and reported, including retries and failed calls. | Must |
| NFR-17 | Efficiency | Deterministic work (traversal, validation, deduplication, access checks) shall be done in code, not by the model; only affected arguments are re-checked after a change. | Must |
| NFR-18 | Deployment | The system shall be installed per organization (single tenant) with Docker Compose, self-hosted or managed on a server in Bangladesh; no database shared across organizations. | Must |
| NFR-19 | Deployment | The server shall have a GPU with enough memory for the local models: Inkling 2 Mini (8-bit, about 22.8 GB), pplx-decider 1.3 Flash (about 5.16 GB), the BGE-M3 bilingual embedder and PaddleOCR-VL 1.6, so about 28 GB for the two language models plus the embedder and OCR model; all four shall be served with vLLM on that one server, with interactive requests ahead of background ingestion. | Must |
| NFR-20 | Maintainability | Orchestration shall be a custom Python state machine with explicit steps, budgets and stop reasons; models and prompts shall be pinned per experiment. | Must |
| NFR-21 | Maintainability | Model choice (the local models or the demo's OpenRouter models) shall be configurable without code changes. | Should |
| NFR-22 | Compliance | Data handling shall align with Bangladesh's PDPO 2025 (encryption and local storage of confidential data) and lawyer-client confidentiality (Evidence Act s.126); to be confirmed with the reviewing lawyer. | Must |
| NFR-23 | Compliance | Only closed, anonymized cases shared with consent shall be used during development and evaluation. | Must |

### 4.3 Exciting Requirements

Features that differentiate Justitia beyond basic case-management software:

- **One-Second Premise-Dispute Highlighting & Selective Re-Check (`FR-54`, `NFR-09`):** Disputing a premise highlights every dependent argument within 1 second and re-checks only those affected arguments rather than recomputing the entire brief.
- **Dual-Side Argument Drafting with Critical-Review Pass (`FR-47`, `FR-49`):** Generates balanced arguments for both sides anchored to claims, evidence, dated provisions, and judgments, followed by a dedicated critical-review pass exposing unsupported assumptions and weak support.
- **"What the AI Saw" Transparency Snapshots (`FR-71`):** Advocates can inspect the exact prompt and passage text sent to an AI model for any extracted item, research task, or argument result.
- **Per-Document `Local Only` Safeguard (`FR-29`):** Sensitive documents can be kept strictly off-LLM even in demo deployments while remaining available for OCR and review.
- **Dated Statutory Provision Versioning (`FR-63`–`FR-65`):** Separates provision identity from effective-dated text so historical cases evaluate against the law in force on the incident date, automatically flagging older arguments when new amendments arrive.

### 4.4 Foreseen Extensions Outside the Current Scope

- **Organizational Single Sign-On (`FR-17`, Could):** Federated login via Google or Microsoft workspace accounts.
- **Decision-Model Citation Routing (`FR-60`, Could):** Deploying `pplx-decider 1.3` to triage low-cost claim-passage support labels and escalate uncertain cases.
- **Automated Statutory Amendment Monitoring (`FR-67`, Could):** Polling official legislative and court feeds to propose shared-library amendment updates automatically.

---

## 5. User Story

Justitia's use cases are organized into four Level 1 modules—Access Control (`1.1`), Case Preparation (`1.2`), Legal Reasoning (`1.3`), and Organization Administration (`1.4`)—covered by the eight user stories below (drawn from `FR-01` to `FR-75`). Primary human actors are **Admin**, **Senior Advocate**, **Junior Advocate**, and **Clerk**; external secondary actors are **Mail Service**, **Authenticator App**, **OCR**, **LLM**, **Legal Library Source**, and **Backup Storage**.

### 5.1 Authentication and User Management

Nobody signs up alone; the Admin brings every user in. The Admin enters the person's email address and picks a role (Admin, Senior advocate, Junior advocate or Clerk), an expiry of 24 hours, 72 hours or 7 days, and optionally the cases they may open. The system creates a single-use link, keeps only its hash, and emails the link to the invited person through the Mail Service.

The Admin can resend a pending invitation, which revokes the old link and emails a new one via the Mail Service, or revoke it outright. The invited person opens the link, enters their name and a password of at least 12 characters, sets up an authenticator app and saves a recovery key. Only then is the account created; a link that has expired, been used or been revoked shows a message and creates nothing.

Users sign in with email, password and a 6-digit authenticator code. Five failed attempts in a row, whether a wrong password or a wrong code, lock the account for 15 minutes unless the Admin unlocks it sooner. A user who lost the authenticator signs in once with the recovery key and sets up 2FA again; a user who forgot the password, or lost both, asks the Admin for a login-reset link, which the system sends via the Mail Service.

Users can change their own password, sign out, and sign out of all devices. The Admin changes roles, grants or removes case access, and deactivates or reactivates users; deactivation ends that user's sessions at once. The last active Admin cannot be deactivated or lose the Admin role. Single sign-on with the organization's Google or Microsoft account may come later.

*Use cases:* `1.1 Access Control` (`1.1.1`–`1.1.4`). *Requirements:* `FR-01` to `FR-17`.

### 5.2 Cases, Document Intake and OCR

A Senior advocate creates a case by entering its jurisdiction (thana, district, court), the relevant dates and the charged sections, and becomes its owner. The owner edits these details, adds or removes Junior advocates and Clerks, and can close the case, which makes it read-only until it is reopened. If the owner leaves, the Admin transfers the case to another Senior advocate.

Each user sees a list of only the cases they are assigned to, with each case's status and processing progress. Senior advocates, Junior advocates and Clerks upload PDFs and images (FIR, charge sheet, s.161/164 statements, seizure list, medical and post-mortem reports, depositions) and set each document's type. A file that is not PDF, JPEG or PNG, or is larger than 100 MB, is rejected with the reason.

A document can be marked local only, so it is never sent to the LLM. Text from a PDF with a text layer is read in the browser; scanned pages are queued for OCR on the server. Each document shows its status (queued, processing, needs review, done or failed), and a failed one can be retried.

Handwritten pages and pages below the OCR confidence threshold are flagged, and a Senior advocate, Junior advocate or Clerk corrects the text beside the scan. A Senior or Junior advocate can delete a document: its passages and extracted items go with it, and arguments that relied on it are flagged for re-check.

*Use cases:* `1.2 Case Preparation` (`1.2.1`–`1.2.2`). *Requirements:* `FR-18` to `FR-30`.

### 5.3 Extraction, Knowledge Graph and Case Analysis

Once a document's text is ready, the system splits it into passages with stable IDs and records each passage's document, page, paragraph, position and language. A model reads each passage and extracts persons, events, claims, evidence items and legal references, each with its exact quote. In the demo this model runs on an external LLM; an organization's installation uses its own local LLM.

Every claim keeps its speaker, whether it affirms or denies, and whether it is direct, hearsay or belief. No claim is shown as established fact, and an uncertain date or time stays uncertain. Code, not the model, builds the knowledge graph from these items and merges mentions of the same person or event.

The system compares claims about the same event and marks them consistent, contradictory or different detail. Each claim gets a status: alleged, disputed, admitted or unresolved.

Senior and Junior advocates open a case summary of parties, witnesses, a timeline of events, claims, and contradictions shown side by side with both sources. It lists gaps: elements of a charged section with no supporting evidence, and documents referred to but never uploaded. It also flags procedural points, such as a delay between the incident and the FIR. When an extracted item or link is wrong, the advocate corrects it, and the correction is kept apart from the system's suggestions.

*Use cases:* `1.2 Case Preparation` (`1.2.3`). *Requirements:* `FR-31` to `FR-41`.

### 5.4 Legal Research and Arguments

A Senior or Junior advocate starts a research task by typing a question or choosing a charged section, within the step and token limits the Admin set. The system plans searches, combining semantic search with exact section and citation lookup, follows citations and graph links, and looks for contrary authority. The advocate sees the current step, steps used and tokens used, and can cancel at any time.

Every task records why it stopped: sufficient, step limit, budget or cancelled. A task that stops early returns a result marked partial with the gaps it left open; it never claims to be complete.

When research finishes, the system proposes arguments for each side, each listing the claims, evidence, provision versions and judgments it relies on. Where the material does not support an argument, the system says so. A critical-review pass then flags unsupported assumptions and weak support.

The Senior advocate accepts or rejects each argument, with an optional reason, and rejected arguments stay in the history. Senior and Junior advocates can also write their own argument or counterargument and link its premises; it is marked as user-written.

*Use cases:* `1.3 Legal Reasoning` (`1.3.1`–`1.3.2`). *Requirements:* `FR-42` to `FR-51`.

### 5.5 Argument Map

The argument map shows every argument linked to the premises it relies on and to the arguments that counter it. Senior and Junior advocates work on the premises: they dispute or exclude a claim, an evidence item or a legal premise, and correct wrong links. Arguments themselves are not disputed; they are countered, accepted or rejected.

When a premise is disputed, the system highlights every argument that depends on it within one second and re-checks only those. Each change creates a new version of the analysis that records what changed and why. An advocate can open any earlier version and compare two versions.

*Use cases:* `1.3 Legal Reasoning` (`1.3.3`). *Requirements:* `FR-52` to `FR-55`.

### 5.6 Citations

Every suggestion cites the passages it rests on by ID, and the system builds the visible citation from stored metadata, not from the model's text. A citation is rejected if its ID was not in the model's context or its quote does not match the passage. Each claim-passage pair is labelled supports, partially supports or does not support, and weak support is flagged.

When a Senior or Junior advocate clicks a citation, the source document opens at the cited page with the passage highlighted. Later, a small decision model (`pplx-decider 1.3`) may make these cheap label decisions and pass low-confidence cases to a larger model.

*Use cases:* `1.3 Legal Reasoning` (`1.3.4`). *Requirements:* `FR-56` to `FR-60`.

### 5.7 Legal Library and Provision Versions

The system holds a curated library: key sections of the Penal Code, CrPC and Evidence Act, plus selected Bangladeshi and Indian judgments, with Act, section, version and judgment paragraph metadata. The Justitia team supplies updates to this shared base library via the Legal Library Source, and the Admin installs them. The Admin can also add organization-private documents, which are kept separate from the shared library.

Each provision is stored once, with its text kept as dated versions linked by amendments. The system picks the version that applied on the case's dates. When a provision gets a new version, arguments that rely on the old one are flagged for review and case members are notified, while the earlier analysis is kept. Automatic monitoring of official sources for amendments is future work.

*Use cases:* `1.4 Organization Administration` (`1.4.1`). *Requirements:* `FR-61` to `FR-67`.

### 5.8 Notifications, Audit and Administration

Case members get in-app notifications when a document finishes or fails processing, pages need OCR review, a research task finishes or stops, or arguments are flagged after a provision change. Senior and Junior advocates can see exactly what text was sent to an AI model for any result.

The system keeps an audit log of sign-ins, failed attempts, case access and the text sent to AI models; the Admin views it and filters by user, case, event type and date. Token usage, latency and stop reasons are recorded for every research task without storing case text, and the Admin sees them as a report per task and per month.

The case owner can delete a case after typing its name to confirm. The case is then removed from files, database, vectors, graph and caches, and its data key is destroyed.

The Admin can also start an encrypted backup to external Backup Storage and restore the installation from one.

*Use cases:* `1.4 Organization Administration` (`1.4.2`–`1.4.3`). *Requirements:* `FR-68` to `FR-75`.

### 5.9 External Systems and Parties

| External System / Actor | Role & Interaction with Justitia |
| --- | --- |
| **Mail Service** | Delivers single-use invitation links, replacement invitation links on resend, and Admin-issued login-reset links; reports delivery status back to Justitia. |
| **Authenticator App** | Pairs with user accounts using TOTP secrets during activation/recovery and supplies 6-digit verification codes during sign-in and password changes. |
| **OCR (`PaddleOCR-VL 1.6`)** | Processes scanned Bangla/English legal page images asynchronously on the server and returns OCR text, word bounding boxes, page numbers, and confidence scores. |
| **LLM (`Inkling 2 Mini` / OpenRouter ZDR)** | Performs passage-scoped JSON extraction, search planning/contrary-authority queries, dual-side argument drafting, and critical-review passes using only non-`local only` passages. |
| **Legal Library Source** | Supplies curated update packages of shared statutes (Penal Code, CrPC, Evidence Act) and selected Bangladeshi/Indian judgments for Admin installation. |
| **Backup Storage** | Stores and supplies encrypted full-installation backup archives initiated and restored by the Admin. |

---

## 6. Use Case Diagrams

Justitia's functional scope is modeled as a strict **20-diagram hierarchy** derived from the eight user stories and `FR-01`–`FR-75`. Level 0 presents the system boundary with all primary human actors and external secondary actors; Level 1 expands into four modules (`1.1`–`1.4`); and Levels `1.1.1`–`1.4.3` detail the fourteen functional sub-processes.

| No. | Diagram Title | Primary Actors | Secondary Actors |
| :---: | --- | --- | --- |
| 1 | Level 0: Justitia | Admin, Senior Advocate, Junior Advocate, Clerk | Mail Service, Authenticator App, OCR, LLM, Legal Library Source, Backup Storage |
| 2 | Level 1: Justitia | Admin, Senior Advocate, Junior Advocate, Clerk | Mail Service, Authenticator App, OCR, LLM, Legal Library Source, Backup Storage |
| 3 | Level 1.1: Access Control | User, Admin | Mail Service, Authenticator App |
| 4 | Level 1.1.1: Onboarding | Admin, User | Mail Service, Authenticator App |
| 5 | Level 1.1.2: Authentication | User | Authenticator App |
| 6 | Level 1.1.3: Account Recovery | User, Admin | Authenticator App, Mail Service |
| 7 | Level 1.1.4: User Administration | Admin | — |
| 8 | Level 1.2: Case Preparation | Senior Advocate, Junior Advocate, Clerk, Admin | OCR, LLM |
| 9 | Level 1.2.1: Case Management | Junior Advocate, Clerk, Senior Advocate, Admin | — |
| 10 | Level 1.2.2: Document Intake | Senior Advocate, Junior Advocate, Clerk | OCR |
| 11 | Level 1.2.3: Case Analysis | Senior Advocate, Junior Advocate | LLM |
| 12 | Level 1.3: Legal Reasoning | Senior Advocate, Junior Advocate | LLM |
| 13 | Level 1.3.1: Legal Research | Senior Advocate, Junior Advocate | LLM |
| 14 | Level 1.3.2: Argument Management | Senior Advocate, Junior Advocate | LLM |
| 15 | Level 1.3.3: Argument Map | Senior Advocate, Junior Advocate | — |
| 16 | Level 1.3.4: Citation Verification | Senior Advocate, Junior Advocate | — |
| 17 | Level 1.4: Organization Administration | Admin, Senior Advocate, Junior Advocate, Clerk | Legal Library Source, Backup Storage |
| 18 | Level 1.4.1: Legal Library Management | Admin, Senior Advocate, Junior Advocate | Legal Library Source |
| 19 | Level 1.4.2: Audit and Transparency | Admin, Senior Advocate, Junior Advocate, Clerk | — |
| 20 | Level 1.4.3: Data Protection | Senior Advocate, Admin | Backup Storage |
