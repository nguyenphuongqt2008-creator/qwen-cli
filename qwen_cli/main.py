"""Main entry point for the Qwen CLI."""

import click
from .cli.commands import cli


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()
