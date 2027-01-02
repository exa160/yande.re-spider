"""标签过滤 SQL 的 MariaDB 转义回归测试。

背景：`_tag_filter` 曾用反斜杠作为 LIKE 转义符（`ESCAPE '\\'`）。
MariaDB Connector/Python 的占位符解析遇到该字面量时会把 SQL 里的 5 个 `?`
误数成 2 个，执行前就抛 ProgrammingError，导致所有带标签过滤的查询（收藏夹
预览、收藏夹详情、带 tags 的图库加载）在正式服 MariaDB 上失败。

本测试锁住两点：
1. MariaDB 方言编译出的标签过滤 SQL 不再含反斜杠 ESCAPE 字面量；
2. SQLite 下精确 token 匹配 / * 通配 / 特殊字符转义语义保持不变。
"""
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.mysql import mariadbconnector
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.dao.database import Base
from src.dao.yande_data_dao import (
    YandeDataRepository,
    YandeData,
    _LIKE_ESCAPE,
    _to_like_pattern,
)


def _compile_mariadb(tags: str, limit: int = 8):
    stmt = (
        select(YandeData)
        .filter(
            YandeDataRepository._tag_filter(tags),
            YandeData.down_flag.is_(True),
        )
        .order_by(YandeData.id.desc())
        .limit(limit)
    )
    compiled = stmt.compile(dialect=mariadbconnector.dialect())
    return str(compiled), compiled.params


def test_mariadb_tag_filter_does_not_use_backslash_escape():
    """标签过滤 SQL 不使用反斜杠 ESCAPE，避免 MariaDB connector 误数占位符。"""
    q, params = _compile_mariadb("iijima_masashi")
    assert _LIKE_ESCAPE == "!"
    assert "\\" not in q
    assert "ESCAPE '!'" in q
    assert q.count("?") == len(params)


def test_to_like_pattern_matches_configured_escape():
    """* 翻译为 %，字面 % / _ / 转义符自身用 ! 转义。"""
    assert _to_like_pattern("pan*") == "pan%"
    assert _to_like_pattern("a_b") == "a!_b"
    assert _to_like_pattern("a!b") == "a!!b"
    assert _to_like_pattern("a%b") == "a!%b"


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
    s = TestSession()
    try:
        yield s
    finally:
        s.close()


def _seed(session, image_id: int, tags: str) -> None:
    session.add(
        YandeData(
            id=image_id,
            tags=tags,
            down_flag=True,
            width=100,
            height=100,
            file_ext="jpg",
            file_size=1024,
            file_url=f"http://a/{image_id}.jpg",
        )
    )


def _matching_ids(session, tags: str) -> set:
    session.flush()
    stmt = select(YandeData.id).filter(YandeDataRepository._tag_filter(tags))
    return set(session.execute(stmt).scalars().all())


def test_exact_token_match_does_not_treat_underscore_as_wildcard(session):
    _seed(session, 1, "foo iijima_masashi bar")
    _seed(session, 2, "iijima_masashi")
    _seed(session, 3, "foo iijimaXmasashi bar")
    _seed(session, 4, "other")
    assert _matching_ids(session, "iijima_masashi") == {1, 2}


def test_star_wildcard_and_literal_escape(session):
    _seed(session, 1, "panty")
    _seed(session, 2, "pizza")
    _seed(session, 3, "a!b")
    _seed(session, 4, "aXb")
    assert _matching_ids(session, "pan*") == {1}
    assert _matching_ids(session, "a!b") == {3}
