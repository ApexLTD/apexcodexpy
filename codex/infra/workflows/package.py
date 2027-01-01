from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from codex.infra.tools import Version
from codex.infra.yamler import Yamler

from .base import YamlWorkflow
from .validate import CheckCodeWorkflow


@dataclass(frozen=True, kw_only=True)
class PackageWorkflow(YamlWorkflow):
    """Publish a library to PyPI when a GitHub Release `vX.Y.Z` is published.

    The pull request checks run first. Only the last job may ask for a PyPI
    identity, and it runs nothing of the project: it uploads what was built.
    """

    name: str = "Package"
    path: Path = Path(".github") / "workflows" / "package.yml"

    TAG_CHECK = (
        'VERSION="${TAG#v}"',
        'if ! [[ "$VERSION" =~ ^[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then',
        "  echo \"Release tag '$TAG' is not a valid version (expected vX.Y.Z).\" >&2",
        "  exit 1",
        "fi",
    )
    MAIN_CHECK = (
        "if ! git merge-base --is-ancestor HEAD origin/main; then",
        "  echo \"Release tag '$TAG' is not on main.\" >&2",
        "  exit 1",
        "fi",
    )

    @property
    def standards(self) -> Yamler:
        checks = CheckCodeWorkflow().standards.as_mapping()["jobs"]
        tag = {"TAG": "${{ github.event.release.tag_name }}"}

        return Yamler.parse(
            {
                "name": "Package and submit to PyPI",
                "on": {"release": {"types": ["published"]}},
                "permissions": {"contents": "read"},
                "jobs": {
                    **checks,
                    "build": {
                        "runs-on": "ubuntu-latest",
                        "needs": list(checks),
                        "steps": [
                            {
                                "name": "Checkout release tag",
                                "uses": "actions/checkout@v7",
                                "with": {
                                    "ref": "${{ github.event.release.tag_name }}",
                                    "fetch-depth": 0,
                                },
                            },
                            {
                                "name": "Check that the release is on main",
                                "env": dict(tag),
                                "run": Yamler.literal(*self.MAIN_CHECK),
                            },
                            *self._install_uv(),
                            {
                                "name": "Set version from release tag",
                                "env": dict(tag),
                                "run": Yamler.literal(
                                    *self.TAG_CHECK, 'uv version --frozen "$VERSION"'
                                ),
                            },
                            {"name": "Build package", "run": "uv build"},
                            {
                                "name": "Upload package",
                                "uses": "actions/upload-artifact@v7",
                                "with": {"name": "dist", "path": "dist/"},
                            },
                        ],
                    },
                    "publish": {
                        "runs-on": "ubuntu-latest",
                        "needs": ["build"],
                        "environment": "pypi",
                        "permissions": {"id-token": "write"},
                        "steps": [
                            *self._install_uv(),
                            {
                                "name": "Download package",
                                "uses": "actions/download-artifact@v8",
                                "with": {"name": "dist", "path": "dist"},
                            },
                            {
                                "name": "Publish package",
                                "run": "uv publish --trusted-publishing always",
                            },
                        ],
                    },
                },
            }
        )

    def _install_uv(self) -> list[dict[str, object]]:
        return [
            {
                "name": "Set up Python",
                "uses": "actions/setup-python@v6",
                "with": {"python-version": Version.of_python()},
            },
            {"name": "Install uv", "run": "python -m pip install uv==0.14.0"},
        ]
