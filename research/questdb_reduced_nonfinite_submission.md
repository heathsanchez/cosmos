# COSMOS submission

**Title:** fix(tsdb): guard reduced telemetry against non-finite sentinels

**Submission branch:** [fix/tsdb-reduced-nonfinite](https://github.com/OpenC3/cosmos/compare/main...heathsanchez:fix/tsdb-reduced-nonfinite?expand=1). Single conventional commit `68f5bf527e7c23737a3b23a46075f8284107b896`, tree `f5d6cc7b9f770a748fe1a86a222e0971b3063bcc`, identical to the tested development head `31a1128878f2700b5893f9eff07411d9fcac17b5`. Current upstream base `3ff79ddab3e764be72ca3095248eff65519eb6f8`.

## Copy-ready PR body

## Summary

Reduced FLOAT telemetry currently includes the storage sentinels for NaN and infinity in numerical aggregates. For example, samples of `10.0`, `NaN` and `12.0` produce a FLOAT64 average of approximately `-5.99e307`.

Return `null` for an affected bucket rather than silently dropping an invalid sample or treating it as a measurement. Ruby and Python use the same typed predicate, including widened FLOAT sentinels in DOUBLE columns. Telemetry Grapher displays unavailable values as gaps without switching the selected value type. No schema or configuration change is required.

### Validation

- [Python](https://github.com/heathsanchez/cosmos/actions/runs/47981073709): 71 unit tests and four native QuestDB regressions pass; all four regressions fail on the original code. Ruff format and lint pass on all changed Python files. Type checking reproduces the same 14 upstream diagnostics on unchanged lines, with zero new diagnostics.
- [Ruby and UI](https://github.com/heathsanchez/cosmos/actions/runs/47980644634): streaming API 116 examples, zero failures; no RuboCop offenses on changed Ruby lines; Vue package ESLint with zero warnings and 99 package tests pass. Nine isolated Graph.vue controls pass.
- [Earlier optimized Ruby qualification](https://github.com/heathsanchez/cosmos/actions/runs/47974019800): 55 unit and 51 native streaming examples, zero failures. The style-only Ruby regression change has a rerun in the Ruby/UI link above; check that run for its final status.
- [Synthetic performance comparison](https://github.com/heathsanchez/cosmos/actions/runs/47973682400): 250,000 rows and eight FLOAT/DOUBLE columns; 135,584 ordinary statistical results unchanged. Median query times: minute 115 vs 89 ms; hour 76 vs 44 ms (seven alternating repetitions).

The proposed null-bucket behavior is open to review; the existing storage format cannot distinguish finite values equal to reserved sentinels. Enterprise was not available, and full mounted-browser and production-workload tests were not performed. Prepared with OpenAI assistance.

## Release notes

Historical reduced floating-point telemetry containing stored NaN or infinity is reported as unavailable rather than including encoded sentinel numbers in its statistics. Telemetry Grapher retains the selected value type for unavailable values; scripts consuming reduced values should handle null.

---

## Research receipts (not part of PR)

[Original reproduction](https://github.com/heathsanchez/cosmos/actions/runs/47968619870) established 1,020 disagreements with a finite-only reference and 1,284 finite controls; the production candidate deliberately uses a null-bucket policy instead of finite-only averaging. Preserve the distinction in all claims.

Precedents checked: [#4433](https://github.com/OpenC3/cosmos/pull/4433), [#3430](https://github.com/OpenC3/cosmos/pull/3430), [#4106](https://github.com/OpenC3/cosmos/pull/4106), [#4268](https://github.com/OpenC3/cosmos/pull/4268). Followed [AGENTS.md](https://github.com/OpenC3/cosmos/blob/main/AGENTS.md), [REVIEW.md](https://github.com/OpenC3/cosmos/blob/main/REVIEW.md), and the [PR template](https://github.com/OpenC3/cosmos/blob/main/.github/pull_request_template.md). No unrelated workflows or research artifacts are in the submission branch.

Earlier GitHub integration rejected upstream PR creation (HTTP 403). No upstream submission has been confirmed.
