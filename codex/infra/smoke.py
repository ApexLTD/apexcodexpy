from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from http import HTTPStatus
from http.client import HTTPException
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from codex.infra.program import (
    BoundedProgram,
    Command,
    Executable,
    ExternalProgram,
    LazyExecutable,
)
from codex.infra.result import ProgramResult

if TYPE_CHECKING:
    from collections.abc import Callable

PORT = 8000
URL = f"http://127.0.0.1:{PORT}/openapi.json"
SETTINGS = Path(".github") / "smoke.env"
LOG_LINES = 50


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        _ = args, kwargs


# No proxy and no redirects: only the container's own answer counts.
_OPENER = build_opener(ProxyHandler({}), _NoRedirect)


def http_status(url: str = URL, *, timeout: float = 2) -> int:
    """Status code of a GET; raises `OSError` or `HTTPException` without one."""
    try:
        with _OPENER.open(url, timeout=timeout) as response:
            return int(response.status)
    except HTTPError as error:
        error.close()

        return error.code


def _execute(command: Command) -> ProgramResult:
    return ExternalProgram(command).execute()


def _container_name() -> str:
    return f"codex-smoke-{uuid.uuid4().hex[:12]}"


class SmokeFailedError(RuntimeError):
    pass


@dataclass(frozen=True, kw_only=True)
class SmokeTest:
    """Starts an image and waits until it serves its OpenAPI document.

    The image runs with its own command. A project that needs settings to start
    keeps fake values in `.github/smoke.env`.
    """

    image: str
    target: Path

    patience: float = 60
    container: str = field(default_factory=_container_name)

    docker: Callable[[Command], ProgramResult] = _execute
    status: Callable[[], int] = http_status
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep

    def program(self) -> Executable:
        return (
            BoundedProgram()
            .attach(LazyExecutable(self._check, name="Smoke"))
            .teardown(LazyExecutable(self._remove, name="Cleanup"))
        )

    def _check(self) -> ProgramResult:
        result = ProgramResult(name="Smoke")

        try:
            seconds = self._seconds_to_answer()
        except SmokeFailedError as error:
            reason = str(error)
        except Exception as error:  # the logs are needed either way
            reason = f"unexpected {type(error).__name__}: {error}"
        else:
            return result.success(
                message=f"{self.image} answered after {seconds:.0f} s.\n"
            )

        return ProgramResult(
            name=result.name,
            stdout=self._logs(),
            stderr=f"Smoke test of {self.image} failed: {_one_line(reason)}\n",
            exit_code=1,
        )

    def _seconds_to_answer(self) -> float:
        started = self.clock()
        self._start()
        last = "none"

        while True:
            self._ensure_running()

            try:
                status = self.status()
            except (OSError, HTTPException) as error:
                last = f"{type(error).__name__}: {error}"
            else:
                if status == HTTPStatus.OK:
                    seconds = self.clock() - started
                    self._ensure_running(after="it answered 200, but ")

                    return seconds

                last = f"HTTP {status}"

            if self.clock() - started >= self.patience:
                raise SmokeFailedError(
                    f"no 200 from {URL} within {self.patience:.0f} s "
                    f"(last answer: {last})"
                )

            self.sleep(1)

    def _start(self) -> None:
        settings = self.target / SETTINGS
        command = (
            Command("docker run")
            .flag(detach=True)
            .with_a(name=self.container)
            .with_a(publish=f"127.0.0.1:{PORT}:{PORT}")
        )

        if settings.is_file():
            command.append("--env-file").append(settings)

        started = self.docker(command.append(self.image))

        if started.exit_code:
            raise SmokeFailedError(f"docker run failed: {started.stderr}")

    def _ensure_running(self, *, after: str = "") -> None:
        inspected = self.docker(
            Command("docker inspect")
            .with_a(format="{{.State.Running}},{{.RestartCount}},{{.State.ExitCode}}")
            .append(self.container)
        )

        if inspected.exit_code:
            raise SmokeFailedError(f"{after}docker inspect failed: {inspected.stderr}")

        running, restarts, code = inspected.stdout.strip().split(",")

        if restarts != "0":
            raise SmokeFailedError(f"{after}the container restarted {restarts} time(s)")

        if running != "true":
            raise SmokeFailedError(
                f"{after}the container stopped with exit code {code}"
            )

    def _logs(self) -> str:
        logs = self.docker(
            Command("docker logs").with_a(tail=LOG_LINES).append(self.container)
        )

        if logs.exit_code:
            return f"No container logs: {_one_line(logs.stderr)}\n"

        # The container's stderr arrives on the stderr of `docker logs`.
        streams = (stream.rstrip("\n") for stream in (logs.stdout, logs.stderr))
        text = "\n".join(stream for stream in streams if stream)

        return f"Last {LOG_LINES} log lines of the container:\n{text}\n"

    def _remove(self) -> ProgramResult:
        removed = self.docker(
            Command("docker rm").flag(force=True).append(self.container)
        )
        result = ProgramResult(name="Cleanup")

        # `docker run` can fail before there is anything to remove.
        if removed.exit_code and "No such container" not in removed.stderr:
            return result.fail(
                message=f"Could not remove {self.container}: {removed.stderr}"
            )

        return result


def _one_line(text: str) -> str:
    return " ".join(text.split())
