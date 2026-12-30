# Debug and verify across boundaries

Trace one input in order. Compare adjacent representations and inspect the first place they diverge. Avoid changing every layer to tolerate the same unexplained mismatch.

| Boundary | Evidence to compare | Regression to try |
| --- | --- | --- |
| UI and client state | Event value, serialized payload, request identity, rendered state after reload | Empty or zero value, stale response arriving last, duplicate submit, offline recovery |
| API and validation | Actual request, schema, defaults, response and access checks | Missing versus explicit invalid field, denied access, older client |
| Service and workers | State transition, retry identity, observable side effects | Interrupted operation, repeated job, competing updates |
| Storage | Written record, transaction outcome, reading path, cache freshness | Rollback, prior data, clean database, concurrent change |
| Release | Old and new readers and writers, feature flags and migration stage | Mixed versions, rollback after new data appears |

## Pick the cheapest discriminating check

If the UI reports success but a value changes after reload, compare a fresh response with the stored value before blaming persistence. If the response is correct, inspect parsing, defaulting, caching and late state updates. If the stored value is correct but the response is wrong, check the read path. Avoid claiming a cause until a value or failing test identifies the boundary.

For asynchronous work, control completion order explicitly. Test both normal and reversed responses. For a timeout, inspect whether the operation already committed before recommending retry. Where duplicates matter, design a stable request identity and verify the side effect occurs only once.

## Design and rollout

Prefer a change at the owner of the invariant. For interface changes state existing consumers, transition behavior and a rollback criterion. When old and new versions must coexist, add compatible structures first, migrate data with verification, switch reads and remove obsolete structures only after confirming old consumers are gone. Identify operations that cannot be rolled back.

For performance problems, define the workload, dataset size, latency distribution and resource budget. Measure before and after under comparable conditions. Separate fewer requests from faster responses. Check correctness and tail latency. If measurements are unavailable, give the benchmark design and identify the expected direction as a hypothesis.

## Report accurately

Name which layer the evidence covered, what failed and what remains uncertain. A mocked service test cannot establish end-to-end behavior. A passing filtered test cannot clear an unrelated failure. If a change invalidates previous evidence, rerun relevant checks where possible.
