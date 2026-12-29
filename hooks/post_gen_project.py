import subprocess
from pathlib import Path

celery_content = """import os

from celery import Celery

# Set the default FastAPI settings module for the 'celery' program.
os.environ.setdefault(
    "FASTAPI_SETTINGS_MODULE", "{package_name}.settings"
)

app = Celery("{package_name}")

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
# - namespace='celery' means all celery-related configuration keys
#   should have a `celery_` prefix.
app.config_from_object(
    "{package_name}.conf:settings", namespace="celery"
)

# Load task modules from tasks.
app.autodiscover_tasks(["{package_name}"])
"""


def create_celery_setup(package_dir: Path, package_name: str) -> None:
    # 1. Create celery.py
    celery_file = package_dir / "celery.py"
    celery_file.write_text(
        celery_content.format(package_name=package_name), encoding="utf-8"
    )

    # 2. Create tasks/ package
    tasks_dir = package_dir / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)

    init_file = tasks_dir / "__init__.py"
    init_file.write_text("", encoding="utf-8")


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


def main() -> None:
    add_celery = "{{ cookiecutter.add_celery }}" == "True"
    package_name = "{{ cookiecutter.package_name }}"
    package_dir = Path("src") / package_name

    if add_celery:
        create_celery_setup(package_dir, package_name)

    run_post_setup_commands()
    
    env_example = Path(".env.example")
    if env_example.exists():
        Path(".env").write_bytes(env_example.read_bytes())


if __name__ == "__main__":
    main()
