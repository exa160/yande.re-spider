"""下载队列「文件已存在」分支必须回写 down_flag 的回归测试。

生产事故（2026-12-30）：
- 收藏夹 #ushiro_muki 在线 26 张，其中 18 张原图早已存在于 NAS 磁盘；
- 调度器把它们入队后，下载队列走「原图已存在且 MD5 匹配 → 跳过下载」分支，
  只把任务写成 completed / error_message="已下载"，**从不回写 down_flag**；
- 于是 yande_data.down_flag 仍为 0：收藏夹二级页按 down_flag=1 过滤 → 只显示 8 张，
  而每次调度都会重复入队这 18 张、重复被跳过。

本测试锁定：跳过分支与真实下载成功分支一样，必须把 down_flag 置 True。
"""
import asyncio
import datetime as dt
import hashlib

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import src.dao.database as dbmod
import src.infrastructure.download_queue as queue_module
from src.common.constant import TaskStatus
from src.infrastructure.download_queue import TaskStore
from src.models.database.yande import Base, DownloadTask, YandeData


@pytest.fixture
def factory(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'skip.db'}",
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(
        engine, tables=[DownloadTask.__table__, YandeData.__table__]
    )
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(dbmod, "_get_session_factory", lambda: session_factory)
    yield session_factory
    engine.dispose()


@pytest.fixture
def originals_dir(tmp_path, monkeypatch):
    """把 originals 目录指到临时目录，并预置一张内容已知的原图。"""
    from src.common.constant import path_constant

    target = tmp_path / "originals"
    target.mkdir()
    payload = b"yande-existing-file"
    (target / "823153.png").write_bytes(payload)

    # PathConstant 是 frozen 模型，只能绕过 __setattr__ 临时改值
    original = path_constant.originals_dir
    object.__setattr__(path_constant, "originals_dir", target)
    yield target, hashlib.md5(payload).hexdigest()
    object.__setattr__(path_constant, "originals_dir", original)


def _seed(session_factory, md5: str) -> str:
    now = dt.datetime.now()
    task_id = "22222222-2222-2222-2222-222222222222"
    session = session_factory()
    session.add(
        YandeData(
            id=823153,
            md5=md5,
            file_url="https://assets.yande.re/data/original/823153.png",
            file_ext="png",
            file_size=1886783,
            down_flag=False,
        )
    )
    session.add(
        DownloadTask(
            task_id=task_id,
            image_id=823153,
            file_name="823153.png",
            status=TaskStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
    )
    session.commit()
    session.close()
    return task_id


def test_existing_file_branch_sets_down_flag_true(factory, originals_dir, monkeypatch):
    """原图已存在且 MD5 匹配 → 跳过下载，但必须把 down_flag 回写为 True。"""
    _, md5 = originals_dir
    task_id = _seed(factory, md5)

    store = TaskStore()
    assert store.load_from_db() == 1
    monkeypatch.setattr(queue_module, "task_store", store)

    asyncio.run(queue_module.run_download_async(task_id))

    session = factory()
    try:
        record = session.get(DownloadTask, task_id)
        image = session.get(YandeData, 823153)
        assert record.status == TaskStatus.COMPLETED
        assert record.error_message == "已下载"
        # 关键断言：跳过下载也必须落 down_flag=True
        assert image.down_flag is True
    finally:
        session.close()


def test_existing_file_branch_missing_row_upserts_with_down_flag(factory, originals_dir, monkeypatch):
    """DB 里没有该图片行时，跳过分支应 upsert 出 down_flag=True 的行。"""
    _, md5 = originals_dir
    task_id = "33333333-3333-3333-3333-333333333333"
    now = dt.datetime.now()
    session = factory()
    session.add(
        YandeData(
            id=823153,
            md5=md5,
            file_url="https://assets.yande.re/data/original/823153.png",
            file_ext="png",
            file_size=1886783,
            down_flag=False,
        )
    )
    session.add(
        DownloadTask(
            task_id=task_id,
            image_id=823153,
            file_name="823153.png",
            status=TaskStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
    )
    session.commit()
    session.close()

    store = TaskStore()
    assert store.load_from_db() == 1
    monkeypatch.setattr(queue_module, "task_store", store)

    # 删掉 yande_data 行：模拟「磁盘有文件但 DB 里还没这条图片元数据」
    session = factory()
    session.delete(session.get(YandeData, 823153))
    session.commit()
    session.close()

    asyncio.run(queue_module.run_download_async(task_id))

    session = factory()
    try:
        image = session.get(YandeData, 823153)
        assert image is not None
        assert image.down_flag is True
    finally:
        session.close()

def test_existing_file_branch_skips_write_when_down_flag_already_true(
    factory, originals_dir, monkeypatch
):
    """down_flag 已是 True 时不应再写库（避免频繁写）。"""
    _, md5 = originals_dir
    task_id = _seed(factory, md5)

    session = factory()
    session.get(YandeData, 823153).down_flag = True
    session.commit()
    session.close()

    calls = []
    original_update = queue_module._update_image_database

    async def _spy(yande_data, down_flag):
        calls.append((yande_data.id, down_flag))
        return await original_update(yande_data, down_flag)

    monkeypatch.setattr(queue_module, "_update_image_database", _spy)

    store = TaskStore()
    assert store.load_from_db() == 1
    monkeypatch.setattr(queue_module, "task_store", store)

    asyncio.run(queue_module.run_download_async(task_id))

    assert calls == []

    session = factory()
    try:
        assert session.get(YandeData, 823153).down_flag is True
    finally:
        session.close()
