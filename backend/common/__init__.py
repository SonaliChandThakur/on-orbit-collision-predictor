"""Cross-cutting web concerns shared by every app: pagination, error shaping,
request instrumentation, and role-based permissions.

Deliberately not a Django app - it defines no models, so it needs no app config
and no entry in ``INSTALLED_APPS``.
"""
