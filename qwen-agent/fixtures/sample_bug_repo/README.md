# Sample Bug Repository

This is a test repository with intentional bugs for demonstrating the Qwen Agent.

## Bugs Present

1. `divide()` function raises `ZeroDivisionError` when dividing by zero
2. `calculate_average()` function raises `ZeroDivisionError` with empty list

## Expected Fixes

- `divide(a, 0)` should return `0.0` instead of raising an exception
- `calculate_average([])` should return `0.0` instead of raising an exception

## Running Tests

```bash
cd fixtures/sample_bug_repo
pip install pytest
pytest -v
```

You should see 2 failing tests:
- `test_divide_by_zero`
- `test_average_empty_list`
