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
        return self.standards_at(Path())

    def standards_at(self, target: Path) -> Yamler:
        tool = "Poetry"
        install = "python -m pip install --upgrade pip poetry"
        set_version = 'poetry version "$VERSION"'
        build = "poetry build"
        publish: dict[str, object] = {
            "run": (
                "poetry publish --username __token__ --password ${{ secrets.PYPI_KEY }}"
            )
        }

        if (target / "uv.lock").exists():
            tool = "uv"
            install = "python -m pip install uv==0.14.0"
            set_version = 'uv version --frozen "$VERSION"'
            build = "uv build"
            publish = {
                "env": {"UV_PUBLISH_TOKEN": "${{ secrets.PYPI_KEY }}"},
                "run": "uv publish",
            }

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
                                "name": f"Install {tool}",
                                "run": install,
                            },
                            {
                                "name": "Set version from release tag",
                                "env": {"TAG": "${{ github.event.release.tag_name }}"},
                                "run": Yamler.literal(*self.TAG_CHECK, set_version),
                            },
                            {"name": "Build package", "run": build},
                            {"name": "Publish package", **publish},
                        ],
                    }
                },
            }
        )
