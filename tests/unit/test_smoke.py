from __future__ import annotations

from email.message import Message
from http.client import IncompleteRead, RemoteDisconnected
from typing import TYPE_CHECKING, Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler

import pytest

from codex.infra import smoke
from codex.infra.result import ProgramResult
from codex.infra.service import CodexTools
from codex.infra.smoke import SmokeTest, http_status

if TYPE_CHECKING:
    from pathlib import Path

    from codex.infra.program import Command

RUNNING = "true,0,0\n"
STOPPED = "false,0,3\n"
RESTARTED = "true,1,0\n"


class FakeDocker:
    def __init__(
        self,
        states: tuple[str, ...] = (RUNNING,),
        *,
        fails: tuple[str, ...] = (),
        stderr: str = "boom\n",
    ) -> None:
        self.states = list(states)
        self.fails = fails
        self.stderr = stderr
        self.commands: list[list[str]] = []

    def __call__(self, command: Command) -> ProgramResult:
        arguments = list(command)
        self.commands.append(arguments)
        verb = arguments[1]

        if verb in self.fails:
            return ProgramResult(name=verb, stderr=self.stderr, exit_code=1)

        if verb == "inspect":
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]

            return ProgramResult(name=verb, stdout=state)

        if verb == "logs":
            return ProgramResult(name=verb, stdout="on out\n", stderr="on err\n")

        return ProgramResult(name=verb, stdout="0123abc\n")

    @property
    def verbs(self) -> list[str]:
        return [command[1] for command in self.commands]


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeServer:
    """Gives each answer once and then repeats the last one."""

    def __init__(self, *answers: int | BaseException) -> None:
        self.answers = list(answers)
        self.asked = 0

    def __call__(self) -> int:
        self.asked += 1
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

        if isinstance(answer, BaseException):
            raise answer

        return answer


class Outcome:
    def __init__(
        self,
        folder: Path,
        docker: FakeDocker,
        server: FakeServer,
        clock: FakeClock | None = None,
    ) -> None:
        clock = clock or FakeClock()
        result: Any = (
            SmokeTest(
                image="my-project:latest",
                target=folder,
                container="codex-smoke-test",
                docker=docker,
                status=server,
                clock=clock,
                sleep=clock.sleep,
            )
            .program()
            .execute()
        )
        check = result.results[1].results[0]
        cleanup = result.results[2].results[0]

        self.exit_code: int = result.exit()
        self.logs: str = check.stdout
        self.reason: str = check.stderr
        self.cleanup: ProgramResult = cleanup


def test_should_pass_when_the_image_answers(tmp_path: Path) -> None:
    docker = FakeDocker()
    server = FakeServer(ConnectionResetError(), 503, 200)

    outcome = Outcome(tmp_path, docker, server)

    assert outcome.exit_code == 0
    assert outcome.logs == "my-project:latest answered after 2 s.\n"
    assert "logs" not in docker.verbs
    assert docker.verbs[-1] == "rm"
    assert docker.commands[-1] == ["docker", "rm", "--force", "codex-smoke-test"]


def test_should_start_the_image_with_its_own_command(tmp_path: Path) -> None:
    docker = FakeDocker()

    Outcome(tmp_path, docker, FakeServer(200))

    assert docker.commands[0] == [
        "docker",
        "run",
        "--detach",
        "--name=codex-smoke-test",
        "--publish=127.0.0.1:8000:8000",
        "my-project:latest",
    ]


def test_should_pass_the_settings_file_when_the_project_has_one(
    tmp_path: Path,
) -> None:
    project = tmp_path / "my project"
    (project / ".github").mkdir(parents=True)
    (project / ".github" / "smoke.env").write_text("KEY=fake\n", encoding="utf-8")
    docker = FakeDocker()

    Outcome(project, docker, FakeServer(200))

    assert docker.commands[0][-3:] == [
        "--env-file",
        str(project / ".github" / "smoke.env"),
        "my-project:latest",
    ]


def test_should_look_the_settings_file_up_when_it_runs(tmp_path: Path) -> None:
    docker = FakeDocker()
    program = SmokeTest(
        image="a", target=tmp_path, docker=docker, status=FakeServer(200)
    ).program()
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "smoke.env").write_text("", encoding="utf-8")

    program.execute()

    assert "--env-file" in docker.commands[0]


def test_should_fail_at_once_when_the_container_crashes(tmp_path: Path) -> None:
    docker = FakeDocker((STOPPED,))
    server = FakeServer(200)
    clock = FakeClock()

    outcome = Outcome(tmp_path, docker, server, clock)

    assert outcome.exit_code == 1
    assert "stopped with exit code 3" in outcome.reason
    assert server.asked == 0
    assert clock.now == 100
    assert docker.verbs == ["run", "inspect", "logs", "rm"]


@pytest.mark.parametrize(
    ("answer", "seen"),
    [
        (ConnectionRefusedError("refused"), "ConnectionRefusedError: refused"),
        (ConnectionResetError("reset"), "ConnectionResetError: reset"),
        (RemoteDisconnected("closed"), "RemoteDisconnected: closed"),
        (URLError("unreachable"), "unreachable"),
        (TimeoutError("timed out"), "TimeoutError: timed out"),
        (IncompleteRead(b""), "IncompleteRead"),
        (500, "HTTP 500"),
        (404, "HTTP 404"),
        (204, "HTTP 204"),
    ],
)
def test_should_keep_asking_until_the_time_is_up(
    tmp_path: Path, answer: int | BaseException, seen: str
) -> None:
    docker = FakeDocker()
    server = FakeServer(answer)
    clock = FakeClock()

    outcome = Outcome(tmp_path, docker, server, clock)

    assert outcome.exit_code == 1
    assert "within 60 s (last answer: " in outcome.reason
    assert seen in outcome.reason
    assert clock.now == 160
    assert server.asked == 61
    assert docker.verbs[-2:] == ["logs", "rm"]


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (STOPPED, "it answered 200, but the container stopped with exit code 3"),
        (RESTARTED, "it answered 200, but the container restarted 1 time(s)"),
    ],
)
def test_should_fail_when_the_container_dies_right_after_answering(
    tmp_path: Path, state: str, reason: str
) -> None:
    docker = FakeDocker((RUNNING, state))

    outcome = Outcome(tmp_path, docker, FakeServer(200))

    assert outcome.exit_code == 1
    assert reason in outcome.reason
    assert docker.verbs[-1] == "rm"


def test_should_stop_at_once_when_the_container_restarted(tmp_path: Path) -> None:
    server = FakeServer(500)

    outcome = Outcome(tmp_path, FakeDocker((RUNNING, RESTARTED)), server)

    assert "restarted 1 time(s)" in outcome.reason
    assert server.asked == 1


def test_should_show_both_log_streams_when_it_fails(tmp_path: Path) -> None:
    docker = FakeDocker((STOPPED,))

    outcome = Outcome(tmp_path, docker, FakeServer(200))

    assert outcome.logs == "Last 50 log lines of the container:\non out\non err\n"
    assert docker.commands[-2] == ["docker", "logs", "--tail=50", "codex-smoke-test"]


def test_should_clean_up_and_report_when_docker_run_fails(tmp_path: Path) -> None:
    docker = FakeDocker(fails=("run",), stderr="port is\nalready allocated\n")

    outcome = Outcome(tmp_path, docker, FakeServer(200))

    assert outcome.exit_code == 1
    assert outcome.reason == (
        "Smoke test of my-project:latest failed: "
        "docker run failed: port is already allocated\n"
    )
    assert docker.verbs == ["run", "logs", "rm"]
    assert "on err" in outcome.logs


def test_should_say_so_when_there_are_no_logs(tmp_path: Path) -> None:
    docker = FakeDocker(fails=("run", "logs", "rm"), stderr="No such container: x\n")

    outcome = Outcome(tmp_path, docker, FakeServer(200))

    assert outcome.logs == "No container logs: No such container: x\n"
    assert outcome.cleanup.exit_code == 0


def test_should_clean_up_after_an_unexpected_error(tmp_path: Path) -> None:
    docker = FakeDocker()

    outcome = Outcome(tmp_path, docker, FakeServer(RuntimeError("surprise")))

    assert outcome.exit_code == 1
    assert "unexpected RuntimeError: surprise" in outcome.reason
    assert docker.verbs[-2:] == ["logs", "rm"]


def test_should_remove_the_container_when_interrupted(tmp_path: Path) -> None:
    docker = FakeDocker()

    with pytest.raises(KeyboardInterrupt):
        Outcome(tmp_path, docker, FakeServer(KeyboardInterrupt()))

    assert docker.verbs[-1] == "rm"


def test_should_report_a_failed_removal_next_to_the_real_failure(
    tmp_path: Path,
) -> None:
    docker = FakeDocker((STOPPED,), fails=("rm",))

    outcome = Outcome(tmp_path, docker, FakeServer(200))

    assert outcome.exit_code == 1
    assert "stopped with exit code 3" in outcome.reason
    assert outcome.cleanup.stderr == "Could not remove codex-smoke-test: boom\n"


def test_should_use_a_new_container_name_every_time(tmp_path: Path) -> None:
    first = SmokeTest(image="a", target=tmp_path)
    second = SmokeTest(image="a", target=tmp_path)

    assert first.container.startswith("codex-smoke-")
    assert first.container != second.container


def test_building_the_program_does_not_run_anything(tmp_path: Path) -> None:
    docker = FakeDocker()

    SmokeTest(image="a", target=tmp_path, docker=docker).program()

    assert docker.commands == []


def test_codex_smoke_uses_the_lower_cased_tag_of_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    images: list[str] = []

    def record(self: SmokeTest) -> None:
        images.append(self.image)

    monkeypatch.setattr(SmokeTest, "program", record)

    CodexTools(tmp_path).smoke("My-Project:latest")

    assert images == ["my-project:latest"]


@pytest.mark.parametrize("code", [302, 404, 500])
def test_http_status_returns_the_code_of_an_error_answer(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    def answer(url: str, timeout: float) -> None:
        raise HTTPError(url, code, f"after {timeout}", Message(), None)

    monkeypatch.setattr(smoke._OPENER, "open", answer)  # noqa: SLF001

    status = http_status()

    assert status == code


def test_http_status_uses_no_proxy_and_follows_no_redirect() -> None:
    handlers: list[Any] = smoke._OPENER.handlers  # type: ignore[attr-defined]  # noqa: SLF001
    redirect: Any = smoke._NoRedirect()  # noqa: SLF001

    followed = redirect.redirect_request("request", "fp", 302, "Found", {}, "/x")

    assert followed is None
    assert not [h for h in handlers if isinstance(h, ProxyHandler) and h.proxies]  # type: ignore[attr-defined]
