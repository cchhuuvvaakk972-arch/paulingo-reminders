# Calendar lesson reminders

A small personal automation for payment reminders in existing Telegram conversations.

## Behavior

- Reads Google Calendar using read-only OAuth access.
- Treats event color ID `2` as paid.
- Targets eight hours before each lesson. If a check is delayed, an unpaid reminder remains eligible until the lesson starts; past lessons are skipped.
- Re-reads the event immediately before sending. Cancelled, moved or paid events are skipped.
- Uses an explicit private roster of pinned Telegram peer IDs, with existing chat history required.
- Logs counts only. Credentials and contacts must be configured exclusively as repository Secrets.
- Durable delivery claims are written before sending. An interrupted or uncertain send stays pending for manual review; it is never blindly retried.
- The public ledger contains keyed hashes and delivery states only, no student names, IDs, schedule or messages.

## Configuration

Secrets: `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION`, `GOOGLE_TOKEN_JSON`, `STUDENTS_JSON`, `DEDUPE_KEY`.

Repository variable: `SEND_ENABLED`. Sending is off unless its value is exactly `true`.

Standard GitHub-hosted runners in public repositories have no runner-minute charge. GitHub schedule events can be delayed or dropped. An independent cron-job.org job now dispatches this workflow every five minutes; the built-in GitHub schedule remains as a backup. Both paths use the same concurrency group and durable ledger. Runner queues and external timer failures can still cause delays; no exact-time or guaranteed-delivery claim is made. Public repository schedules are disabled after 60 days without repository activity, so check the built-in backup after long inactivity.

Google OAuth testing-mode refresh tokens can expire; check the OAuth app's publishing status before relying on unattended operation.

Never commit credentials, session files, roster exports or OAuth tokens. Do not delete/reset `state.json` or change `DEDUPE_KEY` while reminders are enabled: this can invalidate deduplication history.

## Independent timer

The timer calls the workflow-dispatch endpoint with POST and `{"ref":"main"}`. Its dedicated fine-grained GitHub token is limited to this repository with Actions read/write and required Metadata read-only. Google, Telegram and student credentials stay in repository Secrets. Response archiving is disabled in the external timer. The dispatch token expires on 2027-03-08 and must be replaced before that date. Do not copy the CLI account token into the timer.

The setup helper is optional for API provisioning. Keep credentials out of command arguments and logs. A successful dispatch response only proves trigger acceptance: verify the resulting GitHub run and normal timed executions too.
