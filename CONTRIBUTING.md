# Contributing

Thanks for helping improve Model Cost Ledger.

## Local setup

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Development guidelines

- Keep the CLI offline and free of provider API calls.
- Prefer the Python standard library unless a dependency is clearly justified.
- Do not hard-code live provider pricing. Example prices must remain placeholders.
- Add or update tests for parser, calculation, reporting, budget, and CLI behavior when behavior changes.
- Keep public documentation bilingual where practical, with Chinese as the primary README language and a complete English section.

## Pull requests

Please include:

- What changed and why.
- Any new limitations or assumptions.
- The command output from `python -m unittest discover -s tests -v`.
