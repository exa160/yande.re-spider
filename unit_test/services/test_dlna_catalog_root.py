"""DLNA 目录根容器、开关可见性与分页测试（Task 3）。"""

from types import SimpleNamespace

import pytest

from src.common.settings import Config, DlnaConfig, FavoritesConfig
from src.services.dlna import (
    DlnaCatalogService,
    DlnaContainer,
    DlnaObjectNotFound,
)


def _folder(folder_id: int, name: str | None = None) -> SimpleNamespace:
    """构造测试用收藏夹对象（仅需 id / name / sort_order）。"""
    return SimpleNamespace(
        id=folder_id,
        name=name or f"Folder {folder_id}",
        sort_order=folder_id,
    )


def _cfg(
    *,
    max_items: int = 200,
    favorite_folder: bool = True,
    my_favorites: bool = False,
    random_browse: bool = False,
    recent_downloads: bool = False,
) -> Config:
    return Config(
        dlna=DlnaConfig(max_items_per_container=max_items),
        favorites=FavoritesConfig(
            enable_favorite_folder=favorite_folder,
            enable_my_favorites=my_favorites,
            enable_random_browse=random_browse,
            enable_recent_downloads=recent_downloads,
        ),
    )


def test_recent_forced_when_favorite_folder_off(monkeypatch):
    cfg = Config(
        dlna=DlnaConfig(max_items_per_container=200),
        favorites=FavoritesConfig(enable_favorite_folder=False, enable_recent_downloads=False),
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [])
    assert [c.object_id for c in svc.list_root()] == ["recent-downloads"]


def test_root_order_and_visibility(monkeypatch):
    # favorites: folder=True, my=True, random=True, recent=False; 2 folders
    cfg = Config(
        dlna=DlnaConfig(max_items_per_container=200),
        favorites=FavoritesConfig(
            enable_favorite_folder=True, enable_my_favorites=True,
            enable_random_browse=True, enable_recent_downloads=False,
        ),
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1), _folder(2)])
    assert [c.object_id for c in svc.list_root()] == [
        "my-favorites", "random", "folder:1", "folder:2"
    ]


def test_list_root_titles_and_classes(monkeypatch):
    cfg = _cfg(
        my_favorites=True,
        random_browse=True,
        recent_downloads=True,
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, "收藏夹 A")])
    root = svc.list_root()
    assert [c.object_id for c in root] == [
        "my-favorites",
        "random",
        "recent-downloads",
        "folder:1",
    ]
    by_id = {c.object_id: c for c in root}
    assert by_id["my-favorites"].title == "我的最爱"
    assert by_id["random"].title == "随机浏览"
    assert by_id["recent-downloads"].title == "最近下载"
    assert by_id["folder:1"].title == "收藏夹 A"
    for c in root:
        assert c.parent_id == "0"
        assert c.upnp_class == "object.container.storageFolder"
        assert c.child_count is None


def test_recent_visible_follows_own_switch_when_folder_on(monkeypatch):
    monkeypatch.setattr(DlnaCatalogService, "_load_folders", lambda self: [])
    on = DlnaCatalogService(
        cfg=_cfg(favorite_folder=True, recent_downloads=True), random_seed=1
    )
    off = DlnaCatalogService(
        cfg=_cfg(favorite_folder=True, recent_downloads=False), random_seed=1
    )
    assert [c.object_id for c in on.list_root()] == ["recent-downloads"]
    assert on.recent_visible is True
    assert [c.object_id for c in off.list_root()] == []
    assert off.recent_visible is False


def test_my_favorites_and_random_visibility(monkeypatch):
    monkeypatch.setattr(DlnaCatalogService, "_load_folders", lambda self: [])
    svc = DlnaCatalogService(cfg=_cfg(my_favorites=False, random_browse=False), random_seed=1)
    assert svc.list_root() == []
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("my-favorites")
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("random")


def test_favorite_folder_off_hides_all_folders(monkeypatch):
    cfg = _cfg(favorite_folder=False, my_favorites=True)
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])
    assert [c.object_id for c in svc.list_root()] == ["my-favorites", "recent-downloads"]
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("folder:1")


def test_get_object_root(monkeypatch):
    cfg = _cfg(my_favorites=True, random_browse=True, recent_downloads=True)
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1), _folder(2)])
    root = svc.get_object("0")
    assert isinstance(root, DlnaContainer)
    assert root.object_id == "0"
    assert root.parent_id == "-1"
    assert root.title == "Yande.re Gallery"
    assert root.upnp_class == "object.container"
    assert root.child_count == 5


def test_get_object_root_uses_device_name(monkeypatch):
    cfg = Config(
        dlna=DlnaConfig(device_name="Living Room TV"),
        favorites=FavoritesConfig(enable_favorite_folder=False),
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [])
    root = svc.get_object("0")
    assert root.title == "Living Room TV"
    assert root.child_count == 1


def test_get_object_virtual_containers(monkeypatch):
    cfg = _cfg(my_favorites=True, random_browse=True, recent_downloads=True)
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])
    monkeypatch.setattr(svc, "_page_my_favorites", lambda offset, limit: ([], 3))
    monkeypatch.setattr(svc, "_page_random", lambda offset, limit: ([], 4))
    monkeypatch.setattr(svc, "_page_recent", lambda offset, limit: ([], 5))
    for object_id, title, child_count in (
        ("my-favorites", "我的最爱", 3),
        ("random", "随机浏览", 4),
        ("recent-downloads", "最近下载", 5),
    ):
        obj = svc.get_object(object_id)
        assert isinstance(obj, DlnaContainer)
        assert obj.object_id == object_id
        assert obj.parent_id == "0"
        assert obj.title == title
        assert obj.upnp_class == "object.container.storageFolder"
        assert obj.child_count == child_count


def test_get_object_folder(monkeypatch):
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, "收藏夹 A")])
    monkeypatch.setattr(svc, "_page_folder", lambda folder, offset, limit: ([], 6))
    obj = svc.get_object("folder:1")
    assert isinstance(obj, DlnaContainer)
    assert obj.object_id == "folder:1"
    assert obj.parent_id == "0"
    assert obj.title == "收藏夹 A"
    assert obj.upnp_class == "object.container.storageFolder"
    assert obj.child_count == 6


def test_get_object_unknown_folder_raises(monkeypatch):
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("folder:999")


def test_get_object_invalid_folder_id_raises(monkeypatch):
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("folder:abc")
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("folder:")


def test_get_object_unknown_id_raises(monkeypatch):
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [])
    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("bogus")


def test_list_children_root_cap_and_total(monkeypatch):
    # 3 visible containers: my-favorites, random, folder:1; max_items=2
    cfg = _cfg(
        max_items=2,
        my_favorites=True,
        random_browse=True,
        recent_downloads=False,
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])

    items, total = svc.list_children("0", 0, 0)
    assert [c.object_id for c in items] == ["my-favorites", "random"]
    assert total == 3

    items, total = svc.list_children("0", 1, 0)
    assert [c.object_id for c in items] == ["random", "folder:1"]
    assert total == 3

    items, total = svc.list_children("0", 2, 0)
    assert [c.object_id for c in items] == ["folder:1"]
    assert total == 3

    items, total = svc.list_children("0", 3, 0)
    assert items == []
    assert total == 3

    items, total = svc.list_children("0", 99, 10)
    assert items == []
    assert total == 3


def test_list_children_root_requested_count_smaller_and_larger(monkeypatch):
    cfg = _cfg(
        max_items=2,
        my_favorites=True,
        random_browse=True,
        recent_downloads=True,
    )
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])

    items, total = svc.list_children("0", 0, 1)
    assert [c.object_id for c in items] == ["my-favorites"]
    assert total == 4

    items, total = svc.list_children("0", 0, 5)
    assert [c.object_id for c in items] == ["my-favorites", "random"]
    assert total == 4


def test_list_children_root_negative_start_clamped(monkeypatch):
    cfg = _cfg(my_favorites=True, recent_downloads=True)
    svc = DlnaCatalogService(cfg=cfg, random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [])
    items, total = svc.list_children("0", -5, 10)
    assert [c.object_id for c in items] == ["my-favorites", "recent-downloads"]
    assert total == 2


def test_list_children_unknown_non_root_raises(monkeypatch):
    svc = DlnaCatalogService(cfg=_cfg(my_favorites=True), random_seed=1)
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])
    for object_id in ("folder:999", "bogus"):
        with pytest.raises(DlnaObjectNotFound):
            svc.list_children(object_id, 0, 10)


def test_random_seed_default_and_explicit():
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=0)
    assert svc.random_seed == 0
    default_svc = DlnaCatalogService(cfg=_cfg())
    assert isinstance(default_svc.random_seed, int)
    assert 0 <= default_svc.random_seed < 2**31


def test_load_folders_uses_dao(monkeypatch):
    """默认 _load_folders 使用 FavoriteDao 上下文管理器并返回 get_all()。"""
    calls = []

    class FakeDao:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get_all(self):
            calls.append("get_all")
            return [_folder(1), _folder(2)]

    monkeypatch.setattr("src.services.dlna.FavoriteDao", FakeDao)
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    assert [f.id for f in svc._load_folders()] == [1, 2]
    assert calls == ["get_all"]
