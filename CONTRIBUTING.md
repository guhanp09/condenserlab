# Contributing

Use Python 3.11 or later and install `pip install -e '.[dev]'`.

```bash
pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
```

Keep configuration values in SI and identify sourced, measured, and assumed inputs. Changes to geometry, boundary conditions, resistance, or thermal correlations should include the relevant verification evidence. Preserve failed numerical checks in the study record and distinguish software fixtures from hardware measurements.

Use a separate CFD case root for new runs. The versioned reference archive should remain unchanged. Explain the physical reason for numerical/model changes and report their effect on the acceptance metrics.
