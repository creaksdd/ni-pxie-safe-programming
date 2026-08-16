# NI Python Engineering Workflow

## Architecture

Keep these layers separate:

- **Domain models:** immutable channel maps, configs, sequence steps, sample batches, validation.
- **Input adapters:** JSON/CSV/XLSX parsing with no NI imports.
- **Hardware interfaces:** narrow protocols for acquisition, programming, Switch routing, and diagnostics.
- **NI backends:** `nidcpower`, NI System Configuration, NI-Sync, and NI-SE bridge implementations.
- **Simulation backends:** deterministic data, compliance injection, timeout injection, and cleanup tracing.
- **Workers/state machines:** cancellation, progress, lifecycle order, and error aggregation.
- **GUI:** presentation and user intent only; never make the widget tree the safety controller.
- **Logging/export:** timestamps, settings snapshot, raw measurements, compliance, route status, and evidence level.

Avoid NI imports at module import time when that prevents simulation or packaging on development machines. Load drivers inside the hardware backend and return actionable dependency errors.

## NI-DCPower session lifecycle

Use the driver API/version actually installed on the target. The established implementation uses these concepts:

1. Resolve and validate the exact resource and channel list.
2. Open sessions without implicit output.
3. Configure `SourceMode.SINGLE_POINT` and `OutputFunction.DC_VOLTAGE` where appropriate.
4. Set voltage level to the safe initial value, normally 0 V.
5. Configure current limit/range, voltage range, aperture, measurement method, trigger terminals, and record length.
6. Commit configuration where the driver supports it.
7. Enter/initiate sessions in the documented order.
8. Enable output only for channels that must drive a defined potential.
9. Measure/fetch with timeouts and cancellation checks.
10. Use the driver-returned record delta time for timestamps when available.
11. Run the full safe-shutdown path in `finally`.

For multiple sessions, parallel operations only across independent sessions. Serialize access within a single session unless the NI API explicitly documents concurrent safety. Do not allow the GUI thread and worker thread to call the same session independently.

## Trigger design

Document the master/slave sessions, start/measure/source-complete terminals, exported and imported PXI lines, arm order, record length/interval, timeout, and recovery. Strict multi-device synchronization requires a common hardware trigger and target evidence. Calls launched sequentially from Python threads or a loop have software scheduling skew.

## Switch Executive integration

Keep NI-SE behind a small interface: open session, validate/expand a named route state, connect state, query `IsConnected`/all connections, disconnect owned routes, and close.

On the established target, the GUI and NI-DCPower process are 64-bit while NI Switch Executive 2021 is accessed through 32-bit Windows PowerShell and the 32-bit NI-SE runtime. The bridge performs C API calls; 32-bit Python is not required. Validate `t0`-`t127` one state per bridge request to avoid response timeout, and validate `t999` separately.

Bridge rules:

- use structured requests/responses and bounded timeout;
- capture bitness, DLL path/version, host path, device name, operation, status code, and driver message;
- never continue to SMU output after bridge timeout or route validation failure;
- distinguish read-only open/close diagnostics from route-changing operations;
- treat route readback as logical session state only.

## Programming state machine

For each `t0`-`t127`, execute `zero_before`, `write`, and `zero_after`. Before programming, validate the entire workbook and all required Switch states, open Switch before the 132-channel SMU session, set all channels to 0 V, and confirm zero.

Before every nonzero step, connect the expected state, query/verify the route and interlock, and only then apply the vector. During the hold interval, monitor measured V/I at the configured rate, report compliance immediately, and allow cancellation. Any compliance, route mismatch, timeout, or non-finite measurement transitions to cleanup.

## Activation state machine

Use `t999` for simultaneous-array activation. The waveform starts and ends at 0 V. Modes describe the final polarity of an alternating sequence:

- **write positive:** the last nonzero plateau is positive, then 0 V;
- **write negative:** the last nonzero plateau is negative, then 0 V;
- **alternating activation:** execute the selected cycles, finish at the explicitly selected polarity, then 0 V.

Do not interpret a mode name as a single constant-polarity pulse unless explicitly requested.

## Error handling and observability

- Include phase, state, resources, channels, driver code/message, and cleanup result in structured errors.
- Preserve the first failure and attach cleanup failures instead of replacing it.
- Log setpoint, measured V/I, compliance, route state, and elapsed time.
- Rate-limit GUI updates independently so plotting cannot block the safety loop.
- Auto-save only non-secret user parameters. Never auto-resume output or routing after restart.
