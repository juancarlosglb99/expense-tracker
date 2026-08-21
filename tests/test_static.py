"""Production serving: the API serves the built dashboard at / on port 8000.
Skips when web/dist has not been built (make build)."""
from __future__ import annotations

import pytest

from api.main import WEB_DIST

pytestmark = pytest.mark.skipif(
    not (WEB_DIST / "index.html").is_file(), reason="web/dist not built (make build)"
)


def test_root_serves_the_dashboard(client) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Gastos</title>" in response.text


def test_client_routes_fall_back_to_index(client) -> None:
    for route in ("/transacciones", "/categorias", "/cuentas", "/importar"):
        response = client.get(route)
        assert response.status_code == 200, route
        assert "<title>Gastos</title>" in response.text


def test_hashed_assets_are_served_with_correct_mime(client) -> None:
    index = (WEB_DIST / "index.html").read_text()
    import re

    js = re.search(r'src="(/assets/[^"]+\.js)"', index)
    assert js, "no js asset referenced by index.html"
    response = client.get(js.group(1))
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


def test_unknown_api_paths_are_json_404_not_html(client) -> None:
    response = client.get("/api/definitely-not-a-thing")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_no_path_traversal_out_of_dist(client) -> None:
    response = client.get("/..%2f..%2fMakefile")
    assert response.status_code == 200
    # traversal resolves outside dist -> falls back to index.html, never leaks
    assert "<title>Gastos</title>" in response.text
