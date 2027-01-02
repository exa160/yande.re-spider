"""
DLNA 服务生命周期

- ``DlnaLifecycle.apply_config`` 是 DLNA 配置的唯一应用入口：
  - 需要重启的字段（enabled / port / advertise_ip / device_name）变化时停旧起新；
  - 热更新字段（rating_mode / media_source / max_items_per_container）只刷新 catalog 配置；
  - 启动失败只记录日志并返回 False，绝不把应用启动流程带崩；
- 并发调用通过 ``asyncio.Lock`` 串行，锁随事件循环重建（单测里多次 ``asyncio.run``）。
"""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from loguru import logger

from src.common.constant import path_constant
from src.common.settings import Config, DlnaConfig, config
from src.infrastructure.dlna.server import (
    DlnaServer,
    detect_local_ipv4,
    load_or_create_udn,
)
from src.services.dlna import DlnaCatalogService

UDN_RELATIVE_PATH = ("dlna", "uuid")


class DlnaLifecycle:
    """DLNA 服务的启停与配置热应用。"""

    _server: DlnaServer | None = None
    _applied: DlnaConfig | None = None
    _lock: asyncio.Lock | None = None
    _lock_loop: asyncio.AbstractEventLoop | None = None

    @staticmethod
    def _get_lock() -> asyncio.Lock:
        """返回当前事件循环适用的串行锁；跨循环时重建，避免绑定到已关闭的 loop。"""
        loop = asyncio.get_running_loop()
        lock = DlnaLifecycle._lock
        if lock is None or DlnaLifecycle._lock_loop is not loop:
            lock = asyncio.Lock()
            DlnaLifecycle._lock = lock
            DlnaLifecycle._lock_loop = loop
        return lock

    @staticmethod
    def _build_server(cfg: Config) -> DlnaServer:
        """按配置构造 DLNA 服务端（catalog + UDN + 监听地址）。"""
        catalog = DlnaCatalogService(cfg=cfg)
        udn = load_or_create_udn(
            path_constant.user_config_dir.joinpath(*UDN_RELATIVE_PATH)
        )
        host = cfg.dlna.advertise_ip or detect_local_ipv4()
        return DlnaServer(
            catalog,
            host=host,
            port=cfg.dlna.port,
            udn=udn,
            device_name=cfg.dlna.device_name,
        )

    @staticmethod
    def _restart_required(old: DlnaConfig | None, new: DlnaConfig) -> bool:
        """判断是否需要重启：enabled / port / advertise_ip / device_name 变化即重启。"""
        if old is None:
            return True
        return (
            old.enabled != new.enabled
            or old.port != new.port
            or old.advertise_ip != new.advertise_ip
            or old.device_name != new.device_name
        )

    @staticmethod
    def _propagate(cfg: Config) -> None:
        """把最新配置推给运行中的 catalog，使热更新字段立即生效。"""
        catalog = getattr(DlnaLifecycle._server, "catalog", None)
        if catalog is not None and hasattr(catalog, "cfg"):
            catalog.cfg = cfg

    @staticmethod
    async def _stop_server() -> None:
        """停止当前服务；停止异常只记录日志，不向上抛出。"""
        server = DlnaLifecycle._server
        DlnaLifecycle._server = None
        if server is None:
            return
        try:
            await server.stop()
        except Exception as e:
            logger.error(f"Failed to stop DLNA server: {e}")

    @staticmethod
    async def apply_config(cfg: Config | None = None) -> bool:
        """应用 DLNA 配置。

        Args:
            cfg: 目标配置，None 表示使用当前全局配置

        Returns:
            True 表示配置已生效；False 表示启动失败（已记录日志）。
        """
        target = cfg if cfg is not None else config
        async with DlnaLifecycle._get_lock():
            new = target.dlna
            old = DlnaLifecycle._applied
            if not DlnaLifecycle._restart_required(old, new):
                # 热更新：仅刷新 catalog 依赖的配置，不重启服务
                DlnaLifecycle._applied = new
                DlnaLifecycle._propagate(target)
                return True

            # 重启：先停旧服务，再按新配置起新服务
            await DlnaLifecycle._stop_server()
            DlnaLifecycle._applied = None
            if not new.enabled:
                DlnaLifecycle._applied = new
                return True

            try:
                server = DlnaLifecycle._build_server(target)
            except Exception as e:
                logger.error(f"Failed to build DLNA server: {e}")
                return False

            try:
                await server.start()
            except Exception as e:
                logger.error(f"Failed to start DLNA server: {e}")
                DlnaLifecycle._server = None
                return False

            DlnaLifecycle._server = server
            DlnaLifecycle._applied = new
            logger.info(f"DLNA server started on port {new.port}")
            return True

    @staticmethod
    async def stop() -> None:
        """停止 DLNA 服务并清空已应用配置（应用退出时调用）。"""
        await DlnaLifecycle._stop_server()
        DlnaLifecycle._applied = None

    @staticmethod
    @asynccontextmanager
    async def lifespan(app: FastAPI | None) -> AsyncIterator[None]:
        """应用启动时按配置拉起 DLNA 服务，退出时停止。"""
        try:
            started = await DlnaLifecycle.apply_config(config)
            if not started:
                logger.error("DLNA service startup failed; application continues.")
        except Exception as e:
            logger.error(f"DLNA lifespan startup error: {e}")
        try:
            yield
        finally:
            await DlnaLifecycle.stop()
