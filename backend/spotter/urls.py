from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.urls import include, path


def spa(request):
    index = Path(settings.SPA_DIR) / "index.html"
    if not index.is_file():
        return HttpResponse(
            "Frontend is not built. For local development, run the Vite server on port 5173.",
            content_type="text/plain",
        )
    return FileResponse(index.open("rb"), content_type="text/html")


urlpatterns = [
    path("api/", include("planner.infrastructure.api.urls")),
    path("", spa, name="spa"),
]
