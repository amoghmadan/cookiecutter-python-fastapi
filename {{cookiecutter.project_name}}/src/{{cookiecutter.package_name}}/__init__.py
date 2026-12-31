from {{cookiecutter.package_name}}.__version__ import __version__
{%- if cookiecutter.add_celery %}
from {{cookiecutter.package_name}}.celery import app as celery_app
{%- endif %}

__all__ = [
    "__version__",
    {%- if cookiecutter.add_celery %}
    "celery_app",
    {%- endif %}
]
