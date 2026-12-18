from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from codex.infra.tools import Version
from codex.infra.yamler import Yamler

from .base import YamlWorkflow


@dataclass(frozen=True, kw_only=True)
class PackageWorkflow(YamlWorkflow):
    """Publish a library to PyPI when a GitHub Release `vX.Y.Z` is published."""

    name: str = "Package"
    path: Path = Path(".github") / "workflows" / "package.yml"

    VERSION_SCRIPT = (
        'VERSION="${TAG#v}"',
        'if ! [[ "$VERSION" =~ ^[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then',
        "  echo \"Release tag '$TAG' is not a valid version (expected vX.Y.Z).\" >&2",
        "  exit 1",
        "fi",
        'poetry version "$VERSION"',
    )

    @property
    def standards(self) -> Yamler:
        return Yamler.parse(
            {
                "name": "Package and submit to PyPI",
                "on": {"release": {"types": ["published"]}},
                "permissions": {"contents": "read"},
                "jobs": {
                    "publish": {
                        "runs-on": "ubuntu-latest",
                        "steps": [
                            {
                                "name": "Checkout release tag",
                                "uses": "actions/checkout@v7",
                                "with": {"ref": "${{ github.event.release.tag_name }}"},
                            },
                            {
                                "name": "Set up Python",
                                "uses": "actions/setup-python@v6",
                                "with": {"python-version": Version.of_python()},
                            },
                            {
                                "name": "Install Poetry",
                                "run": "python -m pip install --upgrade pip poetry",
                            },
                            {
                                "name": "Set version from release tag",
                                "env": {"TAG": "${{ github.event.release.tag_name }}"},
                                "run": Yamler.literal(*self.VERSION_SCRIPT),
                            },
                            {"name": "Build package", "run": "poetry build"},
                            {
                                "name": "Publish package",
                                "run": (
                                    "poetry publish --username __token__ "
                                    "--password ${{ secrets.PYPI_KEY }}"
                                ),
                            },
                        ],
                    }
                },
            }
        )
