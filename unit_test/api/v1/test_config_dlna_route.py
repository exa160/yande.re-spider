"""GET/PUT /api/v1/config/dlna 与 reset?section=dlna 路由测试（Task 8）。"""

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src import app_config, init_app
from src.common import config as cfg_module
from src.common.constant import ErrMsg, Rating, path_constant
from src.common.settings import Config, DlnaConfig, save_config
from src.lifecycle.dlna import DlnaLifecycle
from src.services.config import ConfigService


class FakeServer:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.running = False

    async def start(self) -> None:
        self.started = True
        self.running = True

    async def stop(self) -> None:
        self.stopped = True
        self.running = False


@pytest.fixture(autouse=True)
def _reset_lifecycle_state():
    DlnaLifecycle._server = None
    DlnaLifecycle._applied = None
    DlnaLifecycle._lock = None
    DlnaLifecycle._lock_loop = None
    yield
    DlnaLifecycle._server = None
    DlnaLifecycle._applied = None
    DlnaLifecycle._lock = None
    DlnaLifecycle._lock_loop = None


@pytest.fixture
def config_env(tmp_path):
    original_dir = path_constant.user_config_dir
    original_dlna = cfg_module.dlna
    object.__setattr__(path_constant, "user_config_dir", tmp_path)
    test_file = tmp_path / "config" / "config.yaml"
    save_config(cfg_module, test_file)
    try:
        yield test_file
    finally:
        try:
            cfg_module.update_config(original_dlna)
        finally:
            object.__setattr__(path_constant, "user_config_dir", original_dir)


@pytest.fixture
def client():
    test_app = FastAPI(**app_config.model_dump())
    init_app(test_app)
    return TestClient(test_app)


def test_get_dlna_config_returns_current(client):
    resp = client.get("/api/v1/config/dlna")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == ErrMsg.OK.code
    assert body["data"] == cfg_module.dlna.model_dump(mode="json")


def test_put_dlna_saves_and_applies(client, config_env, monkeypatch):
    calls: list[Config | None] = []

    async def fake_apply(cfg: Config | None = None) -> bool:
        calls.append(cfg)
        return True

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    payload = DlnaConfig(
        enabled=True,
        device_name="Room",
        port=8300,
        rating_mode=[Rating.S, Rating.R15],
        media_source="preview",
        max_items_per_container=120,
    ).model_dump(mode="json")

    resp = client.put("/api/v1/config/dlna", json=payload)
    assert resp.status_code == 200
    assert resp.json()["message"] == ErrMsg.CONFIG_UPDATE_SUCCESS.msg
    assert len(calls) == 1
    assert calls[0] is None
    assert cfg_module.dlna.port == 8300
    assert cfg_module.dlna.rating_mode == [Rating.S, Rating.R15]
    yaml_data = yaml.safe_load(config_env.read_text(encoding="utf-8"))
    assert yaml_data["dlna"]["port"] == 8300


def test_put_dlna_empty_rating_mode_saved(client, config_env, monkeypatch):
    async def fake_apply(cfg: Config | None = None) -> bool:
        return True

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    payload = DlnaConfig(rating_mode=[]).model_dump(mode="json")

    resp = client.put("/api/v1/config/dlna", json=payload)
    assert resp.status_code == 200
    assert cfg_module.dlna.rating_mode == []


def test_put_dlna_invalid_rating_returns_422(client, config_env, monkeypatch):
    calls: list[Config | None] = []

    async def fake_apply(cfg: Config | None = None) -> bool:
        calls.append(cfg)
        return True

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    resp = client.put("/api/v1/config/dlna", json={"rating_mode": ["x"]})
    assert resp.status_code == 422
    assert calls == []


def test_put_dlna_apply_failure_returns_500(client, config_env, monkeypatch):
    async def fake_apply(cfg: Config | None = None) -> bool:
        return False

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    payload = DlnaConfig(enabled=True).model_dump(mode="json")

    resp = client.put("/api/v1/config/dlna", json=payload)
    assert resp.status_code == 500
    assert resp.json()["code"] == ErrMsg.CONFIG_UPDATE_ERROR.code
    assert cfg_module.dlna.enabled is True


def test_put_dlna_applies_saved_config_to_lifecycle(client, config_env, monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    payload = DlnaConfig(enabled=True, port=8301).model_dump(mode="json")

    resp = client.put("/api/v1/config/dlna", json=payload)
    assert resp.status_code == 200
    assert fake.started is True
    assert DlnaLifecycle._server is fake
    assert DlnaLifecycle._applied is not None
    assert DlnaLifecycle._applied.port == 8301


def test_reset_dlna_triggers_apply(client, config_env, monkeypatch):
    calls: list[bool] = []

    async def fake_apply(cfg: Config | None = None) -> bool:
        calls.append(True)
        return True

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    assert ConfigService.update_dlna_config(
        DlnaConfig(enabled=True, port=8303)
    ) is True

    resp = client.post("/api/v1/config/reset?section=dlna")
    assert resp.status_code == 200
    assert resp.json()["message"] == "Reset success."
    assert len(calls) == 1
    assert cfg_module.dlna == DlnaConfig()


def test_reset_non_dlna_does_not_apply(client, config_env, monkeypatch):
    calls: list[bool] = []

    async def fake_apply(cfg: Config | None = None) -> bool:
        calls.append(True)
        return True

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    monkeypatch.setattr(
        ConfigService,
        "reset_config",
        staticmethod(lambda section: (True, "Reset success.")),
    )

    resp = client.post("/api/v1/config/reset?section=favorites")
    assert resp.status_code == 200
    assert calls == []


def test_reset_dlna_apply_failure_returns_500(client, config_env, monkeypatch):
    async def fake_apply(cfg: Config | None = None) -> bool:
        return False

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fake_apply))
    resp = client.post("/api/v1/config/reset?section=dlna")
    assert resp.status_code == 500
    assert resp.json()["code"] == ErrMsg.CONFIG_UPDATE_ERROR.code
    assert cfg_module.dlna == DlnaConfig()


def test_reset_dlna_stops_running_server(client, config_env, monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    payload = DlnaConfig(enabled=True).model_dump(mode="json")

    resp = client.put("/api/v1/config/dlna", json=payload)
    assert resp.status_code == 200
    assert fake.started is True

    resp = client.post("/api/v1/config/reset?section=dlna")
    assert resp.status_code == 200
    assert fake.stopped is True
    assert cfg_module.dlna.enabled is False
