from {{cookiecutter.package_name}}.__version__ import __version__
{%- if cookiecutter.add_celery in [true, "true", "True", "yes", "1"] %}
from {{cookiecutter.package_name}}.celery import app as celery_app
{%- endif %}

__all__ = [
    "__version__",
    {%- if cookiecutter.add_celery in [true, "true", "True", "yes", "1"] %}
    "celery_app",
    {%- endif %}
]
