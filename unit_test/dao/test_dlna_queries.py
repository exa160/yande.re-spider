"""DLNA 只读查询测试：收藏夹 / 我的最爱 / 随机 / 最近下载。

使用 in-memory SQLite（Base.metadata.create_all），不触碰真实 sqlite 文件。
"""
from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.common.constant import Rating, TaskStatus
from src.dao.download_task_dao import DownloadTaskDao
from src.dao.my_favorite_dao import MyFavoriteDao
from src.dao.seeded_order import install_sqlite_seeded_hash
from src.dao.yande_data_dao import YandeDataRepository
from src.models.database.my_favorite import MyFavorite
from src.models.database.yande import Base, DownloadTask, YandeData
from src.services.favorites import parse_favorites_tags


@pytest.fixture
def session():
    """每个测试独立的 in-memory SQLite 会话（先注册 seed UDF 再建表）。"""
    engine = create_engine("sqlite:///:memory:")
    install_sqlite_seeded_hash(engine)
    Base.metadata.create_all(bind=engine)
    s = Session(bind=engine)
    try:
        yield s
    finally:
        s.close()
        engine.dispose()


def _add_yande(
    session,
    image_id: int,
    rating: Rating,
    down_flag: bool = True,
    tags: str = "",
    *,
    width: int = 800,
    height: int = 600,
    file_size: int = 100 * 1024,
    file_ext: str = "jpg",
    author: str = "tester",
) -> None:
    session.add(
        YandeData(
            id=image_id,
            down_flag=down_flag,
            tags=tags,
            rating=rating,
            width=width,
            height=height,
            file_size=file_size,
            file_ext=file_ext,
            author=author,
            created_at=datetime(2024, 1, 1),
            updated_at=datetime(2024, 1, 1),
        )
    )


@pytest.fixture
def corpus(session):
    """基础语料：
    1: Safe, down=True, tags="foo bar"
    2: Safe, down=True, tags="bar"（png/1200/150KB/alice，供非 tag 过滤测试）
    3: R18,  down=True, tags="foo"
    4: Safe, down=False, tags="bar"
    """
    _add_yande(session, 1, Rating.S, True, "foo bar")
    _add_yande(
        session, 2, Rating.S, True, "bar",
        width=1200, file_size=150 * 1024, file_ext="png", author="alice",
    )
    _add_yande(session, 3, Rating.R18, True, "foo")
    _add_yande(session, 4, Rating.S, False, "bar")
    session.commit()
    return session


# ===== YandeDataRepository.query_dlna =====


def test_query_dlna_filters_rating_and_downloaded(corpus):
    repo = YandeDataRepository(corpus)
    params = parse_favorites_tags("")
    rows, total = repo.query_dlna(params, frozenset({Rating.S}), offset=0, limit=2)
    assert [r.id for r in rows] == [2, 1]
    assert total == 2


def test_query_dlna_multi_rating(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags(""),
        frozenset({Rating.S, Rating.R18}),
        offset=0,
        limit=2,
    )
    assert [r.id for r in rows] == [3, 2]
    assert total == 3


def test_query_dlna_pagination(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags(""), frozenset({Rating.S}), offset=1, limit=1
    )
    assert [r.id for r in rows] == [1]
    assert total == 2


def test_query_dlna_negative_tag_excludes(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags("-foo"), frozenset({Rating.S}), offset=0, limit=10
    )
    assert [r.id for r in rows] == [2]
    assert total == 1


def test_query_dlna_wildcard_tag(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags("bar*"), frozenset({Rating.S}), offset=0, limit=10
    )
    assert [r.id for r in rows] == [2, 1]
    assert total == 2


def test_query_dlna_uses_only_passed_ratings(corpus):
    """query_params 里的 rating 不参与过滤，评级只用显式传入的 ratings。"""
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags("rating:e"),
        frozenset({Rating.S}),
        offset=0,
        limit=10,
    )
    assert [r.id for r in rows] == [2, 1]
    assert total == 2


def test_query_dlna_reuses_query_param_filters(corpus):
    repo = YandeDataRepository(corpus)
    params = YandeDataRepository.YandeDataQueryParams(
        file_types=["png"],
        min_width=1000,
        min_file_size=120,
        max_file_size=200,
        author="ali",
    )
    rows, total = repo.query_dlna(
        params, frozenset({Rating.S}), offset=0, limit=10
    )
    assert [r.id for r in rows] == [2]
    assert total == 1


def test_existing_query_respects_negative_tag(corpus):
    """共享解析器修复后，既有 repo.query 本地查询也保留负标签排除。"""
    repo = YandeDataRepository(corpus)
    params = parse_favorites_tags("-foo")
    rows, total = repo.query(query_params=params, downloaded_only=True)
    assert [r.id for r in rows] == [2]
    assert total == 1


# ===== YandeDataRepository.query_random_dlna =====


def test_random_dlna_total_is_real_and_seed_stable(corpus):
    # 基础语料 Safe+down=True 为 id=1,2；补 id=5 使总数恰为 brief 期望的 3。
    _add_yande(corpus, 5, Rating.S, True, "baz")
    corpus.commit()
    repo = YandeDataRepository(corpus)
    a, total_a = repo.query_random_dlna(
        frozenset({Rating.S}), seed=42, offset=0, limit=2
    )
    b, total_b = repo.query_random_dlna(
        frozenset({Rating.S}), seed=42, offset=0, limit=2
    )
    assert [x.id for x in a] == [x.id for x in b]
    assert total_a == total_b == 3
    assert len(a) == 2
    assert {x.id for x in a} <= {1, 2, 5}


def test_random_dlna_filters_rating_and_down_flag(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_random_dlna(
        frozenset({Rating.S}), seed=7, offset=0, limit=10
    )
    assert total == 2
    assert {r.id for r in rows} == {1, 2}

    rows_multi, total_multi = repo.query_random_dlna(
        frozenset({Rating.S, Rating.R18}), seed=7, offset=0, limit=10
    )
    assert total_multi == 3
    assert {r.id for r in rows_multi} == {1, 2, 3}


def test_random_dlna_pagination_is_seed_stable(corpus):
    _add_yande(corpus, 5, Rating.S, True, "baz")
    corpus.commit()
    repo = YandeDataRepository(corpus)
    ratings = frozenset({Rating.S})
    full, total = repo.query_random_dlna(ratings, seed=42, offset=0, limit=10)
    page1, _ = repo.query_random_dlna(ratings, seed=42, offset=0, limit=2)
    page2, _ = repo.query_random_dlna(ratings, seed=42, offset=2, limit=2)
    assert total == 3
    assert [r.id for r in full] == [r.id for r in page1] + [r.id for r in page2]
    assert len({r.id for r in full}) == 3


# ===== MyFavoriteDao.list_downloaded_paginated / max_created_at =====


def _add_favorite(session, image_id: int, created_at: datetime) -> None:
    session.add(MyFavorite(image_id=image_id, created_at=created_at))


@pytest.fixture
def favorite_corpus(session):
    t1 = datetime(2024, 1, 1)
    t2 = datetime(2024, 1, 2)
    t3 = datetime(2024, 1, 3)
    t4 = datetime(2024, 1, 4)
    _add_yande(session, 10, Rating.S, True, "a")
    _add_yande(session, 11, Rating.R18, True, "a")
    _add_yande(session, 12, Rating.S, True, "a")
    _add_yande(session, 13, Rating.S, False, "a")
    _add_yande(session, 14, Rating.S, True, "a")
    _add_yande(session, 15, Rating.S, True, "a")  # 非收藏，不出现
    _add_favorite(session, 10, t1)
    _add_favorite(session, 11, t3)
    _add_favorite(session, 12, t2)
    _add_favorite(session, 13, t4)  # down=False，不出现
    _add_favorite(session, 14, t2)
    _add_favorite(session, 999, t4)  # 孤儿收藏（yande_data 缺失），不出现
    session.commit()
    return session


def test_list_downloaded_paginated_filters_and_orders(favorite_corpus):
    rows, total = MyFavoriteDao.list_downloaded_paginated(
        favorite_corpus, frozenset({Rating.S}), offset=0, limit=10
    )
    # created_at DESC：14/12 同为 t2（YandeData.id DESC → 14,12），随后 10(t1)
    assert [r.id for r in rows] == [14, 12, 10]
    assert total == 3

    rows_multi, total_multi = MyFavoriteDao.list_downloaded_paginated(
        favorite_corpus,
        frozenset({Rating.S, Rating.R18}),
        offset=0,
        limit=10,
    )
    assert [r.id for r in rows_multi] == [11, 14, 12, 10]
    assert total_multi == 4


def test_list_downloaded_paginated_offset_limit(favorite_corpus):
    rows, total = MyFavoriteDao.list_downloaded_paginated(
        favorite_corpus, frozenset({Rating.S}), offset=1, limit=1
    )
    assert [r.id for r in rows] == [12]
    assert total == 3


def test_max_created_at_returns_none_when_empty(session):
    assert MyFavoriteDao.max_created_at(session) is None


def test_max_created_at_returns_latest(favorite_corpus):
    assert MyFavoriteDao.max_created_at(favorite_corpus) == datetime(2024, 1, 4)


# ===== DownloadTaskDao.list_recent_downloaded_paginated =====


def _add_task(
    session,
    task_id: str,
    image_id: int,
    status: TaskStatus,
    completed_at,
) -> None:
    session.add(
        DownloadTask(
            task_id=task_id,
            image_id=image_id,
            file_name=f"{image_id}.jpg",
            status=status,
            created_at=datetime(2024, 1, 1),
            updated_at=datetime(2024, 1, 1),
            completed_at=completed_at,
        )
    )


@pytest.fixture
def recent_corpus(session):
    t1 = datetime(2024, 2, 1)
    t2 = datetime(2024, 2, 2)
    t3 = datetime(2024, 2, 3)
    t4 = datetime(2024, 2, 4)
    t5 = datetime(2024, 2, 5)
    t6 = datetime(2024, 2, 6)
    _add_yande(session, 20, Rating.S, True, "a")
    _add_yande(session, 21, Rating.S, True, "a")
    _add_yande(session, 22, Rating.R18, True, "a")
    _add_yande(session, 23, Rating.S, False, "a")
    _add_yande(session, 24, Rating.S, True, "a")  # 仅 pending，不出现
    _add_yande(session, 25, Rating.S, True, "a")  # 仅 failed，不出现
    _add_yande(session, 26, Rating.S, True, "a")  # completed_at=NULL，不出现
    _add_yande(session, 27, Rating.S, True, "a")  # 与 21 同时间，tie-break 用
    _add_task(session, "a20a", 20, TaskStatus.COMPLETED, t1)
    _add_task(session, "a20b", 20, TaskStatus.COMPLETED, t3)  # 同图去重取 MAX=t3
    _add_task(session, "a21", 21, TaskStatus.COMPLETED, t2)
    _add_task(session, "a22", 22, TaskStatus.COMPLETED, t4)
    _add_task(session, "a23", 23, TaskStatus.COMPLETED, t5)
    _add_task(session, "a24", 24, TaskStatus.PENDING, None)
    _add_task(session, "a25", 25, TaskStatus.FAILED, t6)
    _add_task(session, "a26", 26, TaskStatus.COMPLETED, None)
    _add_task(session, "a27", 27, TaskStatus.COMPLETED, t2)
    _add_task(session, "a29", 29, TaskStatus.COMPLETED, t6)  # yande_data 缺失，不出现
    session.commit()
    return session


def test_list_recent_downloaded_paginated_filters_dedupes_and_orders(recent_corpus):
    rows, total = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus, frozenset({Rating.S}), offset=0, limit=10
    )
    # MAX(completed_at) DESC：20(t3) → 27(t2) → 21(t2)，同时间按 image_id DESC
    assert [r.id for r in rows] == [20, 27, 21]
    assert total == 3
    assert len({r.id for r in rows}) == 3


def test_list_recent_downloaded_paginated_multi_rating(recent_corpus):
    rows, total = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus,
        frozenset({Rating.S, Rating.R18}),
        offset=0,
        limit=10,
    )
    assert [r.id for r in rows] == [22, 20, 27, 21]
    assert total == 4


def test_list_recent_downloaded_paginated_offset_limit(recent_corpus):
    rows, total = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus, frozenset({Rating.S}), offset=1, limit=1
    )
    assert [r.id for r in rows] == [27]
    assert total == 3

    rows2, total2 = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus, frozenset({Rating.S}), offset=2, limit=5
    )
    assert [r.id for r in rows2] == [21]
    assert total2 == 3

    rows3, total3 = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus, frozenset({Rating.S}), offset=5, limit=5
    )
    assert rows3 == []
    assert total3 == 3

# ===== 空评级集合不得退化为“不过滤” =====


def test_query_dlna_and_random_empty_ratings_return_nothing(corpus):
    repo = YandeDataRepository(corpus)
    rows, total = repo.query_dlna(
        parse_favorites_tags(""), frozenset(), offset=0, limit=10
    )
    assert rows == []
    assert total == 0

    rows_r, total_r = repo.query_random_dlna(
        frozenset(), seed=42, offset=0, limit=10
    )
    assert rows_r == []
    assert total_r == 0


def test_favorite_and_recent_empty_ratings_return_nothing(
    favorite_corpus, recent_corpus
):
    fav_rows, fav_total = MyFavoriteDao.list_downloaded_paginated(
        favorite_corpus, frozenset(), offset=0, limit=10
    )
    assert fav_rows == []
    assert fav_total == 0

    recent_rows, recent_total = DownloadTaskDao.list_recent_downloaded_paginated(
        recent_corpus, frozenset(), offset=0, limit=10
    )
    assert recent_rows == []
    assert recent_total == 0
