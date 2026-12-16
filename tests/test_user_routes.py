"""Every route scoped to a {user_id} must 404 for an unknown user.

Sweeps the app's routes, so a new endpoint that forgets
Depends(get_user_or_404) fails here rather than silently acting on (or
creating rows for) a user that doesn't exist.
"""

import pytest
from fastapi.routing import APIRoute

from app.backend.main import app

USER_ROUTES = sorted(
    (method, route.path)
    for route in app.routes
    if isinstance(route, APIRoute) and "{user_id}" in route.path
    for method in route.methods
)


def test_sweep_finds_the_user_routes():
    assert len(USER_ROUTES) >= 20


@pytest.mark.parametrize("method, path", USER_ROUTES)
def test_unknown_user_is_404(client, method, path):
    url = path.replace("{user_id}", "no-such-user").replace("{horizon}", "today")
    response = client.request(method, url, json={})
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "User not found"
