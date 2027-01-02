"""ImageCache 连接复用回归测试。

背景：每个 ImageCache() 都 new 一个 requests.Session，预览请求各自建连接池、
无法复用 TCP/TLS 连接；应改为同线程共享 Session，跨线程各自隔离。
"""
import threading

import requests

from src.infrastructure import image_cache
from src.infrastructure.image_cache import ImageCache


def _reset_thread_local():
    image_cache._session_local.__dict__.clear()


def test_same_thread_reuses_session(monkeypatch):
    """同线程内多次构造 ImageCache 只创建一个 Session。"""
    _reset_thread_local()
    created = []
    real_session = requests.Session

    def _fake_session():
        session = real_session()
        created.append(session)
        return session

    monkeypatch.setattr(image_cache.requests, "Session", _fake_session)
    first = ImageCache()
    second = ImageCache()
    assert first._session is second._session
    assert len(created) == 1


def test_different_threads_get_distinct_sessions():
    """不同线程各有自己的 Session，避免跨线程共享 requests.Session。"""
    _reset_thread_local()
    main_session = ImageCache()._session
    other = []

    def _run():
        other.append(ImageCache()._session)

    thread = threading.Thread(target=_run)
    thread.start()
    thread.join()
    assert len(other) == 1
    assert other[0] is not main_session
