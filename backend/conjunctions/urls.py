from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import CdmCreateView, CdmViewSet, DashboardView, PredictionViewSet, ReportViewSet

router = DefaultRouter()
router.register("cdms", CdmViewSet, basename="cdm")
router.register("predictions", PredictionViewSet, basename="prediction")
router.register("reports", ReportViewSet, basename="report")

urlpatterns = [
    # Declared before the router so it wins over the viewset's detail route,
    # which would otherwise try to resolve "create" as a primary key.
    path("cdms/create/", CdmCreateView.as_view(), name="cdm-create"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("", include(router.urls)),
]
