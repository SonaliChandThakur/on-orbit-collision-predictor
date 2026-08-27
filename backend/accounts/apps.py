from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
    verbose_name = "Accounts and access control"

    def ready(self):
        # Registers the post_save hook that provisions a Profile for every user.
        from . import signals  # noqa: F401
