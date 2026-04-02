# Demo Bug Repository

This repository contains a simple Python application with a known bug.

## The Bug

The `add` function in `app.py` has an off-by-one error.
It returns `a + b - 1` instead of `a + b`.

## Running Tests

```bash
python -m pytest tests/
```

## Expected Behavior

After fixing the bug:
- `add(2, 3)` should return `5`
- `add(0, 0)` should return `0`
- `add(-1, 1)` should return `0`
