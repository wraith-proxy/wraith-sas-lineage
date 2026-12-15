import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_pages_build import build_published_viewer_data

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="session")
def built_site(tmp_path_factory) -> Path:
    """Zensical build plus the bus viewer data, as pages.yml publishes it."""
    work = tmp_path_factory.mktemp("pages")
    data = build_published_viewer_data(work / "data")
    # Zensical has no --site-dir and builds only inside its project root,
    # so build a copy of the project rather than write into the checkout.
    project = work / "project"
    shutil.copytree(ROOT / "docs", project / "docs")
    for name in ("mkdocs.yml", "README.md"):
        shutil.copy(ROOT / name, project / name)
    subprocess.run(
        [Path(sys.executable).parent / "zensical", "build"],
        cwd=project,
        check=True,
        capture_output=True,
    )
    site = project / "site"
    (site / "viewer" / "data").mkdir(exist_ok=True)
    shutil.copy(data, site / "viewer" / "data" / "viewer-data.json")
    return site
