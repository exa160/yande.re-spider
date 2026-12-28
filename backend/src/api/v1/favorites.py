"""
收藏夹管理 API 路由
"""

import asyncio

from fastapi import APIRouter, Query

from src.common.constant import ErrMsg
from src.dao.favorite_dao import favorite_dao
from src.middleware.errors import APIException
from src.models.request.favorites import (
    FavoriteFolderCreate,
    FavoriteFolderUpdate,
    LastSyncedIdResetRequest,
    ReorderRequest,
)
from src.models.response.base_response import BaseResponse
from src.models.response.favorites import (
    FavoriteFolderPreviewResponse,
    FavoriteFolderRefreshResponse,
    FavoriteFolderResponse,
    FavoriteFolderUpdateResponse,
    FavoriteFoldersResponse,
    FavoriteFoldersWithPreviewListData,
    FavoriteFoldersWithPreviewResponse,
    FolderCountResponse,
    FolderScheduleStatusData,
    FolderScheduleStatusResponse,
    ScheduleTriggerResponse,
    ScheduleTriggerStatsData,
)
from src.services.favorites import FavoritesService

router = APIRouter()


@router.get("", response_model=FavoriteFoldersResponse, summary="获取所有收藏夹")
async def get_all_folders() -> FavoriteFoldersResponse:
    """
    获取所有收藏夹，按排序权重排列
    """
    try:
        folders = FavoritesService.get_all_folders()
        return FavoriteFoldersResponse(data=folders)
    except Exception as e:
        raise APIException(ErrMsg.QUERY_ERROR, e=e)


@router.get(
    "/with-preview",
    response_model=FavoriteFoldersWithPreviewResponse,
    summary="获取所有收藏夹（含精简预览元数据，分页）",
)
async def get_folders_with_preview(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    tile_size: str = Query(
        "adaptive",
        description="tile 尺寸：adaptive/4/6/8（4/6/8 = 固定预览图张数；兼容旧值 small/medium/large）",
        pattern="^(adaptive|4|6|8|small|medium|large)$",
    ),
    keyword: str = Query(
        "",
        description="搜索关键字（按 folder.name / folder.tags 模糊匹配，多 token 之间 OR 关系）",
    ),
    preview_order: str = Query(
        "random",
        description="预览图顺序：random=随机抽样，desc=按 ID 倒序（最新优先），asc=按 ID 正序（最早优先）",
        pattern="^(random|asc|desc)$",
    ),
    include_online: bool = Query(
        False,
        description="True 时预览图包含未下载的在线图片（与 Config.vue 高级功能的「收藏夹预览包含未下载图片」开关联动）",
    ),
) -> FavoriteFoldersWithPreviewResponse:
    """分页获取收藏夹及精简预览图元数据（id/width/height/rating）。

    tile_size: 'adaptive' 统一返 8 张；'4'/'6'/'8' 固定返回对应张数
    （旧值 'small/medium/large' 等价于 4/6/8，仍兼容）。
    keyword: 模糊搜索关键字（收藏夹名 / tags 任一 token 命中即匹配，OR 关系）。
    preview_order: 预览图排序方式；random 在大数据集上较慢（func.random 全表扫描），
                    desc/asc 走主键索引，毫秒级返回。
    include_online: True 时预览图同时包含未下载图片（未来「我的最爱」支持收藏未下载图时启用）。
    preview_images 不含 preview_url —— 前端通过 `/api/v1/gallery/cache/preview/{id}`
    复用现有预览缓存接口渲染图片。

    local_count 会按需重算：当 folder.last_refresh 早于最近一次下载完成时间时，
    用 folder.tags 重新 COUNT 已下载图片并落库（后台调度/自动下载后角标不再陈旧）。
    """
    try:
        kw = keyword.strip() if keyword else ""
        # to_thread 必须：列表会按需重算 local_count（每个过期 folder 一次
        # tags LIKE + down_flag 的 COUNT，随已下载库线性放大），同步执行会阻塞
        # 整个事件循环（下载进度上报、前端轮询全被卡住）。
        items, total, has_more = await asyncio.to_thread(
            FavoritesService.get_folders_with_preview,
            page=page,
            page_size=page_size,
            tile_size=tile_size,
            keyword=kw or None,
            preview_order=preview_order,
            include_online=include_online,
        )
        data = FavoriteFoldersWithPreviewListData(
            items=items, total=total, has_more=has_more
        )
        return FavoriteFoldersWithPreviewResponse(message=ErrMsg.OK.msg, data=data)
    except Exception as e:
        raise APIException(ErrMsg.QUERY_ERROR, e=e)


@router.post("", response_model=FavoriteFolderResponse, summary="创建收藏夹")
async def create_folder(folder: FavoriteFolderCreate) -> FavoriteFolderResponse:
    """创建新收藏夹"""
    try:
        new_folder = FavoritesService.create_folder(folder)
        return FavoriteFolderResponse(message=ErrMsg.OK, data=new_folder)
    except Exception as e:
        raise APIException(ErrMsg.CREATE_ERROR, e=e)


@router.get("/{folder_id}", response_model=FavoriteFolderResponse, summary="获取收藏夹详情")
async def get_folder(folder_id: int) -> FavoriteFolderResponse:
    """获取指定收藏夹详情"""
    # 访问时刷新本地数量
    folder = FavoritesService._refresh_local_count(folder_id)
    if not folder:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FavoriteFolderResponse(data=folder)


@router.put("/{folder_id}", response_model=FavoriteFolderUpdateResponse, summary="更新收藏夹")
async def update_folder(folder_id: int, folder: FavoriteFolderUpdate) -> FavoriteFolderUpdateResponse:
    """更新收藏夹信息"""
    try:
        updated = FavoritesService.update_folder(folder_id, folder)
    except ValueError as e:
        raise APIException(ErrMsg.SCHEDULE_INVALID_CRON, data={"detail": str(e)}, e=e)
    if not updated:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FavoriteFolderUpdateResponse(message="更新成功", data=updated)


@router.delete("/{folder_id}", response_model=BaseResponse, summary="删除收藏夹")
async def delete_folder(folder_id: int) -> BaseResponse:
    """删除收藏夹"""
    success = FavoritesService.delete_folder(folder_id)
    if not success:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return BaseResponse(message="删除成功")


@router.post("/reorder", response_model=BaseResponse, summary="批量更新排序")
async def reorder_folders(request: ReorderRequest) -> BaseResponse:
    """批量更新收藏夹排序"""
    try:
        success = FavoritesService.reorder_folders(request.folder_ids)
        if not success:
            raise APIException(ErrMsg.UPDATE_ERROR)
        return BaseResponse(message="排序更新成功")
    except APIException:
        raise
    except Exception as e:
        raise APIException(ErrMsg.UPDATE_ERROR, e=e)


@router.get(
    "/{folder_id}/preview",
    response_model=FavoriteFolderPreviewResponse,
    summary="预览收藏夹查询结果",
)
async def preview_folder(
    folder_id: int,
    limit: int = Query(6, ge=1, le=50, description="预览图数量上限"),
    preview_order: str = Query(
        "random",
        description="预览图顺序：random=随机抽样，desc=按 ID 倒序（最新优先），asc=按 ID 正序（最早优先）",
        pattern="^(random|asc|desc)$",
    ),
    include_online: bool = Query(
        False,
        description="True 时预览图包含未下载的在线图片",
    ),
) -> FavoriteFolderPreviewResponse:
    """单收藏夹预览（收藏夹一级页逐 folder 异步加载）。

    ``total`` 为本地已下载数量；仅在 ``last_refresh`` 过期时重算并落库，
    其余情况直接返回缓存值，避免一级页列表接口承担 COUNT 成本。
    """
    result = await asyncio.to_thread(
        FavoritesService.preview_folder,
        folder_id=folder_id,
        limit=limit,
        preview_order=preview_order,
        include_online=include_online,
    )
    if not result:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FavoriteFolderPreviewResponse(message=ErrMsg.OK.msg, data=result)


@router.post(
    "/{folder_id}/refresh", response_model=FavoriteFolderRefreshResponse, summary="手动刷新收藏夹数量"
)
async def refresh_folder_count(folder_id: int) -> FavoriteFolderRefreshResponse:
    """手动刷新指定收藏夹的本地数量。

    ``to_thread`` 是必须的：``_refresh_local_count`` 会跑一次
    ``tags LIKE ... AND down_flag=1`` 的 COUNT（随已下载库线性放大），
    同步写在 async 路由里会阻塞事件循环。
    """
    result = await asyncio.to_thread(FavoritesService.get_folder, folder_id)
    if not result:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FavoriteFolderRefreshResponse(message="刷新成功", data=result)


@router.post(
    "/{folder_id}/refresh-online", response_model=FolderCountResponse, summary="刷新在线数量"
)
async def refresh_online_count(
    folder_id: int,
    max_age_seconds: int = Query(
        600,
        ge=0,
        le=86400,
        description="缓存有效期（秒）。距上次远程刷新不足该值时直接返回缓存，不打 yande.re",
    ),
    force: bool = Query(False, description="忽略 TTL 强制刷新（供手动刷新按钮用）"),
) -> FolderCountResponse:
    """从 yande.re XML API 刷新收藏夹的在线图片数量（带 TTL）。

    ``to_thread`` 是必须的：``YandeApi.get_count`` 是同步 requests，跨网络往返直接
    写在 async 路由里会阻塞整个事件循环（下载进度上报、前端轮询全被卡住）。
    """
    count = await asyncio.to_thread(
        FavoritesService.refresh_online_count, folder_id, max_age_seconds, force
    )
    if count is None:
        raise APIException(ErrMsg.QUERY_ERROR)
    return FolderCountResponse(message="刷新成功", data={"count": count})


@router.post(
    "/{folder_id}/local-count", response_model=FolderCountResponse, summary="更新本地数量"
)
async def update_local_count(folder_id: int, count: int) -> FolderCountResponse:
    """更新收藏夹的本地图片数量"""
    success = FavoritesService.update_local_count(folder_id, count)
    if not success:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FolderCountResponse(message="更新成功", data={"count": count})


@router.post(
    "/{folder_id}/schedule/trigger",
    response_model=ScheduleTriggerResponse,
    summary="手动触发收藏夹调度",
)
async def trigger_folder_schedule(folder_id: int) -> ScheduleTriggerResponse:
    """手动触发收藏夹调度（异步执行，立即返回）

    调度任务在后台异步执行，不会阻塞当前 HTTP 响应。
    通过 GET /{folder_id}/schedule/status 查询实时进度。
    """
    from src.services.favorite_scheduler import run_folder_schedule

    folder = favorite_dao.get_by_id(folder_id)
    if not folder:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    asyncio.create_task(run_folder_schedule(folder_id))
    return ScheduleTriggerResponse(
        message="已触发，请通过 /schedule/status 查询进度",
        data=ScheduleTriggerStatsData(status="queued"),
    )


@router.get(
    "/{folder_id}/schedule/status",
    response_model=FolderScheduleStatusResponse,
    summary="获取收藏夹调度状态",
)
async def get_folder_schedule_status(folder_id: int) -> FolderScheduleStatusResponse:
    folder = favorite_dao.get_by_id(folder_id)
    if not folder:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FolderScheduleStatusResponse(
        message=ErrMsg.OK.msg,
        data=FolderScheduleStatusData.model_validate(folder),
    )


@router.post(
    "/{folder_id}/schedule/reset-sync",
    response_model=FavoriteFolderResponse,
    summary="重置 last_synced_id 同步游标",
)
async def reset_last_synced_id(
    folder_id: int,
    request: LastSyncedIdResetRequest = LastSyncedIdResetRequest(),
) -> FavoriteFolderResponse:
    """重置增量调度游标：value=null 清空（首次行为），value=整数 设为该值"""
    folder = favorite_dao.get_by_id(folder_id)
    if not folder:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    try:
        updated = favorite_dao.reset_last_synced_id(folder_id, request.value)
    except ValueError as e:
        raise APIException(ErrMsg.SCHEDULE_INVALID_RESET, data={"detail": str(e)}, e=e)
    if not updated:
        raise APIException(ErrMsg.FAVORITE_FOLDER_NOT_FOUND)
    return FavoriteFolderResponse(message="同步游标已重置", data=updated)
