"""
DLNA 目录业务逻辑层

把收藏体系以只读虚拟目录形式暴露给 DLNA 客户端：
- 根目录与虚拟容器（我的最爱 / 随机浏览 / 最近下载）的可见性跟随 favorites.* 开关；
- 收藏夹容器跟随 favorites.enable_favorite_folder，按 FavoriteFolder.sort_order 排序；
- 收藏夹总开关关闭时最近下载强制作为兜底容器出现；
- 所有容器分页受 dlna.max_items_per_container 单次响应上限约束，但 total 为真实总数；
- 容器图片按 dlna.media_source 选择原图或共享的 600×600 JPEG 预览，预览按需补齐。

分层约束：api / infrastructure → services → dao；本文件只读复用 DAO，不直接拼 SQL。
"""

import hashlib
import secrets
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from src.common.constant import Rating, path_constant
from src.common.settings import Config, config
from src.dao.download_task_dao import DownloadTaskDao
from src.dao.favorite_dao import FavoriteDao
from src.dao.my_favorite_dao import MyFavoriteDao
from src.dao.yande_data_dao import YandeDataRepository
from src.models.database.yande import FavoriteFolder, YandeData
from src.services.favorites import parse_favorites_tags
from src.services.gallery import GalleryService

ROOT_OBJECT_ID = "0"
ROOT_PARENT_ID = "-1"
MY_FAVORITES_ID = "my-favorites"
RANDOM_ID = "random"
RECENT_DOWNLOADS_ID = "recent-downloads"
FOLDER_PREFIX = "folder:"
ITEM_PREFIX = "item:"
MY_FAVORITE_PREFIX = "my-favorite:"
RANDOM_ITEM_PREFIX = "random:"
RECENT_ITEM_PREFIX = "recent:"

ROOT_UPNP_CLASS = "object.container"
CONTAINER_UPNP_CLASS = "object.container.storageFolder"

MY_FAVORITES_TITLE = "我的最爱"
RANDOM_TITLE = "随机浏览"
RECENT_DOWNLOADS_TITLE = "最近下载"

IMAGE_TITLE_PREFIX = "yande-"
ALBUM_ART_PREFIX = "/thumbnail/"
PREVIEW_MIME_TYPE = "image/jpeg"
JPEG_EXTS = frozenset({"jpg", "jpeg"})
MIME_BY_EXT = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
}


def _parse_int_token(raw: str) -> int | None:
    """仅接受 ASCII 十进制非负整数，避免 Unicode 数字或非法串触发 ValueError。"""
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    return int(raw)


def _normalize_ext(ext: str | None) -> str:
    """归一化扩展名（去点、转小写）；空值按 jpg 处理。"""
    normalized = (ext or "jpg").strip().lstrip(".").lower()
    return normalized or "jpg"


def _mime_for_ext(ext: str) -> str:
    return MIME_BY_EXT.get(ext, "application/octet-stream")


def _isoformat(value) -> str | None:
    return value.isoformat() if value is not None else None


class DlnaObjectNotFound(Exception):
    """请求的 ObjectID 不存在、对应收藏夹已删除或容器当前不可见。"""

    def __init__(self, object_id: str) -> None:
        super().__init__(f"DLNA object not found: {object_id}")
        self.object_id = object_id


@dataclass(frozen=True)
class DlnaMedia:
    """媒体变体描述（原图或预览）。"""

    path: Path
    url_path: str
    mime_type: str
    converted: bool
    size: int | None
    needs_generation: bool = False


@dataclass(frozen=True)
class DlnaContainer:
    """DLNA 容器（根 / 虚拟容器 / 收藏夹）。"""

    object_id: str
    parent_id: str
    title: str
    upnp_class: str
    child_count: int | None = None


@dataclass(frozen=True)
class DlnaImage:
    """DLNA 图片 item。"""

    object_id: str
    parent_id: str
    title: str
    image_id: int
    date: str | None
    media: DlnaMedia
    album_art_uri: str


class DlnaCatalogService:
    """DLNA 目录服务：根容器、可见性、分页与媒体变体。"""

    def __init__(
        self,
        cfg: Config | None = None,
        random_seed: int | None = None,
    ) -> None:
        self.cfg: Config = cfg if cfg is not None else config
        self.random_seed: int = (
            random_seed if random_seed is not None else secrets.randbits(31)
        )

    @property
    def recent_visible(self) -> bool:
        """最近下载可见性：自身开关开启，或收藏夹总开关关闭时强制兜底。"""
        return (
            self.cfg.favorites.enable_recent_downloads
            or not self.cfg.favorites.enable_favorite_folder
        )

    def _load_folders(self) -> list[FavoriteFolder]:
        """读取全部收藏夹（DAO 已按 sort_order 升序）；测试可替换此注入点。"""
        with FavoriteDao() as dao:
            return dao.get_all()

    def _virtual_container(
        self, object_id: str, title: str, child_count: int | None = None
    ) -> DlnaContainer:
        return DlnaContainer(
            object_id=object_id,
            parent_id=ROOT_OBJECT_ID,
            title=title,
            upnp_class=CONTAINER_UPNP_CLASS,
            child_count=child_count,
        )

    def _folder_container(
        self, folder: FavoriteFolder, child_count: int | None = None
    ) -> DlnaContainer:
        return DlnaContainer(
            object_id=f"{FOLDER_PREFIX}{folder.id}",
            parent_id=ROOT_OBJECT_ID,
            title=folder.name,
            upnp_class=CONTAINER_UPNP_CLASS,
            child_count=child_count,
        )

    def _build_root_containers(
        self, folders: list[FavoriteFolder]
    ) -> list[DlnaContainer]:
        favorites = self.cfg.favorites
        containers: list[DlnaContainer] = []
        if favorites.enable_my_favorites:
            containers.append(
                self._virtual_container(MY_FAVORITES_ID, MY_FAVORITES_TITLE)
            )
        if favorites.enable_random_browse:
            containers.append(self._virtual_container(RANDOM_ID, RANDOM_TITLE))
        if self.recent_visible:
            containers.append(
                self._virtual_container(RECENT_DOWNLOADS_ID, RECENT_DOWNLOADS_TITLE)
            )
        if favorites.enable_favorite_folder:
            for folder in folders:
                containers.append(self._folder_container(folder))
        return containers

    def list_root(self) -> list[DlnaContainer]:
        """按固定顺序返回当前可见的根子容器（不含根自身）。"""
        folders = (
            self._load_folders()
            if self.cfg.favorites.enable_favorite_folder
            else []
        )
        return self._build_root_containers(folders)

    def _find_folder(self, folder_id: int) -> FavoriteFolder | None:
        for folder in self._load_folders():
            if folder.id == folder_id:
                return folder
        return None

    def _visible_folder(self, folder_id: int) -> FavoriteFolder | None:
        if not self.cfg.favorites.enable_favorite_folder:
            return None
        return self._find_folder(folder_id)

    def get_object(self, object_id: str) -> DlnaContainer | DlnaImage:
        """按 ObjectID 返回根、可见容器或容器内图片 item。"""
        if object_id == ROOT_OBJECT_ID:
            return DlnaContainer(
                object_id=ROOT_OBJECT_ID,
                parent_id=ROOT_PARENT_ID,
                title=self.cfg.dlna.device_name,
                upnp_class=ROOT_UPNP_CLASS,
                child_count=len(self.list_root()),
            )

        favorites = self.cfg.favorites
        if object_id == MY_FAVORITES_ID and favorites.enable_my_favorites:
            _, total = self._page_my_favorites(0, 0)
            return self._virtual_container(
                MY_FAVORITES_ID, MY_FAVORITES_TITLE, total
            )
        if object_id == RANDOM_ID and favorites.enable_random_browse:
            _, total = self._page_random(0, 0)
            return self._virtual_container(RANDOM_ID, RANDOM_TITLE, total)
        if object_id == RECENT_DOWNLOADS_ID and self.recent_visible:
            _, total = self._page_recent(0, 0)
            return self._virtual_container(
                RECENT_DOWNLOADS_ID, RECENT_DOWNLOADS_TITLE, total
            )

        if object_id.startswith(FOLDER_PREFIX):
            folder_id = _parse_int_token(object_id[len(FOLDER_PREFIX):])
            if folder_id is not None:
                folder = self._visible_folder(folder_id)
                if folder is not None:
                    _, total = self._page_folder(folder, 0, 0)
                    return self._folder_container(folder, total)
            raise DlnaObjectNotFound(object_id)

        image = self._image_object(object_id)
        if image is not None:
            return image
        raise DlnaObjectNotFound(object_id)

    def _image_object(self, object_id: str) -> DlnaImage | None:
        """解析容器图片 ObjectID；父容器不可见、图片无效或格式错误返回 None。"""
        favorites = self.cfg.favorites
        if object_id.startswith(ITEM_PREFIX):
            parts = object_id.split(":")
            if len(parts) != 3 or parts[0] != "item":
                return None
            folder_id = _parse_int_token(parts[1])
            image_id = _parse_int_token(parts[2])
            if folder_id is None or image_id is None:
                return None
            if self._visible_folder(folder_id) is None:
                return None
            image = self._get_visible_image(image_id)
            if image is None:
                return None
            return self._make_image(
                image, object_id, f"{FOLDER_PREFIX}{folder_id}"
            )

        if object_id.startswith(MY_FAVORITE_PREFIX):
            image_id = _parse_int_token(object_id[len(MY_FAVORITE_PREFIX):])
            if image_id is None or not favorites.enable_my_favorites:
                return None
            image = self._get_visible_image(image_id)
            if image is None:
                return None
            return self._make_image(image, object_id, MY_FAVORITES_ID)

        if object_id.startswith(RANDOM_ITEM_PREFIX):
            image_id = _parse_int_token(object_id[len(RANDOM_ITEM_PREFIX):])
            if image_id is None or not favorites.enable_random_browse:
                return None
            image = self._get_visible_image(image_id)
            if image is None:
                return None
            return self._make_image(image, object_id, RANDOM_ID)

        if object_id.startswith(RECENT_ITEM_PREFIX):
            image_id = _parse_int_token(object_id[len(RECENT_ITEM_PREFIX):])
            if image_id is None or not self.recent_visible:
                return None
            image = self._get_visible_image(image_id)
            if image is None:
                return None
            return self._make_image(image, object_id, RECENT_DOWNLOADS_ID)

        return None

    def list_children(
        self,
        object_id: str,
        start: int,
        count: int,
    ) -> tuple[list[DlnaContainer | DlnaImage], int]:
        """分页列出容器子项；total 为真实总数，单次返回受 max_items 上限约束。"""
        max_items = self.cfg.dlna.max_items_per_container
        limit = count if count > 0 else max_items
        limit = min(limit, max_items)
        offset = max(start, 0)

        if object_id == ROOT_OBJECT_ID:
            containers = self.list_root()
            return containers[offset:offset + limit], len(containers)

        return self._children_page(object_id, offset, limit)

    def _children_page(
        self, object_id: str, offset: int, limit: int
    ) -> tuple[list[DlnaImage], int]:
        favorites = self.cfg.favorites
        if object_id == MY_FAVORITES_ID and favorites.enable_my_favorites:
            return self._page_my_favorites(offset, limit)
        if object_id == RANDOM_ID and favorites.enable_random_browse:
            return self._page_random(offset, limit)
        if object_id == RECENT_DOWNLOADS_ID and self.recent_visible:
            return self._page_recent(offset, limit)
        if object_id.startswith(FOLDER_PREFIX):
            folder_id = _parse_int_token(object_id[len(FOLDER_PREFIX):])
            if folder_id is not None:
                folder = self._visible_folder(folder_id)
                if folder is not None:
                    return self._page_folder(folder, offset, limit)
        raise DlnaObjectNotFound(object_id)

    def _page_folder(
        self, folder: FavoriteFolder, offset: int, limit: int
    ) -> tuple[list[DlnaImage], int]:
        params = parse_favorites_tags(getattr(folder, "tags", "") or "")
        effective = self.cfg.dlna.effective_ratings
        folder_ratings = (
            (set(params.rating) & effective) if params.rating else effective
        )
        if not folder_ratings:
            return [], 0
        with YandeDataRepository() as repo:
            rows, total = repo.query_dlna(
                params, frozenset(folder_ratings), offset, limit
            )
        parent_id = f"{FOLDER_PREFIX}{folder.id}"
        items = [
            self._make_image(
                image, f"{ITEM_PREFIX}{folder.id}:{image.id}", parent_id
            )
            for image in rows
        ]
        return items, total

    def _page_my_favorites(
        self, offset: int, limit: int
    ) -> tuple[list[DlnaImage], int]:
        ratings = self.cfg.dlna.effective_ratings
        with YandeDataRepository() as repo:
            rows, total = MyFavoriteDao.list_downloaded_paginated(
                repo.session, ratings, offset, limit
            )
        items = [
            self._make_image(
                image, f"{MY_FAVORITE_PREFIX}{image.id}", MY_FAVORITES_ID
            )
            for image in rows
        ]
        return items, total

    def _page_random(
        self, offset: int, limit: int
    ) -> tuple[list[DlnaImage], int]:
        with YandeDataRepository() as repo:
            rows, total = repo.query_random_dlna(
                self.cfg.dlna.effective_ratings,
                self.random_seed,
                offset,
                limit,
            )
        items = [
            self._make_image(
                image, f"{RANDOM_ITEM_PREFIX}{image.id}", RANDOM_ID
            )
            for image in rows
        ]
        return items, total

    def _page_recent(
        self, offset: int, limit: int
    ) -> tuple[list[DlnaImage], int]:
        with YandeDataRepository() as repo:
            rows, total = DownloadTaskDao.list_recent_downloaded_paginated(
                repo.session,
                self.cfg.dlna.effective_ratings,
                offset,
                limit,
            )
        items = [
            self._make_image(
                image, f"{RECENT_ITEM_PREFIX}{image.id}", RECENT_DOWNLOADS_ID
            )
            for image in rows
        ]
        return items, total

    def _make_image(
        self, image: YandeData, object_id: str, parent_id: str
    ) -> DlnaImage:
        created_at = getattr(image, "created_at", None)
        if created_at is None:
            date = None
        elif hasattr(created_at, "isoformat"):
            date = created_at.isoformat()
        else:
            date = str(created_at)
        return DlnaImage(
            object_id=object_id,
            parent_id=parent_id,
            title=f"{IMAGE_TITLE_PREFIX}{image.id}",
            image_id=image.id,
            date=date,
            media=self._media_for(image),
            album_art_uri=f"{ALBUM_ART_PREFIX}{image.id}.jpg",
        )

    def _preview_path(self, image_id: int) -> Path:
        return path_constant.previews_dir / f"{image_id}.jpg"

    def _original_path(self, image_id: int, ext: str) -> Path:
        return path_constant.originals_dir / f"{image_id}.{ext}"

    def _preview_media(self, image_id: int) -> DlnaMedia:
        path = self._preview_path(image_id)
        exists = path.exists()
        return DlnaMedia(
            path=path,
            url_path=f"/media/{image_id}.jpg",
            mime_type=PREVIEW_MIME_TYPE,
            converted=True,
            size=path.stat().st_size if exists else None,
            needs_generation=not exists,
        )

    def _original_media(self, image_id: int, ext: str) -> DlnaMedia:
        path = self._original_path(image_id, ext)
        exists = path.exists()
        return DlnaMedia(
            path=path,
            url_path=f"/media/{image_id}.{ext}",
            mime_type=_mime_for_ext(ext),
            converted=False,
            size=path.stat().st_size if exists else None,
            needs_generation=False,
        )

    def _media_for(self, image: YandeData) -> DlnaMedia:
        """按 media_source 选择媒体变体；auto 仅 JPEG 原图直出。"""
        ext = _normalize_ext(getattr(image, "file_ext", None))
        source = self.cfg.dlna.media_source
        if source == "preview":
            return self._preview_media(image.id)
        if source == "auto" and ext not in JPEG_EXTS:
            return self._preview_media(image.id)
        return self._original_media(image.id, ext)

    def _rating_allowed(self, rating: Rating | str | None) -> bool:
        effective = self.cfg.dlna.effective_ratings
        if rating in effective:
            return True
        try:
            return Rating(rating) in effective
        except (TypeError, ValueError):
            return False

    def _get_visible_image(self, image_id: int) -> YandeData | None:
        """读取图片并校验 down_flag=True 与有效评级；不满足返回 None。"""
        with YandeDataRepository() as repo:
            image = repo.get_by_id(image_id)
        if image is None:
            return None
        if not getattr(image, "down_flag", False):
            return None
        if not self._rating_allowed(getattr(image, "rating", None)):
            return None
        return image

    def resolve_media(self, image_id: int, ext: str) -> DlnaMedia | None:
        """按 media_source 解析媒体变体；扩展名必须与所选变体一致。"""
        image = self._get_visible_image(image_id)
        if image is None:
            return None
        media = self._media_for(image)
        if _normalize_ext(ext) != media.path.suffix.lstrip(".").lower():
            return None
        return media

    def resolve_thumbnail(self, image_id: int) -> DlnaMedia | None:
        """缩略图始终返回共享的 JPEG 预览变体（缺失时标记需生成）。"""
        if self._get_visible_image(image_id) is None:
            return None
        return self._preview_media(image_id)

    def resolve_original(self, image_id: int) -> DlnaMedia | None:
        """解析原图变体（不生成预览）；图片不可见返回 None。"""
        image = self._get_visible_image(image_id)
        if image is None:
            return None
        ext = _normalize_ext(getattr(image, "file_ext", None))
        return self._original_media(image_id, ext)

    def ensure_preview(self, image_id: int, file_ext: str) -> Path | None:
        """命中缓存直接返回预览路径；否则按需生成，失败返回 None。"""
        preview_path = self._preview_path(image_id)
        if preview_path.exists():
            return preview_path
        try:
            return GalleryService.generate_preview(image_id, file_ext)
        except Exception as e:
            logger.warning(
                f"DLNA preview generation failed for image {image_id}: {e}"
            )
            return None

    def system_update_id(self) -> int:
        """返回包含可见容器、收藏夹/收藏/下载时间、有效评级与 seed 的稳定正整数指纹。"""
        folders = (
            self._load_folders()
            if self.cfg.favorites.enable_favorite_folder
            else []
        )
        containers = self._build_root_containers(folders)
        folder_state = tuple(
            (
                folder.id,
                _isoformat(getattr(folder, "updated_at", None)),
            )
            for folder in folders
        )
        with YandeDataRepository() as repo:
            favorite_max = MyFavoriteDao.max_created_at(repo.session)
        with DownloadTaskDao() as dao:
            recent_max = dao.max_completed_at()
        payload = (
            tuple((c.object_id, c.title) for c in containers),
            folder_state,
            _isoformat(favorite_max),
            _isoformat(recent_max),
            tuple(sorted(r.value for r in self.cfg.dlna.effective_ratings)),
            self.random_seed,
        )
        digest = hashlib.sha256(repr(payload).encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big") or 1
