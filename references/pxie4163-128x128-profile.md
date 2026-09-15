# Six-PXIe-4163 128x128 Device Profile

Legacy profile only. For new 144-channel tasks use program-contract.md. The remaining SMU5 channels are physically available; the allocation below belongs only to the old wiring.

This profile is specific to the user's current system. Reconfirm wiring and aliases on the target before any live operation.

## 128-channel acquisition mapping

| Logical columns | NI-DCPower channels |
|---|---|
| COL0-COL23 | SMU0/0-23 |
| COL24-COL47 | SMU1/0-23 |
| COL48-COL71 | SMU2/0-23 |
| COL72-COL95 | SMU3/0-23 |
| COL96-COL119 | SMU4/0-23 |
| COL120-COL127 | SMU5/0-7 |

The exact count is 128. Sample matrices use shape `(N, 128)` and must contain finite values.

The established trigger preference is `/SMU0/PXI_Trig4`; the known fallback is `/SMU0/Engine0/SourceCompleteEvent`. Do not treat the fallback or sequential session startup as proven strict synchronization. Verify trigger export/import and timing on the target chassis.

## 132-channel programming mapping

The first 128 channels are the column mapping above. Four row-bias channels follow:

| Programming index | NI-DCPower channel | Wiring |
|---|---|---|
| 128 | SMU5/8 | Switch10 R1 |
| 129 | SMU5/9 | Switch10 R0 |
| 130 | SMU5/10 | Switch14 R1 |
| 131 | SMU5/11 | Switch14 R0 |

The programming session resource contains SMU0/0-23 through SMU4/0-23 and SMU5/0-11. Every programming step contains exactly 132 finite voltages.

## Switch states

- Virtual device default: `Switch1014-2`.
- Column selection states: `t0` through `t127`.
- `t0`-`t63` select the Switch10 side. The selected R0 source is SMU5/9; the inactive-side R0 source is SMU5/11.
- `t64`-`t127` select the Switch14 side. The selected R0 source is SMU5/11; the inactive-side R0 source is SMU5/9.
- `t999` connects every C terminal to R1 for simultaneous activation or an optional acquisition return path.
- Row indexing in the array visualization is bottom-to-top: row 0 at the bottom, row 127 at the top.

## t999 semantics

Connecting `t999` changes only the Switch route. It must not create an SMU session, enable output, or apply voltage.

Acquisition may run without `t999`. In that mode, do not open SMU5/8 or SMU5/10.

When `t999` is connected and acquisition requires the R1 return at 0 V:

1. connect/verify `t999` as a separately authorized route action;
2. only during acquisition, open SMU5/8 and SMU5/10;
3. configure them for 0 V with the row current limit;
4. enable and confirm 0 V;
5. close/disable those outputs when acquisition stops;
6. leave or disconnect `t999` according to the separately selected Switch policy.

## Established safety defaults

- Column current limit: 10 uA.
- Row R0/R1 current limit: 1 mA.
- Return-to-zero tolerance: 0.050 V.
- Return-to-zero timeout: 2.0 s.
- Consecutive zero confirmations: 2.
- Acquisition initialization delay: configurable 0-60 s; current GUI default 2.0 s.

These are software defaults, not universal safe ratings. Confirm device limits before live use.

## Acquisition initialization delay

For software/external-trigger acquisition, arm and enable the required resources, wait for the configured delay without recording formal measurements, then begin the record.

For an internal-master record topology that cannot wait without consuming samples, acquire and discard the calculated warm-up records, then set the formal record time origin to zero. Exclude discarded samples from plots, anomaly detection, TDMS/XLSX data, and statistics. Keep the delay interruptible by stop and cleanup.
