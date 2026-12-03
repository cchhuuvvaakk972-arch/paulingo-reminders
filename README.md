# Calendar lesson reminders

A small personal automation for payment reminders in existing Telegram conversations.

## Behavior

- Reads Google Calendar using read-only OAuth access.
- Treats event color ID `2` as paid.
- Checks for reminders due eight hours before a lesson; a ten-minute lateness window handles normal scheduler drift.
- Re-reads the event immediately before sending. Cancelled, moved or paid events are skipped.
- Uses an explicit private roster of pinned Telegram peer IDs, with existing chat history required.
- Logs counts only. Credentials and contacts must be configured exclusively as repository Secrets.
- Durable delivery claims are written before sending. An interrupted or uncertain send stays pending for manual review; it is never blindly retried.
- The public ledger contains keyed hashes and delivery states only, no student names, IDs, schedule or messages.

## Configuration

Secrets: `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION`, `GOOGLE_TOKEN_JSON`, `STUDENTS_JSON`, `DEDUPE_KEY`.

Repository variable: `SEND_ENABLED`. Sending is off unless its value is exactly `true`.

Standard GitHub-hosted runners in public repositories have no runner-minute charge. Scheduled workflows can be delayed or dropped, so this is not an exact-time or guaranteed-delivery service. A missed window is skipped, not sent hours late. Public repository schedules are disabled after 60 days without repository activity; delivery ledger updates are normal repository activity, but a long inactive period requires checking/re-enabling the workflow.

Google OAuth testing-mode refresh tokens can expire; check the OAuth app's publishing status before relying on unattended operation.

Never commit credentials, session files, roster exports or OAuth tokens. Do not delete/reset `state.json` or change `DEDUPE_KEY` while reminders are enabled: this can invalidate deduplication history.
