# ADR 0032 · Workspace sync preview

Owner and Admin can preview the active academic year using the local Workspace adapter. The preview collects Classroom courses by section and subject, builds active student rosters and maps exam subjects to calendar events. The fake adapter updates entries under stable references and validates sample coursework grades against the planned roster and score range. API and UI output is limited to aggregate counts.

The `school-workspace-preview` flag is off by default. Enable it for a test school and refresh system role grants to expose **School → Google Workspace preview**. The preview is audited. Google authentication, live write operations and applying coursework grades to the gradebook are separate integration steps. See [external inputs](../blockers.md).
