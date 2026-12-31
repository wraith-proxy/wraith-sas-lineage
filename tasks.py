import subprocess
import sys
from pathlib import Path


def setup() -> None:
    """Set up the development environment."""
    print("--- Ghost Stack: wraith-sas-lineage ---")

    env_file = Path(".env")
    if not env_file.exists():
        print("Creating default .env from .env.example...")
        example = Path(".env.example")
        env_file.write_text(
            example.read_text()
            if example.exists()
            else "# wraith-sas-lineage\n"
        )

    try:
        print("Syncing dependencies with uv...")
        subprocess.run(["uv", "sync", "--all-extras"], check=True)

        if Path(".git").is_dir():
            print("Installing pre-commit hooks...")
            subprocess.run(["uv", "run", "pre-commit", "install"], check=True)

        print("Setup complete. Run tasks via 'uv run poe <task>'")
    except subprocess.CalledProcessError as e:
        print(f"Setup failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    setup()
