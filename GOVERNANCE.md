# IT governance design: open purchase order report

## Where IT sits
The business owns the data and the decision. IT owns the platform, the access and the change process.
Internal audit checks both.

| Step | Procurement analyst | Manager | IT / SAP Basis | IT governance / security | Internal audit |
|---|---|---|---|---|---|
| Enable SAP scripting, grant read-only role | C | I | R | A | I |
| Export and validate | R | A | C | I | I |
| Release the email | I | R/A | - | I | I |
| Change the script or a control | C | C | R | A | I |
| Incident (run blocked or failed) | R | I | R | A | I |
| Periodic access and log review | C | C | C | A | R |

R = does it, A = answers for it, C = consulted, I = informed.

## Controls
| ID | Risk | Control | Type | Evidence |
|---|---|---|---|---|
| C01-C02 | Wrong or changed file | File and column layout check | Preventive | Controls sheet |
| C03 | Old data | Extract must be from today | Preventive | Controls sheet |
| C04, C10 | Lost or added lines | Row count and value reconcile to SAP | Detective | Controls sheet |
| C05-C09 | Bad records | Blank, format, duplicate, arithmetic, currency | Preventive | Controls sheet |
| A01 | Unauthorised release | Approver list | Preventive | Audit log |
| A02 | Self-approval | Preparer cannot release (segregation of duties) | Preventive | Audit log |
| A03 | Changed after validation | SHA-256 fingerprint of export and report | Preventive | Audit log |
| A04 | Sent twice | One release per report | Preventive | Audit log |
| A05 | Edited history | Hash-chained audit log | Detective | `verify-log` |

"Zero error" here means zero tolerance: if one control fails, nothing is released.
It does not mean errors are impossible.

## Limits of this proof of concept (and the production fix)
- Synthetic data; no live SAP connection.
- The user name is typed, not authenticated. Production: company single sign-on.
- Files are local. Production: restricted SharePoint folder or database.
- The log detects edited lines, not removal of the newest ones. Production: write-once central logging.
- SAP control totals are generated with the demo data. Production: capture them from the SAP list itself.
- The email is a draft. Production: send through an approved mail connector.
