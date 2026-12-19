# Invoice intake from email: n8n + Claude + Supabase + QuickBooks Online + Slack

An email with a PDF invoice arrives in a dedicated mailbox. n8n picks it up, Claude reads the PDF and extracts the fields, and SQL rules in Supabase check the arithmetic and look for duplicates. A clean invoice becomes a vendor bill (Bill) in QuickBooks Online with the PDF attached, with no human involved. A doubtful invoice goes to Slack with **Post to QuickBooks / Reject** buttons. Every decision is stored in Supabase with its reason.

The company in the test set is a fictional small US construction contractor with six fictional vendors. QuickBooks runs in a sandbox company.

## Final run

20 test emails, 21 invoices (one email carries two PDFs), sent in one go to the live workflows.

| | |
|---|---|
| Expected vs got | **21 of 21 match**: status, reasons, button, invoice number, subtotal, total, vendor |
| Bills created in QuickBooks | 14, one per invoice number, each with its PDF attached |
| Sent to Slack for a decision | 6 (3 posted, 3 rejected, as planned before the run) |
| Rejected automatically | 2 (repeated invoice number, missing invoice number) |
| Skipped | 2 (order confirmation, email without attachment) |
| Failed executions | 0 |

The expected outcome of every email was fixed before the build and was not adjusted afterwards. Full table: [`results/final-run-results.md`](results/final-run-results.md).

## What it handles

| Case | What happens |
|---|---|
| Clean text invoice, multi-page invoice (48 lines), discount | Bill in QuickBooks with the PDF |
| Two PDF invoices in one email | each PDF is processed on its own, two Bills |
| Same email delivered twice | stopped by Message-ID, nothing is added |
| Same vendor and invoice number | rejected as a duplicate, no Bill |
| Same vendor, amount and date, different number | possible duplicate, Slack |
| Line items do not add up to the subtotal | Slack |
| Subtotal + tax − discount ≠ total | Slack |
| Scanned PDF (no text layer) | always Slack, however confident the model is |
| New vendor | Slack; on approval the Vendor is created in QuickBooks first, then the Bill |
| No invoice number, non-USD currency | rejected |
| Not an invoice (e.g. an order confirmation) | skipped with a reason |
| Email without a PDF | skipped |
| No answer in Slack within the time limit | marked as not answered; the execution ends instead of hanging |

When several reasons apply, the strictest wins: skip, then reject, then Slack, then automatic posting. All reasons are logged.

## How it works

Four n8n workflows ([`workflows/`](workflows)):

1. **Intake** (`1-intake.json`). IMAP trigger → the email is saved by Message-ID → each PDF is split out, hashed (SHA-256) and stored in a private Supabase Storage bucket → a text-layer check decides whether it is a scan → the PDF itself goes to Claude (`claude-haiku-5-5`, document input, JSON-only answer) → one SQL call (`save_invoice`) stores the invoice and its lines and runs the rules → clean invoices go to *Post to QuickBooks*, doubtful ones to *Slack approval*.
2. **Post to QuickBooks** (`2-post-to-quickbooks.json`). Claims the invoice (status `approved → posting`), asks QuickBooks whether a Bill with this number already exists for this vendor, creates the Bill only if it does not, checks that the Bill total equals the invoice total, then attaches the PDF in two requests (upload, then link to the Bill), skipping the upload if the Bill already has this file. Marks the invoice as posted and checks that the row was actually updated.
3. **Slack approval** (`3-slack-approval.json`). Posts the vendor, number, total, the reasons in plain words and a time-limited link to the PDF, then waits for the button. On approval it makes sure the vendor exists in QuickBooks (finds or creates it), then calls *Post to QuickBooks*. For an approved invoice whose lines do not add up, the Bill gets an extra line "Adjustment to invoice total (approved in Slack)" so that the Bill total equals the invoice total.
4. **Error alert** (`4-error-alert.json`). Error Workflow for the three above: posts the workflow, node, error and execution link to Slack.

### Why the numbers can be trusted

- **The model reads, SQL decides.** Claude only extracts fields. Arithmetic, vendor matching and duplicate search are SQL functions in the database ([`database/02_functions.sql`](database/02_functions.sql)).
- **A scan is detected by a check, not by the model's words.** No text layer means a human looks at it.
- **Retry is safe.** Every step that writes to QuickBooks first asks whether the object is already there, so continuing a failed execution from the failed node does not create a second Bill or a second attachment. This was tested with deliberate failures (QuickBooks unreachable, Anthropic API error, database error): each produced a Slack alert, and after Retry there was no lost invoice and no duplicate Bill.
- **Every status change is a row in an append-only journal** (`events`), and every UPDATE from n8n uses `RETURNING` plus an IF node, because the Postgres node reports success even when no row was changed.

### Database

Supabase (Postgres), migrations in [`database/`](database), applied in file order `01` → `07`. Row level security is on; n8n connects as `invoice_app` (read, insert, update, no delete; journal insert-only), reporting uses `invoice_readonly`. `selftest.sql` runs the rules on prepared rows and is run by hand, not as a migration.

Tables: `emails`, `documents`, `invoices`, `invoice_lines`, `vendors`, `approvals`, `events`, `settings`, `test_expectations`.

## Test set

[`test-set/`](test-set): 20 generated PDF invoices from six vendors, each with its own layout, including two scans (one straight, one tilted with noise) and a 48-line multi-page invoice; `expectations.json` with the expected result for each email; `generate_test_set.py`, the generator. `extra/` holds one invoice used during the build (new vendor plus a line-sum mismatch).

## Screenshots

Taken right after the final run, in [`screenshots/`](screenshots):

| | |
|---|---|
| ![Intake](screenshots/0-n8n-intake-workflow.png) | ![Post to QuickBooks](screenshots/1-n8n-post-to-quickbooks-workflow.png) |
| ![Slack approval](screenshots/2-n8n-slack-approval-workflow.png) | ![Slack channel](screenshots/4-slack-invoice-approvals.png) |
| ![Supabase](screenshots/5-supabase-invoices-final-run.png) | ![QuickBooks bills](screenshots/6-qbo-bills-list.png) |

## Setup

1. **Supabase.** Create a project, apply `database/01`–`07` in order, set passwords for the two roles by hand (`alter role invoice_app with password '...'`), create a private Storage bucket `invoices` (PDF only). In `04_seed.sql`, replace the vendor ids and expense account ids with ones from your QuickBooks company.
2. **QuickBooks Online.** An Intuit developer app with OAuth 2.0 (sandbox or production).
3. **Slack.** A bot that can post to the approval channel; invite it to the channel.
4. **n8n.** Import the four workflows, create the credentials and replace the placeholders:

| Placeholder | What goes there |
|---|---|
| `YOUR_IMAP_CREDENTIAL_ID` | IMAP account of the invoice mailbox |
| `YOUR_POSTGRES_CREDENTIAL_ID` | Supabase Postgres as `invoice_app` |
| `YOUR_SUPABASE_API_CREDENTIAL_ID` | Supabase API (secret key) for Storage |
| `YOUR_ANTHROPIC_CREDENTIAL_ID` | Anthropic API |
| `YOUR_QUICKBOOKS_CREDENTIAL_ID` | QuickBooks Online OAuth2 |
| `YOUR_SLACK_CREDENTIAL_ID` | Slack bot |
| `YOUR_QBO_REALM_ID` | QuickBooks company id (in the request URLs and in `settings`) |
| `YOUR_SUPABASE_PROJECT_REF` | Supabase project ref (Storage URLs) |
| `YOUR_SLACK_CHANNEL_ID` | approval channel |
| `YOUR_INTAKE_WORKFLOW_ID`, `YOUR_POST_TO_QUICKBOOKS_WORKFLOW_ID`, `YOUR_SLACK_APPROVAL_WORKFLOW_ID`, `YOUR_ERROR_ALERT_WORKFLOW_ID` | ids of the imported workflows (sub-workflow calls and Error Workflow setting) |

Publish *Post to QuickBooks* and *Slack approval* before *Intake*, because n8n will not publish a workflow that calls an unpublished one.

## Known limitations

- Built and tested against a QuickBooks **sandbox** company.
- PDF attachments only; image attachments (JPG, PNG) are out of scope. USD only.
- After a decision the Slack message keeps its buttons and does not show the outcome; the outcome is in Supabase and QuickBooks.
- Pressing a button after the time limit has expired was not tested.
- A failure inside *Post to QuickBooks* produces two Slack alerts (one for the sub-workflow, one for *Intake*, which waits for it).
- Fields cannot be edited in Slack; an invoice without a number is rejected because duplicate checks depend on it.
