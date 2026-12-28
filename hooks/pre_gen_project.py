import keyword
import re
import sys

EMAIL_REGEX = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
STDLIB = getattr(sys, "stdlib_module_names", frozenset())


def validate_context(context: dict) -> None:
    errors = []

    project_name = context["project_name"].strip()
    package_name = context["package_name"].strip()
    project_description = context["project_description"].strip()
    author_name = context["author_name"].strip()
    author_email = context["author_email"].strip()
    add_celery = context["add_celery"].strip().lower()

    if not project_name:
        errors.append("project_name cannot be empty.")

    if not package_name.isidentifier() or package_name != package_name.lower():
        errors.append(
            f"package_name '{package_name}' must be a lowercase Python identifier."
        )
    elif keyword.iskeyword(package_name) or package_name in STDLIB:
        errors.append(
            f"package_name '{package_name}' cannot be a Python keyword or stdlib module."
        )

    if not project_description:
        errors.append("project_description cannot be empty.")

    if not author_name:
        errors.append("author_name cannot be empty.")

    if not re.match(EMAIL_REGEX, author_email):
        errors.append(f"author_email '{author_email}' is not a valid email address.")

    if add_celery not in {"true", "false"}:
        errors.append(
            f"add_celery '{context['add_celery']}' must be a boolean ('true' or 'false')."
        )

    if errors:
        formatted_errors = "\n".join(f"ERROR: {err}" for err in errors)
        sys.exit(formatted_errors)


if __name__ == "__main__":
    CONTEXT = {
        "project_name": "{{ cookiecutter.project_name }}",
        "package_name": "{{ cookiecutter.package_name }}",
        "project_description": "{{ cookiecutter.project_description }}",
        "author_name": "{{ cookiecutter.author_name }}",
        "author_email": "{{ cookiecutter.author_email }}",
        "add_celery": "{{ cookiecutter.add_celery }}",
    }
    validate_context(CONTEXT)
