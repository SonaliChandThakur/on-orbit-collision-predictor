from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from .views import (
    ActivityLogViewSet,
    AdminUserViewSet,
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    ProfileView,
    RegisterView,
)

#: Mounted by config.urls under /api/admin/.
admin_router = DefaultRouter()
admin_router.register("users", AdminUserViewSet, basename="admin-user")
admin_router.register("activity", ActivityLogViewSet, basename="admin-activity")

#: Mounted under /api/auth/.
auth_urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("verify/", TokenVerifyView.as_view(), name="token-verify"),
    path("me/", MeView.as_view(), name="me"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
]

urlpatterns = [
    path("auth/", include(auth_urlpatterns)),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("admin/", include(admin_router.urls)),
]
