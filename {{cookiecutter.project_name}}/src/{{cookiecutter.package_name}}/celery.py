import os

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
