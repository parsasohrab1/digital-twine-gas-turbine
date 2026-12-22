# Test suite

Run from the repository root:

```powershell
python -m pytest -v
```

- Unit/module/edge tests: files named `test_*.py` directly in this folder.
- Integration tests: `integration/`.
- Shared fixtures: `conftest.py`.
- Test input samples: `data/`.
- Pytest configuration remains in root `pytest.ini`.
