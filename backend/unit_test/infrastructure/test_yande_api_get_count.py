"""YandeApi.get_count 解析失败必须返回 -1（而不是 0）的回归测试。

背景：get_count 过去在「响应里没有 count 属性 / count 不是数字 / XML 非法」时
一律返回 0，而 0 会被 refresh_online_count 当成真实数量写进
favorite_folders.online_count → 前端显示「在线 0」并按 local>=online 误判成
「全部图片已下载」，远端真实数量从未被刷新。

契约：拿不到确切数量 → 返回 -1（=获取失败），调用方据此不落库。
"""
import pytest
import requests

from src.infrastructure.yande_api import YandeApi


class _FakeResponse:
    def __init__(self, content: bytes):
        self.content = content


@pytest.fixture
def api(monkeypatch):
    """构造一个 _get 被替换掉的 YandeApi 实例。"""
    instance = YandeApi.__new__(YandeApi)
    instance.post_xml_api = "https://yande.re/post.xml"
    return instance


def _patch_get(monkeypatch, api, result):
    def _fake_get(url, params=None, timeout=None):
        if isinstance(result, Exception):
            raise result
        return _FakeResponse(result)

    monkeypatch.setattr(api, "_get", _fake_get)


def test_get_count_returns_real_count(api, monkeypatch):
    """正常响应 → 返回真实数量。"""
    _patch_get(monkeypatch, api, b'<?xml version="1.0"?><posts count="26" offset="0"></posts>')
    assert api.get_count("ushiro_muki") == 26


def test_get_count_missing_count_attribute_returns_minus_one(api, monkeypatch):
    """响应缺 count 属性 → -1（失败），不能返回 0。"""
    _patch_get(monkeypatch, api, b'<?xml version="1.0"?><posts offset="0"></posts>')
    assert api.get_count("ushiro_muki") == -1


def test_get_count_invalid_count_value_returns_minus_one(api, monkeypatch):
    """count 属性不是数字 → -1。"""
    _patch_get(monkeypatch, api, b'<posts count="abc"></posts>')
    assert api.get_count("ushiro_muki") == -1


def test_get_count_invalid_xml_returns_minus_one(api, monkeypatch):
    """响应不是合法 XML → -1。"""
    _patch_get(monkeypatch, api, b"<html>502 Bad Gateway</html>")
    assert api.get_count("ushiro_muki") == -1


def test_get_count_request_error_returns_minus_one(api, monkeypatch):
    """网络异常 → -1（保持原有语义）。"""
    _patch_get(
        monkeypatch,
        api,
        requests.RequestException("boom"),
    )
    assert api.get_count("ushiro_muki") == -1


def test_get_count_zero_is_valid_value(api, monkeypatch):
    """count="0" 是合法结果（该标签确实 0 张），不能被当成失败。"""
    _patch_get(monkeypatch, api, b'<posts count="0"></posts>')
    assert api.get_count("nonexistent_tag") == 0
