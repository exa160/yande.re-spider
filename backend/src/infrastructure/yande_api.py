from functools import wraps
from random import uniform
import time
from typing import Optional, List, Union
from xml.etree import ElementTree as ET

import requests
from loguru import logger
from pydantic import BaseModel, Field, model_validator

from src.common import config
from src.common.constant import Rating, yande_constant
from src.common.utils import configure_proxy_session
from src.models.request.yande import YandeSearchTags
from src.models.response.yande import YandePostData

# yande.re 的 order meta-tag 后缀规则**按字段不一致**，不能字符串拼接：
#   id 升序是「无后缀」形式（order:id），降序才加 _desc；
#   而 score / mpixels 恰恰相反，升序要写 _asc、降序才是「无后缀」。
# 详见 docs/superpowers/specs/2026-10-19-favorite-scheduler-simplify-design.md §5.3.1
# （含 2026-10-19 对真实 yande.re 的实测记录）。
ORDER_TOKENS: dict[str, dict[str, str]] = {
    "id":      {"asc": "order:id",         "desc": "order:id_desc"},
    "score":   {"asc": "order:score_asc",   "desc": "order:score"},
    "mpixels": {"asc": "order:mpixels_asc", "desc": "order:mpixels"},
}


def _with_retry(method):
    """重试装饰器 - 参考 image_cache.py 的实现"""
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        action_name = method.__name__.replace("_", " ")
        last_exception: Exception = Exception("Unknown error")
        for attempt in range(config.yande_api.retry):
            try:
                return method(self, *args, **kwargs)
            except requests.RequestException as e:
                last_exception = e
                logger.warning(f"[{attempt + 1}] {action_name} failed: {e}")
                if attempt < config.yande_api.retry - 1:
                    time.sleep(uniform(0.1, 1.0))
        raise last_exception
    return wrapper


class YandeApi:
    class PostRankQueryParams(BaseModel):
        page: int = 1
        limit: Optional[int] = 25
        tags: Optional[str] = None
        search_tags: YandeSearchTags = Field(
            default_factory=YandeSearchTags,
            exclude=True,
        )

        @model_validator(mode='after')
        def serialize(self) -> str:
            search_str = YandeApi.search_trans(self.search_tags)
            self.tags = f"{self.tags} {search_str}" if self.tags else search_str
            return self

    def __init__(self):
        self.post_json_api = yande_constant.post_json_api
        self.post_xml_api = yande_constant.post_xml_api
        self.tag_json_api = yande_constant.tag_json_api
        self.artist_json_api = yande_constant.artist_json_api

        self._session = configure_proxy_session(requests.Session())
        headers = config.yande_api.headers
        if headers is not None:
            self._session.headers.update(headers.model_dump(by_alias=True, exclude_none=True))


    def _get(self, url: str, params: Optional[dict] = None, timeout: Optional[int] = None) -> requests.Response:
        """统一 GET 请求 - 内部使用 session"""
        if timeout is None:
            timeout = config.yande_api.timeout
        actual_params = params if params is not None else {}
        resp = self._session.get(url, params=actual_params, timeout=timeout)
        resp.raise_for_status()
        return resp


    def get_count(self, tags: str = "") -> int:
        """使用 XML API 获取指定标签的总数，返回 -1 表示获取失败"""
        query_params: dict[str, Union[str, int]] = {"page": 1, "limit": 1}
        if tags:
            query_params["tags"] = tags

        try:
            resp = self._get(self.post_xml_api, params=query_params)
            root = ET.fromstring(resp.content)
            count_attr = root.get("count")
            # 解析不出 count 时必须返回 -1（获取失败），不能返回 0：
            # 0 会被当成「该标签在线 0 张」写进 favorite_folders.online_count，
            # 于是前端显示「在线 0」并按 local>=online 误判成「全部图片已下载」，
            # 而真实远端数量从未被刷新过。
            if count_attr is None:
                logger.warning("get count error: response has no count attribute")
                return -1
            try:
                return int(count_attr)
            except (TypeError, ValueError) as e:
                logger.warning(f"get count error: invalid count attribute {count_attr!r}: {e}")
                return -1
        except ET.ParseError as e:
            logger.warning(f"get count error: invalid XML response: {e}")
            return -1
        except requests.RequestException as e:
            logger.warning(f"get count error: {e}")
            return -1

    @staticmethod
    def search_trans(search_tags: YandeSearchTags) -> str:
        """将 YandeSearchTags 转换为 yande.re API 识别的搜索标签字符串"""
        parts = []

        simple_mappings = {
            "tags": "{value}",
            "artist": "artist:{value}",
            "vote": "vote:{value}",
            "md5": "md5:{value}",
            "source": "source:{value}",
            "ratio": "ratio:{value}",
            "parent_id": "parent:{value}",
        }

        range_mappings = {
            "min_id": ("id:>=", "id:<="),
            "max_id": ("id:<=", "id:>="),
            "min_width": ("width:>=", "width:<="),
            "max_width": ("width:<=", "width:>="),
            "min_height": ("height:>=", "height:<="),
            "max_height": ("height:<=", "height:>="),
            "min_mpixels": ("mpixels:>=", "mpixels:<="),
            "max_mpixels": ("mpixels:<=", "mpixels:>="),
            "min_date": ("date:>=", "date:<="),
            "max_date": ("date:<=", "date:>="),
            "min_score": ("score:>=", "score:<="),
            "max_score": ("score:<=", "score:>="),
            "min_filesize": ("filesize:>=", "filesize:<="),
            "max_filesize": ("filesize:<=", "filesize:>="),
        }

        for field, fmt in simple_mappings.items():
            value = getattr(search_tags, field, None)
            if value:
                parts.append(fmt.format(value=value))

        for field, (min_prefix, max_prefix) in range_mappings.items():
            if field.startswith("min_"):
                value = getattr(search_tags, field, None)
                if value is not None:
                    parts.append(f"{min_prefix}{value}")
            elif field.startswith("max_"):
                value = getattr(search_tags, field, None)
                if value is not None:
                    parts.append(f"{max_prefix}{value}")

        if search_tags.rating:
            rating_set = set(search_tags.rating)
            if len(rating_set) == 3:
                pass
            elif len(rating_set) == 2:
                excluded = list(set(Rating) - rating_set)
                if excluded:
                    parts.append(f"-rating:{excluded[0].value}")
            else:
                parts.append(f"rating:{next(iter(rating_set)).value}")

        if search_tags.file_exts:
            parts.extend(f"ext:{ext}" for ext in search_tags.file_exts)

        if search_tags.sort_by:
            sort_by = search_tags.sort_by
            order = search_tags.sort_order if search_tags.sort_order in ("asc", "desc") else "desc"
            token = ORDER_TOKENS.get(sort_by, {}).get(order)
            if token:
                parts.append(token)
            else:
                # 未显式登记的排序字段（如 landscape / portrait / vote）：yande.re
                # 没有对应的 asc/desc 变体，沿用历史拼接行为以保证行为不变。
                logger.debug(f"search_trans: sort_by='{sort_by}' 未登记 order 映射，回退到 order:{sort_by}_{order}")
                parts.append(f"order:{sort_by}_{order}")

        if search_tags.parent_none:
            parts.append("parent:none")

        return " ".join(parts)

    @_with_retry
    def get_ranking(self, query_params: PostRankQueryParams) -> YandePostData:
        """获取 ranking 数据"""
        resp = self._get(
            self.post_json_api,
            params=query_params.model_dump(mode="json"),
        )
        return YandePostData.model_validate_json(resp.content)

    def get_post_by_id(self, image_id: int) -> Optional[YandePostData.YandePostItem]:
        """按图片 ID 拉取单条 post；远端不存在时返回 None。

        复用 ``get_ranking``（已带重试）而不是另发请求，保证 posts JSON 的
        解析/重试逻辑只有一份。``id:`` 是 yande.re 的精确 ID 搜索语法。
        """
        result = self.get_ranking(
            self.PostRankQueryParams(tags=f"id:{image_id}", limit=1)
        )
        return result.root[0] if result.root else None

    @_with_retry
    def get_tags(
        self,
        page: int = 1,
        limit: int = 100,
        name_pattern: Optional[str] = None,
        after_id: Optional[int] = None,
    ) -> List[dict]:
        """获取标签列表"""
        query_params: dict[str, Union[str, int]] = {"page": page, "limit": min(limit, 1000)}
        if name_pattern is not None:
            query_params["name"] = name_pattern
        if after_id is not None:
            query_params["after_id"] = after_id
        resp = self._get(self.tag_json_api, params=query_params, timeout=60)
        return resp.json()


    @_with_retry
    def get_artists(self, page: int = 1, name_pattern: Optional[str] = None) -> List[dict]:
        """获取艺术家列表"""
        query_params: dict[str, Union[str, int]] = {"page": page}
        if name_pattern is not None:
            query_params["name"] = name_pattern

        resp = self._get(self.artist_json_api, params=query_params, timeout=60)
        return resp.json()


    def get_tag_count(self) -> int:
        """获取标签总数"""
        try:
            resp = self._get(self.tag_json_api, params={"page": 1, "limit": 1}, timeout=60)
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                return data[0].get("id", 0)
        except requests.RequestException as e:
            logger.warning(f"get_tag_count error: {e}")
        return 0


    def get_artist_count(self) -> int:
        """获取艺术家总数"""
        try:
            resp = self._get(self.artist_json_api, params={"page": 1, "limit": 1}, timeout=60)
            data = resp.json()
            if isinstance(data, list) and len(data) > 0:
                return data[0].get("id", 0)
        except requests.RequestException as e:
            logger.warning(f"get_artist_count error: {e}")
        return 0
