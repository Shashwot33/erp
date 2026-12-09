# ADR 0029 · Gate arrivals into daily attendance

The existing school notification scheduler imports today's first arrival for each active student in an active academic year. Enable the tenant flag `school-gate-attendance` and set the same tenant setting to an object with a school-selected local `cutoff` in HH:MM format. Arrivals at or before the cutoff are present. Later arrivals are late. Approved leave and existing daily marks take precedence.

The import uses a transaction and locks enrollment rows in the same order as teacher roll call. It creates the missing mark at most once. Teachers can confirm or correct a gate mark through regular roll call, with the change audited. The roster shows the source.

A departure or lack of a scan does not create a mark. Period attendance and payroll continue through their existing workflows.
