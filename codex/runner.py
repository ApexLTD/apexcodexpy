from codex.infra.console import make_output_resilient
from codex.infra.typer import root_cli, testing_cli


def cli() -> None:
    make_output_resilient()

    root_cli.add_typer(testing_cli, name="test", short_help="Run tests.")

    root_cli()


if __name__ == "__main__":
    cli()
