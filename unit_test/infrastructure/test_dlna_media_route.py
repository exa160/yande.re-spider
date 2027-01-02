"""DLNA 媒体与缩略图路由测试（Task 7）。"""

import asyncio
import threading
import time
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from src.infrastructure.dlna.media import media_route, thumbnail_route
from src.services.dlna import DlnaMedia

EXPECTED_FLAGS = "DLNA.ORG_OP=01;DLNA.ORG_CI={ci};DLNA.ORG_FLAGS=00f00000000000000000000000000000"


def _media_dirs(tmp_path: Path) -> tuple[Path, Path]:
    originals = tmp_path / "originals"
    previews = tmp_path / "previews"
    originals.mkdir()
    previews.mkdir()
    return originals, previews


def _request(
    filename: str, *, method: str = "GET", prefix: str = "/media/"
) -> web.Request:
    return make_mocked_request(
        method, f"{prefix}{filename}", match_info={"filename": filename}
    )


def _assert_dlna_headers(
    resp: web.StreamResponse, *, mime_type: str, ci: str
) -> None:
    assert resp.headers["Content-Type"] == mime_type
    assert resp.headers["Accept-Ranges"] == "bytes"
    assert resp.headers["transferMode.dlna.org"] == "Interactive"
    assert resp.headers["contentFeatures.dlna.org"] == EXPECTED_FLAGS.format(ci=ci)


class FakeCatalog:
    """测试用目录：返回预置媒体，记录调用并可按需写入预览文件。"""

    def __init__(
        self,
        *,
        media: DlnaMedia | None = None,
        thumbnail: DlnaMedia | None = None,
        original: DlnaMedia | None = None,
    ) -> None:
        self.media = media
        self.thumbnail = thumbnail
        self.original = original
        self.media_by_id: dict[int, DlnaMedia] = {}
        self.thumbnail_by_id: dict[int, DlnaMedia] = {}
        self.original_by_id: dict[int, DlnaMedia] = {}
        self.preview_writes: dict[int, Path] = {}
        self.resolve_media_calls: list[tuple[int, str]] = []
        self.resolve_thumbnail_calls: list[int] = []
        self.resolve_original_calls: list[int] = []
        self.ensure_calls: list[tuple[int, str]] = []
        self.ensure_thread_ids: list[int] = []

    def resolve_media(self, image_id: int, ext: str) -> DlnaMedia | None:
        self.resolve_media_calls.append((image_id, ext))
        media = self.media_by_id.get(image_id, self.media)
        if media is None:
            return None
        if ext != media.path.suffix.lstrip(".").lower():
            return None
        return media

    def resolve_thumbnail(self, image_id: int) -> DlnaMedia | None:
        self.resolve_thumbnail_calls.append(image_id)
        return self.thumbnail_by_id.get(image_id, self.thumbnail)

    def resolve_original(self, image_id: int) -> DlnaMedia | None:
        self.resolve_original_calls.append(image_id)
        return self.original_by_id.get(image_id, self.original)

    def ensure_preview(self, image_id: int, file_ext: str) -> Path | None:
        self.ensure_calls.append((image_id, file_ext))
        self.ensure_thread_ids.append(threading.get_ident())
        target = self.preview_writes.get(image_id)
        if target is None:
            return None
        target.write_bytes(b"generated")
        return target


class BlockingCatalog(FakeCatalog):
    """预览生成阻塞在 release 事件上，用于验证并发控制。"""

    def __init__(
        self,
        *,
        media: DlnaMedia | None = None,
        thumbnail: DlnaMedia | None = None,
        original: DlnaMedia | None = None,
    ) -> None:
        super().__init__(media=media, thumbnail=thumbnail, original=original)
        self.entered = threading.Event()
        self.release = threading.Event()
        self.active = 0
        self.max_active = 0
        self._active_lock = threading.Lock()

    def ensure_preview(self, image_id: int, file_ext: str) -> Path | None:
        self.ensure_calls.append((image_id, file_ext))
        with self._active_lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        self.entered.set()
        self.release.wait(timeout=2)
        target = self.preview_writes[image_id]
        target.write_bytes(b"generated")
        with self._active_lock:
            self.active -= 1
        return target


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_media_route_serves_existing_file(method: str, tmp_path: Path) -> None:
    originals, _ = _media_dirs(tmp_path)
    path = originals / "1.jpg"
    path.write_bytes(b"jpeg")
    media = DlnaMedia(path, "/media/1.jpg", "image/jpeg", False, 4)
    catalog = FakeCatalog(media=media)
    resp = asyncio.run(media_route(_request("1.jpg", method=method), catalog=catalog))
    assert resp.status == 200
    assert isinstance(resp, web.FileResponse)
    _assert_dlna_headers(resp, mime_type="image/jpeg", ci="0")
    assert catalog.resolve_media_calls == [(1, "jpg")]
    assert catalog.ensure_calls == []
    assert catalog.resolve_original_calls == []


def test_media_route_serves_original_png_without_mime_change(tmp_path: Path) -> None:
    originals, _ = _media_dirs(tmp_path)
    path = originals / "10.png"
    path.write_bytes(b"png")
    media = DlnaMedia(path, "/media/10.png", "image/png", False, 3)
    catalog = FakeCatalog(media=media)
    resp = asyncio.run(media_route(_request("10.png"), catalog=catalog))
    assert resp.status == 200
    _assert_dlna_headers(resp, mime_type="image/png", ci="0")


def test_media_route_generates_missing_preview_in_thread(tmp_path: Path) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = FakeCatalog(media=media, original=original_media)
    catalog.preview_writes[10] = preview
    main_thread = threading.get_ident()

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 200
    assert isinstance(resp, web.FileResponse)
    _assert_dlna_headers(resp, mime_type="image/jpeg", ci="1")
    assert catalog.ensure_calls == [(10, "png")]
    assert catalog.resolve_original_calls == [10]
    assert catalog.ensure_thread_ids
    assert catalog.ensure_thread_ids[0] != main_thread
    assert preview.read_bytes() == b"generated"


def test_media_route_returns_404_when_preview_generation_fails(tmp_path: Path) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = FakeCatalog(media=media, original=original_media)

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 404
    assert catalog.ensure_calls == [(10, "png")]


def test_media_route_returns_404_when_original_resolver_missing(tmp_path: Path) -> None:
    _, previews = _media_dirs(tmp_path)
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    catalog = FakeCatalog(media=media, original=None)

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 404
    assert catalog.resolve_original_calls == [10]
    assert catalog.ensure_calls == []


def test_media_route_does_not_fallback_to_jpeg_original_on_preview_failure(
    tmp_path: Path,
) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.jpg"
    original.write_bytes(b"jpeg")
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.jpg", "image/jpeg", False, 4)
    catalog = FakeCatalog(media=media, original=original_media)

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 404
    assert catalog.ensure_calls == [(10, "jpg")]
    assert catalog.resolve_original_calls == [10]


def test_media_route_returns_404_for_ext_mismatch(tmp_path: Path) -> None:
    originals, _ = _media_dirs(tmp_path)
    path = originals / "10.jpg"
    path.write_bytes(b"jpeg")
    media = DlnaMedia(path, "/media/10.jpg", "image/jpeg", False, 4)
    catalog = FakeCatalog(media=media)

    resp = asyncio.run(media_route(_request("10.png"), catalog=catalog))

    assert resp.status == 404
    assert catalog.resolve_media_calls == [(10, "png")]
    assert catalog.ensure_calls == []


def test_media_route_returns_404_when_original_file_missing(tmp_path: Path) -> None:
    originals, _ = _media_dirs(tmp_path)
    missing = originals / "10.jpg"
    media = DlnaMedia(missing, "/media/10.jpg", "image/jpeg", False, None)
    catalog = FakeCatalog(media=media)

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 404
    assert catalog.ensure_calls == []
    assert catalog.resolve_original_calls == []


@pytest.mark.parametrize("reason", ["unknown", "not_downloaded", "rating_disallowed"])
def test_media_route_returns_404_when_resolver_rejects(
    reason: str, tmp_path: Path
) -> None:
    del reason
    catalog = FakeCatalog(media=None)

    resp = asyncio.run(media_route(_request("10.jpg"), catalog=catalog))

    assert resp.status == 404
    assert catalog.resolve_media_calls == [(10, "jpg")]
    assert catalog.ensure_calls == []


@pytest.mark.parametrize(
    "filename", ["bad", "10", "10.", ".jpg", "abc.jpg", "-1.jpg", "10.jpg.bak"]
)
def test_media_route_returns_404_for_invalid_filename(
    filename: str, tmp_path: Path
) -> None:
    originals, _ = _media_dirs(tmp_path)
    path = originals / "10.jpg"
    path.write_bytes(b"jpeg")
    catalog = FakeCatalog(
        media=DlnaMedia(path, "/media/10.jpg", "image/jpeg", False, 4)
    )

    resp = asyncio.run(media_route(_request(filename), catalog=catalog))

    assert resp.status == 404
    assert catalog.resolve_media_calls == []


@pytest.mark.parametrize("digits", ["9" * 5000, "9" * 19])
def test_media_route_returns_404_for_oversized_image_id(
    digits: str, tmp_path: Path
) -> None:
    originals, _ = _media_dirs(tmp_path)
    path = originals / "10.jpg"
    path.write_bytes(b"jpeg")
    catalog = FakeCatalog(
        media=DlnaMedia(path, "/media/10.jpg", "image/jpeg", False, 4)
    )

    resp = asyncio.run(
        media_route(_request(f"{digits}.jpg"), catalog=catalog)
    )

    assert resp.status == 404
    assert catalog.resolve_media_calls == []


def test_media_route_generates_preview_once_for_concurrent_same_image(
    tmp_path: Path,
) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = BlockingCatalog(media=media, original=original_media)
    catalog.preview_writes[10] = preview

    async def runner() -> list[web.StreamResponse]:
        tasks = [
            asyncio.create_task(media_route(_request("10.jpg"), catalog=catalog))
            for _ in range(2)
        ]
        deadline = time.monotonic() + 1.0
        while catalog.max_active == 0 and time.monotonic() < deadline:
            await asyncio.sleep(0.005)
        await asyncio.sleep(0.02)
        catalog.release.set()
        responses = await asyncio.gather(*tasks)
        return list(responses)

    responses = asyncio.run(runner())

    assert [resp.status for resp in responses] == [200, 200]
    assert catalog.ensure_calls == [(10, "png")]


def test_media_and_thumbnail_share_preview_generation_lock(tmp_path: Path) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    media = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = BlockingCatalog(
        media=media, thumbnail=media, original=original_media
    )
    catalog.preview_writes[10] = preview

    async def runner() -> list[web.StreamResponse]:
        tasks = [
            asyncio.create_task(media_route(_request("10.jpg"), catalog=catalog)),
            asyncio.create_task(
                thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
            ),
        ]
        deadline = time.monotonic() + 1.0
        while catalog.max_active == 0 and time.monotonic() < deadline:
            await asyncio.sleep(0.005)
        await asyncio.sleep(0.02)
        catalog.release.set()
        responses = await asyncio.gather(*tasks)
        return list(responses)

    responses = asyncio.run(runner())

    assert [resp.status for resp in responses] == [200, 200]
    assert catalog.ensure_calls == [(10, "png")]


def test_media_route_limits_global_preview_generation_to_two(
    tmp_path: Path,
) -> None:
    originals, previews = _media_dirs(tmp_path)
    catalog = BlockingCatalog()
    for image_id in range(1, 6):
        original = originals / f"{image_id}.png"
        original.write_bytes(b"png")
        preview = previews / f"{image_id}.jpg"
        catalog.media_by_id[image_id] = DlnaMedia(
            preview, f"/media/{image_id}.jpg", "image/jpeg", True, None, True
        )
        catalog.original_by_id[image_id] = DlnaMedia(
            original, f"/media/{image_id}.png", "image/png", False, 3
        )
        catalog.preview_writes[image_id] = preview

    async def runner() -> list[web.StreamResponse]:
        tasks = [
            asyncio.create_task(
                media_route(_request(f"{image_id}.jpg"), catalog=catalog)
            )
            for image_id in range(1, 6)
        ]
        deadline = time.monotonic() + 1.0
        while catalog.max_active < 2 and time.monotonic() < deadline:
            await asyncio.sleep(0.005)
        await asyncio.sleep(0.02)
        catalog.release.set()
        responses = await asyncio.gather(*tasks)
        return list(responses)

    responses = asyncio.run(runner())

    assert [resp.status for resp in responses] == [200] * 5
    assert catalog.max_active == 2
    assert len(catalog.ensure_calls) == 5


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_thumbnail_route_serves_cached_preview(method: str, tmp_path: Path) -> None:
    _, previews = _media_dirs(tmp_path)
    preview = previews / "10.jpg"
    preview.write_bytes(b"preview")
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, 7, False)
    catalog = FakeCatalog(thumbnail=thumb)

    resp = asyncio.run(
        thumbnail_route(
            _request("10.jpg", method=method, prefix="/thumbnail/"),
            catalog=catalog,
        )
    )

    assert resp.status == 200
    assert isinstance(resp, web.FileResponse)
    _assert_dlna_headers(resp, mime_type="image/jpeg", ci="1")
    assert catalog.ensure_calls == []
    assert catalog.resolve_original_calls == []


def test_thumbnail_route_generates_missing_preview(tmp_path: Path) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = FakeCatalog(thumbnail=thumb, original=original_media)
    catalog.preview_writes[10] = preview

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 200
    _assert_dlna_headers(resp, mime_type="image/jpeg", ci="1")
    assert catalog.ensure_calls == [(10, "png")]
    assert catalog.resolve_original_calls == [10]
    assert preview.exists()


def test_thumbnail_route_falls_back_to_jpeg_original(tmp_path: Path) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.jpg"
    original.write_bytes(b"jpeg")
    preview = previews / "10.jpg"
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.jpg", "image/jpeg", False, 4)
    catalog = FakeCatalog(thumbnail=thumb, original=original_media)

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 200
    assert isinstance(resp, web.FileResponse)
    _assert_dlna_headers(resp, mime_type="image/jpeg", ci="0")
    assert catalog.ensure_calls == [(10, "jpg")]
    assert catalog.resolve_original_calls == [10]
    assert getattr(resp, "_path", None) == original


def test_thumbnail_route_returns_404_for_non_jpeg_original_on_failure(
    tmp_path: Path,
) -> None:
    originals, previews = _media_dirs(tmp_path)
    original = originals / "10.png"
    original.write_bytes(b"png")
    preview = previews / "10.jpg"
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(original, "/media/10.png", "image/png", False, 3)
    catalog = FakeCatalog(thumbnail=thumb, original=original_media)

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 404
    assert catalog.ensure_calls == [(10, "png")]
    assert catalog.resolve_original_calls == [10]


def test_thumbnail_route_returns_404_when_jpeg_original_missing(
    tmp_path: Path,
) -> None:
    originals, previews = _media_dirs(tmp_path)
    missing = originals / "10.jpg"
    preview = previews / "10.jpg"
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    original_media = DlnaMedia(missing, "/media/10.jpg", "image/jpeg", False, None)
    catalog = FakeCatalog(thumbnail=thumb, original=original_media)

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 404
    assert catalog.ensure_calls == [(10, "jpg")]


def test_thumbnail_route_returns_404_when_original_resolver_missing(
    tmp_path: Path,
) -> None:
    _, previews = _media_dirs(tmp_path)
    preview = previews / "10.jpg"
    thumb = DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, None, True)
    catalog = FakeCatalog(thumbnail=thumb, original=None)

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 404
    assert catalog.resolve_original_calls == [10]
    assert catalog.ensure_calls == []


def test_thumbnail_route_returns_404_for_unknown_image(tmp_path: Path) -> None:
    del tmp_path
    catalog = FakeCatalog(thumbnail=None)

    resp = asyncio.run(
        thumbnail_route(_request("10.jpg", prefix="/thumbnail/"), catalog=catalog)
    )

    assert resp.status == 404
    assert catalog.resolve_thumbnail_calls == [10]
    assert catalog.resolve_original_calls == []


@pytest.mark.parametrize("filename", ["10.png", "10.jpeg", "bad", "10"])
def test_thumbnail_route_returns_404_for_invalid_filename(
    filename: str, tmp_path: Path
) -> None:
    _, previews = _media_dirs(tmp_path)
    preview = previews / "10.jpg"
    preview.write_bytes(b"preview")
    catalog = FakeCatalog(
        thumbnail=DlnaMedia(preview, "/media/10.jpg", "image/jpeg", True, 7, False)
    )

    resp = asyncio.run(
        thumbnail_route(
            _request(filename, prefix="/thumbnail/"), catalog=catalog
        )
    )

    assert resp.status == 404
    assert catalog.resolve_thumbnail_calls == []
