"""
DLNA 媒体与缩略图 HTTP 路由

- GET/HEAD /media/<image_id>.<ext>：按 media_source 返回原图或共享 JPEG 预览；
- GET/HEAD /thumbnail/<image_id>.jpg：始终返回共享 JPEG 预览，失败时仅回退 JPEG 原图；
- 预览缺失时按 image_id 轻量锁 + 全局信号量(2) 在 asyncio.to_thread 中补齐；
- 所有响应显式设置 Content-Type 与 DLNA 头，缺失/失败返回 404，不做 MIME 猜测。
"""

import asyncio
import re
from weakref import WeakKeyDictionary, WeakValueDictionary

from aiohttp import web

from src.infrastructure.dlna.didl import DLNA_FLAGS_IMAGE, DLNA_OP
from src.services.dlna import DlnaCatalogService, DlnaMedia

FILENAME_PATTERN = re.compile(r"^([0-9]+)\.([A-Za-z0-9]+)$")
MAX_IMAGE_ID_DIGITS = 19
MAX_IMAGE_ID = 2**63 - 1
PREVIEW_SEMAPHORE_LIMIT = 2
DLNA_TRANSFER_MODE = "Interactive"
THUMBNAIL_EXT = "jpg"


class _LoopPreviewGuard:
    """单个事件循环内的按图片锁表与全局生成信号量。"""

    def __init__(self) -> None:
        self.locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()
        self.semaphore: asyncio.Semaphore = asyncio.Semaphore(PREVIEW_SEMAPHORE_LIMIT)


class _PreviewGuard:
    """按事件循环隔离预览生成并发控制，避免跨 asyncio.run 复用已绑定循环的锁。"""

    def __init__(self) -> None:
        self._loops: WeakKeyDictionary[
            asyncio.AbstractEventLoop, _LoopPreviewGuard
        ] = WeakKeyDictionary()

    def _state(self) -> _LoopPreviewGuard:
        loop = asyncio.get_running_loop()
        state = self._loops.get(loop)
        if state is None:
            state = _LoopPreviewGuard()
            self._loops[loop] = state
        return state

    def lock_for(self, image_id: int) -> asyncio.Lock:
        locks = self._state().locks
        lock = locks.get(image_id)
        if lock is None:
            lock = asyncio.Lock()
            locks[image_id] = lock
        return lock

    def semaphore(self) -> asyncio.Semaphore:
        return self._state().semaphore


_preview_guard = _PreviewGuard()


def _parse_filename(filename: str) -> tuple[int, str] | None:
    """解析 <image_id>.<ext> 文件名；非法格式或越界 ID 返回 None。"""
    match = FILENAME_PATTERN.fullmatch(filename)
    if match is None:
        return None
    digits = match.group(1)
    if len(digits) > MAX_IMAGE_ID_DIGITS:
        return None
    image_id = int(digits)
    if image_id > MAX_IMAGE_ID:
        return None
    return image_id, match.group(2).lower()


def _content_features(media: DlnaMedia) -> str:
    """生成与 DIDL protocolInfo 一致的 contentFeatures.dlna.org 值。"""
    ci = "1" if media.converted else "0"
    return f"{DLNA_OP};DLNA.ORG_CI={ci};DLNA.ORG_FLAGS={DLNA_FLAGS_IMAGE}"


def _file_response(media: DlnaMedia) -> web.FileResponse:
    """返回带 DLNA 头的文件响应，保持 media.mime_type 不被扩展名猜测覆盖。"""
    return web.FileResponse(
        media.path,
        headers={
            "Content-Type": media.mime_type,
            "Accept-Ranges": "bytes",
            "contentFeatures.dlna.org": _content_features(media),
            "transferMode.dlna.org": DLNA_TRANSFER_MODE,
        },
    )


def _not_found() -> web.Response:
    """返回空 404 响应。"""
    return web.Response(status=404)


async def _ensure_preview_file(
    catalog: DlnaCatalogService,
    image_id: int,
    media: DlnaMedia,
    file_ext: str,
) -> bool:
    """确保预览文件存在；按图片锁 + 全局信号量串行化并复核文件。"""
    if media.path.exists():
        return True
    lock = _preview_guard.lock_for(image_id)
    async with lock:
        if media.path.exists():
            return True
        async with _preview_guard.semaphore():
            if media.path.exists():
                return True
            result = await asyncio.to_thread(
                catalog.ensure_preview, image_id, file_ext
            )
            return result is not None and media.path.exists()


async def media_route(
    request: web.Request, catalog: DlnaCatalogService
) -> web.StreamResponse:
    """处理 GET/HEAD /media/<image_id>.<ext>，缺失预览时按需补齐。"""
    parsed = _parse_filename(request.match_info.get("filename", ""))
    if parsed is None:
        return _not_found()
    image_id, ext = parsed
    media = catalog.resolve_media(image_id, ext)
    if media is None:
        return _not_found()
    if media.needs_generation:
        original = catalog.resolve_original(image_id)
        if original is None:
            return _not_found()
        file_ext = original.path.suffix.lstrip(".").lower()
        if not await _ensure_preview_file(catalog, image_id, media, file_ext):
            return _not_found()
    if not media.path.exists():
        return _not_found()
    return _file_response(media)


async def thumbnail_route(
    request: web.Request, catalog: DlnaCatalogService
) -> web.StreamResponse:
    """处理 GET/HEAD /thumbnail/<image_id>.jpg，缺失时补齐或回退 JPEG 原图。"""
    parsed = _parse_filename(request.match_info.get("filename", ""))
    if parsed is None:
        return _not_found()
    image_id, ext = parsed
    if ext != THUMBNAIL_EXT:
        return _not_found()
    thumb = catalog.resolve_thumbnail(image_id)
    if thumb is None:
        return _not_found()
    if thumb.needs_generation or not thumb.path.exists():
        original = catalog.resolve_original(image_id)
        generated = False
        if original is not None:
            file_ext = original.path.suffix.lstrip(".").lower()
            generated = await _ensure_preview_file(
                catalog, image_id, thumb, file_ext
            )
        if not generated:
            if (
                original is not None
                and original.mime_type == "image/jpeg"
                and original.path.exists()
            ):
                return _file_response(original)
            return _not_found()
    if not thumb.path.exists():
        return _not_found()
    return _file_response(thumb)
