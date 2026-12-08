from django.urls import path

from planner.infrastructure.api.views import CorridorView, GeocodeView, HealthView, PlanView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("geocode/", GeocodeView.as_view(), name="geocode"),
    path("plan/", PlanView.as_view(), name="plan"),
    path("corridor/", CorridorView.as_view(), name="corridor"),
]
