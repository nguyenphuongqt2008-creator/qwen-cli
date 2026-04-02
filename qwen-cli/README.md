# Qwen CLI - Token-Based Coding Agent

A real local CLI coding agent for Qwen-style model access using token-based authentication.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI Layer                                │
│  (login, logout, ask, repo, plan, patch, exec, report, config)  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Auth Manager                                │
│  (token validation, secure storage, env override, redaction)    │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Provider Client                              │
│  (base URL, model, timeout, retries, streaming, JSON mode)      │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       Agent Loop                                 │
│  (inspect → plan → patch → exec → verify → retry → report)      │
└─────────────────────────────────────────────────────────────────┘
         │              │               │              │
         ▼              ▼               ▼              ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│ RepoScanner │ │ PatchApplier│ │ ShellRunner │ │ReportWriter │
│ContextBuilder│ │ Verifier   │ │RetryController│ │ArtifactStore│
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

## Why This Design Matches a Real Coding Agent Workflow

1. **Separation of Concerns**: Each module has a single responsibility, making the system testable and maintainable.

2. **Token-Based Security**: No browser scraping or session hijacking. Uses official token-based auth with secure local storage.

3. **Provider Abstraction**: The agent loop doesn't know about HTTP details. Swap providers without changing agent logic.

4. **Verification-Driven**: The model proposes, but local execution verifies. Success is determined by actual command results.

5. **Bounded Autonomy**: Retry limits, timeouts, and safe-mode shell execution prevent runaway operations.

6. **Human Reviewability**: Dry-run modes, diff previews, and artifact logging enable human oversight.

7. **Cross-Platform**: Config storage works on Linux, macOS, and Windows.

## Project Tree

```
qwen-cli/
├── pyproject.toml
├── README.md
├── src/
│   ├── __init__.py
│   ├── main.py                 # CLI entry point
│   ├── auth/
│   │   ├── __init__.py
│   │   ├── manager.py          # AuthManager: token storage & validation
│   │   └── validator.py        # TokenValidator: API validation
│   ├── provider/
│   │   ├── __init__.py
│   │   ├── client.py           # ProviderClient: API communication
│   │   ├── config.py           # ProviderConfig: URL, model, timeout
│   │   └── streaming.py        # StreamingOutput: SSE/stream handling
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── loop.py             # AgentLoop: main autonomous loop
│   │   ├── planner.py          # Planner: generate task plans
│   │   ├── patcher.py          # PatchGenerator/PatchApplier
│   │   └── verifier.py         # Verifier: check results
│   ├── cli/
│   │   ├── __init__.py
│   │   ├── commands.py         # Command definitions
│   │   └── dispatcher.py       # CommandDispatcher
│   ├── config/
│   │   ├── __init__.py
│   │   ├── manager.py          # ConfigManager: settings storage
│   │   └── paths.py            # cross-platform path resolution
│   ├── repo/
│   │   ├── __init__.py
│   │   ├── scanner.py          # RepoScanner: detect stack/files
│   │   └── context.py          # ContextBuilder: compact context
│   ├── shell/
│   │   ├── __init__.py
│   │   ├── runner.py           # ShellRunner: execute commands
│   │   └── safety.py           # SafeMode: block dangerous commands
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── logger.py           # LoggerSetup: redacted logging
│   │   ├── artifacts.py        # ArtifactStore: run artifacts
│   │   └── retry.py            # RetryController: bounded retries
│   └── reports/
│       ├── __init__.py
│       └── writer.py           # ReportWriter: final reports
├── tests/
│   ├── __init__.py
│   ├── test_auth.py
│   ├── test_config.py
│   ├── test_provider.py
│   ├── test_shell_safety.py
│   ├── test_agent_loop.py
│   └── conftest.py
├── fixtures/
│   └── demo-repo/
│       ├── README.md
│       ├── app.py              # Has a bug to fix
│       └── tests/
│           └── test_app.py
└── .qwen/                      # Local config directory
```
