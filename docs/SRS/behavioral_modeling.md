# Justitia — SRS Section 11: Behavioral Modeling

Behavioral modeling identifies the events that trigger class responsibilities and the state transitions through which the **13** CRC classes from Section 10 ([class_based_modeling.md](file:///e:/Justitia/docs/SRS/class_based_modeling.md)) respond. Every cross-class request is mirrored as a request/receive/handle handshake, and every advisory `LLM` output returns to a human decision state. All **121** CRC methods appear in **exactly one** state.

- **State Transition Diagrams (13 pages, one per CRC class):** [Justitia — State Transition Diagrams](https://lucid.app/lucidchart/05388ae6-9c6a-4afc-bd00-5f36910536e8/edit?referringApp=other+mcp+clients)
- **Event-Trace Sequence Diagrams (8 pages, 13 consistent lifelines):** [Justitia — Sequence Diagrams](https://lucid.app/lucidchart/685758ce-413f-4140-8fdd-24ba0e44d3e4/edit?referringApp=other+mcp+clients)

---

## 11.1 Event Identification

Each event below is a stimulus that makes one CRC class perform work. The initiator is the class whose methods run; collaborators are taken from its CRC card. The **66** events are grouped by initiator in the same order as the 13 state transition diagrams.

| Serial | Event | Initiator Class | Collaborator Class(es) |
| ---: | :--- | :--- | :--- |
| 1 | Manage Invitations | User | Mail Service |
| 2 | Accept Invitation | User | Authenticator App |
| 3 | Sign In Attempt | User | Authenticator App, Audit Log |
| 4 | Recover 2FA Access | User | Authenticator App |
| 5 | Issue Login Reset | User | Mail Service |
| 6 | Change Password | User | Authenticator App |
| 7 | Sign Out | User | Audit Log |
| 8 | Administer User Account | User | Audit Log |
| 9 | Manage Case Access | User | Case |
| 10 | View Notifications | User | — |
| 11 | Start Backup Job | User | Backup Storage |
| 12 | Restore From Backup | User | Backup Storage |
| 13 | Create or Edit Case | Case | User |
| 14 | Manage Case Team | Case | User |
| 15 | Close or Reopen Case | Case | Audit Log |
| 16 | Delete Case & Key | Case | Case Document, Audit Log |
| 17 | Request Case Extraction | Case | Case Document, LLM |
| 18 | Build Graph & Compare Claims | Case | LLM |
| 19 | View Case Summary & Graph | Case | — |
| 20 | Correct Extracted Item | Case | — |
| 21 | Upload & Validate File | Case Document | Case |
| 22 | Extract Text Layer | Case Document | — |
| 23 | Queue or Retry OCR | Case Document | OCR |
| 24 | Flag & Review OCR Pages | Case Document | OCR, User |
| 25 | Split Into Passages | Case Document | Case, User |
| 26 | Track Document Status | Case Document | User |
| 27 | Delete Document | Case Document | Case, Argument |
| 28 | Start Research Task | Research Task | Case, Audit Log |
| 29 | Plan & Retrieve Law | Research Task | Case, Legal Provision, LLM |
| 30 | Assess & Checkpoint Step | Research Task | Audit Log |
| 31 | Track Research Progress | Research Task | User |
| 32 | Cancel Research Task | Research Task | User |
| 33 | Finalize Stop & Result | Research Task | Argument, User, Audit Log |
| 34 | Supply Usage Metrics | Research Task | Audit Log |
| 35 | Request Argument Drafting | Argument | Research Task, LLM, Audit Log |
| 36 | Run Critical Review | Argument | LLM, Audit Log |
| 37 | Verify & Open Citations | Argument | Case, Legal Provision |
| 38 | Add User Argument | Argument | Case |
| 39 | Senior Reviews Argument | Argument | User |
| 40 | View Unsupported Arguments | Argument | — |
| 41 | Open Map & Dispute Premise | Argument | Case |
| 42 | Save & Compare Versions | Argument | — |
| 43 | Flag Arguments for Recheck | Argument | Case Document, Legal Provision, User |
| 44 | Install Library Update | Legal Provision | Legal Library Source |
| 45 | Index Library Passages | Legal Provision | — |
| 46 | Flag Outdated Arguments | Legal Provision | Argument, User |
| 47 | Add Private Document | Legal Provision | — |
| 48 | Select Applicable Version | Legal Provision | Research Task, Argument |
| 49 | View Provision Versions | Legal Provision | — |
| 50 | Record Audit Event | Audit Log | User, Case, Research Task |
| 51 | Record & View AI Context | Audit Log | Research Task, Argument |
| 52 | View & Filter Audit Log | Audit Log | User |
| 53 | Generate Usage Report | Audit Log | User, Research Task |
| 54 | Send Invitation Email | Mail Service | User |
| 55 | Send Login-Reset Email | Mail Service | User |
| 56 | Report Delivery Status | Mail Service | — |
| 57 | Pair TOTP Secret | Authenticator App | User |
| 58 | Supply 6-Digit 2FA Code | Authenticator App | User |
| 59 | OCR Scanned Pages | OCR | Case Document |
| 60 | Extract Case Entities | LLM | Case |
| 61 | Plan Research & Check Law | LLM | Research Task |
| 62 | Draft Dual-Side Arguments | LLM | Argument |
| 63 | Review Arguments Critically | LLM | Argument |
| 64 | Supply Library Update | Legal Library Source | Legal Provision |
| 65 | Store Encrypted Backup | Backup Storage | User |
| 66 | Return Encrypted Backup | Backup Storage | User |

### State Transition Diagram Index

Editable Lucidchart document (13 pages): [Justitia — State Transition Diagrams](https://lucid.app/lucidchart/05388ae6-9c6a-4afc-bd00-5f36910536e8/edit?referringApp=other+mcp+clients).

| Fig | Class | Ref | States | Methods |
| :--- | :--- | :--- | ---: | ---: |
| Fig std.1 | User | CRC Card 1 | 12 | 23 |
| Fig std.2 | Case | CRC Card 2 | 8 | 21 |
| Fig std.3 | Case Document | CRC Card 3 | 7 | 11 |
| Fig std.4 | Research Task | CRC Card 4 | 7 | 14 |
| Fig std.5 | Argument | CRC Card 5 | 9 | 20 |
| Fig std.6 | Legal Provision | CRC Card 6 | 6 | 9 |
| Fig std.7 | Audit Log | CRC Card 7 | 4 | 6 |
| Fig std.8 | Mail Service | CRC Card 8 | 3 | 3 |
| Fig std.9 | Authenticator App | CRC Card 9 | 2 | 2 |
| Fig std.10 | OCR | CRC Card 10 | 1 | 3 |
| Fig std.11 | LLM | CRC Card 11 | 4 | 5 |
| Fig std.12 | Legal Library Source | CRC Card 12 | 1 | 2 |
| Fig std.13 | Backup Storage | CRC Card 13 | 2 | 2 |

---

## 11.2 Sequence Diagram

The event-trace sequence diagrams arrange the same **13** CRC classes as vertical lifelines (in the exact same column order on every page). **Boxes** represent STD states; **arrows** represent triggering events. Together, the **8 threads** cover **100%** of all 66 STD states.

Editable Lucidchart document (8 pages): [Justitia — Sequence Diagrams](https://lucid.app/lucidchart/685758ce-413f-4140-8fdd-24ba0e44d3e4/edit?referringApp=other+mcp+clients).

**Consistent lifeline order (all pages):** `User`, `Mail Service`, `Authenticator App`, `Case`, `Case Document`, `OCR`, `LLM`, `Research Task`, `Argument`, `Legal Provision`, `Legal Library Source`, `Audit Log`, `Backup Storage`.

| Page | Thread | Reference | States | Events |
| ---: | :--- | :--- | ---: | ---: |
| 1 | Thread 1 - Onboarding & Auth | Use Cases 1.1.1-1.1.2 | 9 | 10 |
| 2 | Thread 2 - Recovery & User Admin | Use Cases 1.1.3-1.1.4 | 10 | 11 |
| 3 | Thread 3 - Case & Document OCR | Use Cases 1.2.1-1.2.2 | 11 | 13 |
| 4 | Thread 4 - Extraction & Analysis | Use Case 1.2.3 | 6 | 7 |
| 5 | Thread 5 - Legal Research | Use Case 1.3.1 | 10 | 11 |
| 6 | Thread 6 - Arguments & Citations | Use Cases 1.3.2 & 1.3.4 | 9 | 10 |
| 7 | Thread 7 - Argument Map & Doc Delete | Use Cases 1.2.2 & 1.3.3 | 7 | 8 |
| 8 | Thread 8 - Library, Audit & Backup | Use Cases 1.4.1-1.4.3 | 13 | 14 |
