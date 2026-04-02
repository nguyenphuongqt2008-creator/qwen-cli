# Qwen CLI - Production-Ready Coding Agent

A local-first CLI coding agent for Qwen-style models with verification-driven execution, safe patch application, and comprehensive artifact logging.

## Features

- **Token-based authentication** - Secure login with API tokens, environment variable override support
- **Verification-driven execution** - Local runtime verifies all AI-proposed changes
- **Safe patch application** - Backup before apply, rollback on failure, diff preview
- **Shell safety** - Denylist/allowlist for dangerous commands, timeout protection
- **Streaming responses** - Real-time output from model responses
- **Run artifacts** - Complete audit trail with run-id based directories
- **Secret redaction** - Automatic token/password masking in logs
- **Bounded retries** - Evidence-based retry logic with exponential backoff

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/qwen-cli.git
cd qwen-cli

# Install in development mode
pip install -e ".[dev]"

# Or install directly
pip install qwen-cli
```

## Quick Start

```bash
# Login with your API token
qwen login

# Check authentication status
qwen auth status

# Ask a simple question
qwen ask "How do I fix a null pointer exception in Python?"

# Analyze current repository
qwen repo analyze

# Generate a plan for a task
qwen plan "Add error handling to all database operations"

# Generate and preview patches (dry-run)
qwen patch "Add type hints to all functions" --dry-run

# Apply patches after review
qwen patch "Add type hints to all functions" --apply

# Run full agent loop with verification
qwen exec "Fix the failing tests in test_user.py"

# View recent reports
qwen report

# Show configuration
qwen config show

# Set configuration
qwen config set provider_base_url https://api.example.com/v1
```

## Configuration

Configuration is stored in `~/.config/qwen-cli/config.yaml` (Linux), `~/Library/Application Support/qwen-cli/config.yaml` (macOS), or `%APPDATA%\qwen-cli\config.yaml` (Windows).

### Environment Variables

- `QWEN_API_KEY` - Override stored token
- `QWEN_CONFIG_DIR` - Custom config directory
- `QWEN_BASE_URL` - Override provider base URL
- `QWEN_MODEL` - Override default model name

## Architecture

See ARCHITECTURE.md for detailed design documentation.

## Security Considerations

- Tokens are stored with 600 permissions (owner read/write only)
- Dangerous shell commands are blocked by default
- All sensitive data is redacted from logs
- File operations are validated for path traversal attacks

## License

MIT
