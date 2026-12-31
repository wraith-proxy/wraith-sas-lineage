"""Flask web UI for lineage exploration: sparse by design.

Six views backed by flat SQL queries. No heavy JS framework.
Markdown and mermaid diagrams rendered server-side.
"""

from __future__ import annotations

import os
from pathlib import Path

import click
from flask import Flask, g, render_template_string

from sas_lineage.web_ui.db import get_connection
from sas_lineage.web_ui.views.flags import flags_bp
from sas_lineage.web_ui.views.lineage import lineage_bp
from sas_lineage.web_ui.views.provenance import provenance_bp

_INDEX = """
<!doctype html><html><head><title>SAS Lineage Explorer</title></head><body>
<h1>SAS Lineage Explorer</h1>
<p>Trace column provenance across your SAS estate.</p>
<ul>
  <li><a href="/provenance">Column Provenance</a> &ndash; upstream chain</li>
  <li><a href="/lineage">Reverse Lineage</a> &ndash; downstream to MARTs</li>
  <li><a href="/flags">Flag Dashboard</a> &ndash; unresolved references</li>
</ul>
</body></html>
"""


def create_app(db_path: Path | None = None) -> Flask:
    """Create the Flask app with its database and routes.

    The database path comes from db_path, else the DB_PATH env var, else
    lineage.db.

    Args:
        db_path: Path to the lineage database. Overrides the DB_PATH env var
            when given.

    Returns:
        The configured Flask application.
    """
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or Path(
        os.environ.get("DB_PATH", "lineage.db")
    )

    @app.before_request
    def open_db() -> None:
        """Open a database connection for the current request.

        The connection is stored on the request context g so views can use it.
        """
        g.db = get_connection(app.config["DB_PATH"])

    @app.teardown_appcontext
    def close_db(exc: BaseException | None) -> None:
        """Close the request's database connection, if one is open.

        Args:
            exc: Error that ended the app context, or None when none did. Not
                used.
        """
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.route("/")
    def index() -> str:
        """Render the lineage explorer's landing page.

        Returns:
            The rendered HTML of the index page.
        """
        return render_template_string(_INDEX)

    app.register_blueprint(provenance_bp)
    app.register_blueprint(lineage_bp)
    app.register_blueprint(flags_bp)

    return app


@click.command()
@click.option(
    "--db",
    default=None,
    type=click.Path(path_type=Path),
    help="Path to lineage.db (default: DB_PATH env or ./lineage.db).",
)
@click.option(
    "--port",
    default=None,
    type=int,
    help="Port to serve on (default: FLASK_PORT env or 5000).",
)
def main(db: Path | None, port: int | None) -> None:
    """Serve the lineage explorer web UI.

    \f

    Args:
        db: Path to lineage.db. Falls back to the DB_PATH env var, then
            ./lineage.db.
        port: Port to serve on. Falls back to the FLASK_PORT env var, then
            5000.
    """  # noqa: D301
    port = port or int(os.environ.get("FLASK_PORT", 5000))
    create_app(db).run(port=port)
