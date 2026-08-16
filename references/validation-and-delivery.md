# Validation and Delivery

## Development-machine checks

Run without NI hardware mutation:

1. `python -m compileall` on source and skill scripts.
2. Focused unit tests for changed models, parsers, state machines, workers, and GUI logic.
3. Full relevant test suite.
4. Simulation tests for normal completion, stop, timeout, compliance, route mismatch, non-finite measurement, and cleanup failure.
5. Hardware-profile validator.
6. Voltage-workbook validator.
7. Read-only static project audit.
8. Portable/package smoke test with simulation and outputs disabled.

Report unavailable linters or dependencies accurately. Do not imply a tool ran if it was absent.

## Required fault-injection assertions

- No nonzero command occurs before route verification.
- No output is enabled before current limit/range is configured.
- Stop and exception enter cleanup once and are idempotent.
- Zero confirmation timeout is reported and does not become “success”.
- Compliance identifies affected channels and prevents further programming.
- A Switch bridge timeout prevents SMU programming.
- Cleanup attempts every remaining step even if an earlier cleanup step fails.
- Restart restores parameters but does not reconnect routes or resume output.
- Initialization-delay samples are excluded from formal records and exports.

## Target-machine acceptance

Run only with explicit authorization and an agreed low-risk commissioning plan. Record the computer and driver versions, chassis/module identities, virtual-device states, channel map, wiring revision, limits, load, triggers, timing, measured V/I, compliance, zero confirmation, and all stop/cleanup results.

Use an oscilloscope or other independent measurement when timing or physical waveform shape is an acceptance criterion. Driver readback alone is insufficient.

## Delivery report

Provide the versioned output paths, checksums when distributing portable packages, changed behavior, tests and evidence level, known limitations, target tests still required, safe startup/shutdown instructions, and parameter-storage location. Never label a package hardware verified until a target acceptance record exists.
