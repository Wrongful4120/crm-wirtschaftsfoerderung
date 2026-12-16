from django.apps import AppConfig


class KonfigurationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "konfiguration"
    verbose_name = "Einstellungen"

    def ready(self):
        from . import signals  # noqa: F401
