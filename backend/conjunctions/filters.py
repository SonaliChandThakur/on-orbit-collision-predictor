"""Query filters for the list endpoints."""

from django_filters import rest_framework as filters

from .models import CollisionPrediction, ConjunctionDataMessage


class CdmFilter(filters.FilterSet):
    tca_after = filters.IsoDateTimeFilter(field_name="tca", lookup_expr="gte")
    tca_before = filters.IsoDateTimeFilter(field_name="tca", lookup_expr="lte")
    max_miss_distance_km = filters.NumberFilter(method="filter_max_miss_km")
    min_miss_distance_km = filters.NumberFilter(method="filter_min_miss_km")
    upcoming = filters.BooleanFilter(method="filter_upcoming")
    object_designator = filters.CharFilter(method="filter_object_designator")
    # These operate on the `latest_risk` annotation added by CdmViewSet, so a CDM
    # can be filtered by the outcome of its most recent assessment.
    risk_level = filters.CharFilter(method="filter_risk_level")
    actionable = filters.BooleanFilter(method="filter_actionable")
    assessed = filters.BooleanFilter(method="filter_assessed")

    class Meta:
        model = ConjunctionDataMessage
        fields = {
            "originator": ["exact", "icontains"],
            "sat1_object_type": ["exact"],
            "sat2_object_type": ["exact"],
            "source": ["exact"],
        }

    def filter_max_miss_km(self, queryset, name, value):
        return queryset.filter(miss_distance__lte=float(value) * 1_000.0)

    def filter_min_miss_km(self, queryset, name, value):
        return queryset.filter(miss_distance__gte=float(value) * 1_000.0)

    def filter_upcoming(self, queryset, name, value):
        from django.utils import timezone

        if value is None:
            return queryset
        lookup = "gte" if value else "lt"
        return queryset.filter(**{f"tca__{lookup}": timezone.now()})

    def filter_object_designator(self, queryset, name, value):
        """Match the designator against either object in the pair."""
        from django.db.models import Q

        return queryset.filter(
            Q(sat1_object_designator__iexact=value) | Q(sat2_object_designator__iexact=value)
        )

    def filter_risk_level(self, queryset, name, value):
        """Accepts one level or a comma-separated list."""
        levels = [item.strip().upper() for item in str(value).split(",") if item.strip()]
        if not levels:
            return queryset
        return queryset.filter(latest_risk__in=levels)

    def filter_actionable(self, queryset, name, value):
        if value is None:
            return queryset
        levels = ["CRITICAL", "HIGH"]
        if value:
            return queryset.filter(latest_risk__in=levels)
        return queryset.exclude(latest_risk__in=levels)

    def filter_assessed(self, queryset, name, value):
        if value is None:
            return queryset
        return queryset.filter(latest_risk__isnull=not value)


class PredictionFilter(filters.FilterSet):
    min_probability = filters.NumberFilter(field_name="probability", lookup_expr="gte")
    max_probability = filters.NumberFilter(field_name="probability", lookup_expr="lte")
    created_after = filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_before = filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")
    actionable = filters.BooleanFilter(method="filter_actionable")

    class Meta:
        model = CollisionPrediction
        fields = {
            "risk_level": ["exact", "in"],
            "recommended_action": ["exact"],
            "method": ["exact"],
            "orbital_regime": ["exact"],
            "cdm": ["exact"],
        }

    def filter_actionable(self, queryset, name, value):
        if value is None:
            return queryset
        levels = ["CRITICAL", "HIGH"]
        if value:
            return queryset.filter(risk_level__in=levels)
        return queryset.exclude(risk_level__in=levels)
