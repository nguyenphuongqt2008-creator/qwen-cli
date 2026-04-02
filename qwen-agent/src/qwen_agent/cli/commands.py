"""CLI commands for the Qwen agent."""

import os
import sys
import json
from pathlib import Path
from typing import Optional
import click
from rich.console import Console
from rich.prompt import Prompt
from rich.text import Text
from rich.panel import Panel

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
from ..utils.security import sanitize_for_logging


console = Console()


@click.group()
@click.pass_context
@click.option('--verbose', '-v', is_flag=True, help='Enable verbose output')
def cli(ctx, verbose):
    """Qwen CLI - A real local coding agent for Qwen-style models."""
    ctx.ensure_object(dict)
    ctx.obj['verbose'] = verbose
    
    # Initialize managers
    config_manager = ConfigManager()
    ctx.obj['config_manager'] = config_manager
    
    # Auth manager uses config path for token storage location
    auth_manager = AuthManager(config_manager.get_config_path())
    ctx.obj['auth_manager'] = auth_manager
    
    # Provider client
    provider_client = ProviderClient(
        base_url=config_manager.config.provider_base_url,
        model=config_manager.config.provider_model,
        timeout=config_manager.config.provider_timeout
    )
    ctx.obj['provider_client'] = provider_client
    
    if verbose:
        console.print("[dim]Verbose mode enabled[/dim]")


@cli.command()
@click.pass_context
def login(ctx):
    """Login with an API token."""
    auth: AuthManager = ctx.obj['auth_manager']
    config = ctx.obj['config_manager'].config
    
    console.print(Panel.fit(
        "[bold blue]Qwen Agent Login[/bold blue]\n\n"
        "Enter your API token below. The token will be stored securely\n"
        "and never printed in logs.",
        border_style="blue"
    ))
    
    # Check for environment variable first
    env_token = os.environ.get("QWEN_API_KEY")
    if env_token:
        console.print("[yellow]Found QWEN_API_KEY environment variable[/yellow]")
        use_env = click.confirm("Use environment variable token?", default=True)
        if use_env:
            # Validate env token
            console.print("Validating token...")
            is_valid, message = auth.validate_token(
                base_url=config.provider_base_url,
                model=config.provider_model,
                timeout=5,
            )
            if is_valid:
                auth.store_token(env_token)
                console.print("[green]✓ Successfully logged in with environment token![/green]")
                return
            else:
                console.print(f"[red]✗ Environment token validation failed: {message}[/red]")
    
    # Prompt for token
    token = Prompt.ask("Token", hide_input=True, password=True)
    
    if not token or len(token.strip()) == 0:
        console.print("[red]✗ Token cannot be empty[/red]")
        return
    
    # Validate token
    console.print("Validating token...")
    is_valid, message = auth.validate_token(
        base_url=config.provider_base_url,
        model=config.provider_model,
        timeout=5,
    )
    
    if is_valid:
        auth.store_token(token)
        console.print("[green]✓ Successfully logged in![/green]")
        console.print(f"[dim]Token stored at: {auth.token_file}[/dim]")
    else:
        console.print(f"[red]✗ Token validation failed: {message}[/red]")
        console.print("[yellow]You can still try to use it, or run 'qwen login' again.[/yellow]")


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
    
    has_token = auth.has_token()
    token_source = "Environment variable" if "QWEN_API_KEY" in os.environ else "Stored file"
    
    if has_token:
        console.print(f"✓ Token: Available ({token_source})")
        
        # Quick validation
        console.print("Validating token...")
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
    
    console.print(f"\nConfig directory: {Path(auth.token_file).parent}")


@cli.command()
@click.argument("task")
@click.pass_context
def ask(ctx, task: str):
    """Ask the model a question."""
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    
    token = auth.get_token()
    if not token:
        console.print("[red]Error: No token found. Please run 'qwen login' first.[/red]")
        return
    
    console.print(f"[dim]Asking model: {sanitize_for_logging(task)[:100]}...[/dim]")
    
    try:
        with console.status("[bold green]Thinking...", spinner="dots"):
            response = provider.send_request(task, token)
        console.print(Panel(response, title="Response", border_style="green"))
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")


@cli.command()
@click.pass_context
def repo_analyze(ctx):
    """Analyze the current repository."""
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    
    cwd = os.getcwd()
    console.print(f"[bold]Analyzing repository:[/bold] {cwd}\n")
    
    try:
        with console.status("[bold green]Scanning...", spinner="dots"):
            repo_info = scanner.scan_repo(cwd)
            context = context_builder.build_context(repo_info)
        
        console.print(Panel(context[:2000] + ("..." if len(context) > 2000 else ""), 
                           title="Repository Context", border_style="blue"))
    except Exception as e:
        console.print(f"[red]Error analyzing repository: {str(e)}[/red]")


@cli.command()
@click.argument("task")
@click.pass_context
def plan(ctx, task: str):
    """Generate a plan for the given task."""
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    planner = Planner(provider)
    
    token = auth.get_token()
    if not token:
        console.print("[red]Error: No token found.[/red]")
        return
    
    cwd = os.getcwd()
    console.print(f"[bold]Generating plan for:[/bold] {task}\n")
    
    try:
        with console.status("[bold green]Analyzing repository...", spinner="dots"):
            repo_info = scanner.scan_repo(cwd)
            context = context_builder.build_context(repo_info)
        
        with console.status("[bold green]Generating plan...", spinner="dots"):
            plan = planner.generate_plan(task, context, token)
        
        console.print(Panel(plan, title="Plan", border_style="cyan"))
    except Exception as e:
        console.print(f"[red]Error generating plan: {str(e)}[/red]")


@cli.command()
@click.argument("task")
@click.option("--dry-run", is_flag=True, help="Show proposed changes without applying them")
@click.option("--apply", is_flag=True, help="Apply the changes after reviewing")
@click.pass_context
def patch(ctx, task: str, dry_run: bool, apply: bool):
    """Generate and apply patches for the given task."""
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    patch_generator = PatchGenerator(provider)
    patch_applier = PatchApplier()
    
    token = auth.get_token()
    if not token:
        console.print("[red]Error: No token found.[/red]")
        return
    
    cwd = os.getcwd()
    console.print(f"[bold]Processing patch for:[/bold] {task}\n")
    
    try:
        with console.status("[bold green]Analyzing repository...", spinner="dots"):
            repo_info = scanner.scan_repo(cwd)
            context = context_builder.build_context(repo_info)
        
        with console.status("[bold green]Generating patches...", spinner="dots"):
            patches = patch_generator.generate_patches(task, context, token)
        
        if not patches:
            console.print("[yellow]No patches generated.[/yellow]")
            return
        
        console.print(f"[bold]Generated {len(patches)} patch(es):[/bold]\n")
        
        for i, patch_data in enumerate(patches):
            console.print(Panel(
                patch_data['diff'],
                title=f"Patch {i+1}: {patch_data['file_path']}",
                border_style="yellow" if dry_run else "green"
            ))
            
            if patch_data.get('reason'):
                console.print(f"[dim]Reason: {patch_data['reason']}[/dim]\n")
        
        if dry_run or not apply:
            if not apply:
                console.print("\n[yellow]Dry run complete. Use --apply to apply changes.[/yellow]")
                return
        
        # Apply patches
        console.print("\n[bold]Applying patches...[/bold]")
        for patch_data in patches:
            try:
                backup_path = patch_applier.apply_patch_with_backup(
                    patch_data['file_path'],
                    patch_data['new_content']
                )
                console.print(f"[green]✓ Applied patch to {patch_data['file_path']}[/green]")
                console.print(f"[dim]  Backup: {backup_path}[/dim]")
            except Exception as e:
                console.print(f"[red]✗ Failed to apply patch to {patch_data['file_path']}: {e}[/red]")
                
    except Exception as e:
        console.print(f"[red]Error processing patches: {str(e)}[/red]")


@cli.command()
@click.argument("task")
@click.pass_context
def exec(ctx, task: str):
    """Execute a full agent loop for the given task."""
    from datetime import datetime
    
    provider: ProviderClient = ctx.obj['provider_client']
    auth: AuthManager = ctx.obj['auth_manager']
    config_manager: ConfigManager = ctx.obj['config_manager']
    
    token = auth.get_token()
    if not token:
        console.print("[red]Error: No token found.[/red]")
        return
    
    # Generate run ID
    run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{os.urandom(4).hex()}"
    artifacts_dir = Path.home() / ".qwen-agent" / "runs" / run_id
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    
    console.print(Panel.fit(
        f"[bold]Starting Agent Execution[/bold]\n\n"
        f"Task: {task}\n"
        f"Run ID: {run_id}\n"
        f"Artifacts: {artifacts_dir}",
        border_style="blue"
    ))
    
    # Initialize components
    scanner = RepoScanner()
    context_builder = ContextBuilder(scanner)
    planner = Planner(provider)
    patch_generator = PatchGenerator(provider)
    patch_applier = PatchApplier()
    shell_runner = ShellRunner()
    verifier = Verifier(shell_runner)
    retry_controller = RetryController(max_attempts=3)
    report_writer = ReportWriter()
    
    cwd = os.getcwd()
    
    # Save initial state
    initial_state = {
        'run_id': run_id,
        'task': task,
        'cwd': cwd,
        'timestamp': datetime.now().isoformat(),
        'config': {
            'model': config_manager.config.provider_model,
            'timeout': config_manager.config.provider_timeout,
            'max_retries': retry_controller.max_attempts
        }
    }
    
    with open(artifacts_dir / 'initial_state.json', 'w') as f:
        json.dump(initial_state, f, indent=2)
    
    try:
        # Build initial context
        console.print("\n[bold step 1/6] Building context...[/bold step 1/6]")
        with console.status("[dim]Scanning repository...", spinner="dots"):
            repo_info = scanner.scan_repo(cwd)
            context = context_builder.build_context(repo_info)
        
        # Save context
        with open(artifacts_dir / 'context.txt', 'w') as f:
            f.write(context)
        console.print(f"[green]✓ Context built ({len(context)} chars)[/green]")
        
        # Agent loop
        attempt = 0
        all_patches = []
        all_commands = []
        verification_results = []
        
        while attempt < retry_controller.max_attempts:
            attempt += 1
            console.print(f"\n[bold step {attempt+1}/6] Attempt {attempt}/{retry_controller.max_attempts}[/bold step {attempt+1}/6]")
            
            attempt_log = {'attempt': attempt, 'steps': []}
            
            # Generate plan
            console.print("  [dim]Generating plan...[/dim]")
            plan = planner.generate_plan(task, context, token)
            attempt_log['steps'].append({'step': 'plan', 'content': plan})
            
            with open(artifacts_dir / f'plan_attempt_{attempt}.txt', 'w') as f:
                f.write(plan)
            console.print(f"  [green]✓ Plan generated[/green]")
            
            # Generate patches
            console.print("  [dim]Generating patches...[/dim]")
            patches = patch_generator.generate_patches(task, context, token)
            attempt_log['steps'].append({'step': 'patches', 'count': len(patches), 'details': patches})
            
            if not patches:
                console.print("  [yellow]No patches generated, trying different approach...[/yellow]")
                context += "\n\nNote: Previous attempt generated no patches. Try a different approach."
                continue
            
            # Save patches
            with open(artifacts_dir / f'patches_attempt_{attempt}.json', 'w') as f:
                json.dump(patches, f, indent=2)
            
            # Apply patches with backup
            console.print("  [dim]Applying patches...[/dim]")
            applied_patches = []
            for patch_data in patches:
                try:
                    backup_path = patch_applier.apply_patch_with_backup(
                        patch_data['file_path'],
                        patch_data['new_content']
                    )
                    applied_patches.append({
                        'file': patch_data['file_path'],
                        'backup': str(backup_path),
                        'success': True
                    })
                    console.print(f"    [green]✓ {patch_data['file_path']}[/green]")
                except Exception as e:
                    applied_patches.append({
                        'file': patch_data['file_path'],
                        'error': str(e),
                        'success': False
                    })
                    console.print(f"    [red]✗ {patch_data['file_path']}: {e}[/red]")
            
            attempt_log['steps'].append({'step': 'apply', 'results': applied_patches})
            all_patches.extend(applied_patches)
            
            # Run verification
            console.print("  [dim]Running verification...[/dim]")
            verification_result = verifier.verify(task, cwd)
            verification_results.append(verification_result)
            attempt_log['steps'].append({'step': 'verify', 'result': verification_result})
            
            # Save verification result
            with open(artifacts_dir / f'verification_attempt_{attempt}.json', 'w') as f:
                json.dump(verification_result, f, indent=2)
            
            if verification_result['success']:
                console.print(f"  [green]✓ Verification passed![/green]")
                break
            else:
                error_msg = verification_result.get('error_message', 'Unknown error')
                console.print(f"  [red]✗ Verification failed: {error_msg[:200]}[/red]")
                
                # Capture failing command output if available
                if verification_result.get('command_output'):
                    with open(artifacts_dir / f'command_output_attempt_{attempt}.txt', 'w') as f:
                        f.write(verification_result['command_output'])
                    all_commands.append(verification_result.get('command', ''))
                
                # Update context with failure info for next iteration
                context += f"\n\nPrevious attempt (#{attempt}) failed:\n{error_msg}"
                
                if attempt >= retry_controller.max_attempts:
                    console.print(f"\n[red]Max attempts ({retry_controller.max_attempts}) reached.[/red]")
        
        # Determine final status
        final_success = verification_results[-1]['success'] if verification_results else False
        
        # Write final report
        report = {
            'run_id': run_id,
            'task': task,
            'status': 'success' if final_success else 'failed',
            'attempts': attempt,
            'patches_applied': all_patches,
            'commands_run': all_commands,
            'verification_results': verification_results,
            'final_verification': verification_results[-1] if verification_results else None
        }
        
        report_id = report_writer.write_report(report, run_id)
        
        # Save final report to artifacts
        with open(artifacts_dir / 'final_report.json', 'w') as f:
            json.dump(report, f, indent=2)
        
        console.print(f"\n[bold]{'='*50}[/bold]")
        if final_success:
            console.print(f"[bold green]✓ Task completed successfully![/bold green]")
        else:
            console.print(f"[bold red]✗ Task could not be completed.[/bold red]")
        console.print(f"[bold]Report saved:[/bold] {report_id}")
        console.print(f"[bold]Artifacts:[/bold] {artifacts_dir}")
        console.print(f"[bold]{'='*50}[/bold]")
        
    except Exception as e:
        console.print(f"[red]Error executing agent loop: {str(e)}[/red]")
        # Save error to artifacts
        with open(artifacts_dir / 'error.txt', 'w') as f:
            f.write(str(e))
        raise


@cli.command()
@click.pass_context
def report(ctx):
    """Show recent reports."""
    report_writer = ReportWriter()
    
    try:
        reports = report_writer.list_reports()
        if not reports:
            console.print("No reports found.")
            return
        
        console.print("[bold]Recent Reports (last 10):[/bold]\n")
        for report_id in reports[-10:]:
            report_data = report_writer.read_report(report_id)
            status_icon = "✓" if report_data.get('status') == 'success' else "✗"
            console.print(f"  {status_icon} [bold]{report_id}[/bold]")
            console.print(f"    Task: {report_data.get('task', 'N/A')[:60]}")
            console.print(f"    Status: {report_data.get('status', 'N/A')} | Attempts: {report_data.get('attempts', 'N/A')}")
            console.print()
    except Exception as e:
        console.print(f"[red]Error listing reports: {str(e)}[/red]")


@cli.group()
def config():
    """Configuration management."""
    pass


@config.command("show")
@click.pass_context
def config_show(ctx):
    """Show current configuration."""
    config_manager: ConfigManager = ctx.obj['config_manager']
    config = config_manager.config
    
    console.print("[bold]Current Configuration:[/bold]\n")
    console.print(f"Provider Base URL: [cyan]{config.provider_base_url}[/cyan]")
    console.print(f"Provider Model: [cyan]{config.provider_model}[/cyan]")
    console.print(f"Provider Timeout: [cyan]{config.provider_timeout}s[/cyan]")
    console.print(f"Max Retries: [cyan]{config.max_retries}[/cyan]")
    console.print(f"Config File: [dim]{config_manager.get_config_path()}[/dim]")


@config.command("set")
@click.argument("key")
@click.argument("value")
@click.pass_context
def config_set(ctx, key: str, value: str):
    """Set a configuration value."""
    config_manager: ConfigManager = ctx.obj['config_manager']
    
    valid_keys = ['provider_base_url', 'provider_model', 'provider_timeout', 'max_retries']
    if key not in valid_keys:
        console.print(f"[red]Invalid key. Valid keys: {', '.join(valid_keys)}[/red]")
        return
    
    try:
        # Convert type if needed
        if key == 'provider_timeout' or key == 'max_retries':
            value = int(value)
        
        config_manager.update_config({key: value})
        console.print(f"[green]✓ Configuration updated: {key} = {value}[/green]")
    except Exception as e:
        console.print(f"[red]Error updating config: {str(e)}[/red]")
