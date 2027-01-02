"""DlnaLifecycle 启停、热应用与失败处理测试（Task 8）。

全部用例替换 DlnaLifecycle._build_server 或 DlnaServer，
不创建真实 UDP/HTTP 端口。
"""

import asyncio

import pytest

from src.common.settings import Config, DlnaConfig, FavoritesConfig
from src.common.constant import Rating, path_constant
from src.lifecycle import dlna as dlna_module
from src.lifecycle.dlna import DlnaLifecycle


class FakeServer:
    """测试用 DLNA 服务：记录启停次数，可注入启动/停止异常。"""

    def __init__(
        self,
        *,
        start_error: Exception | None = None,
        stop_error: Exception | None = None,
    ) -> None:
        self.started = False
        self.stopped = False
        self.start_count = 0
        self.stop_count = 0
        self.running = False
        self.start_error = start_error
        self.stop_error = stop_error

    async def start(self) -> None:
        self.start_count += 1
        if self.start_error is not None:
            raise self.start_error
        self.started = True
        self.running = True

    async def stop(self) -> None:
        self.stop_count += 1
        if self.stop_error is not None:
            raise self.stop_error
        self.stopped = True
        self.running = False


@pytest.fixture(autouse=True)
def _reset_lifecycle_state():
    DlnaLifecycle._server = None
    DlnaLifecycle._applied = None
    DlnaLifecycle._lock = None
    DlnaLifecycle._lock_loop = None
    yield
    DlnaLifecycle._server = None
    DlnaLifecycle._applied = None
    DlnaLifecycle._lock = None
    DlnaLifecycle._lock_loop = None


def test_enabled_starts_and_disabled_stops(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)

    assert asyncio.run(
        DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True)))
    ) is True
    assert fake.started is True
    assert DlnaLifecycle._server is fake

    assert asyncio.run(
        DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=False)))
    ) is True
    assert fake.stopped is True
    assert DlnaLifecycle._server is None


def test_live_fields_do_not_restart(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)

    async def run() -> None:
        await DlnaLifecycle.apply_config(
            Config(dlna=DlnaConfig(enabled=True, rating_mode=[Rating.S]))
        )
        await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(
                    enabled=True,
                    rating_mode=[],
                    media_source="preview",
                    max_items_per_container=50,
                )
            )
        )

    asyncio.run(run())
    assert fake.start_count == 1
    assert fake.stop_count == 0
    assert DlnaLifecycle._applied is not None
    assert DlnaLifecycle._applied.rating_mode == []
    assert DlnaLifecycle._applied.media_source == "preview"
    assert DlnaLifecycle._applied.max_items_per_container == 50


def test_restart_fields_trigger_restart(monkeypatch):
    built: list[FakeServer] = []

    def fake_build(cfg: Config) -> FakeServer:
        server = FakeServer()
        built.append(server)
        return server

    monkeypatch.setattr(DlnaLifecycle, "_build_server", fake_build)

    async def run() -> None:
        assert await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(
                    enabled=True,
                    port=8200,
                    advertise_ip="192.168.1.10",
                    device_name="A",
                )
            )
        )
        assert await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(
                    enabled=True,
                    port=8200,
                    advertise_ip="192.168.1.10",
                    device_name="B",
                )
            )
        )
        assert await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(
                    enabled=True,
                    port=8201,
                    advertise_ip="192.168.1.10",
                    device_name="B",
                )
            )
        )
        assert await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(
                    enabled=True,
                    port=8201,
                    advertise_ip="192.168.1.11",
                    device_name="B",
                )
            )
        )

    asyncio.run(run())
    assert len(built) == 4
    assert built[0].start_count == 1
    assert built[0].stop_count == 1
    assert built[1].start_count == 1
    assert built[1].stop_count == 1
    assert built[2].start_count == 1
    assert built[2].stop_count == 1
    assert built[3].start_count == 1
    assert built[3].stop_count == 0
    assert DlnaLifecycle._server is built[3]


def test_favorites_switch_does_not_restart(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)

    async def run() -> None:
        await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(enabled=True),
                favorites=FavoritesConfig(enable_my_favorites=False),
            )
        )
        await DlnaLifecycle.apply_config(
            Config(
                dlna=DlnaConfig(enabled=True),
                favorites=FavoritesConfig(enable_my_favorites=True),
            )
        )

    asyncio.run(run())
    assert fake.start_count == 1
    assert fake.stop_count == 0


def test_build_failure_returns_false_and_does_not_crash(monkeypatch):
    def boom(cfg: Config) -> FakeServer:
        raise RuntimeError("no non-loopback IPv4")

    monkeypatch.setattr(DlnaLifecycle, "_build_server", boom)

    assert asyncio.run(
        DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True)))
    ) is False
    assert DlnaLifecycle._server is None


def test_start_failure_returns_false_and_clears_server(monkeypatch):
    fake = FakeServer(start_error=RuntimeError("bind failed"))
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)

    assert asyncio.run(
        DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True)))
    ) is False
    assert fake.started is False
    assert DlnaLifecycle._server is None


def test_restart_stops_old_and_returns_false_when_new_start_fails(monkeypatch):
    first = FakeServer()
    failing = FakeServer(start_error=RuntimeError("bind failed"))
    servers = iter([first, failing])
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: next(servers))

    async def run() -> None:
        assert await DlnaLifecycle.apply_config(
            Config(dlna=DlnaConfig(enabled=True, port=8200))
        )
        assert await DlnaLifecycle.apply_config(
            Config(dlna=DlnaConfig(enabled=True, port=8201))
        ) is False

    asyncio.run(run())
    assert first.stopped is True
    assert DlnaLifecycle._server is None


def test_stop_failure_logged_and_disable_returns_true(monkeypatch):
    fake = FakeServer(stop_error=RuntimeError("stop failed"))
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)

    async def run() -> None:
        assert await DlnaLifecycle.apply_config(
            Config(dlna=DlnaConfig(enabled=True))
        )
        assert await DlnaLifecycle.apply_config(
            Config(dlna=DlnaConfig(enabled=False))
        )

    asyncio.run(run())
    assert fake.stop_count == 1
    assert DlnaLifecycle._server is None


def test_apply_config_serializes_concurrent_calls(monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()

    class SlowStartServer(FakeServer):
        async def start(self) -> None:
            entered.set()
            await release.wait()
            await super().start()

    slow = SlowStartServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: slow)

    async def run() -> tuple[bool, bool]:
        first_task = asyncio.create_task(
            DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=True)))
        )
        await entered.wait()
        second_task = asyncio.create_task(
            DlnaLifecycle.apply_config(Config(dlna=DlnaConfig(enabled=False)))
        )
        await asyncio.sleep(0)
        assert not second_task.done()
        assert slow.stop_count == 0
        release.set()
        return await first_task, await second_task

    first_ok, second_ok = asyncio.run(run())
    assert (first_ok, second_ok) == (True, True)
    assert slow.stop_count == 1


def test_lifespan_starts_enabled_and_stops_on_exit(monkeypatch):
    fake = FakeServer()
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    monkeypatch.setattr(
        dlna_module, "config", Config(dlna=DlnaConfig(enabled=True))
    )

    async def run() -> None:
        async with DlnaLifecycle.lifespan(None):
            assert fake.started is True
            assert DlnaLifecycle._server is fake

    asyncio.run(run())
    assert fake.stopped is True
    assert DlnaLifecycle._server is None


def test_lifespan_disabled_does_not_build(monkeypatch):
    def fail_build(cfg: Config) -> FakeServer:
        raise AssertionError("_build_server must not be called when disabled")

    monkeypatch.setattr(DlnaLifecycle, "_build_server", fail_build)
    monkeypatch.setattr(
        dlna_module, "config", Config(dlna=DlnaConfig(enabled=False))
    )

    async def run() -> None:
        async with DlnaLifecycle.lifespan(None):
            assert DlnaLifecycle._server is None

    asyncio.run(run())


def test_lifespan_stop_failure_does_not_raise(monkeypatch):
    fake = FakeServer(stop_error=RuntimeError("stop failed"))
    monkeypatch.setattr(DlnaLifecycle, "_build_server", lambda cfg: fake)
    monkeypatch.setattr(
        dlna_module, "config", Config(dlna=DlnaConfig(enabled=True))
    )

    async def run() -> None:
        async with DlnaLifecycle.lifespan(None):
            assert DlnaLifecycle._server is fake

    asyncio.run(run())
    assert fake.stop_count == 1
    assert DlnaLifecycle._server is None


def test_build_server_wires_catalog_host_port_udn(monkeypatch):
    cfg = Config(
        dlna=DlnaConfig(
            enabled=True,
            port=8201,
            device_name="My DLNA",
            advertise_ip="192.168.1.20",
        )
    )
    captured: dict = {}

    class FakeCatalog:
        def __init__(self, cfg: Config) -> None:
            captured["catalog_cfg"] = cfg

    class FakeDlnaServer:
        def __init__(
            self,
            catalog: object,
            *,
            host: str,
            port: int,
            udn: str,
            device_name: str,
        ) -> None:
            captured["catalog"] = catalog
            captured["host"] = host
            captured["port"] = port
            captured["udn"] = udn
            captured["device_name"] = device_name

    def fake_load_udn(path):
        captured["udn_path"] = path
        return "uuid:test-udn"

    def fail_detect() -> str:
        raise AssertionError("detect_local_ipv4 must not run when advertise_ip set")

    monkeypatch.setattr(dlna_module, "DlnaCatalogService", FakeCatalog)
    monkeypatch.setattr(dlna_module, "DlnaServer", FakeDlnaServer)
    monkeypatch.setattr(dlna_module, "load_or_create_udn", fake_load_udn)
    monkeypatch.setattr(dlna_module, "detect_local_ipv4", fail_detect)

    server = DlnaLifecycle._build_server(cfg)
    assert isinstance(server, FakeDlnaServer)
    assert captured["catalog_cfg"] is cfg
    assert captured["udn_path"] == path_constant.user_config_dir / "dlna" / "uuid"
    assert captured["host"] == "192.168.1.20"
    assert captured["port"] == 8201
    assert captured["udn"] == "uuid:test-udn"
    assert captured["device_name"] == "My DLNA"


def test_build_server_uses_detected_ip_when_advertise_ip_empty(monkeypatch):
    cfg = Config(dlna=DlnaConfig(enabled=True, advertise_ip=""))
    captured: dict = {}

    class FakeCatalog:
        def __init__(self, cfg: Config) -> None:
            captured["catalog_cfg"] = cfg

    class FakeDlnaServer:
        def __init__(
            self,
            catalog: object,
            *,
            host: str,
            port: int,
            udn: str,
            device_name: str,
        ) -> None:
            captured["host"] = host

    monkeypatch.setattr(dlna_module, "DlnaCatalogService", FakeCatalog)
    monkeypatch.setattr(dlna_module, "DlnaServer", FakeDlnaServer)
    monkeypatch.setattr(dlna_module, "load_or_create_udn", lambda path: "uuid:x")
    monkeypatch.setattr(dlna_module, "detect_local_ipv4", lambda: "10.0.0.5")

    DlnaLifecycle._build_server(cfg)
    assert captured["host"] == "10.0.0.5"
