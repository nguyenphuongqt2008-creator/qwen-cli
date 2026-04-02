"""CLI commands for the Qwen agent."""

import os
import sys
import json
from typing import Optional
from pathlib import Path
import click
from rich.console import Console
from rich.prompt import Prompt
from rich.text import Text
from rich.panel import Panel
from rich.syntax import Syntax
from rich.progress import Progress, SpinnerColumn, TextColumn

from ..core.config import ConfigManager
from ..core.auth import AuthManager
from ..core.provider import ProviderClient
from ..core.repo_scanner import RepoScanner
from ..core.context_builder import ContextBuilder
from ..core.planner import Planner
from ..core.patch_generator import PatchGenerator
from ..core.patch_applier import PatchApplier
from ..core.shell_runner import ShellRunner
from ..core.verifier import Verifier
from ..core.retry_controller import RetryController
from ..core.report_writer import ReportWriter
from ..core.agent_loop import AgentLoop
from .utils import get_config_dir, get_reports_dir, get_runs_dir


console = Console()


@click.group()
@click.pass_context
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def cli(ctx, verbose: bool):
    """Qwen CLI - A production-ready coding agent for Qwen-style models.
    
    This tool provides token-based authentication and verification-driven
    autonomous code modification with safety checks and comprehensive logging.
    """
    # Initialize managers
    config_manager = ConfigManager()
    
    # Set up context object
    ctx.ensure_object(dict)
    ctx.obj['config_manager'] = config_manager
    ctx.obj['auth_manager'] = AuthManager(str(config_manager.get_config_path()))
    ctx.obj['verbose'] = verbose
    
    # Initialize provider client with retry policy from config
    ctx.obj['provider_client'] = ProviderClient(
        base_url=config_manager.config.provider_base_url,
        model=config_manager.config.provider_model,
        timeout=config_manager.config.provider_timeout,
        max_retries=config_manager.config.max_retries,
    )
    
    # Validate token if needed (except for auth-related commands)
    cmd_name = ctx.invoked_subcommand
    if cmd_name not in ['login', 'logout', 'auth', 'config', 'version']:
        auth_manager = ctx.obj['auth_manager']
        if not auth_manager.has_token():
            console.print(Panel(
                "[red]No authentication token found.[/red]\n\n"
                "Please run [bold]qwen login[/bold] to authenticate,\n"
                "or set the [bold]QWEN_API_KEY[/bold] environment variable.",
                title="Authentication Required",
                border_style="red"
            ))
            sys.exit(1)


@cli.command()
@click.pass_context
def login(ctx):
    """Login with an API token.
    
    Prompts for your API token securely (hidden input), validates it
    against the configured provider, and stores it in a secure location.
    """
    auth: AuthManager = ctx.obj['auth_manager']
    config = ctx.obj['config_manager'].config
    
    console.print("\n[bold blue]Qwen CLI Login[/bold blue]\n")
    console.print("Please enter your API token:")
    console.print("[dim]Your token will be stored securely and never printed in logs.[/dim]\n")
    
    token = Prompt.ask("Token", hide_input=True, password=True)
    
    if not token or len(token.strip()) == 0:
        console.print("[red]✗ Token cannot be empty.[/red]")
        return
    
    # Validate token with a lightweight request
    console.print("\n[dim]Validating token...[/dim]")
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
    ) as progress:
        progress.add_task("Validating...", total=None)
        
        is_valid, message = auth.validate_token(
            base_url=config.provider_base_url,
            model=config.provider_model,
            timeout=min(config.provider_timeout, 10),  # Short timeout for validation
        )
    
    if is_valid:
        auth.store_token(token)
        console.print(f"\n[green]✓ Successfully logged in![/green]")
        console.print(f"[dim]Token stored at: {auth.token_file}[/dim]")
        console.print(f"[dim]Provider: {config.provider_base_url}[/dim]")
        console.print(f"[dim]Model: {config.provider_model}[/dim]")
    else:
        console.print(f"\n[yellow]⚠ Token validation warning: {message}[/yellow]")
        console.print("\nYou can still try to use this token, but it may fail.")
        console.print("Run [bold]qwen login[/bold] again with a different token if needed.")
        
        # Still allow storing invalid tokens (user might have network issues)
        store_anyway = Prompt.ask(
            "Store this token anyway?",
            choices=["y", "n"],
            default="n"
        )
        if store_anyway.lower() == 'y':
            auth.store_token(token)
            console.print("[yellow]Token stored (unverified).[/yellow]")


@cli.command()
@click.pass_context
def logout(ctx):
    """Logout and remove stored token."""
    auth: AuthManager = ctx.obj['auth_manager']
    
    if auth.delete_token():
        console.print("[green]✓ Logged out successfully. Token removed.[/green]")
    else:
        console.print("[yellow]No stored token found.[/yellow]")
    
    # Also clear environment variable if set
    if "QWEN_API_KEY" in os.environ:
        console.print("[dim]Note: QWEN_API_KEY environment variable is still set.[/dim]")


@cli.group()
def auth():
    """Authentication management commands."""
    pass


@auth.command("status")
@click.pass_context
def auth_status(ctx):
    """Show detailed authentication status."""
    auth: AuthManager = ctx.obj['auth_manager']
    config = ctx.obj['config_manager'].config
    
    console.print("\n[bold]Authentication Status[/bold]\n")
    
    # Check for token
    has_token = auth.has_token()
    token_source = None
    if "QWEN_API_KEY" in os.environ:
        token_source = "Environment variable (QWEN_API_KEY)"
    elif has_token:
        token_source = f"Stored file ({auth.token_file})"
    
    if token_source:
        console.print(f"[green]✓ Token:[/green] Available")
        console.print(f"   Source: {token_source}")
        
        # Quick validation
        console.print("\n[dim]Running quick validation...[/dim]")
        is_valid, message = auth.validate_token(
            base_url=config.provider_base_url,
            model=config.provider_model,
            timeout=5,
        )
        if is_valid:
            console.print(f"[green]✓ Validation:[/green] {message}")
        else:
            console.print(f"[red]✗ Validation:[/red] {message}")
    else:
        console.print("[red]✗ Token:[/red] Not found")
        console.print("\n[dim]To authenticate, run:[/dim]")
        console.print("  [bold]qwen login[/bold]")
        console.print("\n[dim]Or set the environment variable:[/dim]")
        console.print("  [bold]export QWEN_API_KEY=your_token_here[/bold]")
    
    # Show configuration
    console.print(f"\n[bold]Configuration[/bold]")
    console.print(f"  Config directory: {get_config_dir()}")
    console.print(f"  Config file: {ctx.obj['config_manager'].get_config_path()}")
    console.print(f"  Provider URL: {config.provider_base_url}")
    console.print(f"  Model: {config.provider_model}")


@cli.command()
@click.argument("task")
@click.option("--stream", is_flag=True, help="Stream the response")
@click.pass_context
def ask(ctx, task: str, stream: bool):
    """Ask the model a question.
    
    Sends your question to the AI model and displays the response.
    Use --stream for real-time streaming output.
    """
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    
    token = auth.get_token()
    if not token:
        console.print("[red]Error: No token found. Please run 'qwen login' first.[/red]")
        return
    
    try:
        if stream:
            console.print("\n[bold]Streaming response:[/bold]\n")
            response_text = ""
            for chunk in provider.send_streaming_request(task, token):
                console.print(chunk, end="", markup=False)
                response_text += chunk
            console.print("\n")
        else:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                transient=True,
            ) as progress:
                progress.add_task("Thinking...", total=None)
                response = provider.send_request(task, token)
            
            console.print("\n[bold]Response:[/bold]\n")
            console.print(response)
            
    except Exception as e:
        error_msg = str(e)
        # Redact any potential secrets from error message
        from ..utils.security import sanitize_for_logging
        sanitized_error = sanitize_for_logging(error_msg)
        console.print(f"[red]Error communicating with provider: {sanitized_error}[/red]")
        if ctx.obj.get('verbose'):
            raise


@cli.command()
@click.pass_context
def repo_analyze(ctx):
    """Analyze the current repository.
    
    Scans the repository structure, detects languages, dependencies,
    and configuration files to build context for the AI model.
    """
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    
    try:
        console.print("[dim]Scanning repository...[/dim]")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
        ) as progress:
            progress.add_task("Analyzing...", total=None)
            
            repo_info = scanner.scan_repo(".")
            context = context_builder.build_context(repo_info)
        
        console.print("\n[bold]Repository Analysis[/bold]\n")
        console.print(context)
        
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"[red]Error analyzing repository: {error_msg}[/red]")
        if ctx.obj.get('verbose'):
            raise


@cli.command()
@click.argument("task")
@click.pass_context
def plan(ctx, task: str):
    """Generate a plan for the given task.
    
    Uses the AI model to create a step-by-step plan based on
    the current repository context.
    """
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    planner = Planner(provider, auth.get_token())
    
    try:
        console.print("[dim]Analyzing repository and generating plan...[/dim]")
        
        repo_info = scanner.scan_repo(".")
        context = context_builder.build_context(repo_info)
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
        ) as progress:
            progress.add_task("Planning...", total=None)
            plan = planner.generate_plan(task, context)
        
        console.print("\n[bold]Generated Plan[/bold]\n")
        console.print(Panel(plan, title=f"Task: {task[:50]}...", border_style="blue"))
        
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"[red]Error generating plan: {error_msg}[/red]")
        if ctx.obj.get('verbose'):
            raise


@cli.command()
@click.argument("task")
@click.option("--dry-run", is_flag=True, help="Show proposed changes without applying them")
@click.option("--apply", "do_apply", is_flag=True, help="Apply the changes after preview")
@click.option("--backup/--no-backup", default=True, help="Create backups before applying")
@click.pass_context
def patch(ctx, task: str, dry_run: bool, do_apply: bool, backup: bool):
    """Generate and optionally apply patches for the given task.
    
    Generates code patches using the AI model. By default, shows a preview.
    Use --apply to apply patches after review, or --dry-run to see changes only.
    """
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    patch_generator = PatchGenerator(provider, auth.get_token())
    patch_applier = PatchApplier()
    
    try:
        console.print("[dim]Generating patches...[/dim]")
        
        repo_info = scanner.scan_repo(".")
        context = context_builder.build_context(repo_info)
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
        ) as progress:
            progress.add_task("Generating patches...", total=None)
            patches = patch_generator.generate_patches(task, context)
        
        if not patches:
            console.print("[yellow]No patches generated. The task may not require code changes.[/yellow]")
            return
        
        console.print(f"\n[bold]Generated {len(patches)} patch(es)[/bold]\n")
        
        # Preview all patches
        for i, patch in enumerate(patches):
            console.print(f"\n[bold cyan]Patch {i+1}: {patch['file_path']}[/bold cyan]")
            console.print(f"[dim]Reason: {patch.get('reason', 'Not specified')}[/dim]")
            console.print(
                Syntax(patch['diff'], "diff", theme="monokai", line_numbers=False),
            )
        
        # Decide whether to apply
        should_apply = do_apply
        if not dry_run and not do_apply:
            should_apply = Prompt.ask(
                "\nApply these patches?",
                choices=["yes", "no", "review"],
                default="no"
            ) == "yes"
        
        if should_apply:
            console.print("\n[bold]Applying patches...[/bold]")
            
            applied = []
            failed = []
            
            for patch in patches:
                try:
                    result = patch_applier.apply_patch(
                        patch['file_path'], 
                        patch['diff'],
                        create_backup=backup
                    )
                    if result['success']:
                        console.print(f"[green]✓ Applied: {patch['file_path']}[/green]")
                        if result.get('backup_path'):
                            console.print(f"  [dim]Backup: {result['backup_path']}[/dim]")
                        applied.append(patch['file_path'])
                    else:
                        console.print(f"[red]✗ Failed: {patch['file_path']} - {result.get('error', 'Unknown error')}[/red]")
                        failed.append(patch['file_path'])
                except Exception as e:
                    error_msg = sanitize_for_logging(str(e))
                    console.print(f"[red]✗ Error applying {patch['file_path']}: {error_msg}[/red]")
                    failed.append(patch['file_path'])
            
            console.print(f"\n[bold]Summary:[/bold] {len(applied)} applied, {len(failed)} failed")
            
            if failed and backup:
                console.print("\n[dim]Backups were created. To rollback, use the backup files.[/dim]")
                
        elif not dry_run:
            console.print("\n[yellow]Patches not applied. Run with --apply to apply them.[/yellow]")
            
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"[red]Error processing patches: {error_msg}[/red]")
        if ctx.obj.get('verbose'):
            raise


@cli.command()
@click.argument("task")
@click.option("--max-attempts", type=int, default=3, help="Maximum retry attempts")
@click.option("--timeout", type=int, default=300, help="Overall timeout in seconds")
@click.option("--allow-dangerous", is_flag=True, help="Allow potentially dangerous shell commands")
@click.option("--dry-run", is_flag=True, help="Simulate execution without making changes")
@click.pass_context
def exec(ctx, task: str, max_attempts: int, timeout: int, allow_dangerous: bool, dry_run: bool):
    """Execute a full agent loop for the given task.
    
    Runs the complete autonomous agent loop:
    1. Analyze repository
    2. Generate plan
    3. Create patches
    4. Apply patches (with backup)
    5. Run verification commands
    6. Retry on failure (bounded)
    7. Generate final report
    
    All artifacts are saved to ~/.qwen-cli/runs/<run-id>/
    """
    config_manager: ConfigManager = ctx.obj['config_manager']
    auth: AuthManager = ctx.obj['auth_manager']
    provider: ProviderClient = ctx.obj['provider_client']
    
    # Initialize the agent loop
    agent_loop = AgentLoop(
        provider=provider,
        token=auth.get_token(),
        config=config_manager.config,
        max_attempts=max_attempts,
        overall_timeout=timeout,
        allow_dangerous=allow_dangerous,
        dry_run=dry_run,
        verbose=ctx.obj.get('verbose', False),
    )
    
    try:
        console.print("\n[bold blue]╔════════════════════════════════════════╗[/bold blue]")
        console.print("[bold blue]║     Qwen Agent Loop Starting           ║[/bold blue]")
        console.print(f"[bold blue]║  Task: {task[:35]:<35} ║[/bold blue]")
        console.print(f"[bold blue]║  Max Attempts: {max_attempts:<24} ║[/bold blue]")
        console.print("[bold blue]╚════════════════════════════════════════╝[/bold blue]\n")
        
        if dry_run:
            console.print("[yellow]⚠ DRY RUN MODE - No changes will be applied[/yellow]\n")
        
        # Run the agent loop
        result = agent_loop.run(task)
        
        # Display results
        console.print("\n[bold]════════════════════════════════════════[/bold]")
        console.print("[bold]Agent Loop Complete[/bold]")
        console.print("[bold]════════════════════════════════════════[/bold]\n")
        
        if result.success:
            console.print("[green]✓ Task completed successfully![/green]")
        else:
            console.print(f"[red]✗ Task failed after {result.attempts} attempt(s)[/red]")
            if result.error_message:
                console.print(f"[dim]Error: {sanitize_for_logging(result.error_message)}[/dim]")
        
        console.print(f"\n[bold]Artifacts saved to:[/bold]")
        console.print(f"  {result.artifacts_dir}")
        console.print(f"\n[bold]Files created:[/bold]")
        for artifact in result.artifacts:
            console.print(f"  - {artifact}")
        
        console.print(f"\n[bold]Statistics:[/bold]")
        console.print(f"  Attempts: {result.attempts}")
        console.print(f"  Patches generated: {result.patches_generated}")
        console.print(f"  Commands executed: {result.commands_executed}")
        console.print(f"  Duration: {result.duration:.1f}s")
        
    except KeyboardInterrupt:
        console.print("\n\n[yellow]⚠ Interrupted by user[/yellow]")
        console.print("[dim]Partial artifacts may have been saved.[/dim]")
        sys.exit(130)
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"\n[red]Fatal error in agent loop: {error_msg}[/red]")
        if ctx.obj.get('verbose'):
            raise
        sys.exit(1)


@cli.command()
@click.option("--limit", type=int, default=10, help="Number of recent reports to show")
@click.pass_context
def report(ctx, limit: int):
    """Show recent execution reports."""
    report_writer = ReportWriter()
    
    try:
        reports = report_writer.list_reports(limit=limit)
        
        if not reports:
            console.print("No reports found.")
            return
        
        console.print(f"\n[bold]Recent Reports (last {len(reports)})[/bold]\n")
        
        for report_id in reports:
            try:
                report_data = report_writer.read_report(report_id)
                timestamp = report_data.get('timestamp', 'Unknown')[:19]
                task = report_data.get('task', 'Unknown task')[:50]
                success = report_data.get('final_result', {}).get('success', False)
                
                status_icon = "[green]✓[/green]" if success else "[red]✗[/red]"
                console.print(f"{status_icon} [bold]{report_id}[/bold]")
                console.print(f"   Time: {timestamp}")
                console.print(f"   Task: {task}...")
                console.print()
                
            except Exception:
                console.print(f"[yellow]? {report_id}[/yellow] (could not read)")
                
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"[red]Error listing reports: {error_msg}[/red]")


@cli.group()
def config():
    """Configuration management commands."""
    pass


@config.command("show")
@click.pass_context
def config_show(ctx):
    """Show current configuration."""
    config_manager: ConfigManager = ctx.obj['config_manager']
    config = config_manager.config
    
    console.print("\n[bold]Current Configuration[/bold]\n")
    console.print(f"[bold]Provider Settings:[/bold]")
    console.print(f"  Base URL: {config.provider_base_url}")
    console.print(f"  Model: {config.provider_model}")
    console.print(f"  Timeout: {config.provider_timeout}s")
    console.print(f"  Max Retries: {config.max_retries}")
    console.print(f"  Max Tokens: {config.max_tokens}")
    console.print(f"  Temperature: {config.temperature}")
    console.print(f"\n[bold]File Locations:[/bold]")
    console.print(f"  Config: {config_manager.get_config_path()}")
    console.print(f"  Config Dir: {get_config_dir()}")
    console.print(f"  Reports: {get_reports_dir()}")
    console.print(f"  Runs: {get_runs_dir()}")
    
    # Show environment overrides
    env_overrides = []
    if "QWEN_API_KEY" in os.environ:
        env_overrides.append("QWEN_API_KEY (token)")
    if "QWEN_BASE_URL" in os.environ:
        env_overrides.append("QWEN_BASE_URL")
    if "QWEN_MODEL" in os.environ:
        env_overrides.append("QWEN_MODEL")
    
    if env_overrides:
        console.print(f"\n[yellow]Environment Overrides:[/yellow]")
        for override in env_overrides:
            console.print(f"  - {override}")


@config.command("set")
@click.argument("key")
@click.argument("value")
@click.pass_context
def config_set(ctx, key: str, value: str):
    """Set a configuration value.
    
    Valid keys: provider_base_url, provider_model, provider_timeout,
    max_retries, max_tokens, temperature
    """
    config_manager: ConfigManager = ctx.obj['config_manager']
    
    valid_keys = [
        'provider_base_url', 'provider_model', 'provider_timeout',
        'max_retries', 'max_tokens', 'temperature'
    ]
    
    if key not in valid_keys:
        console.print(f"[red]Invalid key '{key}'.[/red]")
        console.print(f"[dim]Valid keys: {', '.join(valid_keys)}[/dim]")
        return
    
    try:
        # Type conversion
        if key in ['provider_timeout', 'max_retries', 'max_tokens']:
            value = int(value)
        elif key == 'temperature':
            value = float(value)
        
        config_manager.update_config({key: value})
        console.print(f"[green]✓ Configuration updated: {key} = {value}[/green]")
        
    except ValueError as e:
        console.print(f"[red]Invalid value for {key}: {value}[/red]")
    except Exception as e:
        error_msg = sanitize_for_logging(str(e))
        console.print(f"[red]Error updating config: {error_msg}[/red]")


@cli.command()
def version():
    """Show version information."""
    from .. import __version__
    console.print(f"\n[bold]Qwen CLI[/bold] version [green]{__version__}[/green]")
    console.print("[dim]A production-ready coding agent for Qwen-style models[/dim]\n")
