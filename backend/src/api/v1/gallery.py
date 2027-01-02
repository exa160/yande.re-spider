"""
图库展示相关API路由
"""
import asyncio
from typing import List

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from src.common.constant import ErrMsg
from src.common.settings import config
from src.middleware.errors import APIException
from src.models.request.gallery import CleanupPreviewsRequest, GalleryLoadRequest
from src.models.response.base_response import BaseResponse
from src.models.response.gallery import (
    CleanupPreviewsResponse,
    CleanupResult,
    GalleryLoadResponse,
    ImageDetail,
    ImageDetailResponse,
)
from src.services.gallery import GalleryService
from src.infrastructure.image_cache import PREVIEW_CACHE_CONTROL, _preview_executor

router = APIRouter()


@router.post("/load", response_model=GalleryLoadResponse, summary="加载图库")
async def load_gallery(request: GalleryLoadRequest) -> GalleryLoadResponse:
    """加载图库数据（支持 local / yande / favorites 三种 source）。

    favorites 源：用 favorite_id 定位 folder → 取其 tags → 先查 local；
    若 include_online=True，再查 yande 并按 id 去重合并（local 优先）。
    """
    if request.source == "favorites":
        from src.dao.favorite_dao import favorite_dao

        folder = (
            await asyncio.to_thread(favorite_dao.get_by_id, request.favorite_id)
            if request.favorite_id
            else None
        )
        if not folder:
            return GalleryLoadResponse(
                message=ErrMsg.OK.msg,
                data=[],
                total=0,
                page=request.page,
                page_size=request.page_size,
                has_more=False,
            )
        local_req = request.model_copy(
            update={
                "source": "local",
                "tags": folder.tags or "",
                "favorite_id": None,
            }
        )
        images, total = await asyncio.to_thread(
            GalleryService.query_local_database, local_req
        )
        if request.include_online:
            yande_req = request.model_copy(
                update={
                    "source": "yande",
                    "tags": folder.tags or "",
                    "favorite_id": None,
                }
            )
            yande_images, _ = await asyncio.to_thread(
                GalleryService.query_yande_api, yande_req
            )
            seen = {img.id if isinstance(img, dict) else img.id for img in images}
            for img in yande_images:
                img_id = img["id"] if isinstance(img, dict) else img.id
                if img_id not in seen:
                    images.append(img)
                    seen.add(img_id)
    elif request.source == "local":
        images, total = await asyncio.to_thread(
            GalleryService.query_local_database,
            request,
            request.include_favorite_status,
            request.random,
            request.random_seed,
        )
    else:
        images, total = await asyncio.to_thread(
            GalleryService.query_yande_api, request
        )

    has_more = len(images) >= request.page_size

    return GalleryLoadResponse(
        message=ErrMsg.OK.msg,
        data=images,
        total=total,
        page=request.page,
        page_size=request.page_size,
        has_more=has_more
        )


@router.get(
    "/image/{image_id}", response_model=ImageDetailResponse, summary="获取图片详情"
)
async def get_image_detail(
    image_id: int,
    source: str = Query("local", description="数据源"),
    include_favorite_status: bool = Query(
        default=False,
        description=(
            "True 时响应附带 is_favorited 字段（需 "
            "config.favorites.enable_my_favorites 开启；总开关关闭时强制为 None）"
        ),
    ),
) -> ImageDetailResponse:
    """获取单张图片详情（双判断 include_favorite_status）。

    双判断 (binding constraint)：
        effective_include_favorite = (include_favorite_status
                                      AND config.favorites.enable_my_favorites)
        总开关关闭时，即便前端请求也返回 is_favorited=None（不连表）。
    """
    effective_include_favorite = bool(
        include_favorite_status
        and getattr(config.favorites, "enable_my_favorites", False)
    )
    detail = await asyncio.to_thread(
        GalleryService.get_image_detail,
        image_id,
        effective_include_favorite,
    )
    if not detail:
        raise APIException(ErrMsg.NOT_FOUND)
    return ImageDetailResponse(message=ErrMsg.OK.msg, data=detail)


@router.post(
    "/image/{image_id}/refresh-tags",
    response_model=BaseResponse,
    summary="从 yande.re 更新图片标签",
)
async def refresh_image_tags(image_id: int) -> BaseResponse:
    """仅允许本地 tags 含 ``tagme`` 的图片；用 yande.re 最新 tags 覆盖本地记录"""
    result = await asyncio.to_thread(GalleryService.refresh_image_tags, image_id)
    return BaseResponse(message=ErrMsg.OK.msg, data=result)


@router.post(
    "/convert-to-download", response_model=BaseResponse, summary="转换为下载任务"
)
async def convert_to_download_task(
    image_ids: List[int], save_path: str
) -> BaseResponse:
    """将图片转换为下载任务"""
    return BaseResponse(
        message=f"成功创建 {len(image_ids)} 个下载任务"
    )


@router.get("/statistics", response_model=BaseResponse, summary="获取图库统计")
async def get_gallery_statistics(
    source: str = Query("local", description="数据源"),
) -> BaseResponse:
    """获取图库统计信息"""
    try:
        stats = GalleryService.get_statistics(source)
        return BaseResponse(message=ErrMsg.OK.msg, data=stats)
    except Exception as e:
        raise APIException(ErrMsg.QUERY_ERROR, e=e)


@router.get("/cache/preview/{image_id}", summary="获取预览图文件")
async def get_preview_image(image_id: int):
    """获取预览图文件"""
    preview_path = GalleryService.get_preview_path(f"{image_id}.jpg")
    if preview_path.exists():
        return FileResponse(
            str(preview_path),
            headers={"Cache-Control": PREVIEW_CACHE_CONTROL},
        )
    raise APIException(ErrMsg.NOT_FOUND)


@router.get("/cache/preview/generate/{image_id}", summary="生成预览图")
async def generate_preview_from_original(image_id: int, file_ext: str = "jpg"):
    """从原图生成预览图"""
    preview_path = await asyncio.get_event_loop().run_in_executor(
        _preview_executor, GalleryService.generate_preview, image_id, file_ext
    )
    if preview_path:
        return FileResponse(
            str(preview_path),
            headers={"Cache-Control": PREVIEW_CACHE_CONTROL},
        )
    raise APIException(ErrMsg.NOT_FOUND)


@router.get("/cache/preview/local/{image_id}", summary="本地模式获取预览图")
async def get_preview_for_local(image_id: int):
    """本地模式获取预览图 - 优先从原图生成，其次从远程下载"""
    preview_path = await asyncio.get_event_loop().run_in_executor(
        _preview_executor, GalleryService.get_preview_for_local, image_id
    )
    if preview_path:
        return FileResponse(
            str(preview_path),
            headers={"Cache-Control": PREVIEW_CACHE_CONTROL},
        )
    raise APIException(ErrMsg.NOT_FOUND)


@router.get("/cache/preview/fetch/{image_id}", summary="获取并缓存预览图")
async def fetch_and_cache_preview(image_id: int):
    """从远程获取并缓存预览图"""
    preview_path = await asyncio.get_event_loop().run_in_executor(
        _preview_executor, GalleryService.fetch_and_cache_preview, image_id
    )
    if preview_path:
        return FileResponse(
            str(preview_path),
            headers={"Cache-Control": PREVIEW_CACHE_CONTROL},
        )
    raise APIException(ErrMsg.NOT_FOUND)


@router.get("/cache/original/{filename}", summary="获取原图文件")
async def get_original_image(filename: str):
    """获取原图文件"""
    original_path = GalleryService.get_original_path(filename)
    if original_path.exists():
        return FileResponse(str(original_path))
    raise APIException(ErrMsg.NOT_FOUND)


@router.post(
    "/cache/preview/cleanup",
    response_model=CleanupPreviewsResponse,
    summary="清理 preview 缩略图缓存",
)
async def cleanup_previews(request: CleanupPreviewsRequest) -> CleanupPreviewsResponse:
    """清理 preview 缩略图（支持评估模式 dry_run）"""
    try:
        result = await asyncio.to_thread(
            GalleryService.cleanup_previews,
            mode=request.mode,
            dry_run=request.dry_run,
        )
        return CleanupPreviewsResponse(
            message=ErrMsg.OK.msg,
            data=CleanupResult(**result),
        )
    except APIException:
        raise
    except Exception as e:
        raise APIException(ErrMsg.CLEANUP_PREVIEW_ERROR, e=e)
