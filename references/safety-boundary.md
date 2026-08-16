# Safety and Authorization Boundary

## Permission matrix

| Action | Default | Required evidence or confirmation |
|---|---|---|
| Read source, configuration, logs, and documentation | Allowed | Keep secrets and unrelated files out of reports |
| Edit code, tests, documentation, and package configuration | Allowed | Preserve user changes; verify edits |
| Run unit tests, simulation, static audits, workbook validators | Allowed | State that no hardware was exercised |
| NI System Configuration inventory queries | Allowed if read-only | Do not reset, reserve, rename, or configure hardware |
| Open and immediately close NI-SE/NI-DCPower session for diagnostics | Allowed only when the diagnostic is provably read-only | No route connection, output enable, initiate, or voltage command |
| Connect/disconnect a Switch route | Explicit current-task authorization required | Confirm virtual device, route/state, affected terminals, safe electrical state, and disconnect plan |
| Enable SMU output, initiate output-capable session, or set nonzero voltage | Explicit current-task authorization required | Confirm resources/channels, voltage, polarity, current limit/range, timing, stop conditions, and safe shutdown |

Authorization is not transferable between tasks. A prior successful target run does not authorize a new live run.

## Preflight for an authorized live operation

1. Identify the exact chassis, devices, aliases, channels, Switch virtual device, and route/state.
2. Confirm physical wiring against the current setup, not only a saved profile.
3. Confirm voltage waveform, polarity, dwell, repetition, sample rate, current limits, voltage limits, and compliance response.
4. Confirm all inactive terminals have a defined electrical state and nothing is left floating unintentionally.
5. Confirm software stop behavior and a separate physical emergency/disconnect method.
6. Confirm no competing LabVIEW, MAX test panel, Python process, or service owns the sessions.
7. Perform a zero-voltage/low-risk commissioning step before the intended waveform when practical.

## Required shutdown order

Implement cleanup in an idempotent `finally` path. Prefer this order when supported by the hardware and wiring:

1. Stop new acquisition/programming work and prevent new nonzero commands.
2. Command all owned SMU channels to 0 V.
3. Measure/confirm zero within the configured tolerance and timeout when a session remains healthy.
4. Disconnect Switch routes that must not persist.
5. Disable all owned SMU outputs.
6. Abort/exit initiated contexts as required by the driver.
7. Close Switch and SMU sessions.
8. Report every cleanup failure while preserving the initiating error.

If the session is already broken, make best-effort calls and report that zero could not be confirmed. Never report a safe state merely because `close()` returned.

## Evidence levels

- **Static evidence:** source/config inspection only.
- **Simulation evidence:** mock backend and deterministic test behavior.
- **Driver-present read-only evidence:** runtimes load and sessions can be opened/closed without mutation.
- **Target-hardware evidence:** actual chassis run with recorded resources, route readback, measured V/I, compliance, timing, and shutdown results.

Keep these levels separate in reports. NI-SE readback confirms session routing state; it is not a continuity measurement. Software timing measurements do not prove deterministic synchronization.
