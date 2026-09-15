# 132-Channel Voltage Workbook Contract

Legacy 132-channel format only; new variable-length 144-channel plans use program-contract.md and validate_program.py.

## Required structure

- One active worksheet or CSV table.
- Header fields `state` and `phase`; the current loader also accepts the Chinese aliases `状态` and `相位`.
- Required 132 channel columns: SMU0/0-23, SMU1/0-23, SMU2/0-23, SMU3/0-23, SMU4/0-23, and SMU5/0-11. Resolve values by canonical column name, not by worksheet position.
- Exactly 384 data rows: 128 states times 3 phases.
- State order `t0`, `t0`, `t0`, `t1`, through `t127`, `t127`, `t127`.
- Phase order 1, 2, 3 for each state.
- Every voltage cell must be present, numeric, and finite.
- Phases 1 and 3 must be exactly 0 V within parser tolerance.

| Phase | Name | Required content |
|---|---|---|
| 1 | zero_before | all 132 values zero |
| 2 | write | validated programming voltage vector |
| 3 | zero_after | all 132 values zero |

## Formula handling

When loading `.xlsx`, read calculated values (`data_only=True`). A formula without a cached calculated result is invalid for hardware programming. Do not evaluate arbitrary formulas in the acquisition/programming process.

## Validation sequence

1. Check file type and active sheet/table.
2. Normalize header whitespace but do not silently rename unknown channels.
3. Check required headers and reject duplicates.
4. Check exact row count.
5. Check state and phase sequence.
6. Parse every voltage as a finite float.
7. Check zero phases.
8. Apply project-specific voltage and polarity limits before a live run.
9. Produce a validation report and immutable in-memory sequence.

The bundled validator checks structural invariants but cannot know the material/device-safe voltage. Live voltage bounds must be explicitly configured and confirmed.
