# ShikshaOS build log

## Q00 Baseline · DONE

63 backend tests and six browser tests passed, including database isolation, registered permission coverage, and seed checks.
No provider or business behavior changes. Nurse, Gate Operator and Canteen Vendor have no module grants until scoped endpoints exist.
No human input needed to reproduce local checks. See [status report](status-report.md).

## Q01 Dev role switcher · BLOCKED on Q06 POS landing

The localhost-gated endpoint, production startup refusal, 12 seeded demo roles, banner and role switching work. Local checks include 65 pytest cases and ten Playwright cases.
Existing staff and family routes open. Vendor, gate and nurse land on their profile while their modules are pending.
Revisit the vendor POS landing after Q06. No external credentials are needed for demo sign-in.

## Resume and ordering

Use [BUILD_QUEUE.md](BUILD_QUEUE.md) as the ordered driver. It combines the Vision Build Pack with the applicable details from the Autonomous School plan. Earlier commits remain available. Demo implementation starts from `bb139e6` and school identity from checkpoint `09d314a`. Reapply each onto its matching queue branch before filling the remaining acceptance criteria. See [blockers.md](blockers.md) for external inputs.
