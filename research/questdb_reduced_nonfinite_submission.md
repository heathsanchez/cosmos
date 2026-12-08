# COSMOS reduced telemetry: proposed PR

## Title

fix(tsdb): prevent encoded non-finite values from corrupting reduced telemetry

## Summary

Historical FLOAT telemetry reduction currently aggregates storage sentinels for NaN and infinity as ordinary numeric values. With samples 10.0, NaN and 12.0, the original FLOAT64 average is approximately -5.992310449541051e307.

Return null for a reduced bucket containing an encoded non-finite value, rather than silently treating the sentinel as a measurement or dropping the invalid sample. Use a typed SQL IN predicate in Ruby and Python, recognizing widened FLOAT sentinels in DOUBLE columns. Preserve finite and integer reductions and graph unavailable values as gaps without switching the selected value type.

No schema change or migration is required. The original representation already conflates finite values equal to reserved sentinels with non-finite values; this patch does not attempt to recover those values.

## Qualification

Candidate head: a78986e12992bd8c1054cc51531947f9ac063245, based on current upstream main 3ff79ddab3e764be72ca3095248eff65519eb6f8. Cross-fork comparison showed 0 commits behind.

- [Original QWP reproduction](https://github.com/heathsanchez/cosmos/actions/runs/47968619870/job/147148677436): 1,020 non-finite bucket discrepancies against finite-only reference, 1,284 ordinary finite controls; 6 actual storage collisions. This is defect evidence, not the null-policy patch's pass count.
- [Final Python verification](https://github.com/heathsanchez/cosmos/actions/runs/47974019800/job/147166857188): 71 unit tests and 4 native database regressions pass; all four regressions fail with original code; formatting and lint pass.
- [Final optimized Ruby verification](https://github.com/heathsanchez/cosmos/actions/runs/47974019800/job/147166857595): 55 unit examples, 51 native streaming examples, zero failures. All three final qualification jobs succeeded.
- [Graph method qualification](https://github.com/heathsanchez/cosmos/actions/runs/47974019800/job/147166857490): actual Graph.vue method controls and original null-to-RAW regression. No full mounted browser test.
- [Predicate benchmark](https://github.com/heathsanchez/cosmos/actions/runs/47973682400/job/147165728866): 29 exact sentinel/adjacent-finite boundary controls, 135,584 equal ordinary statistics per accepted variant. Synthetic 250,000-row, eight-float-column workload, seven alternating repetitions: typed IN median 115 ms versus 89 ms (minute), 76 ms versus 44 ms (hour). The initial OR repair was slower. Production workload overhead is unknown.

## Release notes

Historical reduced floating-point telemetry containing stored NaN or infinity values is now reported as unavailable instead of aggregating encoded sentinel numbers. Telemetry Grapher retains the selected value type for unavailable values. No database migration or upgrade step is required.

## Boundaries

The null-bucket behavior is a proposed conservative policy, subject to review. The original large experiment compared finite-only statistics; the new policy returns null rather than discarding invalid samples. Enterprise, full mounted browser and mission-specific impact remain unverified. Upstream PR creation was attempted and rejected by the GitHub integration (HTTP 403: Resource not accessible by integration). No upstream issue or PR has been submitted. Open the upstream comparison in a signed-in GitHub session to submit the qualified branch.
