# ADR 0030 · Student learning progress

The staff student profile shows the current enrollment's monthly daily attendance, published results and homework submissions. Daily counts exclude period attendance. Published results and assignments keep their original school data and authorization scope. The service derives progress directly from existing records.

Enable the `school-student-analytics` feature flag and refresh system grants for existing schools. Owner, Admin, Principal, Coordinator and Teacher receive the student analytics permission. The existing student visibility rules still apply. Progress reads create an audit event.
