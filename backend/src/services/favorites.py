"""
收藏夹业务逻辑层
"""

from datetime import datetime
from typing import List, Optional

from loguru import logger

from src.common.constant import ErrMsg, Rating
from src.dao.download_task_dao import DownloadTaskDao
from src.dao.favorite_dao import FavoriteDao, favorite_dao
from src.dao.yande_data_dao import YandeDataRepository, SortBy
from src.infrastructure.scheduler import schedule_manager
from src.infrastructure.yande_api import YandeApi
from src.middleware.errors import APIException
from src.models.request.favorites import (
    FavoriteFolderCreate,
    FavoriteFolderUpdate,
)
from src.models.response.favorites import (
    FavoriteFolder,
    FavoriteFolderWithMinimalPreview,
    FolderPreviewImageMinimal,
)


def parse_favorites_tags(tags: str) -> YandeDataRepository.YandeDataQueryParams:
    """解析收藏夹标签字符串为本地查询参数（收藏夹与 DLNA 共用）。

    支持 meta tag：``rating:`` / ``order:`` / ``width:`` / ``height:`` / ``ext:``；
    其余 token 原样保留，包括 ``-`` 排除 token 与 ``*`` 通配 token，
    交由 ``YandeDataRepository._tag_filter`` 解释。
    """
    params = YandeDataRepository.YandeDataQueryParams()

    if not tags:
        return params

    tags_list = []
    for part in tags.split():
        if part.startswith("rating:"):
            rating_str = part.split(":", 1)[1]
            if not params.rating:
                params.rating = []
            params.rating.append(Rating(rating_str))
        elif part.startswith("order:"):
            order = part.split(":", 1)[-1]
            params.sort_by = order.split("_")[0]
            params.sort_order = order.split("_")[1] if "_" in order else "desc"
        elif part.startswith("width:>="):
            width = part.split(":", 1)[1].removeprefix(">=")
            params.min_width = int(width)
        elif part.startswith("width:<="):
            width = part.split(":", 1)[1].removeprefix("<=")
            params.max_width = int(width)
        elif part.startswith("height:>="):
            height = part.split(":", 1)[1].removeprefix(">=")
            params.min_height = int(height)
        elif part.startswith("height:<="):
            height = part.split(":", 1)[1].removeprefix("<=")
            params.max_height = int(height)
        elif part.startswith("ext:"):
            ext = part.split(":", 1)[1]
            params.file_types = [ext]
        else:
            tags_list.append(part)

    if tags_list:
        params.tags = " ".join(tags_list)

    return params


def _preview_count_for_local_count(local_count: int, tile_size: str = "adaptive") -> int:
    """根据 tile_size 计算每个收藏夹返回的预览图数量。

    合法取值（新契约，与 ``FavoritesConfig.tile_size`` 校验一致）：
    ``'adaptive' | '4' | '6' | '8'``。

    - ``'adaptive'``：前端按 tile 宽度像素裁剪，后端统一返 8 张作为上限。
    - ``'4' | '6' | '8'``：固定返回 4 / 6 / 8 张。

    兼容旧值（历史前端曾发送 ``'small' | 'medium' | 'large'``）：
    ``'small' -> 4``、``'medium' -> 6``、``'large' -> 8``。

    任何无法识别的取值（含 ``None`` / 空串 / 非法值）统一按 ``'adaptive'``
    兜底返回 8 张，避免请求参数异常时返回 0 张预览图。

    ``local_count`` 目前不参与分档（``'adaptive'`` 固定返 8），保留参数以兼容调用方签名。
    """
    if not tile_size:
        # 空值（None / ''）兜底：按 adaptive 处理
        return 8
    normalized = str(tile_size).strip()
    # 新契约：数字字符串
    if normalized in ("4", "6", "8"):
        return int(normalized)
    # 兼容旧值：small / medium / large
    legacy_map = {"small": 4, "medium": 6, "large": 8}
    if normalized in legacy_map:
        return legacy_map[normalized]
    # adaptive 及其它未知取值：统一返 8 作为上限
    return 8


class FavoritesService:
    """收藏夹服务类"""

    @staticmethod
    def _sync_schedule(folder, strict: bool = False) -> None:
        if folder.schedule_enabled and folder.schedule_cron:
            try:
                schedule_manager.register_folder(
                    folder_id=folder.id,
                    cron=folder.schedule_cron,
                )
            except ValueError as e:
                if strict:
                    raise
                logger.warning(f"Failed to register schedule for folder {folder.id}: {e}")
        else:
            schedule_manager.unregister_folder(folder.id)

    @staticmethod
    def get_all_folders() -> List[FavoriteFolder]:
        """获取所有收藏夹"""
        folders = favorite_dao.get_all()
        return folders

    @staticmethod
    def get_folders_with_preview(
        page: int = 1,
        page_size: int = 20,
        tile_size: str = "adaptive",
        keyword: Optional[str] = None,
        preview_order: str = "random",
        include_online: bool = False,
    ) -> tuple[list[FavoriteFolderWithMinimalPreview], int, bool]:
        """分页获取收藏夹及精简预览元数据（瀑布流视图）。

        Args:
            page: 页码，从 1 开始
            page_size: 每页数量
            tile_size: 'adaptive' → 返 8 张作为上限（前端按 tile 宽度像素裁剪显示 4/6/8 张）；
                        '4'/'6'/'8' → 固定返 4/6/8 张（旧值 small/medium/large 兼容同映射）
            keyword: 关键字过滤，按 folder.name / folder.tags 模糊匹配（不区分大小写）
            preview_order: 预览图顺序。
                - 'random'（默认）：随机抽样
                - 'desc'      ：按 ID 倒序（最新优先）
                - 'asc'       ：按 ID 正序（最早优先）
            include_online: True 时预览图同时包含未下载的在线图片（未来「我的最爱」
                            支持收藏未下载图时启用；启用后前端预览加载走
                            /cache/preview → /local → /fetch 的 fallback chain）。

        性能要点（v1 旧实现的 N+1 已修复）：
        - 旧实现：每个 folder 新开一个 session，调 query_random_for_tags → func.random() 在
          大表上 O(n) 排序，一页 20 个 folder = 20 次慢查询 + 20 次 session open/close。
        - 新实现：单次会话遍历所有 folder，每 folder 用 ORDER BY id + LIMIT（命中索引），
          random 模式才走 func.random()（按需）。
        - 跨 folder 的 tags 字符串可能重复（多个 folder 引用同一组 tags），用 LRU 缓存复用
          query 结果，避免同一查询重复跑。

        local_count 刷新（2026-10-24 恢复「访问列表时刷新」语义）：
        - 缓存列只在下载完成时才会变；后台调度/收藏自动下载不会主动更新它。
        - 仅当 ``last_refresh`` 早于最近一次 completed 下载时间时才重算，
          避免每次翻页都对整页 folder 跑全量 COUNT。
        """
        # 本方法会由路由放进 asyncio.to_thread 执行，**不能**使用请求级
        # favorite_dao 单例：跨线程复用同一个 Session（及其连接）会让两个请求
        # 直接踩坏共享的 sqlite 连接（实测会卡死事件循环）。这里用 with 自建
        # session，所有读写（含 local_count 回写）都在 worker 线程内提交。
        with FavoriteDao() as dao:
            # 1. 关键字过滤（在 DAO 层做，避免 N 个 folder 都被加载后过滤）
            if keyword:
                folders, total = dao.search_paginated(
                    page=page, page_size=page_size, keyword=keyword
                )
            else:
                folders, total = dao.list_paginated(
                    page=page, page_size=page_size
                )
            if not folders:
                return [], total, False

            # 2. 按需重算本地数量。
            #
            # local_count 是缓存列，唯一会改变它的事实是「某张图下载完成」
            # （down_flag False→True）。列表接口此前直接返回旧值，后台调度/收藏自动
            # 下载完成后角标会长期停在旧数字（实测生产 78 个收藏夹里 48 个不准）。
            #
            # 用最近一次 completed 下载时间判断是否可能过期：last_refresh 早于它才
            # 重算，避免每次翻页都为整页 folder 跑全量 COUNT（单次 ~0.3s）。
            with DownloadTaskDao() as download_task_dao:
                latest_completed = download_task_dao.max_completed_at()
            now = datetime.now()

            # 3. 共享一个 repo session，遍历所有 folder 收集预览元数据
            items: list[FavoriteFolderWithMinimalPreview] = []
            # 缓存同 tags 字符串的查询结果（多 folder 共享时复用）
            # cache_key 加 include_online 维度，因为相同 tags 在不同 include_online 下结果不同
            tags_query_cache: dict[str, list[FolderPreviewImageMinimal]] = {}
            with YandeDataRepository() as repo:
                for f in folders:
                    needs_count_refresh = f.tags and (
                        f.last_refresh is None
                        or (
                            latest_completed is not None
                            and f.last_refresh < latest_completed
                        )
                    )
                    if needs_count_refresh:
                        try:
                            search_params = FavoritesService._parse_tags_to_params(f.tags)
                            search_params.page = 1
                            search_params.page_size = 1
                            _, fresh_count = repo.query(
                                query_params=search_params, downloaded_only=True
                            )
                            dao.update(
                                f.id, local_count=fresh_count, last_refresh=now
                            )
                        except Exception as e:
                            # 单个 folder 的 tags 异常不应拖垮整页列表；下次加载会重试
                            logger.warning(
                                f"Refresh local_count failed for folder {f.id}: {e}"
                            )

                    limit = _preview_count_for_local_count(
                        f.local_count or 0, tile_size
                    )
                    preview_meta: list[FolderPreviewImageMinimal] = []
                    if f.tags and limit > 0:
                        cache_key = f"{f.tags}|{limit}|{preview_order}|{include_online}"
                        if cache_key not in tags_query_cache:
                            sampled = repo.query_preview_for_tags(
                                tags=f.tags,
                                limit=limit,
                                downloaded_only=not include_online,
                                order=preview_order,
                            )
                            tags_query_cache[cache_key] = [
                                FolderPreviewImageMinimal.model_validate(img)
                                for img in sampled
                            ]
                        preview_meta = tags_query_cache[cache_key]
                    items.append(
                        FavoriteFolderWithMinimalPreview(
                            **FavoriteFolder.model_validate(f).model_dump(),
                            preview_images=preview_meta,
                        )
                    )
            has_more = page * page_size < total
            return items, total, has_more

    @staticmethod
    def create_folder(folder: FavoriteFolderCreate) -> FavoriteFolder:
        """创建收藏夹"""
        count = favorite_dao.count()
        new_folder = favorite_dao.create(
            name=folder.name,
            tags=folder.tags,
            color=folder.color,
            icon=folder.icon,
            sort_order=folder.sort_order if folder.sort_order else count,
            schedule_enabled=folder.schedule_enabled,
            schedule_cron=folder.schedule_cron,
        )

        new_folder = FavoritesService._refresh_local_count(new_folder.id)
        FavoritesService._sync_schedule(new_folder)
        return FavoriteFolder.model_validate(new_folder)

    @staticmethod
    def get_folder(folder_id: int) -> Optional[FavoriteFolder]:
        """获取收藏夹详情"""
        folder = FavoritesService._refresh_local_count(folder_id)
        if folder is None:
            return None
        return FavoriteFolder.model_validate(folder)

    @staticmethod
    def update_folder(
        folder_id: int, folder: FavoriteFolderUpdate
    ) -> Optional[FavoriteFolder]:
        """更新收藏夹"""
        update_data = folder.model_dump(exclude_unset=True)

        # schedule_mode / schedule_max_images 两个旋钮已下线（设计文档 §4）：
        # 请求模型保留字段仅为存量前端兼容（继续传不 422），DAO 侧忽略不落库。
        # 必须 pop —— 否则 FavoriteDao.update 的 setattr 会把旧值写回 DB 列。
        update_data.pop("schedule_mode", None)
        update_data.pop("schedule_max_images", None)

        # tags 变更 → 游标置 NULL：换了一批候选图，旧游标必然失效。
        # 必须与库中现值比较：前端编辑面板每次保存都回传完整 payload（含未变的
        # tags），只判断字段存在会把开关定时任务 / 改名 / 改色都误判为换标签。
        existing = favorite_dao.get_by_id(folder_id)
        if existing is None:
            return None
        tags_changed = (
            "tags" in update_data
            and (update_data["tags"] or "") != (existing.tags or "")
        )
        if tags_changed:
            update_data["last_synced_id"] = None

        updated = favorite_dao.update(folder_id, **update_data)
        if not updated:
            return None

        if tags_changed:
            FavoritesService._refresh_local_count(folder_id)

        updated = favorite_dao.get_by_id(folder_id)
        schedule_fields_changed = bool(
            set(update_data) & {"schedule_enabled", "schedule_cron"}
        )
        FavoritesService._sync_schedule(updated, strict=schedule_fields_changed)
        return FavoriteFolder.model_validate(updated)

    @staticmethod
    def delete_folder(folder_id: int) -> bool:
        """删除收藏夹"""
        schedule_manager.unregister_folder(folder_id)
        return favorite_dao.delete(folder_id)

    @staticmethod
    def reorder_folders(folder_ids: List[int]) -> bool:
        """批量更新排序"""
        return favorite_dao.reorder(folder_ids)

    @staticmethod
    def preview_folder(
        folder_id: int,
        limit: int = 6,
        preview_order: str = "random",
        include_online: bool = False,
    ) -> Optional[dict]:
        """单文件夹预览（收藏夹一级页逐 folder 异步加载用）。

        计数只在可能过期时重算：``last_refresh`` 早于最近一次 completed 下载
        （或从未刷新过）才跑一次 COUNT 并落库；否则直接返回缓存 ``local_count``。
        这样一级页列表接口可以只读缓存，把计数成本挪到预览的异步请求里。
        """
        with FavoriteDao() as dao:
            folder = dao.get_by_id(folder_id)
            if not folder:
                return None

            total = folder.local_count or 0
            images = []
            if folder.tags and folder.tags.strip():
                with DownloadTaskDao() as download_task_dao:
                    latest_completed = download_task_dao.max_completed_at()

                with YandeDataRepository() as repo:
                    needs_count_refresh = folder.last_refresh is None or (
                        latest_completed is not None
                        and folder.last_refresh < latest_completed
                    )
                    if needs_count_refresh:
                        try:
                            search_params = FavoritesService._parse_tags_to_params(
                                folder.tags
                            )
                            search_params.page = 1
                            search_params.page_size = 1
                            _, total = repo.query(
                                query_params=search_params,
                                downloaded_only=True,
                            )
                            dao.update(
                                folder_id,
                                local_count=total,
                                last_refresh=datetime.now(),
                            )
                        except Exception as e:
                            # COUNT 失败不应让预览整体失败；继续返回缓存值，下次重试
                            logger.warning(
                                f"Refresh local_count failed for folder {folder_id}: {e}"
                            )

                    images = repo.query_preview_for_tags(
                        tags=folder.tags,
                        limit=limit,
                        downloaded_only=not include_online,
                        order=preview_order,
                    )

            return {"total": total, "preview_images": images[:limit]}

    @staticmethod
    def update_local_count(folder_id: int, count: int) -> bool:
        """更新本地数量"""
        folder = favorite_dao.get_by_id(folder_id)
        if not folder:
            return False

        favorite_dao.update(folder_id, local_count=count, last_refresh=datetime.now())
        return True

    @staticmethod
    def refresh_online_count(
        folder_id: int, max_age_seconds: int = 600, force: bool = False
    ) -> Optional[int]:
        """从 yande.re XML API 刷新收藏夹的在线图片数量（带 TTL 保鲜）

        online_count 是**远端数据**（yande.re 全站该 tags 的图片数），本地算不出来，
        每次刷新都是一次真实 HTTP 请求到 yande.re。因此：

        - TTL：距 ``online_refreshed_at`` 不足 ``max_age_seconds`` 时直接返回缓存值，
          不打远端。避免「进一次收藏夹二级页 = 打一次 yande.re」这种无节制调用；
        - force=True 跳过 TTL，供将来加「手动刷新」按钮用；
        - 刷新时刻写 ``online_refreshed_at``，**不再写 last_refresh**——后者语义是
          「本地数据最后变动时间」，被 online/local 共用会让 TTL 判定失效
          （刚重算过 local_count 的 folder 会把陈旧的 online_count 当成新鲜的）。

        Args:
            folder_id: 收藏夹 ID
            max_age_seconds: 缓存有效期（秒），0 = 每次都打远端
            force: True 时忽略 TTL 强制刷新

        Returns:
            刷新后的在线数量；收藏夹不存在或远端失败（get_count 返回 -1）时返回 None
        """
        folder = favorite_dao.get_by_id(folder_id)
        if not folder:
            return None

        now = datetime.now()
        if not force and max_age_seconds > 0 and folder.online_refreshed_at:
            age = (now - folder.online_refreshed_at).total_seconds()
            if age < max_age_seconds:
                return folder.online_count

        yande_api = YandeApi()
        count = yande_api.get_count(folder.tags or "")

        if count < 0:
            return None

        favorite_dao.update(
            folder_id, online_count=count, online_refreshed_at=now
        )
        return count

    @staticmethod
    def _refresh_local_count(folder_id: int):
        """刷新收藏夹的本地图片数量"""
        folder = favorite_dao.get_by_id(folder_id)
        if not folder:
            return None
        try:
            search_params = FavoritesService._parse_tags_to_params(folder.tags)
            search_params.page = 1
            search_params.page_size = 1
            with YandeDataRepository() as repo:
                _, total = repo.query(
                    query_params=search_params,
                    downloaded_only=True,
                )
            folder = favorite_dao.update(
                folder_id, local_count=total, last_refresh=datetime.now()
            )
            return folder
        except Exception as e:
            folder = favorite_dao.update(folder_id, last_refresh=datetime.now())
            raise APIException[FavoriteFolder](err_msg=ErrMsg.REFRESH_LOCAL_COUNT_FAILED, data=folder, e=e)

    @staticmethod
    def _parse_tags_to_params(tags_str: str) -> YandeDataRepository.YandeDataQueryParams:
        """解析标签字符串为查询参数（委托共享解析器，保持既有调用方兼容）。"""
        return parse_favorites_tags(tags_str)
