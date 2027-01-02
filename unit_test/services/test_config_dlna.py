"""ConfigService 的 DLNA 配置读写与重置测试（Task 8）。"""

import pytest
import yaml

from src.common import config as cfg_module
from src.common.constant import Rating, path_constant
from src.common.settings import Config, DlnaConfig, save_config
from src.services.config import ConfigService


@pytest.fixture
def redirected_config(tmp_path):
    """把配置文件重定向到 tmp_path，并还原全局 config.dlna。"""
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


def test_get_dlna_config_returns_current_config(redirected_config):
    assert ConfigService.get_dlna_config() == cfg_module.dlna


def test_update_dlna_config_writes_yaml(redirected_config):
    new_cfg = DlnaConfig(
        enabled=True,
        device_name="Living Room",
        port=8300,
        advertise_ip="192.168.1.30",
        rating_mode=[Rating.R15, Rating.S, Rating.R15],
        media_source="preview",
        max_items_per_container=150,
    )
    assert ConfigService.update_dlna_config(new_cfg) is True
    assert cfg_module.dlna == new_cfg

    yaml_data = yaml.safe_load(redirected_config.read_text(encoding="utf-8"))
    dlna_section = yaml_data["dlna"]
    assert dlna_section["enabled"] is True
    assert dlna_section["device_name"] == "Living Room"
    assert dlna_section["port"] == 8300
    assert dlna_section["advertise_ip"] == "192.168.1.30"
    assert dlna_section["rating_mode"] == ["s", "q"]
    assert dlna_section["media_source"] == "preview"
    assert dlna_section["max_items_per_container"] == 150


def test_update_dlna_config_accepts_empty_rating_mode(redirected_config):
    assert ConfigService.update_dlna_config(DlnaConfig(rating_mode=[])) is True
    assert cfg_module.dlna.rating_mode == []
    yaml_data = yaml.safe_load(redirected_config.read_text(encoding="utf-8"))
    assert yaml_data["dlna"]["rating_mode"] == []


def test_update_dlna_config_rejects_invalid_and_keeps_current(redirected_config):
    original = cfg_module.dlna
    assert ConfigService.update_dlna_config({"port": 0}) is False
    assert cfg_module.dlna == original


def test_update_dlna_config_does_not_apply_lifecycle(redirected_config, monkeypatch):
    from src.lifecycle.dlna import DlnaLifecycle

    async def fail_apply(cfg=None) -> bool:
        raise AssertionError(
            "ConfigService.update_dlna_config must not call apply_config"
        )

    monkeypatch.setattr(DlnaLifecycle, "apply_config", staticmethod(fail_apply))
    assert ConfigService.update_dlna_config(DlnaConfig(port=8301)) is True


def test_reset_dlna_restores_defaults(redirected_config):
    assert ConfigService.update_dlna_config(
        DlnaConfig(enabled=True, port=8302, rating_mode=[Rating.R18])
    ) is True

    ok, message = ConfigService.reset_config("dlna")
    assert ok is True
    assert message == "Reset success."
    assert cfg_module.dlna == DlnaConfig()

    yaml_data = yaml.safe_load(redirected_config.read_text(encoding="utf-8"))
    assert yaml_data["dlna"]["enabled"] is False
    assert yaml_data["dlna"]["port"] == 8200
    assert yaml_data["dlna"]["rating_mode"] == ["s"]


def test_reset_unknown_section_lists_dlna(redirected_config):
    ok, message = ConfigService.reset_config("bogus")
    assert ok is False
    assert "dlna" in message
