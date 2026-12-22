from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from codex.infra.settings import ProjectSettings
from codex.infra.tools import Version
from codex.infra.yamler import Yamler

from .base import YamlWorkflow
from .ci import CiJob

DEPLOY = "needs.build.outputs.deploy == 'true'"

# Changed files that never end up in the image. Anything else, including the
# lock, `pyproject.toml` and this workflow itself, is a change worth deploying.
NOT_IN_THE_IMAGE = (
    r"^(tests/|docs/|LICENSE$|\.gitignore$"
    r"|\.github/(workflows/(check_code|package)\.yml|dependabot\.yml)$)|\.md$"
)

DETECT_IMAGE_CHANGES = Yamler.literal(
    "deploy=true",
    'if git fetch --no-tags --depth=1 origin "$BEFORE" 2>/dev/null; then',
    '  files=$(git diff --name-only "$BEFORE" "$SHA")',
    f'  if [ -n "$files" ] && ! echo "$files" | grep -qvE \'{NOT_IN_THE_IMAGE}\'; then',
    "    deploy=false",
    "  fi",
    "fi",
    'echo "deploy=$deploy" >> "$GITHUB_OUTPUT"',
)


@dataclass(frozen=True, kw_only=True)
class BuildCodeWorkflow(YamlWorkflow):
    name: str = "BuildCode"
    path: Path = Path(".github") / "workflows" / "build_code.yml"

    @property
    def standards(self) -> Yamler:
        return self.standards_at(Path())

    def standards_at(self, target: Path) -> Yamler:
        workflow = Yamler.read(target / self.path).as_mapping()
        workflow["name"] = "Build Python Application"
        workflow["on"] = {"push": {"branches": ["main"]}}
        workflow["permissions"] = {"contents": "read", "packages": "write"}
        workflow["jobs"] = workflow.get("jobs", {})
        build = (
            CiJob(name="build")
            .with_step(
                Yamler.parse(
                    {
                        "name": "Setup Environment",
                        "uses": "ApexLTD/apexcodexpy/setup@main",
                        "with": {
                            "python": Version.of_python(),
                        },
                    }
                )
            )
            .with_step(
                Yamler.parse(
                    {
                        "name": "Detect image changes",
                        "id": "changes",
                        "env": {
                            "BEFORE": "${{ github.event.before }}",
                            "SHA": "${{ github.sha }}",
                        },
                        "run": DETECT_IMAGE_CHANGES,
                    }
                )
            )
            .output("deploy", "${{ steps.changes.outputs.deploy }}")
            .run(
                step="Build Docker image",
                command=Yamler.folded(
                    lines=[
                        "codex build",
                        "  --tag ${{ github.event.repository.name }}:latest",
                    ]
                ),
            )
        )

        if ProjectSettings(target).smoke:
            build.run(
                step="Check Docker image",
                command=Yamler.folded(
                    lines=[
                        "codex smoke",
                        "  --tag ${{ github.event.repository.name }}:latest",
                    ]
                ),
            )

        workflow["jobs"]["build"] = (
            build.with_step(
                Yamler.parse(
                    {
                        "name": "Push Docker image",
                        "if": "steps.changes.outputs.deploy == 'true'",
                        "run": Yamler.folded(
                            lines=[
                                "codex push",
                                "  --tag ${{ github.event.repository.name }}:latest",
                                "  --token ${{ secrets.GITHUB_TOKEN }}",
                                "  --actor ${{ github.actor }}",
                                "  --organization ${{ github.repository_owner }}",
                            ],
                        ),
                    }
                )
            )
            .yamlify()
            .as_mapping()
        )

        for name, job in workflow["jobs"].items():
            if name != "build" and "build" in _needs_of(job):
                workflow["jobs"][name] = _deployed_when_changed(job)

        return Yamler.parse(workflow)


def _needs_of(job: Any) -> list[str]:
    needs = job.get("needs", []) if isinstance(job, dict) else []

    return [needs] if isinstance(needs, str) else list(needs)


def _deployed_when_changed(job: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in job.items():
        if key != "if":
            result[key] = value
        if key == "needs":
            result["if"] = DEPLOY

    return result
