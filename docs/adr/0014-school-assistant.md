# ADR 0014 · School assistant

## Status

Accepted.

## Decision

The assistant uses a local bilingual topic index to rank supported questions. It returns a translated workflow guide or runs one of two allowlisted reads for the family portal. Those reads reuse the portal's outstanding balance and monthly attendance queries. The server checks tenant membership, permissions, enabled modules and the selected child's relationship before returning data. Ambiguous questions ask the user to narrow the request.

The browser holds the transcript in memory. Audit records contain the surface, topic or outcome, and acting user. Sensitive reads also record the child identifier. The assistant has no third-party model or messaging integration. It does not retain question text in audit records.

## Consequences

No model credentials or infrastructure are required. Coverage follows the indexed vocabulary and supported tools. Answers are read-only, so approval flows and school policies continue to be enforced in the workflow that owns them. A tenant can switch off the assistant with its `assistant` feature flag.
