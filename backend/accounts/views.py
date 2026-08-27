"""Authentication, profile management, and administrative user control."""

from __future__ import annotations

from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import CreateAPIView, RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from common.permissions import IsAdminRole

from .models import ActivityLog, Profile, User
from .serializers import (
    ActivityLogSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    ProfileSerializer,
    RegisterSerializer,
    RoleUpdateSerializer,
    UserAdminSerializer,
    UserSerializer,
)
from .services import log_activity


class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        log_activity(request, ActivityLog.Action.REGISTER, f"{user.email} registered")

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            email = (response.data.get("user") or {}).get("email", "")
            actor = User.objects.filter(email__iexact=email).first()
            # `request.user` is anonymous during login, so name the actor directly.
            request.user = actor or request.user
            log_activity(request, ActivityLog.Action.LOGIN, f"{email} signed in")
        return response


class LogoutView(APIView):
    """Blacklist a refresh token so it cannot be exchanged again."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.data.get("refresh")
        if not token:
            return Response(
                {"error": {"message": "A `refresh` token is required.", "status": 400}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            RefreshToken(token).blacklist()
        except TokenError:
            # An already-expired or already-blacklisted token means the caller is
            # signed out, which is the outcome they asked for.
            pass
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class ProfileView(RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        return profile


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "auth"

    @extend_schema(request=ChangePasswordSerializer, responses={200: None})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])

        return Response({"detail": "Password updated."})


class AdminUserViewSet(viewsets.ModelViewSet):
    """User administration: role assignment and activation."""

    serializer_class = UserAdminSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    search_fields = ("email", "username", "first_name", "last_name", "organization")
    ordering_fields = ("date_joined", "last_login", "email")
    ordering = ("-date_joined",)
    filterset_fields = ("role", "is_active")
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return User.objects.annotate(
            prediction_count=Count("predictions", distinct=True),
            report_count=Count("reports", distinct=True),
        )

    @extend_schema(request=RoleUpdateSerializer, responses={200: UserAdminSerializer})
    @action(detail=True, methods=["patch"], url_path="role")
    def set_role(self, request, pk=None):
        target = self.get_object()
        serializer = RoleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # An administrator must not be able to strand the console by removing
        # their own access.
        if target == request.user and (
            data.get("is_active") is False or data.get("role") not in (None, User.Role.ADMIN)
        ):
            return Response(
                {
                    "error": {
                        "message": "You cannot remove your own administrator access.",
                        "status": 400,
                    }
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        changes = {}
        if "role" in data and data["role"] != target.role:
            changes["role"] = {"from": target.role, "to": data["role"]}
            target.role = data["role"]
        if "is_active" in data and data["is_active"] != target.is_active:
            changes["is_active"] = {"from": target.is_active, "to": data["is_active"]}
            target.is_active = data["is_active"]

        if changes:
            target.save(update_fields=list({"role", "is_active"} & set(changes)))
            log_activity(
                request,
                ActivityLog.Action.ROLE_CHANGED
                if "role" in changes
                else ActivityLog.Action.USER_DEACTIVATED,
                f"Updated {target.email}",
                target_user=target.email,
                changes=changes,
            )

        return Response(UserAdminSerializer(self.get_queryset().get(pk=target.pk)).data)


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ActivityLogSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    filterset_fields = ("action", "actor")
    ordering = ("-created_at",)

    def get_queryset(self):
        return ActivityLog.objects.select_related("actor")
