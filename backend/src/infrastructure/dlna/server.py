"""
DLNA 服务器生命周期与网络辅助

- DlnaServer 使用 build_media_server_device 生成动态设备类并挂载 /media、/thumbnail 路由；
- 通过 UpnpServer 启停 HTTP/SSDP，running 反映启动是否成功；
- detect_local_ipv4 优先 UDP 路由探测，失败后枚举非回环 IPv4；
- load_or_create_udn 持久化并复用 uuid:<uuid4>。
"""

import socket
from functools import partial
from pathlib import Path
from uuid import uuid4

from aiohttp import web
from async_upnp_client.server import UpnpServer, UpnpServerDevice

from src.infrastructure.dlna.device import build_media_server_device
from src.infrastructure.dlna.media import media_route, thumbnail_route
from src.services.dlna import DlnaCatalogService

UDP_PROBE_TARGET = ("8.8.8.8", 80)
MEDIA_ROUTE_PATH = "/media/{filename}"
THUMBNAIL_ROUTE_PATH = "/thumbnail/{filename}"
UDN_PREFIX = "uuid:"


def _build_routes(catalog: DlnaCatalogService) -> tuple[web.RouteDef, ...]:
    """构造绑定 catalog 的 GET/HEAD 媒体与缩略图路由定义。"""
    return (
        web.get(
            MEDIA_ROUTE_PATH,
            partial(media_route, catalog=catalog),
            allow_head=True,
        ),
        web.get(
            THUMBNAIL_ROUTE_PATH,
            partial(thumbnail_route, catalog=catalog),
            allow_head=True,
        ),
    )


class DlnaServer:
    """DLNA MediaServer 的启停封装。"""

    def __init__(
        self,
        catalog: DlnaCatalogService,
        *,
        host: str,
        port: int,
        udn: str,
        device_name: str,
    ) -> None:
        self.catalog = catalog
        self.host = host
        self.port = port
        self.udn = udn
        self.device_name = device_name
        self._server: UpnpServer | None = None
        self._running = False

    @property
    def running(self) -> bool:
        """是否已成功启动且尚未停止。"""
        return self._running

    async def start(self) -> None:
        """生成设备类并启动 UpnpServer；成功后置 running。"""
        if self._running:
            return
        device_cls: type[UpnpServerDevice] = build_media_server_device(
            self.catalog, friendly_name=self.device_name, udn=self.udn
        )
        device_cls.ROUTES = _build_routes(self.catalog)
        server = UpnpServer(
            device_cls, source=(self.host, 0), http_port=self.port
        )
        try:
            await server.async_start()
        except Exception:
            await server.async_stop()
            raise
        self._server = server
        self._running = True

    async def stop(self) -> None:
        """停止 UpnpServer 并清除运行状态。"""
        server = self._server
        self._server = None
        self._running = False
        if server is not None:
            await server.async_stop()


def detect_local_ipv4() -> str:
    """优先通过 UDP 路由探测本机出口 IPv4，失败后枚举非回环 IPv4；无可用地址时抛出 RuntimeError。"""
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(UDP_PROBE_TARGET)
        ip = sock.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        if sock is not None:
            sock.close()
    if ip and ip != "0.0.0.0" and not ip.startswith("127."):
        return ip
    try:
        _, _, addresses = socket.gethostbyname_ex(socket.gethostname())
    except OSError:
        addresses = []
    for address in addresses:
        if address and address != "0.0.0.0" and not address.startswith("127."):
            return address
    raise RuntimeError(
        "Unable to detect a non-loopback IPv4 address; "
        "configure dlna.advertise_ip explicitly"
    )


def load_or_create_udn(path: Path) -> str:
    """读取持久化 UDN；缺失或为空时生成 uuid:<uuid4> 并写入文件。"""
    if path.exists():
        raw = path.read_text(encoding="utf-8").strip()
        if raw:
            udn = raw if raw.startswith(UDN_PREFIX) else f"{UDN_PREFIX}{raw}"
            if udn != raw:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(udn, encoding="utf-8")
            return udn
    udn = f"{UDN_PREFIX}{uuid4()}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(udn, encoding="utf-8")
    return udn
