"""预览图路由必须下发 Cache-Control，避免浏览器每次回源校验。"""
from fastapi import FastAPI
from fastapi.testclient import TestClient

import pytest

from src.services.gallery import GalleryService

EXPECTED_CACHE_CONTROL = "public, max-age=604800, immutable"


@pytest.fixture
def client(tmp_path, monkeypatch):
    from src.api.v1.gallery import router

    preview_file = tmp_path / "1.jpg"
    preview_file.write_bytes(b"\xff\xd8\xff\xd9")

    monkeypatch.setattr(
        GalleryService, "get_preview_path",
        staticmethod(lambda filename: preview_file),
    )
    monkeypatch.setattr(
        GalleryService, "generate_preview",
        staticmethod(lambda image_id, file_ext="jpg": preview_file),
    )
    monkeypatch.setattr(
        GalleryService, "get_preview_for_local",
        staticmethod(lambda image_id: preview_file),
    )
    monkeypatch.setattr(
        GalleryService, "fetch_and_cache_preview",
        staticmethod(lambda image_id: preview_file),
    )

    app = FastAPI()
    app.include_router(router, prefix="/api/v1/gallery")
    return TestClient(app)


@pytest.mark.parametrize("path", [
    "/api/v1/gallery/cache/preview/1",
    "/api/v1/gallery/cache/preview/generate/1",
    "/api/v1/gallery/cache/preview/local/1",
    "/api/v1/gallery/cache/preview/fetch/1",
])
def test_preview_endpoints_send_cache_control(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == EXPECTED_CACHE_CONTROL
