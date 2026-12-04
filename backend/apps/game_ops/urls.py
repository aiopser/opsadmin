from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    GameConfigTemplateViewSet,
    GameOpsBootstrapView,
    GameOpsOverviewView,
    GameProjectViewSet,
    GameZoneBindingViewSet,
    GameZoneViewSet,
)

router = SimpleRouter(trailing_slash=False)
router.register(
    r"v1/game-ops/projects", GameProjectViewSet, basename="game-ops-projects"
)
router.register(r"v1/game-ops/zones", GameZoneViewSet, basename="game-ops-zones")
router.register(
    r"v1/game-ops/zone-bindings",
    GameZoneBindingViewSet,
    basename="game-ops-zone-bindings",
)
router.register(
    r"v1/game-ops/config-templates",
    GameConfigTemplateViewSet,
    basename="game-ops-config-templates",
)

urlpatterns = [
    path(
        "v1/game-ops/bootstrap",
        GameOpsBootstrapView.as_view(),
        name="game-ops-bootstrap",
    ),
    path(
        "v1/game-ops/overview", GameOpsOverviewView.as_view(), name="game-ops-overview"
    ),
    *router.urls,
]
