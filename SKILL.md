---
name: ni-pxie-safe-programming
description: Safely design, implement, review, test, and package Python software for NI PXIe systems using NI-DCPower, NI System Configuration, NI-Sync, and NI Switch Executive. Use for channel mapping, session lifecycle, trigger architecture, voltage-programming workbooks, Switch routing and readback, acquisition GUIs, safe shutdown, simulation, target-machine acceptance, and portable delivery. Includes the user's six-PXIe-4163 128-channel acquisition and 132-channel programming profile with Switch1014-2, t0-t127, and t999. Any live Switch connection, SMU output enable, or nonzero-voltage action requires explicit per-task authorization and parameter confirmation.
---

# NI PXIe Safe Programming

## Purpose

Build and validate NI PXIe Python applications with an evidence-based safety workflow. Keep code/package validation separate from target-hardware acceptance, and never infer electrical behavior from resource labels or software calls alone.

## Apply the Authorization Boundary First

Classify every requested action before running tools.

- Proceed without extra authorization for source inspection, code edits, unit tests, simulation, workbook validation, packaging, and read-only diagnostics that only open and close a session.
- Require explicit authorization in the current task before any NI Switch Executive `Connect`/route change, NI-DCPower output enable, or nonzero voltage.
- Before an authorized live action, restate and confirm exact hardware resources, channels, route/state, voltage, current limits, timing, stop behavior, and expected safe state.
- Treat authorization as task-specific. Do not reuse permission from a previous task or conversation.
- If the requested scope is ambiguous, stop before the first hardware-mutating call.

Read [safety-boundary.md](references/safety-boundary.md) before implementing or running any hardware backend.

## Select the Hardware Profile

For this user's 128x128 device setup, read:

- [pxie4163-128x128-profile.md](references/pxie4163-128x128-profile.md)
- [pxie4163-128x128-profile.json](references/pxie4163-128x128-profile.json)

Validate the profile before relying on it:

```powershell
python scripts/validate_hardware_profile.py references/pxie4163-128x128-profile.json
```

For another NI system, create a project-specific profile and explicitly verify its resource names, channel counts, wiring, terminal assignments, trigger routes, limits, and safe state. Do not silently reuse this profile.

## Follow the Engineering Workflow

1. Inspect the existing project, installed runtime expectations, configuration files, and tests. Search before editing.
2. State the evidence level: static inspection, simulation, driver-present read-only diagnostic, or target-hardware acceptance.
3. Model acquisition, programming, activation, stopping, and cleanup as explicit state machines.
4. Separate GUI, domain models, workbook parsing, hardware interfaces, NI backends, simulation backends, workers, logging, and packaging.
5. Validate all mappings and input data before opening output-capable sessions.
6. Configure limits and measurement settings before enabling output.
7. Verify the Switch state immediately before each nonzero programming step.
8. Monitor measured voltage, measured current, compliance, cancellation, and timeout during execution.
9. Put safe shutdown in `finally`; report cleanup failures without hiding the original error.
10. Test with simulation and fault injection, then run a distinct target-machine acceptance procedure.

Read [ni-python-workflow.md](references/ni-python-workflow.md) for implementation details.

## Enforce Core Invariants

- Start with outputs disabled; do not connect routes or apply voltage automatically at application startup.
- Reject missing, duplicated, malformed, or non-finite channel and waveform data.
- Set current limit/range before output enable.
- Use zero-before, write/measure, zero-after sequencing for voltage programming.
- Do not apply a nonzero voltage unless the expected Switch route has just been validated and read back as allowed.
- Treat NI Switch Executive route readback as driver/session state, not proof of physical electrical continuity.
- Treat sequential software calls as nondeterministic. Claim strict synchronization only when a common hardware-trigger path is configured and proven on the target chassis.
- Treat a GUI “emergency stop” as software-controlled stopping, not as a certified hardwired emergency cutoff.
- On normal completion, stop, cancellation, timeout, compliance, or exception: command 0 V, confirm zero within tolerance, disconnect routes when required, disable outputs, close sessions, and preserve cleanup diagnostics.
- Never claim live output, routing, synchronization, compliance behavior, or measurement accuracy from simulation-only evidence.

## Validate Programming Tables

Read [workbook-contract.md](references/workbook-contract.md). Validate a workbook without opening NI sessions:

```powershell
python scripts/validate_voltage_program.py path\to\program.xlsx
```

The validator accepts `.xlsx` (when `openpyxl` is installed) and `.csv`. It checks the exact 132-channel/384-step contract, finite numeric values, state/phase ordering, and zero phases. It never writes to the workbook or hardware.

## Audit a Python Project

Run the read-only static audit:

```powershell
python scripts/audit_ni_python_project.py path\to\project
```

Use its findings as navigation aids, not certification. Manually review lifecycle order, exception paths, driver semantics, and target acceptance evidence.

## Verify and Deliver

Read [validation-and-delivery.md](references/validation-and-delivery.md). At minimum:

- compile Python sources;
- run focused unit tests and the full relevant suite;
- run simulation/fault-injection tests for stop, compliance, timeout, and cleanup;
- validate the hardware profile and programming workbook;
- smoke-test the packaged application without hardware mutation;
- provide a separate target-machine acceptance checklist and record its evidence.

Report exactly what ran and what remains unverified. Include changed files, configuration assumptions, safety behavior, test results, package path/version, and target acceptance status.

## Avoid These Anti-Patterns

- Do not use channel labels as evidence that a device was opened or produced voltage/current.
- Do not enable output before limits and safe initial voltage are configured.
- Do not continue after a failed route validation, zero confirmation, compliance event, or session error.
- Do not swallow cleanup errors or overwrite the primary exception.
- Do not share a session concurrently unless the driver/session topology explicitly permits it.
- Do not add an initialization delay by merely hiding early samples unless acquisition topology and record accounting are defined.
- Do not rename voltage tables or trust timestamps as proof that weights and pulses match; validate point by point.
- Do not package a driver DLL copied from another machine as a substitute for a supported NI runtime installation.
