import shutil
import subprocess
from ast import literal_eval
from pathlib import Path


def clear_celery_setup(package_dir: Path) -> None:
    # 1. Remove celery.py
    (package_dir / "celery.py").unlink(missing_ok=True)
    # 2. Remove tasks/ package
    shutil.rmtree(package_dir / "tasks", ignore_errors=True)


def run_post_setup_commands() -> None:
    commands = [
        ["uv", "sync"],
        ["uv", "run", "ruff", "format", "src", "test"],
        ["git", "init", "-b", "main"],
        ["git", "add", "."],
        ["git", "commit", "-m", "Initial commit"],
    ]
    for cmd in commands:
        subprocess.run(cmd, check=True)


def generate_dotenv() -> None:
    env_example = Path(".env.example")
    if env_example.exists():
        Path(".env").write_bytes(env_example.read_bytes())


def main() -> None:
    add_celery = literal_eval("{{ cookiecutter.add_celery }}")
    package_name = "{{ cookiecutter.package_name }}"
    package_dir = Path("src") / package_name

    if not add_celery:
        clear_celery_setup(package_dir)

    run_post_setup_commands()
    generate_dotenv()


if __name__ == "__main__":
    main()
