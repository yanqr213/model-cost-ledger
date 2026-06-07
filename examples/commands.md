# Example Commands

```powershell
python -m pip install -e .
model-cost-ledger inspect --usage examples/usage.jsonl --prices examples/prices.json
model-cost-ledger report --usage examples/usage.jsonl --prices examples/prices.json --format markdown
model-cost-ledger report --usage examples/usage.jsonl --usage examples/usage.csv --prices examples/prices.json --group-by team,project,month --format json
model-cost-ledger check --usage examples/usage.jsonl --prices examples/prices.json --budget examples/budget.json
model-cost-ledger init-prices --output scratch/prices.json --include-budget
```
