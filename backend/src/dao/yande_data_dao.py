from enum import Enum
from typing import List, Optional, Tuple

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select, func, or_
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from src.common import config
from src.common.constant import Rating
from src.common.utils import check_local_file
from src.dao.database import BaseDAO
from src.dao.seeded_order import seeded_order_expr
from src.models.database.yande import YandeData


# 用 `!` 而不是反斜杠作为 LIKE 转义符：MariaDB Connector/Python 解析 `?` 占位符时
# 会被 SQL 里的 `ESCAPE '\\'` 字面量干扰，把 5 个 `?` 误数成 2 个而直接报
# ProgrammingError（收藏夹预览等所有标签过滤查询都受影响）。
_LIKE_ESCAPE = "!"


def _to_like_pattern(token: str) -> str:
    """把 yande DSL 的通配形式翻译为 SQL LIKE 模式：
    - `*` 翻译为未转义的 SQL 通配符 %
    - 字面 `%`、`_`、`\\` 加转义符，避免被解释为通配/转义
    """
    out = []
    for ch in token:
        if ch == "*":
            out.append("%")
        elif ch in ("%", "_", _LIKE_ESCAPE):
            out.append(_LIKE_ESCAPE)
            out.append(ch)
        else:
            out.append(ch)
    return "".join(out)


class SortBy(str, Enum):
    """排序字段枚举"""
    ID = "id"
    CREATED_AT = "created_at"
    RATING = "rating"
    FILE_SIZE = "file_size"
    WIDTH = "width"
    HEIGHT = "height"
    # 「最近下载」排序：yande_data **没有** downloaded_at 列，
    # 取值来自 download_task.completed_at，只能由 GalleryService._query_local_with_options
    # 的子查询 + JOIN 分支实现（见设计文档 2026-09-21-recent-downloads-design.md §3.4）。
    # 直接走 YandeDataRepository.query() 的 getattr(YandeData, sort_by) 会退化为按 id 排序。
    DOWNLOADED_AT = "downloaded_at"


class SortOrder(str, Enum):
    """排序方向枚举"""

    ASC = "asc"
    DESC = "desc"


class YandeDataRepository(BaseDAO):
    class YandeDataQueryParams(BaseModel):
        """高级查询参数"""

        tags: Optional[str] = Field(
            None,
            description="标签表达式，空格分隔；无 * 表精确 token 匹配，前缀 - 表排除；含 *（如 pan* / p*n）表前缀/中间通配",
        )
        min_width: Optional[int] = Field(None, ge=0, description="最小宽度")
        max_width: Optional[int] = Field(None, ge=0, description="最大宽度")
        min_height: Optional[int] = Field(None, ge=0, description="最小高度")
        max_height: Optional[int] = Field(None, ge=0, description="最大高度")
        rating: Optional[list[Rating]] = Field(None, description="评分过滤")
        min_file_size: Optional[int] = Field(None, ge=0, description="最小文件大小(KB)")
        max_file_size: Optional[int] = Field(None, ge=0, description="最大文件大小(KB)")
        file_types:  Optional[List[str]] = Field(None, description="文件类型列表")
        author: Optional[str] = Field(None, max_length=100, description="作者名称")
        sort_by: Optional[SortBy] = Field(SortBy.CREATED_AT, description="排序字段")
        sort_order: Optional[SortOrder] = Field(SortOrder.DESC, description="排序方向")
        page: int = Field(1, ge=1, description="页码")
        page_size: int = Field(20, ge=1, le=100, description="每页数量")

        model_config = ConfigDict(from_attributes=True)

    @staticmethod
    def _tag_filter(tags: str):
        """本地 tag 过滤。

        规则：
          - 无 * -> 精确 token 匹配（按空格分词）
          - 含 * -> 走 LIKE 通配，与 yande.re DSL 一致；用户输入 * 翻译为 SQL %
          - 前缀 - -> 排除语义（取反）
          - 纯 * 或空 token -> 静默忽略
        多 token 之间为 AND 关系（与历史行为一致）。
        """
        if not tags:
            return None
        parts = [t for t in tags.split() if t.strip()]
        filters = []
        for raw in parts:
            negated = raw.startswith("-")
            token = raw[1:] if negated else raw
            if not token or token == "*":
                continue

            if "*" in token:
                pattern = _to_like_pattern(token)
                cond = or_(
                    YandeData.tags.like(pattern, escape=_LIKE_ESCAPE),
                    YandeData.tags.like(f"% {pattern}", escape=_LIKE_ESCAPE),
                )
            else:
                escaped = _to_like_pattern(token)
                cond = or_(
                    YandeData.tags == token,
                    YandeData.tags.like(f"{escaped} %", escape=_LIKE_ESCAPE),
                    YandeData.tags.like(f"% {escaped}", escape=_LIKE_ESCAPE),
                    YandeData.tags.like(f"% {escaped} %", escape=_LIKE_ESCAPE),
                )

            filters.append(~cond if negated else cond)

        if not filters:
            return None
        return and_(*filters)

    @staticmethod
    def _build_upsert_stmt(yande_items: list, returning: bool = False):
        use_mariadb = config.database.enable and config.database.host

        if use_mariadb:
            stmt = mysql_insert(YandeData).values(yande_items)
            update_cols = {
                k: stmt.inserted[k]
                for k in yande_items[0].keys()
                if k not in ("id", "down_flag")
            }
            update_cols["down_flag"] = YandeData.down_flag
            stmt = stmt.on_duplicate_key_update(**update_cols)
        else:
            stmt = sqlite_insert(YandeData).values(yande_items)
            stmt = stmt.on_conflict_do_update(
                index_elements=[YandeData.id],
                set_={
                    k: stmt.excluded[k]
                    for k in yande_items[0].keys()
                    if k != "id"
                },
            )

        if returning:
            stmt = stmt.returning(YandeData)

        return stmt

    def query(
        self, query_params: YandeDataQueryParams, downloaded_only: bool = None
        ) -> Tuple[List[YandeData], int]:
        filter_funcs = []

        # 过滤器映射字典
        filter_mappings = {
            "tags": lambda v: self._tag_filter(v),
            "rating": lambda v: YandeData.rating.in_(v),
            "file_types": lambda v: YandeData.file_ext.in_(v),
            "min_width": lambda v: YandeData.width >= v,
            "max_width": lambda v: YandeData.width <= v,
            "min_height": lambda v: YandeData.height >= v,
            "max_height": lambda v: YandeData.height <= v,
            "min_file_size": lambda v: YandeData.file_size >= v * 1024,
            "max_file_size": lambda v: YandeData.file_size <= v * 1024,
            "author": lambda v: YandeData.author.contains(v),
        }
        if not query_params.rating or len(query_params.rating) == len(Rating):
            query_params.rating = None  # 全部评分不需要过滤
        if downloaded_only is not None:
            filter_funcs.append(YandeData.down_flag == downloaded_only)
        # 应用简单过滤器
        for param_name, filter_func in filter_mappings.items():
            param_value = getattr(query_params, param_name, None)
            if param_value is not None:
                filter_funcs.append(filter_func(param_value))

        count_stmt = select(func.count()).select_from(YandeData).filter(*filter_funcs)
        query_stmt = select(YandeData).filter(*filter_funcs)

        offset = (query_params.page - 1) * query_params.page_size
        query_stmt = query_stmt.offset(offset).limit(query_params.page_size)

        sort_column = getattr(YandeData, query_params.sort_by, YandeData.id)
        if query_params.sort_order == "desc":
            query_stmt = query_stmt.order_by(sort_column.desc())
        elif query_params.sort_order == "asc":
            query_stmt = query_stmt.order_by(sort_column.asc())
        else:
            query_stmt = query_stmt.order_by(sort_column.desc())

        results = self.session.execute(query_stmt).scalars().all()
        total = self.session.execute(count_stmt).scalar() or 0

        return results, total

    def query_dlna(
        self,
        query_params: YandeDataQueryParams,
        ratings: frozenset[Rating],
        offset: int,
        limit: int,
    ) -> Tuple[List[YandeData], int]:
        """DLNA 收藏夹容器只读分页查询。

        固定只返回 down_flag=True 且评级命中 ``ratings`` 的图片；评级只用显式
        传入的 ``ratings``（忽略 query_params.rating，交集由调用方先算）。
        tags/file_types/尺寸/大小/作者过滤复用 query_params 现有语义，排序固定 id DESC。

        Args:
            query_params: 解析后的查询参数（tags 走 _tag_filter，含 * 与 - 语义）
            ratings: 有效评级集合；空集合表示无匹配
            offset: 跳过的行数
            limit: 单次返回上限

        Returns:
            (rows, total)：rows 为当前页 YandeData 列表，total 为过滤后实际总数
        """
        filter_funcs = [
            YandeData.down_flag.is_(True),
            YandeData.rating.in_(list(ratings)),
        ]
        filter_mappings = {
            "tags": lambda v: self._tag_filter(v),
            "file_types": lambda v: YandeData.file_ext.in_(v),
            "min_width": lambda v: YandeData.width >= v,
            "max_width": lambda v: YandeData.width <= v,
            "min_height": lambda v: YandeData.height >= v,
            "max_height": lambda v: YandeData.height <= v,
            "min_file_size": lambda v: YandeData.file_size >= v * 1024,
            "max_file_size": lambda v: YandeData.file_size <= v * 1024,
            "author": lambda v: YandeData.author.contains(v),
        }
        for param_name, filter_func in filter_mappings.items():
            param_value = getattr(query_params, param_name, None)
            if param_value is None:
                continue
            cond = filter_func(param_value)
            if cond is not None:
                filter_funcs.append(cond)

        count_stmt = select(func.count()).select_from(YandeData).filter(*filter_funcs)
        query_stmt = (
            select(YandeData)
            .filter(*filter_funcs)
            .order_by(YandeData.id.desc())
            .offset(max(offset, 0))
            .limit(limit)
        )
        results = list(self.session.execute(query_stmt).scalars().all())
        total = int(self.session.execute(count_stmt).scalar() or 0)
        return results, total

    def query_random_dlna(
        self,
        ratings: frozenset[Rating],
        seed: int,
        offset: int,
        limit: int,
    ) -> Tuple[List[YandeData], int]:
        """DLNA 随机浏览容器只读分页查询。

        固定 down_flag=True 且评级命中 ``ratings``；排序使用 seed 稳定的确定性
        随机顺序（seeded_order_expr + id 兜底），同 seed 同候选池返回同一序列。
        total 为过滤后实际总数，不因 limit 截断。

        Args:
            ratings: 有效评级集合；空集合表示无匹配
            seed: 确定性随机种子
            offset: 跳过的行数
            limit: 单次返回上限

        Returns:
            (rows, total)
        """
        filter_funcs = [
            YandeData.down_flag.is_(True),
            YandeData.rating.in_(list(ratings)),
        ]
        count_stmt = select(func.count()).select_from(YandeData).filter(*filter_funcs)
        query_stmt = (
            select(YandeData)
            .filter(*filter_funcs)
            .order_by(seeded_order_expr(self.session, seed), YandeData.id)
            .offset(max(offset, 0))
            .limit(limit)
        )
        results = list(self.session.execute(query_stmt).scalars().all())
        total = int(self.session.execute(count_stmt).scalar() or 0)
        return results, total

    def get_by_id(self, image_id: int) -> Optional[YandeData]:
        stmt = select(YandeData).filter_by(id=image_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def query_random_for_tags(
        self,
        tags: str,
        limit: int,
        downloaded_only: bool = True,
        seed: Optional[int] = None,
    ) -> List[YandeData]:
        """按 tags 过滤，随机抽样 limit 条图片。

        seed 不为 None 时使用确定性顺序（见 ``seeded_order_expr``），
        使同 seed 的预览与瀑布流首屏完全一致；为 None 时保持原
        ``ORDER BY RANDOM()`` 行为。

        Args:
            tags: 标签字符串（与 query() 使用同一 _tag_filter 解析）
            limit: 抽样上限
            downloaded_only: True 时仅返回 down_flag=True 的图片（收藏夹预览场景）
            seed: 确定性随机种子；None 时退回 func.random()

        Returns:
            随机排序的 YandeData 列表，最多 limit 条；无匹配返回空列表
        """
        filter_funcs = []
        if tags and tags.strip():
            tag_cond = self._tag_filter(tags)
            if tag_cond is not None:
                filter_funcs.append(tag_cond)
        if downloaded_only:
            filter_funcs.append(YandeData.down_flag.is_(True))
        stmt = select(YandeData).filter(*filter_funcs)
        if seed is None:
            stmt = stmt.order_by(func.random())
        else:
            stmt = stmt.order_by(
                seeded_order_expr(self.session, seed), YandeData.id
            )
        return list(self.session.execute(stmt.limit(limit)).scalars().all())

    def query_preview_for_tags(
        self,
        tags: str,
        limit: int,
        downloaded_only: bool = True,
        order: str = "random",
    ) -> List[YandeData]:
        """按 tags 过滤，返回 limit 条图片（收藏夹预览元数据用）。

        与 query_random_for_tags 区别：order 可控，性能关键路径上避免 func.random()
        （func.random() 在 SQLite 上没有索引可用，需 O(n) 排序；desc/asc 走主键索引毫秒返回）。

        Args:
            tags: 标签字符串（与 query() 使用同一 _tag_filter 解析）
            limit: 上限
            downloaded_only: True 时仅返回 down_flag=True 的图片
            order: 'random'（默认，func.random 抽样）
                   'desc'（按 id 倒序，最新优先）
                   'asc'（按 id 正序，最早优先）
        """
        filter_funcs = []
        if tags and tags.strip():
            tag_cond = self._tag_filter(tags)
            if tag_cond is not None:
                filter_funcs.append(tag_cond)
        if downloaded_only:
            filter_funcs.append(YandeData.down_flag.is_(True))
        stmt = select(YandeData).filter(*filter_funcs).limit(limit)
        if order == "desc":
            stmt = stmt.order_by(YandeData.id.desc())
        elif order == "asc":
            stmt = stmt.order_by(YandeData.id.asc())
        else:  # random 或未知值兜底为 random
            stmt = stmt.order_by(func.random())
        return list(self.session.execute(stmt).scalars().all())

    def insert(self, data: dict) -> bool:
        try:
            record = YandeData(**data)
            self.session.add(record)
            return True
        except Exception:
            return False

    def check_exists(self, image_id: int) -> bool:
        stmt = select(YandeData.id).filter_by(id=image_id)
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def check_downloaded(self, image_id: int) -> bool:
        stmt = select(YandeData.id).filter_by(id=image_id, down_flag=True)
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def get_downloaded_ids(self) -> set[int]:
        """查询所有已下载原图的 image_id（单次 SQL，仅取 id 字段）

        Returns:
            set[int]: down_flag=True 的 image_id 集合
        """
        stmt = select(YandeData.id).where(YandeData.down_flag.is_(True))
        rows = self.session.execute(stmt).scalars().all()
        return set(rows)

    def count_downloaded(self) -> int:
        """统计已下载原图的总数（down_flag=True）。

        随机浏览磁贴角标用：随机浏览的候选池就是本地已下载图片，
        所以总数 = 可随机浏览的图片数（与 query_random_for_tags(downloaded_only=True) 一致）。
        """
        stmt = select(func.count()).select_from(YandeData).where(YandeData.down_flag.is_(True))
        return int(self.session.execute(stmt).scalar() or 0)

    def get_file_ext(self, image_id: int) -> Optional[str]:
        """只查询 file_ext，轻量级方法"""
        stmt = select(YandeData.file_ext).filter_by(id=image_id)
        result = self.session.execute(stmt).scalar_one_or_none()
        return result if result else "jpg"

    def update_down_flag(self, image_id: int, down_flag: bool = True) -> bool:
        try:
            stmt = select(YandeData).filter_by(id=image_id)
            record = self.session.execute(stmt).scalar_one_or_none()

            if record:
                record.down_flag = down_flag
                return True
            return False
        except Exception as e:
            logger.warning(f"Update down_flag error: {e}")
            return False

    def upsert_batch(self, yande_items: list) -> int:
        if not yande_items:
            return 0

        try:
            stmt = self._build_upsert_stmt(yande_items)
            self.session.execute(stmt)
            return len(yande_items)
        except Exception as e:
            logger.warning(f"Upsert batch error: {e}")
            self.session.rollback()
            return 0

    def upsert_batch_with_down_flags(self, yande_items: list) -> Optional[List[YandeData]]:
        if not yande_items:
            return None

        try:
            stmt = self._build_upsert_stmt(yande_items, returning=True)
            result = self.session.execute(stmt)
            rows = result.scalars().all()
            return rows
        except Exception as e:
            logger.warning(f"Upsert batch with returning failed: {e}")
            self.session.rollback()

        try:
            # 回退方案：不使用 returning，直接查询更新后的 down_flag
            stmt = self._build_upsert_stmt(yande_items)
            self.session.execute(stmt)
            existing_ids = [r["id"] for r in yande_items]
            existing_stmt = select(YandeData).where(
                YandeData.id.in_(existing_ids)
            )
            rows = self.session.execute(existing_stmt).scalars().all()
            return rows
        except Exception as e:
            logger.warning(f"Fallback down_flag query failed: {e}")
            self.session.rollback()
            raise e

    def upsert(self, yande_item) -> bool:
        if hasattr(yande_item, '__dict__'):
            yande_item = {k: v for k, v in yande_item.__dict__.items() if not k.startswith('_')}
        result = self.upsert_batch([yande_item])
        return result > 0


yande_data_repository = YandeDataRepository()
