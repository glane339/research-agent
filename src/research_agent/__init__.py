__all__ = ["main"]


def main() -> None:
    """Load the CLI lazily so ``python -m research_agent.cli`` stays warning-free."""
    from .cli import main as cli_main

    cli_main()
