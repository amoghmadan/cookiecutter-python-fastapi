# Cookiecutter FastAPI

Use this template to create a FastAPI Python project.

## Prerequisites

- You just need `Git`, `Python` >= 3.14 and `uv`.

## Set-up?

- Set-up base.
  ```bash
  uvx cookiecutter https://github.com/amoghmadan/cookiecutter-python-fastapi.git
  ```
- Follow the prompts to customize your project.
  ```
  [1/6] project_name (app-api): play-api
  [2/6] package_name (app): play
  [3/6] project_description (Example application): Play with cookie cutter.
  [4/6] author_name (Your Name): Your Name
  [5/6] author_email (your@email.com): your@email.com
  [6/6] add_celery [y/n] (n): n
  ```

## How to run?

- Run the server.
  ```bash
  uv run python -m {{package_name}} runserver
  ```
- Load JSON data (fixtures) into your models.
  ```bash
  uv run python -m {{package_name}} loaddata <file>.json
  ```
- Dump your models as JSON fixtures.
  ```bash
  uv run python -m {{package_name}} dumpdata [model ...]
  ```
- Run the python shell (with application context).
  ```bash
  uv run python -m {{package_name}} shell
  ```
