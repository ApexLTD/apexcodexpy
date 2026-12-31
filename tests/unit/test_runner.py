import subprocess
import sys
from pathlib import Path


def test_module_runs_the_command_line() -> None:
    """Without it, `python -m codex.runner` does nothing and still ends with 0."""
    result = subprocess.run(
        [sys.executable, "-m", "codex.runner", "no-such-command"],
        cwd=Path(__file__).parents[2],
        capture_output=True,
        check=False,
    )

    assert result.returncode == 2
