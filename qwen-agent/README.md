# Qwen Agent - Real Local CLI Coding Agent

A production-ready CLI coding agent that works with Qwen-style models using token-based authentication.

## Features

- **Token-based authentication** - No browser scraping, just secure API tokens
- **Verification-driven execution** - Model proposes, local runtime verifies
- **Safe patch application** - Backup before apply, rollback on failure
- **Bounded retries** - Evidence-based iteration with max attempts
- **Shell safety** - Denylist/allowlist for dangerous commands
- **Structured artifacts** - Complete run logs for post-analysis
- **Streaming support** - Real-time model output streaming

## Installation

```bash
cd qwen-agent
pip install -e .
```

## Quick Start

### 1. Login with your API token

```bash
export QWEN_API_KEY="your-api-token-here"
qwen login
```

Or paste token interactively:

```bash
qwen login
```

### 2. Analyze a repository

```bash
cd fixtures/sample_bug_repo
qwen repo analyze
```

### 3. Generate a plan

```bash
qwen plan "Fix the division by zero bug in calculator.py"
```

### 4. Preview patches (dry-run)

```bash
qwen patch "Fix the division by zero bug" --dry-run
```

### 5. Apply patches

```bash
qwen patch "Fix the division by zero bug" --apply
```

### 6. Run full agent loop

```bash
qwen exec "Fix the division by zero bug in calculator.py"
```

### 7. View reports

```bash
qwen report
```

## Demo Repository

The `fixtures/sample_bug_repo` contains a real bug:
- `calculator.py` has a division by zero bug
- `test_calculator.py` has a failing test
- Running `qwen exec` will fix it automatically

## Expected Flow

See `DEMO_FLOW.md` for complete terminal output examples.

## Architecture

```
src/qwen_agent/
├── main.py           # CLI entry point
├── cli/
│   └── commands.py   # All CLI commands
├── core/
│   ├── config.py     # Configuration management
│   ├── auth.py       # Token validation & storage
│   ├── provider.py   # Model API client
│   ├── repo_scanner.py
│   ├── context_builder.py
│   ├── planner.py
│   ├── patch_generator.py
│   ├── patch_applier.py
│   ├── shell_runner.py
│   ├── verifier.py
│   ├── retry_controller.py
│   └── report_writer.py
└── utils/
    ├── file_ops.py
    └── security.py
```

## Security Features

- Tokens stored with 600 permissions
- Secret redaction in all logs
- Shell command denylist/allowlist
- Timeout on all external calls
- Bounded retry loops

## License

MIT
