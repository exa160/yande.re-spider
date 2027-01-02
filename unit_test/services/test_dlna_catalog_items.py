"""DLNA 容器图片、评级、媒体变体与预览补齐测试（Task 4）。

使用 fake DAO 注入验证目录查询参数、真实总数、媒体变体与 SystemUpdateID。
"""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.common.constant import Rating
from src.common.settings import Config, DlnaConfig, FavoritesConfig
from src.services.dlna import (
    DlnaCatalogService,
    DlnaContainer,
    DlnaImage,
    DlnaMedia,
    DlnaObjectNotFound,
)


def _folder(
    folder_id: int = 1,
    name: str = "Folder 1",
    tags: str = "",
    updated_at: datetime | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=folder_id,
        name=name,
        sort_order=folder_id,
        tags=tags,
        updated_at=updated_at,
    )


def _image(
    image_id: int = 10,
    *,
    ext: str = "jpg",
    rating: Rating = Rating.S,
    down: bool = True,
    created_at: datetime | None = datetime(2024, 1, 2, 3, 4, 5),
) -> SimpleNamespace:
    return SimpleNamespace(
        id=image_id,
        file_ext=ext,
        rating=rating,
        down_flag=down,
        created_at=created_at,
    )


def _cfg(
    *,
    rating_mode: list[Rating] | None = None,
    media_source: str = "auto",
    max_items: int = 200,
    favorite_folder: bool = True,
    my_favorites: bool = False,
    random_browse: bool = False,
    recent_downloads: bool = False,
) -> Config:
    return Config(
        dlna=DlnaConfig(
            rating_mode=[Rating.S] if rating_mode is None else rating_mode,
            media_source=media_source,
            max_items_per_container=max_items,
        ),
        favorites=FavoritesConfig(
            enable_favorite_folder=favorite_folder,
            enable_my_favorites=my_favorites,
            enable_random_browse=random_browse,
            enable_recent_downloads=recent_downloads,
        ),
    )


@pytest.fixture
def media_paths(tmp_path, monkeypatch):
    previews = tmp_path / "previews"
    originals = tmp_path / "originals"
    previews.mkdir()
    originals.mkdir()
    monkeypatch.setattr(
        "src.services.dlna.path_constant",
        SimpleNamespace(previews_dir=previews, originals_dir=originals),
    )
    return SimpleNamespace(previews=previews, originals=originals)


class FakeRepo:
    def __init__(self, rows=None, total: int = 0, image=None):
        self.rows = list(rows or [])
        self.total = total
        self.image = image
        self.session = object()
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def query_dlna(self, query_params, ratings, offset, limit):
        self.calls.append(("query_dlna", query_params, ratings, offset, limit))
        return self.rows[:limit], self.total

    def query_random_dlna(self, ratings, seed, offset, limit):
        self.calls.append(("query_random_dlna", ratings, seed, offset, limit))
        return self.rows[:limit], self.total

    def get_by_id(self, image_id):
        self.calls.append(("get_by_id", image_id))
        return self.image


def _fake_my_favorite_dao(rows=(), total: int = 0, max_created=None):
    calls = []

    class FakeMyFavoriteDao:
        @staticmethod
        def list_downloaded_paginated(session, ratings, offset, limit):
            calls.append(("list", ratings, offset, limit))
            return list(rows)[:limit], total

        @staticmethod
        def max_created_at(session):
            calls.append(("max_created_at",))
            return max_created

    FakeMyFavoriteDao.calls = calls
    return FakeMyFavoriteDao


def _fake_download_task_dao(rows=(), total: int = 0, max_completed=None):
    calls = []

    class FakeDownloadTaskDao:
        def __init__(self, session=None):
            self._session = session

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def max_completed_at(self):
            calls.append(("max_completed_at",))
            return max_completed

        @staticmethod
        def list_recent_downloaded_paginated(session, ratings, offset, limit):
            calls.append(("list_recent", ratings, offset, limit))
            return list(rows)[:limit], total

    FakeDownloadTaskDao.calls = calls
    return FakeDownloadTaskDao


def _install_repo(monkeypatch, repo: FakeRepo) -> None:
    monkeypatch.setattr("src.services.dlna.YandeDataRepository", lambda: repo)


# ===== 容器查询 / 总数 / 评级 =====


def test_duplicate_image_has_distinct_ids_and_shared_media(monkeypatch, media_paths):
    (media_paths.originals / "10.jpg").write_bytes(b"jpeg-data")
    img = _image(10)
    repo = FakeRepo(rows=[img], total=1)
    _install_repo(monkeypatch, repo)
    monkeypatch.setattr(
        "src.services.dlna.MyFavoriteDao",
        _fake_my_favorite_dao(rows=[img], total=1),
    )
    svc = DlnaCatalogService(
        cfg=_cfg(favorite_folder=True, my_favorites=True), random_seed=1
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, tags="")])

    folder_items, folder_total = svc.list_children("folder:1", 0, 10)
    fav_items, fav_total = svc.list_children("my-favorites", 0, 10)

    assert folder_total == fav_total == 1
    folder_img, fav_img = folder_items[0], fav_items[0]
    assert isinstance(folder_img, DlnaImage)
    assert isinstance(fav_img, DlnaImage)
    assert folder_img.object_id == "item:1:10"
    assert fav_img.object_id == "my-favorite:10"
    assert folder_img.object_id != fav_img.object_id
    assert folder_img.parent_id == "folder:1"
    assert fav_img.parent_id == "my-favorites"
    assert folder_img.media.url_path == fav_img.media.url_path == "/media/10.jpg"
    assert folder_img.media.path == fav_img.media.path == media_paths.originals / "10.jpg"
    assert folder_img.title == "yande-10"
    assert folder_img.album_art_uri == "/thumbnail/10.jpg"


def test_random_total_is_real_not_truncated(monkeypatch):
    repo = FakeRepo(rows=[_image(10), _image(11)], total=5)
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(max_items=2, random_browse=True), random_seed=99)

    items, total = svc.list_children("random", 0, 2)
    assert len(items) == 2
    assert total == 5
    assert [i.object_id for i in items] == ["random:10", "random:11"]
    assert all(i.parent_id == "random" for i in items)
    assert repo.calls[-1] == (
        "query_random_dlna",
        frozenset({Rating.S}),
        99,
        0,
        2,
    )

    items_cap, total_cap = svc.list_children("random", 0, 0)
    assert len(items_cap) == 2
    assert total_cap == 5
    assert repo.calls[-1][3:] == (0, 2)

    items_page, total_page = svc.list_children("random", 1, 10)
    assert len(items_page) == 2
    assert total_page == 5
    assert repo.calls[-1][3:] == (1, 2)


def test_rating_empty_effective_safe(monkeypatch):
    repo = FakeRepo(rows=[], total=0)
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(
        cfg=_cfg(rating_mode=[], random_browse=True), random_seed=1
    )
    svc.list_children("random", 0, 10)
    assert repo.calls[-1][0] == "query_random_dlna"
    assert repo.calls[-1][1] == frozenset({Rating.S})

    repo_folder = FakeRepo(rows=[_image(3, rating=Rating.R18)], total=1)
    _install_repo(monkeypatch, repo_folder)
    svc_folder = DlnaCatalogService(
        cfg=_cfg(rating_mode=[], favorite_folder=True), random_seed=1
    )
    monkeypatch.setattr(
        svc_folder, "_load_folders", lambda: [_folder(1, tags="rating:e")]
    )
    items, total = svc_folder.list_children("folder:1", 0, 10)
    assert items == []
    assert total == 0
    assert repo_folder.calls == []


def test_folder_page_total_real_and_rating_intersection(monkeypatch):
    repo = FakeRepo(rows=[_image(11), _image(10)], total=7)
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            rating_mode=[Rating.S, Rating.R15],
            max_items=2,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(
        svc, "_load_folders", lambda: [_folder(1, tags="rating:q -foo pan*")]
    )

    items, total = svc.list_children("folder:1", 1, 2)
    assert len(items) == 2
    assert total == 7
    call = repo.calls[-1]
    assert call[0] == "query_dlna"
    params, ratings, offset, limit = call[1:]
    assert ratings == frozenset({Rating.R15})
    assert offset == 1
    assert limit == 2
    assert params.rating == [Rating.R15]
    assert params.tags == "-foo pan*"

    svc.list_children("folder:1", 0, 10)
    assert repo.calls[-1][4] == 2
    svc.list_children("folder:1", 0, 0)
    assert repo.calls[-1][4] == 2


def test_my_favorites_and_recent_totals_real(monkeypatch):
    img10, img11 = _image(10), _image(11)
    repo = FakeRepo()
    _install_repo(monkeypatch, repo)
    my_fav = _fake_my_favorite_dao(rows=[img10, img11], total=5)
    task = _fake_download_task_dao(rows=[img11, img10], total=4)
    monkeypatch.setattr("src.services.dlna.MyFavoriteDao", my_fav)
    monkeypatch.setattr("src.services.dlna.DownloadTaskDao", task)
    svc = DlnaCatalogService(
        cfg=_cfg(favorite_folder=False, my_favorites=True, recent_downloads=False),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [])

    items, total = svc.list_children("my-favorites", 1, 2)
    assert len(items) == 2
    assert total == 5
    assert [i.object_id for i in items] == ["my-favorite:10", "my-favorite:11"]
    assert all(i.parent_id == "my-favorites" for i in items)
    assert my_fav.calls[-1] == ("list", frozenset({Rating.S}), 1, 2)

    recent_items, recent_total = svc.list_children("recent-downloads", 0, 2)
    assert len(recent_items) == 2
    assert recent_total == 4
    assert [i.object_id for i in recent_items] == ["recent:11", "recent:10"]
    assert all(i.parent_id == "recent-downloads" for i in recent_items)
    assert task.calls[-1] == ("list_recent", frozenset({Rating.S}), 0, 2)


def test_hidden_and_unknown_containers_raise(monkeypatch):
    repo = FakeRepo()
    _install_repo(monkeypatch, repo)
    monkeypatch.setattr(
        "src.services.dlna.MyFavoriteDao", _fake_my_favorite_dao()
    )
    monkeypatch.setattr(
        "src.services.dlna.DownloadTaskDao", _fake_download_task_dao()
    )
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            my_favorites=False,
            random_browse=False,
            recent_downloads=False,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1)])

    for object_id in (
        "my-favorites",
        "random",
        "recent-downloads",
        "folder:999",
        "folder:abc",
        "bogus",
    ):
        with pytest.raises(DlnaObjectNotFound):
            svc.list_children(object_id, 0, 10)

    hidden_folder_svc = DlnaCatalogService(
        cfg=_cfg(favorite_folder=False), random_seed=1
    )
    monkeypatch.setattr(
        hidden_folder_svc, "_load_folders", lambda: [_folder(1)]
    )
    with pytest.raises(DlnaObjectNotFound):
        hidden_folder_svc.list_children("folder:1", 0, 10)


# ===== 媒体变体 =====


def test_auto_png_uses_preview_and_needs_generation(monkeypatch, media_paths):
    (media_paths.originals / "10.png").write_bytes(b"png")
    repo = FakeRepo(image=_image(10, ext="png"))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(media_source="auto"), random_seed=1)

    media = svc.resolve_media(10, "jpg")
    assert isinstance(media, DlnaMedia)
    assert media.path == media_paths.previews / "10.jpg"
    assert media.url_path == "/media/10.jpg"
    assert media.mime_type == "image/jpeg"
    assert media.converted is True
    assert media.needs_generation is True
    assert media.size is None
    assert svc.resolve_media(10, "png") is None

    (media_paths.previews / "10.jpg").write_bytes(b"preview")
    cached = svc.resolve_media(10, "jpg")
    assert cached is not None
    assert cached.needs_generation is False
    assert cached.size == 7


def test_auto_jpeg_uses_original(monkeypatch, media_paths):
    (media_paths.originals / "10.jpg").write_bytes(b"jpeg")
    repo = FakeRepo(image=_image(10, ext="jpg"))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(media_source="auto"), random_seed=1)

    media = svc.resolve_media(10, "jpg")
    assert media is not None
    assert media.path == media_paths.originals / "10.jpg"
    assert media.url_path == "/media/10.jpg"
    assert media.mime_type == "image/jpeg"
    assert media.converted is False
    assert media.needs_generation is False
    assert media.size == 4
    assert svc.resolve_media(10, "png") is None


def test_media_source_preview_and_original(monkeypatch, media_paths):
    (media_paths.originals / "10.jpg").write_bytes(b"jpeg")
    (media_paths.originals / "11.png").write_bytes(b"png")
    repo = FakeRepo(image=_image(10, ext="jpg"))
    _install_repo(monkeypatch, repo)
    preview_svc = DlnaCatalogService(cfg=_cfg(media_source="preview"), random_seed=1)
    media = preview_svc.resolve_media(10, "jpg")
    assert media is not None
    assert media.path == media_paths.previews / "10.jpg"
    assert media.url_path == "/media/10.jpg"
    assert media.mime_type == "image/jpeg"
    assert media.converted is True
    assert media.needs_generation is True
    assert preview_svc.resolve_media(10, "png") is None

    repo.image = _image(11, ext="png")
    original_svc = DlnaCatalogService(cfg=_cfg(media_source="original"), random_seed=1)
    media_png = original_svc.resolve_media(11, "png")
    assert media_png is not None
    assert media_png.path == media_paths.originals / "11.png"
    assert media_png.url_path == "/media/11.png"
    assert media_png.mime_type == "image/png"
    assert media_png.converted is False
    assert media_png.needs_generation is False
    assert media_png.size == 3
    assert original_svc.resolve_media(11, "jpg") is None


def test_resolve_thumbnail_always_jpeg_preview(monkeypatch, media_paths):
    (media_paths.originals / "10.png").write_bytes(b"png")
    repo = FakeRepo(image=_image(10, ext="png"))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(media_source="original"), random_seed=1)

    thumb = svc.resolve_thumbnail(10)
    assert thumb is not None
    assert thumb.path == media_paths.previews / "10.jpg"
    assert thumb.url_path == "/media/10.jpg"
    assert thumb.mime_type == "image/jpeg"
    assert thumb.converted is True
    assert thumb.needs_generation is True

    (media_paths.previews / "10.jpg").write_bytes(b"preview")
    thumb_cached = svc.resolve_thumbnail(10)
    assert thumb_cached is not None
    assert thumb_cached.needs_generation is False
    assert thumb_cached.size == 7


def test_resolve_original_returns_original_media(monkeypatch, media_paths):
    (media_paths.originals / "10.png").write_bytes(b"png")
    repo = FakeRepo(image=_image(10, ext="png"))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(media_source="preview"), random_seed=1)

    media = svc.resolve_original(10)
    assert media is not None
    assert media.path == media_paths.originals / "10.png"
    assert media.url_path == "/media/10.png"
    assert media.mime_type == "image/png"
    assert media.converted is False
    assert media.needs_generation is False
    assert media.size == 3

    repo.image = None
    assert svc.resolve_original(10) is None


def test_resolve_requires_downloaded_and_allowed_rating(monkeypatch, media_paths):
    repo = FakeRepo(image=_image(10, down=False))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)
    assert svc.resolve_media(10, "jpg") is None
    assert svc.resolve_thumbnail(10) is None
    assert svc.resolve_original(10) is None

    repo.image = _image(10, rating=Rating.R18)
    assert svc.resolve_media(10, "jpg") is None
    assert svc.resolve_thumbnail(10) is None
    assert svc.resolve_original(10) is None

    repo.image = None
    assert svc.resolve_media(10, "jpg") is None
    assert svc.resolve_thumbnail(10) is None
    assert svc.resolve_original(10) is None


def test_ensure_preview_cache_hit_generate_and_failure(monkeypatch, media_paths):
    preview = media_paths.previews / "10.jpg"
    calls = []

    def fake_generate(image_id, file_ext):
        calls.append((image_id, file_ext))
        preview.write_bytes(b"generated")
        return preview

    monkeypatch.setattr(
        "src.services.dlna.GalleryService",
        SimpleNamespace(generate_preview=fake_generate),
    )
    svc = DlnaCatalogService(cfg=_cfg(), random_seed=1)

    preview.write_bytes(b"cached")
    assert svc.ensure_preview(10, "png") == preview
    assert calls == []

    preview.unlink()
    assert svc.ensure_preview(10, "png") == preview
    assert calls == [(10, "png")]

    preview.unlink()
    monkeypatch.setattr(
        "src.services.dlna.GalleryService",
        SimpleNamespace(generate_preview=lambda image_id, file_ext: None),
    )
    assert svc.ensure_preview(10, "png") is None

    def boom(image_id, file_ext):
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "src.services.dlna.GalleryService",
        SimpleNamespace(generate_preview=boom),
    )
    assert svc.ensure_preview(10, "png") is None


# ===== get_object 图片 ID 与容器 child_count =====


def test_get_object_image_ids_and_metadata(monkeypatch, media_paths):
    (media_paths.originals / "10.jpg").write_bytes(b"jpeg")
    repo = FakeRepo(image=_image(10))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            my_favorites=True,
            random_browse=True,
            recent_downloads=True,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, tags="")])

    folder_obj = svc.get_object("item:1:10")
    assert isinstance(folder_obj, DlnaImage)
    assert folder_obj.object_id == "item:1:10"
    assert folder_obj.parent_id == "folder:1"
    assert folder_obj.title == "yande-10"
    assert folder_obj.date == "2024-01-02T03:04:05"
    assert folder_obj.album_art_uri == "/thumbnail/10.jpg"
    assert folder_obj.media.url_path == "/media/10.jpg"

    for object_id, parent_id in (
        ("my-favorite:10", "my-favorites"),
        ("random:10", "random"),
        ("recent:10", "recent-downloads"),
    ):
        obj = svc.get_object(object_id)
        assert isinstance(obj, DlnaImage)
        assert obj.object_id == object_id
        assert obj.parent_id == parent_id
        assert obj.image_id == 10
        assert obj.media.url_path == "/media/10.jpg"

    repo.image = _image(10, created_at=None)
    no_date = svc.get_object("item:1:10")
    assert isinstance(no_date, DlnaImage)
    assert no_date.date is None


def test_get_object_rejects_malformed_and_invalid_images(monkeypatch):
    repo = FakeRepo(image=_image(10))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            my_favorites=True,
            random_browse=True,
            recent_downloads=True,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, tags="")])

    for bad_id in (
        "item:abc:10",
        "item:1:abc",
        "item:1",
        "item:1:10:2",
        "my-favorite:abc",
        "my-favorite:",
        "random:",
        "random:x",
        "recent:",
        "recent:x",
        "bogus",
    ):
        with pytest.raises(DlnaObjectNotFound):
            svc.get_object(bad_id)

    with pytest.raises(DlnaObjectNotFound):
        svc.get_object("item:999:10")

    repo.image = _image(10, down=False)
    for object_id in ("item:1:10", "my-favorite:10", "random:10", "recent:10"):
        with pytest.raises(DlnaObjectNotFound):
            svc.get_object(object_id)

    repo.image = _image(10, rating=Rating.R18)
    for object_id in ("item:1:10", "my-favorite:10", "random:10", "recent:10"):
        with pytest.raises(DlnaObjectNotFound):
            svc.get_object(object_id)

    repo.image = None
    for object_id in ("item:1:10", "my-favorite:10", "random:10", "recent:10"):
        with pytest.raises(DlnaObjectNotFound):
            svc.get_object(object_id)


def test_get_object_image_requires_visible_parent(monkeypatch):
    repo = FakeRepo(image=_image(10))
    _install_repo(monkeypatch, repo)
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            my_favorites=False,
            random_browse=False,
            recent_downloads=False,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, tags="")])
    for object_id in ("my-favorite:10", "random:10", "recent:10"):
        with pytest.raises(DlnaObjectNotFound):
            svc.get_object(object_id)

    hidden_folder_svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=False,
            my_favorites=True,
            random_browse=True,
            recent_downloads=True,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(
        hidden_folder_svc, "_load_folders", lambda: [_folder(1, tags="")]
    )
    with pytest.raises(DlnaObjectNotFound):
        hidden_folder_svc.get_object("item:1:10")


def test_get_object_container_child_count(monkeypatch):
    repo = FakeRepo(rows=[], total=7)
    _install_repo(monkeypatch, repo)
    monkeypatch.setattr(
        "src.services.dlna.MyFavoriteDao",
        _fake_my_favorite_dao(rows=[], total=5),
    )
    monkeypatch.setattr(
        "src.services.dlna.DownloadTaskDao",
        _fake_download_task_dao(rows=[], total=4),
    )
    svc = DlnaCatalogService(
        cfg=_cfg(
            favorite_folder=True,
            my_favorites=True,
            random_browse=True,
            recent_downloads=True,
        ),
        random_seed=1,
    )
    monkeypatch.setattr(svc, "_load_folders", lambda: [_folder(1, tags="")])

    folder_obj = svc.get_object("folder:1")
    assert isinstance(folder_obj, DlnaContainer)
    assert folder_obj.child_count == 7
    assert repo.calls[-1][0] == "query_dlna"
    assert repo.calls[-1][3:] == (0, 0)

    fav_obj = svc.get_object("my-favorites")
    assert fav_obj.child_count == 5

    random_obj = svc.get_object("random")
    assert random_obj.child_count == 7
    assert repo.calls[-1][0] == "query_random_dlna"
    assert repo.calls[-1][3:] == (0, 0)

    recent_obj = svc.get_object("recent-downloads")
    assert recent_obj.child_count == 4

    root = svc.get_object("0")
    assert root.child_count == 4


# ===== system_update_id =====


def test_system_update_id_stable_and_sensitive(monkeypatch):
    repo = FakeRepo()
    _install_repo(monkeypatch, repo)

    folders = [_folder(1, tags="", updated_at=datetime(2024, 1, 1))]
    my_fav = _fake_my_favorite_dao(max_created=datetime(2024, 1, 2))
    task = _fake_download_task_dao(max_completed=datetime(2024, 1, 3))
    monkeypatch.setattr("src.services.dlna.MyFavoriteDao", my_fav)
    monkeypatch.setattr("src.services.dlna.DownloadTaskDao", task)

    def make_id(
        *,
        cfg: Config,
        seed: int = 7,
        folders_arg=None,
        my_fav_arg=None,
        task_arg=None,
    ) -> int:
        if my_fav_arg is not None:
            monkeypatch.setattr("src.services.dlna.MyFavoriteDao", my_fav_arg)
        if task_arg is not None:
            monkeypatch.setattr("src.services.dlna.DownloadTaskDao", task_arg)
        svc = DlnaCatalogService(cfg=cfg, random_seed=seed)
        monkeypatch.setattr(
            svc, "_load_folders", lambda: folders if folders_arg is None else folders_arg
        )
        return svc.system_update_id()

    base_cfg = _cfg(favorite_folder=True, my_favorites=True)
    id1 = make_id(cfg=base_cfg)
    assert isinstance(id1, int)
    assert id1 > 0
    assert make_id(cfg=base_cfg) == id1

    # 可见容器集合变化
    assert make_id(cfg=_cfg(favorite_folder=True, my_favorites=False)) != id1
    # 有效评级变化
    assert (
        make_id(
            cfg=_cfg(
                favorite_folder=True,
                my_favorites=True,
                rating_mode=[Rating.S, Rating.R15],
            )
        )
        != id1
    )
    # rating_mode=[] 与 [S] 有效评级相同
    assert (
        make_id(
            cfg=_cfg(
                favorite_folder=True,
                my_favorites=True,
                rating_mode=[],
            )
        )
        == id1
    )
    # 随机 seed 变化
    assert make_id(cfg=base_cfg, seed=8) != id1
    # 收藏夹 updated_at 变化
    changed_folder = [
        _folder(1, tags="", updated_at=datetime(2024, 1, 9))
    ]
    assert make_id(cfg=base_cfg, folders_arg=changed_folder) != id1
    # 我的最爱最大收藏时间变化
    assert (
        make_id(
            cfg=base_cfg,
            my_fav_arg=_fake_my_favorite_dao(
                max_created=datetime(2024, 1, 9)
            ),
        )
        != id1
    )
    # 最近下载最大完成时间变化
    assert (
        make_id(
            cfg=base_cfg,
            task_arg=_fake_download_task_dao(
                max_completed=datetime(2024, 1, 9)
            ),
        )
        != id1
    )
