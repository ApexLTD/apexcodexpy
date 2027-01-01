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

    TAG_CHECK = (
        'VERSION="${TAG#v}"',
        'if ! [[ "$VERSION" =~ ^[0-9]+\\.[0-9]+\\.[0-9]+$ ]]; then',
        "  echo \"Release tag '$TAG' is not a valid version (expected vX.Y.Z).\" >&2",
        "  exit 1",
        "fi",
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
                                "name": "Install uv",
                                "run": "python -m pip install uv==0.14.0",
                            },
                            {
                                "name": "Set version from release tag",
                                "env": {"TAG": "${{ github.event.release.tag_name }}"},
                                "run": Yamler.literal(
                                    *self.TAG_CHECK, 'uv version --frozen "$VERSION"'
                                ),
                            },
                            {"name": "Build package", "run": "uv build"},
                            {
                                "name": "Publish package",
                                "env": {"UV_PUBLISH_TOKEN": "${{ secrets.PYPI_KEY }}"},
                                "run": "uv publish",
                            },
                        ],
                    }
                },
            }
        )
