# Demo Flow - Complete Terminal Output Examples

This document shows the expected terminal output for a complete demo flow using the Qwen Agent.

## Prerequisites

```bash
# Install the agent
cd qwen-agent
pip install -e .

# Set your API key
export QWEN_API_KEY="sk-your-api-key-here"
```

## Step 1: Login

```bash
$ qwen login
╭─────────────────────────────────────╮
│  Qwen Agent Login                   │
│                                     │
│  Enter your API token below. The    │
│  token will be stored securely and  │
│  never printed in logs.             │
╰─────────────────────────────────────╯
Found QWEN_API_KEY environment variable
Use environment variable token? [Y/n]: Y
Validating token...
✓ Successfully logged in with environment token!
```

## Step 2: Navigate to Sample Bug Repository

```bash
$ cd fixtures/sample_bug_repo
$ ls -la
total 24
drwxr-xr-x  1 user  staff   32 Dec  1 12:00 .
drwxr-xr-x  1 user  staff   32 Dec  1 12:00 ..
-rw-r--r--  1 user  staff  587 Dec  1 12:00 calculator.py
-rw-r--r--  1 user  staff  342 Dec  1 12:00 README.md
-rw-r--r--  1 user  staff 1204 Dec  1 12:00 test_calculator.py
```

## Step 3: Verify Tests Fail (Bug Exists)

```bash
$ python -m pytest -v
============================= test session starts ==============================
platform darwin -- Python 3.10.0, pytest-7.0.0
collected 6 items

test_calculator.py::TestDivide::test_divide_normal PASSED                [ 16%]
test_calculator.py::TestDivide::test_divide_by_zero FAILED               [ 33%]
test_calculator.py::TestCalculateAverage::test_average_normal PASSED     [ 50%]
test_calculator.py::TestCalculateAverage::test_average_empty_list FAILED [ 66%]
test_calculator.py::TestMultiply::test_multiply_normal PASSED            [ 83%]
test_calculator.py::TestAdd::test_add_normal PASSED                      [100%]

=================================== FAILURES ===================================
_______________________ TestDivide.test_divide_by_zero ________________________

self = <test_calculator.TestDivide object at 0x1234567890>

    def test_divide_by_zero(self):
        result = divide(10, 0)
E       ZeroDivisionError: division by zero

__________________ TestCalculateAverage.test_average_empty_list _________________

self = <test_calculator.TestCalculateAverage object at 0x1234567891>

    def test_average_empty_list(self):
        result = calculate_average([])
E       ZeroDivisionError: division by zero

=========================== short test summary info ============================
FAILED test_calculator.py::TestDivide::test_divide_by_zero - ZeroDivisionError
FAILED test_calculator.py::TestCalculateAverage::test_average_empty_list
========================= 2 failed, 4 passed in 0.05s ==========================
```

## Step 4: Analyze Repository

```bash
$ qwen repo analyze
Analyzing repository: /path/to/qwen-agent/fixtures/sample_bug_repo

╭─────────────────────────────────────╮
│  Repository Context                 │
╰─────────────────────────────────────╯
============================================================
REPOSITORY OVERVIEW
============================================================
Root Path: /path/to/qwen-agent/fixtures/sample_bug_repo
Git Branch: main
Git Commit: abc12345

FILE STATISTICS
----------------------------------------
Total Files: 3
Source Files: 2
Test Files: 1
Config Files: 0

SOURCE FILES
----------------------------------------
  calculator.py
  test_calculator.py

TEST FILES
----------------------------------------
  test_calculator.py

FILE CONTENTS (Preview)
----------------------------------------

--- test_calculator.py ---
"""Tests for calculator module."""

import pytest
from calculator import divide, calculate_average, multiply, add

class TestDivide:
    def test_divide_normal(self):
        assert divide(10, 2) == 5.0

    def test_divide_by_zero(self):
        result = divide(10, 0)
        assert result == 0.0  # Should return 0

... [truncated for brevity] ...
```

## Step 5: Generate Plan

```bash
$ qwen plan "Fix the division by zero bugs in calculator.py"
Generating plan for: Fix the division by zero bugs in calculator.py

╭─────────────────────────────────────╮
│  Plan                               │
╰─────────────────────────────────────╯
1. Identify the bugs in calculator.py:
   - divide() function raises ZeroDivisionError when b=0
   - calculate_average() raises ZeroDivisionError with empty list

2. Fix divide() function:
   - Add check for b == 0 before division
   - Return 0.0 when dividing by zero

3. Fix calculate_average() function:
   - Add check for empty list before division
   - Return 0.0 for empty lists

4. Verify fixes:
   - Run pytest to confirm tests pass
   - Ensure no regressions in other tests
```

## Step 6: Preview Patches (Dry Run)

```bash
$ qwen patch "Fix the division by zero bugs" --dry-run
Processing patch for: Fix the division by zero bugs

Generated 1 patch(es):

╭─────────────────────────────────────╮
│  Patch 1: calculator.py             │
╰─────────────────────────────────────╯
--- original
+++ new
-def divide(a: float, b: float) -> float:
-    """Divide two numbers."""
-    return a / b
+def divide(a: float, b: float) -> float:
+    """Divide two numbers. Returns 0 if dividing by zero."""
+    if b == 0:
+        return 0.0
+    return a / b

-def calculate_average(numbers: list) -> float:
-    total = sum(numbers)
-    count = len(numbers)
-    return total / count
+def calculate_average(numbers: list) -> float:
+    """Calculate average. Returns 0 for empty lists."""
+    if not numbers:
+        return 0.0
+    total = sum(numbers)
+    count = len(numbers)
+    return total / count

Reason: Handle edge cases to prevent ZeroDivisionError

Dry run complete. Use --apply to apply changes.
```

## Step 7: Execute Full Agent Loop

```bash
$ qwen exec "Fix the division by zero bugs in calculator.py"
╭─────────────────────────────────────────────────────────────╮
│  Starting Agent Execution                                   │
│                                                             │
│  Task: Fix the division by zero bugs in calculator.py       │
│  Run ID: run_20231201_123456_a1b2c3d4                       │
│  Artifacts: ~/.qwen-agent/runs/run_20231201_123456_a1b2c3d4 │
╰─────────────────────────────────────────────────────────────╯

[step 1/6] Building context...
✓ Context built (4521 chars)

[step 2/6] Attempt 1/3
  Generating plan...
  ✓ Plan generated
  Generating patches...
  Applying patches...
    ✓ calculator.py
  Running verification...
  ✗ Verification failed: 2 failed, 4 passed
  
  Previous attempt failed with test errors. Retrying...

[step 3/6] Attempt 2/3
  Generating plan...
  ✓ Plan generated
  Generating patches...
  Applying patches...
    ✓ calculator.py (backup: calculator.py.backup_20231201_123457)
  Running verification...
  ✓ Verification passed!

==================================================
✓ Task completed successfully!
Report saved: report_20231201_123458_e5f6g7h8
Artifacts: ~/.qwen-agent/runs/run_20231201_123456_a1b2c3d4
==================================================
```

## Step 8: View Final Report

```bash
$ qwen report
Recent Reports (last 10):

  ✓ report_20231201_123458_e5f6g7h8
    Task: Fix the division by zero bugs in calculator.py
    Status: success | Attempts: 2

  ✗ report_20231201_110000_x9y8z7w6
    Task: Add feature X
    Status: failed | Attempts: 3
```

## Step 9: Verify Tests Now Pass

```bash
$ python -m pytest -v
============================= test session starts ==============================
platform darwin -- Python 3.10.0, pytest-7.0.0
collected 6 items

test_calculator.py::TestDivide::test_divide_normal PASSED                [ 16%]
test_calculator.py::TestDivide::test_divide_by_zero PASSED               [ 33%]
test_calculator.py::TestCalculateAverage::test_average_normal PASSED     [ 50%]
test_calculator.py::TestCalculateAverage::test_average_empty_list PASSED [ 66%]
test_calculator.py::TestMultiply::test_multiply_normal PASSED            [ 83%]
test_calculator.py::TestAdd::test_add_normal PASSED                      [100%]

============================== 6 passed in 0.03s ===============================
```

## Step 10: View Artifacts

```bash
$ ls -la ~/.qwen-agent/runs/run_20231201_123456_a1b2c3d4/
total 48
-rw-r--r--  1 user  staff   256 Dec  1 12:34 initial_state.json
-rw-r--r--  1 user  staff  4521 Dec  1 12:34 context.txt
-rw-r--r--  1 user  staff   892 Dec  1 12:34 plan_attempt_1.txt
-rw-r--r--  1 user  staff   934 Dec  1 12:34 plan_attempt_2.txt
-rw-r--r--  1 user  staff   512 Dec  1 12:34 patches_attempt_1.json
-rw-r--r--  1 user  staff   512 Dec  1 12:34 patches_attempt_2.json
-rw-r--r--  1 user  staff   128 Dec  1 12:34 verification_attempt_1.json
-rw-r--r--  1 user  staff   128 Dec  1 12:34 verification_attempt_2.json
-rw-r--r--  1 user  staff   342 Dec  1 12:34 command_output_attempt_1.txt
-rw-r--r--  1 user  staff  1024 Dec  1 12:34 final_report.json
```

## Expected Calculator.py After Fix

```python
"""Calculator module with fixed bugs."""


def divide(a: float, b: float) -> float:
    """Divide two numbers.
    
    Returns 0.0 when dividing by zero instead of raising an exception.
    """
    if b == 0:
        return 0.0
    return a / b


def calculate_average(numbers: list) -> float:
    """Calculate the average of a list of numbers.
    
    Returns 0.0 for empty lists instead of raising an exception.
    """
    if not numbers:
        return 0.0
    total = sum(numbers)
    count = len(numbers)
    return total / count


def multiply(a: float, b: float) -> float:
    """Multiply two numbers."""
    return a * b


def add(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b
```
