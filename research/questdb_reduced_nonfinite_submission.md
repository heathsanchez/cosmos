# COSMOS reduced telemetry: non-finite storage sentinels

## Status and scope

WARRANTED: upstream main at `3ff79ddab3e764be72ca3095248eff65519eb6f8` aggregates encoded non-finite samples as ordinary finite numbers. The same unguarded query construction exists in the v7.5.0 and v7.6.0 Ruby sources; those releases were not independently executed.

CANDIDATE: the clean branch `fix/tsdb-nonfinite-reduced-statistics`, head `2f7e1844af0d8103a2a98ae115d331244fceee47`, implements a conservative null-bucket policy. Maintainer agreement on that policy is required. No upstream issue or pull request has been opened.

## Suggested issue

**Title:** Reduced telemetry aggregates include encoded NaN and infinity values

When reducing historical FLOAT telemetry, the QuestDB aggregation operates on the storage sentinels used for NaN and infinity rather than the original measurement values. For example, a minute containing 10.0, NaN, and 12.0 produces a finite average of approximately -5.992310449541051e307 for FLOAT 64.

Reproduced on main with the normal COSMOS QWP writer and QuestDB 10.2.0. A targeted experiment covers raw and converted values, both floating widths and minute/hour/day reduction; all 1,020 non-finite-containing bucket comparisons disagree with a finite-only reference and all 1,284 ordinary finite controls agree.

Would returning an unavailable aggregate for a bucket containing a sentinel be appropriate? This avoids both misleading statistics and silently dropping invalid measurements. I have a candidate patch with Python and Ruby regressions, plus a small Grapher change so unavailable converted data does not switch the series to RAW.

[Reproduction and QWP results](https://github.com/heathsanchez/cosmos/actions/runs/47968619870/job/147148677436) · [Candidate diff](https://github.com/heathsanchez/cosmos/compare/3ff79ddab3e764be72ca3095248eff65519eb6f8...fix/tsdb-nonfinite-reduced-statistics)

## PR draft (after Ruby qualification and maintainer policy agreement)

Title: fix(tsdb): prevent encoded non-finite values from corrupting reduced telemetry

### Summary

Guard min/max/avg/stddev queries on floating-point columns against the existing non-finite storage sentinels. Return null for an affected bucket, retain normal numerical results and integer query expressions, and keep null Grapher points as gaps without changing the selected value type. Apply the same query construction in Ruby and Python. No schema changes.

The Python regressions exercise the actual writer, raw/converted/fallback/integer queries, both float widths, and all three reduction intervals. Both fail on the original implementation and pass on the repair. The graph-method qualification invokes the actual original and repaired component method, not a mounted browser.

### Release notes

Historical reduced floating-point telemetry containing stored NaN or infinity values is reported as unavailable instead of aggregating encoded sentinel numbers. Telemetry Grapher retains the selected value type for unavailable values. No upgrade or database migration step is required.

## Verification receipts

- [Native database and QWP experiment](https://github.com/heathsanchez/cosmos/actions/runs/47968619870): 2,304 bucket comparisons; 1,020 original discrepancies under the finite-only reference, 1,284 finite controls. All six finite/special encoding collisions also reproduced at the actual storage boundary.
- [Final Python qualification](https://github.com/heathsanchez/cosmos/actions/runs/47972714971/job/147162513341): 71 unit tests, two native integration tests passed; two native regressions failed on original; Ruff formatting and lint passed.
- [Graph method qualification](https://github.com/heathsanchez/cosmos/actions/runs/47972714971/job/147162513819): nine controls passed; original null-to-RAW regression reproduced.
- [Final Ruby qualification](https://github.com/heathsanchez/cosmos/actions/runs/47972714971/job/147162513735): unit tests passed; full streaming suite was still running when this note was written. Consult the exact run before submitting.

## Boundaries

The original large experiment uses a finite-only reference; the production candidate instead marks the entire affected bucket unavailable. Do not attribute the 2,304 comparison pass count to the null-bucket patch. The final native regression exercises 168 buckets (672 statistic fields). The existing storage representation cannot recover genuine finite values equal to a reserved sentinel, including legacy data. Lossless storage would need a separately agreed representation change. Full mounted browser, Enterprise, workload-level performance and mission consequences are unverified. No live mission system was used.
