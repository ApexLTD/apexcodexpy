from pathlib import Path

import typer

from codex.infra.reporters import reporter_for
from codex.infra.service import Codex

cli = typer.Typer()


@cli.command(
    name="unit",
    help="Run programmer tests.",
)
def run_unit_tests(
    path: str = typer.Option(
        ".",
        "--path",
        "-p",
        help="Target directory.",
    ),
    *,
    ai: bool = typer.Option(
        False,  # noqa: FBT003
        "--ai",
        envvar="CODEX_AI",
        help="Compact plain output for AI agents.",
    ),
    ci: bool = typer.Option(
        False,  # noqa: FBT003
        "--ci",
        help="Run in CI mode.",
    ),
) -> None:
    (
        Codex.target(Path(path))
        .ai(on=ai)
        .ci(on=ci)
        .unit()
        .report(using=reporter_for(ai=ai))
        .exit(using=typer.Exit)
    )


@cli.command(
    name="integration",
    help="Run integration tests.",
)
def _(
    path: str = typer.Option(
        ".",
        "--path",
        "-p",
        help="Target directory.",
    ),
    *,
    ai: bool = typer.Option(
        False,  # noqa: FBT003
        "--ai",
        envvar="CODEX_AI",
        help="Compact plain output for AI agents.",
    ),
    ci: bool = typer.Option(
        False,  # noqa: FBT003
        "--ci",
        help="Run in CI mode.",
    ),
) -> None:
    (
        Codex.target(Path(path))
        .ai(on=ai)
        .ci(on=ci)
        .integration()
        .report(using=reporter_for(ai=ai))
        .exit(using=typer.Exit)
    )


@cli.command(
    name="behaviour",
    help="Run behaviour tests.",
)
def _(
    path: str = typer.Option(
        ".",
        "--path",
        "-p",
        help="Target directory.",
    ),
    *,
    ai: bool = typer.Option(
        False,  # noqa: FBT003
        "--ai",
        envvar="CODEX_AI",
        help="Compact plain output for AI agents.",
    ),
    ci: bool = typer.Option(
        False,  # noqa: FBT003
        "--ci",
        help="Run in CI mode.",
    ),
) -> None:
    (
        Codex.target(Path(path))
        .ai(on=ai)
        .ci(on=ci)
        .behaviour()
        .report(using=reporter_for(ai=ai))
        .exit(using=typer.Exit)
    )


@cli.callback(invoke_without_command=True)
def _(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return

    run_unit_tests(path="", ai=False, ci=False)
