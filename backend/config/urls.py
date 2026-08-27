"""Root URL configuration.

The ``/api/`` prefix is assembled here from each app's own urlconf. Ordering
matters: ``monitoring`` is included before ``conjunctions`` so its explicit
``admin/metrics/`` path is matched before the accounts admin router could
interpret ``metrics`` as a resource id.
"""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

api_urlpatterns = [
    path("", include("monitoring.urls")),
    path("", include("accounts.urls")),
    path("", include("conjunctions.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api_urlpatterns)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
