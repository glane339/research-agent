import subprocess
import sys

from research_agent.cli import build_parser


def test_cli_accepts_question_and_optional_iteration_limit() -> None:
    """Would catch a CLI that cannot configure its only exposed limit."""
    args = build_parser().parse_args(["research this", "--max-iterations", "2"])

    assert args.question == "research this"
    assert args.max_iterations == 2


def test_module_cli_help_does_not_emit_a_runpy_warning() -> None:
    """Would catch package imports that preload cli before module execution."""
    result = subprocess.run(
        [sys.executable, "-m", "research_agent.cli", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "RuntimeWarning" not in result.stderr
