# Module 01 — Member 2 Contracts, Member 1 Alignment & Offline Tests

Member 2 (`risk/`) directly reuses the team's shared v1 contracts in [evidence/models.py](../evidence/models.py) and [schemas/v1/](../schemas/v1/) rather than duplicating `Entity`, `Edge`, `Metric`, or `Allocation`.

## 1. Shared Contract Sign-Off Status

Member 1's proposals (`DEC-01` through `DEC-08` in [member1_blockers.md](./member1_blockers.md)) align with Member 2 requirements:
- Dependency edges (`depends_on`) set `transaction_label`, `ownership_label`, and `funding_label` to `NOT_APPLICABLE`, with `source_confidence` tracking source provenance.
- Unknown funding stays `null` (`None`), never `0`.
- Multi-currency amounts (`OP`, `OPx`, `USD`) are never silently converted to USD without an explicit team-approved FX rate interval.
- **Pending team sign-off:** Formal acceptance of Member 2's `PackageRiskRecord` and `RiskExportBundle` schemas ([risk/schemas.py](../risk/schemas.py)) by Members 3 and 4.

## 2. Running Member 2 Offline Tests

```powershell
.\.venv\Scripts\python.exe -m pytest risk/tests
```

All fixtures under `risk/tests/fixtures/` carry `is_synthetic: true` and are strictly isolated from real `data/processed/demo-v1/` outputs.
