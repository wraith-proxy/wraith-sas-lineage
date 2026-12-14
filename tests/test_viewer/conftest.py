import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_pages_build import build_published_viewer_data

ROOT = Path(__file__).parents[2]


@pytest.fixture(scope="session")
def built_site(tmp_path_factory) -> Path:
    """mkdocs build plus the bus viewer data, as pages.yml publishes it."""
    work = tmp_path_factory.mktemp("pages")
    data = build_published_viewer_data(work / "data")
    site = work / "site"
    subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-q", "-d", str(site)],
        cwd=ROOT,
        check=True,
    )
    (site / "viewer" / "data").mkdir(exist_ok=True)
    shutil.copy(data, site / "viewer" / "data" / "viewer-data.json")
    return site
