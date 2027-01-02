"""DLNA 服务器生命周期、IP/UDN 辅助测试（Task 7）。"""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

import pytest
from aiohttp import web
from async_upnp_client.server import UpnpServerDevice

from src.infrastructure.dlna import server as server_module
from src.infrastructure.dlna.server import (
    DlnaServer,
    detect_local_ipv4,
    load_or_create_udn,
)


class FakeCatalog:
    """测试用目录占位：服务器构造不触发目录查询。"""


class FakeUpnpServer:
    """测试用 UpnpServer：记录构造参数与启停状态，不创建真实 UDP/HTTP。"""

    def __init__(
        self,
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
        start_error: Exception | None = None,
    ) -> None:
        self.server_device = server_device
        self.source = source
        self.http_port = http_port
        self.start_error = start_error
        self.started = False
        self.stopped = False

    async def async_start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.started = True

    async def async_stop(self) -> None:
        self.stopped = True


class FakeSocket:
    """测试用 UDP socket，可模拟探测成功或 connect 失败。"""

    def __init__(self, *, error: OSError | None = None) -> None:
        self.error = error
        self.connected: tuple[str, int] | None = None
        self.closed = False

    def connect(self, target: tuple[str, int]) -> None:
        self.connected = target
        if self.error is not None:
            raise self.error

    def getsockname(self) -> tuple[str, int]:
        return ("192.168.1.50", 54321)

    def close(self) -> None:
        self.closed = True


def _route_methods(routes: Sequence[web.RouteDef]) -> dict[str, set[str]]:
    app = web.Application()
    app.router.add_routes(routes)
    methods: dict[str, set[str]] = {}
    for route in app.router.routes():
        methods.setdefault(route.resource.canonical, set()).add(route.method)
    return methods


def _server() -> DlnaServer:
    return DlnaServer(
        FakeCatalog(),
        host="192.168.1.2",
        port=8200,
        udn="uuid:test",
        device_name="Test",
    )


def test_dlna_server_start_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[FakeUpnpServer] = []

    def factory(
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
    ) -> FakeUpnpServer:
        fake = FakeUpnpServer(server_device, source=source, http_port=http_port)
        created.append(fake)
        return fake

    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", factory)
    server = _server()

    asyncio.run(server.start())
    fake = created[0]
    assert server.running is True
    assert fake.started is True and fake.stopped is False
    assert fake.source == ("192.168.1.2", 0)
    assert fake.http_port == 8200
    assert fake.server_device.DEVICE_DEFINITION.friendly_name == "Test"
    assert fake.server_device.DEVICE_DEFINITION.udn == "uuid:test"

    asyncio.run(server.stop())
    assert server.running is False
    assert fake.stopped is True


def test_dlna_server_routes_contain_media_and_thumbnail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[FakeUpnpServer] = []

    def factory(
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
    ) -> FakeUpnpServer:
        fake = FakeUpnpServer(server_device, source=source, http_port=http_port)
        created.append(fake)
        return fake

    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", factory)
    server = _server()
    asyncio.run(server.start())
    routes = created[0].server_device.ROUTES
    assert routes is not None
    assert [route.path for route in routes] == [
        "/media/{filename}",
        "/thumbnail/{filename}",
    ]
    methods = _route_methods(routes)
    assert methods["/media/{filename}"] == {"GET", "HEAD"}
    assert methods["/thumbnail/{filename}"] == {"GET", "HEAD"}
    asyncio.run(server.stop())


def test_dlna_server_start_is_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[FakeUpnpServer] = []

    def factory(
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
    ) -> FakeUpnpServer:
        fake = FakeUpnpServer(server_device, source=source, http_port=http_port)
        created.append(fake)
        return fake

    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", factory)
    server = _server()
    asyncio.run(server.start())
    asyncio.run(server.start())
    assert len(created) == 1
    assert server.running is True
    asyncio.run(server.stop())


def test_dlna_server_start_failure_cleans_up_and_keeps_stopped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[FakeUpnpServer] = []

    def factory(
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
    ) -> FakeUpnpServer:
        fake = FakeUpnpServer(
            server_device,
            source=source,
            http_port=http_port,
            start_error=RuntimeError("boom"),
        )
        created.append(fake)
        return fake

    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", factory)
    server = _server()
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(server.start())
    assert server.running is False
    assert created[0].started is False
    assert created[0].stopped is True


def test_dlna_server_can_restart_after_stop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[FakeUpnpServer] = []

    def factory(
        server_device: type[UpnpServerDevice],
        *,
        source: tuple[str, int],
        http_port: int,
    ) -> FakeUpnpServer:
        fake = FakeUpnpServer(server_device, source=source, http_port=http_port)
        created.append(fake)
        return fake

    monkeypatch.setattr("src.infrastructure.dlna.server.UpnpServer", factory)
    server = _server()
    asyncio.run(server.start())
    asyncio.run(server.stop())
    asyncio.run(server.start())
    assert len(created) == 2
    assert created[0].stopped is True
    assert created[1].started is True
    assert server.running is True
    asyncio.run(server.stop())
    assert created[1].stopped is True


def test_detect_local_ipv4_uses_udp_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSocket()
    monkeypatch.setattr("src.infrastructure.dlna.server.socket.socket", lambda *a, **k: fake)
    assert detect_local_ipv4() == "192.168.1.50"
    assert fake.connected == ("8.8.8.8", 80)
    assert fake.closed is True


def test_detect_local_ipv4_falls_back_to_non_loopback_ipv4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSocket(error=OSError("no route"))
    monkeypatch.setattr("src.infrastructure.dlna.server.socket.socket", lambda *a, **k: fake)
    monkeypatch.setattr(
        "src.infrastructure.dlna.server.socket.gethostbyname_ex",
        lambda host: (host, [], ["127.0.0.1", "10.1.2.3"]),
    )
    assert detect_local_ipv4() == "10.1.2.3"
    assert fake.closed is True


def test_detect_local_ipv4_raises_when_no_non_loopback_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSocket(error=OSError("no route"))
    monkeypatch.setattr("src.infrastructure.dlna.server.socket.socket", lambda *a, **k: fake)
    monkeypatch.setattr(
        "src.infrastructure.dlna.server.socket.gethostbyname_ex",
        lambda host: (host, [], ["127.0.0.1"]),
    )
    with pytest.raises(RuntimeError, match="non-loopback IPv4"):
        detect_local_ipv4()


def test_detect_local_ipv4_raises_when_all_probes_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_socket(*args: object, **kwargs: object) -> object:
        del args, kwargs
        raise OSError("no socket")

    def fail_lookup(host: str) -> tuple[str, list[str], list[str]]:
        del host
        raise OSError("no lookup")

    monkeypatch.setattr("src.infrastructure.dlna.server.socket.socket", fail_socket)
    monkeypatch.setattr(
        "src.infrastructure.dlna.server.socket.gethostbyname_ex", fail_lookup
    )
    with pytest.raises(RuntimeError, match="non-loopback IPv4"):
        detect_local_ipv4()


def test_load_or_create_udn_persists_and_reuses(tmp_path: Path) -> None:
    path = tmp_path / "dlna" / "uuid"
    first = load_or_create_udn(path)
    assert first.startswith("uuid:")
    assert UUID(first[5:]).version == 4
    assert path.read_text(encoding="utf-8") == first
    second = load_or_create_udn(path)
    assert second == first
    assert path.read_text(encoding="utf-8") == first


def test_load_or_create_udn_normalizes_existing_raw_uuid(tmp_path: Path) -> None:
    path = tmp_path / "uuid"
    raw = "11111111-2222-3333-4444-555555555555"
    path.write_text(raw, encoding="utf-8")
    assert load_or_create_udn(path) == f"uuid:{raw}"
    assert path.read_text(encoding="utf-8") == f"uuid:{raw}"


def test_load_or_create_udn_replaces_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "uuid"
    path.write_text("  \n", encoding="utf-8")
    udn = load_or_create_udn(path)
    assert udn.startswith("uuid:")
    assert path.read_text(encoding="utf-8") == udn
