"""
CLI Commands for Qwen CLI.

Defines all available commands using Click.
"""
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from ..auth.manager import AuthManager
from ..config.manager import ConfigManager
from ..config.paths import get_config_dir
from ..provider.client import ProviderClient, ProviderConfig, ChatMessage
from ..agent.loop import AgentLoop
from ..utils.artifacts import ArtifactStore
from ..reports.writer import ReportWriter


console = Console()


@click.group()
@click.version_option(version="0.1.0", prog_name="qwen")
@click.pass_context
def cli(ctx):
    """Qwen CLI - Token-based coding agent."""
    ctx.ensure_object(dict)
    ctx.obj['config_manager'] = ConfigManager()
    ctx.obj['auth_manager'] = AuthManager()


@cli.command()
@click.pass_context
def login(ctx):
    """Login with an API token."""
    auth: AuthManager = ctx.obj['auth_manager']
    config = ctx.obj['config_manager'].config
    
    console.print(Panel.fit("[bold blue]Qwen CLI Login[/bold blue]"))
    console.print("")
    console.print("Enter your API token.")
    console.print("The token will be stored securely and never printed in logs.")
    console.print("")
    
    # Check for environment variable first
    import os
    env_token = os.environ.get("QWEN_API_KEY") or os.environ.get("QWEN_API_KEY_TEST")
    
    if env_token:
        console.print("[dim]Using token from QWEN_API_KEY environment variable.[/dim]\n")
        token = env_token.strip()
    else:
        # Use getpass for secure input (works across all Python versions)
        import getpass
        try:
            token = getpass.getpass("API Token: ").strip()
        except Exception:
            # Fallback for environments where getpass might fail
            token = input("API Token: ").strip()
    
    if not token or len(token) < 10:
        console.print("[red]Error: Invalid token format.[/red]")
        sys.exit(1)
    
    # Save token
    auth.save_token(token)
    
    # Validate token
    console.print("\n[bold]Validating token...[/bold]")
    is_valid, message = auth.validate_token(
        base_url=config.provider_base_url,
        model=config.provider_model,
    )
    
    if is_valid:
        console.print(f"[green]✓ {message}[/green]")
        console.print("\n[bold green]Login successful![/bold green]")
    else:
        console.print(f"[yellow]⚠ {message}[/yellow]")
        console.print("\nToken saved but validation failed.")
        console.print("You can still try to use it, or run 'qwen login' again with a different token.")


@cli.command()
@click.pass_context
def logout(ctx):
    """Logout and remove stored token."""
    auth: AuthManager = ctx.obj['auth_manager']
    
    if auth.delete_token():
        console.print("[green]✓ Logged out successfully. Token removed.[/green]")
    else:
        console.print("[yellow]No stored token found.[/yellow]")


@cli.group()
def auth():
    """Authentication management."""
    pass


@auth.command("status")
@click.pass_context
def auth_status(ctx):
    """Show authentication status."""
    auth: AuthManager = ctx.obj['auth_manager']
    config = ctx.obj['config_manager'].config
    
    console.print("[bold]Authentication Status[/bold]\n")
    
    # Check for token
    has_token = auth.has_token()
    token_source = "Environment variable" if "QWEN_API_KEY" in __import__('os').environ else "Stored file"
    
    if has_token:
        console.print(f"✓ Token: Available ({token_source})")
        
        # Quick validation
        is_valid, message = auth.validate_token(
            base_url=config.provider_base_url,
            model=config.provider_model,
            timeout=5,
        )
        if is_valid:
            console.print(f"✓ Validation: [green]{message}[/green]")
        else:
            console.print(f"✗ Validation: [red]{message}[/red]")
    else:
        console.print("✗ Token: Not found")
        console.print("\nRun [bold]qwen login[/bold] to authenticate.")
    
    # Show config location
    console.print(f"\nConfig directory: {get_config_dir()}")


@cli.command()
@click.argument("task")
@click.option("--stream", is_flag=True, help="Stream the response")
@click.pass_context
def ask(ctx, task: str, stream: bool):
    """Ask a question and get an answer."""
    config_manager = ctx.obj['config_manager']
    auth: AuthManager = ctx.obj['auth_manager']
    config = config_manager.config
    
    # Check auth
    api_key = auth.get_token()
    if not api_key:
        console.print("[red]Error: Not authenticated. Run 'qwen login' first.[/red]")
        sys.exit(1)
    
    # Create client
    provider_config = ProviderConfig(
        base_url=config.provider_base_url,
        api_key=api_key,
        model=config.provider_model,
        timeout=config.provider_timeout,
    )
    client = ProviderClient(provider_config)
    
    console.print(f"[bold]Asking:[/bold] {task}\n")
    
    messages = [ChatMessage(role="user", content=task)]
    
    if stream:
        console.print("[dim]Streaming response...[/dim]\n")
        for chunk in client.chat_stream(messages):
            console.print(chunk, end="")
        console.print("")
    else:
        response = client.chat(messages)
        console.print(response.content)


@cli.command()
@click.argument("path", default=".")
@click.pass_context
def repo_analyze(ctx, path: str):
    """Analyze a repository."""
    from ..repo.scanner import RepoScanner
    
    scanner = RepoScanner(path)
    info = scanner.scan()
    
    console.print("[bold]Repository Analysis[/bold]\n")
    console.print(info.to_summary())
    
    console.print(f"\n[bold]Files by extension:[/bold]")
    ext_counts = {}
    for f in info.files:
        ext = f.extension or "(no ext)"
        ext_counts[ext] = ext_counts.get(ext, 0) + 1
    
    for ext, count in sorted(ext_counts.items(), key=lambda x: -x[1])[:10]:
        console.print(f"  {ext}: {count}")


@cli.command()
@click.argument("task")
@click.pass_context
def plan(ctx, task: str):
    """Generate a plan for a task."""
    config_manager = ctx.obj['config_manager']
    auth: AuthManager = ctx.obj['auth_manager']
    config = config_manager.config
    
    api_key = auth.get_token()
    if not api_key:
        console.print("[red]Error: Not authenticated.[/red]")
        sys.exit(1)
    
    from ..repo.scanner import RepoScanner
    
    # Get repo context
    scanner = RepoScanner(".")
    context = scanner.build_context(max_context_tokens=4000)
    
    provider_config = ProviderConfig(
        base_url=config.provider_base_url,
        api_key=api_key,
        model=config.provider_model,
    )
    client = ProviderClient(provider_config)
    
    console.print("[bold]Generating plan...[/bold]\n")
    
    prompt = f"""Context:
{context}

Task: {task}

Please create a detailed plan including:
1. Files that need to be modified or created
2. Specific changes needed
3. How to verify the changes
4. Potential risks
"""
    
    response = client.chat([ChatMessage(role="user", content=prompt)])
    console.print(response.content)


@cli.command()
@click.argument("task")
@click.option("--dry-run", is_flag=True, help="Preview changes without applying")
@click.option("--apply", "do_apply", is_flag=True, help="Apply changes directly")
@click.pass_context
def patch(ctx, task: str, dry_run: bool, do_apply: bool):
    """Generate and apply patches for a task."""
    config_manager = ctx.obj['config_manager']
    auth: AuthManager = ctx.obj['auth_manager']
    config = config_manager.config
    
    api_key = auth.get_token()
    if not api_key:
        console.print("[red]Error: Not authenticated.[/red]")
        sys.exit(1)
    
    provider_config = ProviderConfig(
        base_url=config.provider_base_url,
        api_key=api_key,
        model=config.provider_model,
        max_retries=config.provider_max_retries,
    )
    client = ProviderClient(provider_config)
    
    mode = "dry-run" if dry_run else ("apply" if do_apply else "interactive")
    console.print(f"[bold]Patch Mode:[/bold] {mode}")
    console.print(f"[bold]Task:[/bold] {task}\n")
    
    agent = AgentLoop(
        provider_client=client,
        working_dir=".",
        max_iterations=config.agent_max_iterations,
        dry_run=dry_run or not do_apply,
    )
    
    state = agent.run(task)
    
    # Show summary
    report_writer = ReportWriter()
    console.print("\n" + "=" * 50)
    console.print(report_writer.generate_summary(state.to_dict()))
    
    # Save artifacts
    artifacts = agent.get_artifacts()
    store = ArtifactStore()
    run_id = store.create_run_id()
    store.save_run(run_id, task, artifacts)
    
    console.print(f"\nArtifacts saved to: {store.runs_dir / run_id}")
    
    if not state.success:
        sys.exit(1)


@cli.command()
@click.argument("task")
@click.pass_context
def exec(ctx, task: str):
    """Execute a task with full agent loop."""
    config_manager = ctx.obj['config_manager']
    auth: AuthManager = ctx.obj['auth_manager']
    config = config_manager.config
    
    api_key = auth.get_token()
    if not api_key:
        console.print("[red]Error: Not authenticated.[/red]")
        sys.exit(1)
    
    provider_config = ProviderConfig(
        base_url=config.provider_base_url,
        api_key=api_key,
        model=config.provider_model,
    )
    client = ProviderClient(provider_config)
    
    console.print(f"[bold red]Executing:[/bold red] {task}\n")
    console.print("[dim]This will run the full agent loop with shell execution.[/dim]\n")
    
    agent = AgentLoop(
        provider_client=client,
        working_dir=".",
        max_iterations=config.agent_max_iterations,
        dry_run=False,
    )
    
    state = agent.run(task)
    
    report_writer = ReportWriter()
    console.print("\n" + "=" * 50)
    console.print(report_writer.generate_summary(state.to_dict()))
    
    # Generate and show report
    artifacts = agent.get_artifacts()
    report = report_writer.generate_report(task, state.to_dict(), artifacts)
    
    # Save artifacts
    store = ArtifactStore()
    run_id = store.create_run_id()
    store.save_run(run_id, task, artifacts)
    
    # Save report
    (store.runs_dir / run_id / "report.md").write_text(report)
    
    console.print(f"\nFull report: {store.runs_dir / run_id / 'report.md'}")
    
    if not state.success:
        sys.exit(1)


@cli.command()
@click.pass_context
def report(ctx):
    """Show the latest run report."""
    store = ArtifactStore()
    
    latest_run = store.get_latest_run()
    if not latest_run:
        console.print("[yellow]No runs found.[/yellow]")
        sys.exit(0)
    
    artifacts = store.load_run(latest_run)
    if not artifacts:
        console.print("[red]Could not load run artifacts.[/red]")
        sys.exit(1)
    
    # Load state
    state = artifacts.get('state', {})
    task = artifacts.get('task', 'Unknown')
    
    report_writer = ReportWriter()
    report = report_writer.generate_report(task, state, artifacts)
    
    console.print(report)


@cli.group()
def config():
    """Configuration management."""
    pass


@config.command("show")
@click.pass_context
def config_show(ctx):
    """Show current configuration."""
    config_manager: ConfigManager = ctx.obj['config_manager']
    
    console.print("[bold]Current Configuration[/bold]\n")
    
    cfg = config_manager.show()
    
    for section, values in cfg.items():
        console.print(f"[bold]{section}[/bold]:")
        if isinstance(values, dict):
            for key, value in values.items():
                console.print(f"  {key}: {value}")
        else:
            console.print(f"  {values}")
        console.print("")


@config.command("set")
@click.argument("key")
@click.argument("value")
@click.pass_context
def config_set(ctx, key: str, value: str):
    """Set a configuration value."""
    config_manager: ConfigManager = ctx.obj['config_manager']
    
    # Try to parse value as int or bool
    parsed_value: any = value
    if value.lower() == "true":
        parsed_value = True
    elif value.lower() == "false":
        parsed_value = False
    else:
        try:
            parsed_value = int(value)
        except ValueError:
            pass
    
    config_manager.set(key, parsed_value)
    console.print(f"[green]✓ Set {key} = {parsed_value}[/green]")
