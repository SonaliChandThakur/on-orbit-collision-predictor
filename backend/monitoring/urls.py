from django.urls import path

from .views import AdminMetricsView, HealthView, ModelInfoView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("model/", ModelInfoView.as_view(), name="model-info"),
    path("admin/metrics/", AdminMetricsView.as_view(), name="admin-metrics"),
]
