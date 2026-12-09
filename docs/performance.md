# Performance verification

The repository includes the disposable pilot load fixture in [infra/load](../infra/load). It currently covers fee and attendance workflows. No new throughput or latency thresholds have been measured for POS, homework or GPS in this checkpoint.

A separate release rehearsal should cover concurrent POS payment attempts, duplicate gate scans, authenticated position reporting and homework submission. Use synthetic records, a disposable tenant and the actual pilot deployment topology.
