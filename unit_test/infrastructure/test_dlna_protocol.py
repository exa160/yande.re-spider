"""DLNA 协议服务测试（Task 6）。"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from async_upnp_client.aiohttp import AiohttpRequester
from async_upnp_client.exceptions import UpnpActionError
from async_upnp_client.server import UpnpServerDevice, _create_action_response

from src.infrastructure.dlna.device import (
    ConnectionManagerService,
    ContentDirectoryService,
    MsMediaReceiverRegistrarService,
    build_media_server_device,
)
from src.services.dlna import (
    DlnaContainer,
    DlnaImage,
    DlnaMedia,
    DlnaObjectNotFound,
)

BASE_URI = "http://192.168.1.2:8200"
DEVICE_UDN = "uuid:11111111-2222-3333-4444-555555555555"
EXPECTED_SOURCE_PROTOCOL_INFO = (
    "http-get:*:image/jpeg:*,http-get:*:image/png:*,"
    "http-get:*:image/webp:*,http-get:*:image/gif:*"
)


def _container(
    *,
    object_id: str = "folder:1",
    parent_id: str = "0",
    title: str = "Favorites",
    upnp_class: str = "object.container.storageFolder",
    child_count: int | None = 2,
) -> DlnaContainer:
    return DlnaContainer(
        object_id=object_id,
        parent_id=parent_id,
        title=title,
        upnp_class=upnp_class,
        child_count=child_count,
    )


def _media(
    *,
    url_path: str = "/media/10.jpg",
    mime_type: str = "image/jpeg",
    converted: bool = True,
    size: int | None = 1234,
    needs_generation: bool = False,
) -> DlnaMedia:
    return DlnaMedia(
        path=Path("/tmp/10.jpg"),
        url_path=url_path,
        mime_type=mime_type,
        converted=converted,
        size=size,
        needs_generation=needs_generation,
    )


def _image(
    *,
    object_id: str = "item:1:10",
    parent_id: str = "folder:1",
    title: str = "yande-10",
    image_id: int = 10,
    date: str | None = "2024-01-02T03:04:05",
    media: DlnaMedia | None = None,
    album_art_uri: str = "/thumbnail/10.jpg",
) -> DlnaImage:
    return DlnaImage(
        object_id=object_id,
        parent_id=parent_id,
        title=title,
        image_id=image_id,
        date=date,
        media=media if media is not None else _media(),
        album_art_uri=album_art_uri,
    )


class FakeCatalog:
    """测试用目录：预置对象/子项，记录调用参数，可注入异常。"""

    def __init__(self) -> None:
        self.update_id: int = 42
        self.objects: dict[str, DlnaContainer | DlnaImage] = {}
        self.children: dict[
            str, tuple[list[DlnaContainer | DlnaImage], int]
        ] = {}
        self.error: Exception | None = None
        self.get_calls: list[str] = []
        self.list_calls: list[tuple[str, int, int]] = []

    def get_object(self, object_id: str) -> DlnaContainer | DlnaImage:
        self.get_calls.append(object_id)
        if self.error is not None:
            raise self.error
        obj = self.objects.get(object_id)
        if obj is None:
            raise DlnaObjectNotFound(object_id)
        return obj

    def list_children(
        self, object_id: str, start: int, count: int
    ) -> tuple[list[DlnaContainer | DlnaImage], int]:
        self.list_calls.append((object_id, start, count))
        if self.error is not None:
            raise self.error
        entry = self.children.get(object_id)
        if entry is None:
            raise DlnaObjectNotFound(object_id)
        return entry

    def system_update_id(self) -> int:
        if self.error is not None:
            raise self.error
        return self.update_id


def _content_directory(catalog: FakeCatalog) -> ContentDirectoryService:
    service = ContentDirectoryService(
        requester=AiohttpRequester(), catalog=catalog
    )
    service._device = SimpleNamespace(base_uri=BASE_URI)
    return service


def _browse(
    service: ContentDirectoryService,
    *,
    object_id: str,
    browse_flag: str,
    start: int = 0,
    count: int = 0,
) -> dict[str, Any]:
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action(
            "Browse",
            BrowseFlag=browse_flag,
            Filter="*",
            ObjectID=object_id,
            StartingIndex=start,
            RequestedCount=count,
            SortCriteria="",
        )
    )
    return result


def _search(
    service: ContentDirectoryService,
    *,
    container_id: str,
    start: int = 0,
    count: int = 0,
    criteria: str = "upnp:class derivedfrom \"object.item.imageItem\"",
) -> dict[str, Any]:
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action(
            "Search",
            ContainerID=container_id,
            SearchCriteria=criteria,
            Filter="*",
            StartingIndex=start,
            RequestedCount=count,
            SortCriteria="",
        )
    )
    return result


def test_browse_root_returns_didl() -> None:
    catalog = FakeCatalog()
    catalog.children["0"] = ([_container(object_id="my-favorites")], 1)
    service = _content_directory(catalog)
    result = _browse(
        service, object_id="0", browse_flag="BrowseDirectChildren"
    )
    assert result["NumberReturned"] == 1
    assert result["TotalMatches"] == 1
    assert "DIDL-Lite" in result["Result"]
    assert result["UpdateID"] == 42
    assert catalog.list_calls == [("0", 0, 0)]


def test_browse_metadata_returns_self() -> None:
    catalog = FakeCatalog()
    catalog.objects["0"] = _container(
        object_id="0",
        parent_id="-1",
        title="Yande.re",
        upnp_class="object.container",
        child_count=2,
    )
    service = _content_directory(catalog)
    result = _browse(service, object_id="0", browse_flag="BrowseMetadata")
    assert result["NumberReturned"] == 1
    assert result["TotalMatches"] == 1
    assert '<container id="0"' in result["Result"]
    assert result["UpdateID"] == 42
    assert catalog.get_calls == ["0"]
    assert catalog.list_calls == []


def test_browse_children_forwards_paging_and_returns_totals() -> None:
    catalog = FakeCatalog()
    catalog.children["folder:1"] = (
        [_image(object_id="item:1:10", parent_id="folder:1")],
        7,
    )
    service = _content_directory(catalog)
    result = _browse(
        service,
        object_id="folder:1",
        browse_flag="BrowseDirectChildren",
        start=5,
        count=10,
    )
    assert catalog.list_calls == [("folder:1", 5, 10)]
    assert result["NumberReturned"] == 1
    assert result["TotalMatches"] == 7
    assert '<item id="item:1:10"' in result["Result"]
    assert BASE_URI + "/media/10.jpg" in result["Result"]


@pytest.mark.parametrize("browse_flag", ["BrowseMetadata", "BrowseDirectChildren"])
def test_browse_unknown_object_is_701(browse_flag: str) -> None:
    service = _content_directory(FakeCatalog())
    with pytest.raises(UpnpActionError) as exc:
        _browse(
            service, object_id="folder:999", browse_flag=browse_flag
        )
    assert exc.value.error_code == 701
    assert exc.value.error_desc == "No such object"


def test_browse_internal_error_is_501() -> None:
    catalog = FakeCatalog()
    catalog.error = RuntimeError("boom")
    service = _content_directory(catalog)
    with pytest.raises(UpnpActionError) as exc:
        _browse(
            service, object_id="0", browse_flag="BrowseDirectChildren"
        )
    assert exc.value.error_code == 501


def test_search_uses_container_children_and_ignores_criteria() -> None:
    catalog = FakeCatalog()
    catalog.children["folder:1"] = (
        [_image(object_id="item:1:10", parent_id="folder:1")],
        3,
    )
    service = _content_directory(catalog)
    result = _search(
        service, container_id="folder:1", start=2, count=5
    )
    assert catalog.list_calls == [("folder:1", 2, 5)]
    assert result["NumberReturned"] == 1
    assert result["TotalMatches"] == 3
    assert result["UpdateID"] == 42
    assert '<item id="item:1:10"' in result["Result"]


def test_search_unknown_container_is_701() -> None:
    service = _content_directory(FakeCatalog())
    with pytest.raises(UpnpActionError) as exc:
        _search(service, container_id="folder:999")
    assert exc.value.error_code == 701
    assert exc.value.error_desc == "No such object"


def test_search_internal_error_is_501() -> None:
    catalog = FakeCatalog()
    catalog.error = RuntimeError("boom")
    service = _content_directory(catalog)
    with pytest.raises(UpnpActionError) as exc:
        _search(service, container_id="folder:1")
    assert exc.value.error_code == 501


def test_get_system_update_id_returns_catalog_value() -> None:
    service = _content_directory(FakeCatalog())
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetSystemUpdateID")
    )
    assert result["Id"] == 42


def test_get_system_update_id_internal_error_is_501() -> None:
    catalog = FakeCatalog()
    catalog.error = RuntimeError("boom")
    service = _content_directory(catalog)
    with pytest.raises(UpnpActionError) as exc:
        asyncio.run(service.async_handle_action("GetSystemUpdateID"))
    assert exc.value.error_code == 501


def test_search_and_sort_capabilities_return_empty_strings() -> None:
    service = _content_directory(FakeCatalog())
    search: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetSearchCapabilities")
    )
    sort: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetSortCapabilities")
    )
    assert search["SearchCaps"] == ""
    assert sort["SortCaps"] == ""


def test_content_directory_actions_are_discoverable() -> None:
    service = _content_directory(FakeCatalog())
    assert service.SERVICE_DEFINITION.service_type == (
        "urn:schemas-upnp-org:service:ContentDirectory:1"
    )
    assert set(service.actions) == {
        "Browse",
        "Search",
        "GetSearchCapabilities",
        "GetSortCapabilities",
        "GetSystemUpdateID",
    }
    assert {arg.name for arg in service.actions["Browse"].in_arguments()} == {
        "BrowseFlag",
        "Filter",
        "ObjectID",
        "RequestedCount",
        "SortCriteria",
        "StartingIndex",
    }
    assert [
        arg.name for arg in service.actions["Browse"].out_arguments()
    ] == ["Result", "NumberReturned", "TotalMatches", "UpdateID"]
    assert [
        arg.name for arg in service.actions["Search"].out_arguments()
    ] == ["Result", "NumberReturned", "TotalMatches", "UpdateID"]
    assert [
        arg.name
        for arg in service.actions["GetSearchCapabilities"].out_arguments()
    ] == ["SearchCaps"]
    assert [
        arg.name
        for arg in service.actions["GetSortCapabilities"].out_arguments()
    ] == ["SortCaps"]
    assert [
        arg.name for arg in service.actions["GetSystemUpdateID"].out_arguments()
    ] == ["Id"]


def _connection_manager() -> ConnectionManagerService:
    return ConnectionManagerService(requester=AiohttpRequester())


def test_connection_manager_get_protocol_info() -> None:
    service = _connection_manager()
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetProtocolInfo")
    )
    assert result["Source"] == EXPECTED_SOURCE_PROTOCOL_INFO
    assert result["Sink"] == ""


def test_connection_manager_ids_and_info() -> None:
    service = _connection_manager()
    ids: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetCurrentConnectionIDs")
    )
    assert ids["ConnectionIDs"] == "0"
    info: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetCurrentConnectionInfo", ConnectionID=0)
    )
    assert info == {
        "RcsID": -1,
        "AVTransportID": -1,
        "ProtocolInfo": "",
        "PeerConnectionManager": "",
        "PeerConnectionID": -1,
        "Direction": "Output",
        "Status": "OK",
    }


def test_connection_manager_actions_are_discoverable() -> None:
    service = _connection_manager()
    assert service.SERVICE_DEFINITION.service_type == (
        "urn:schemas-upnp-org:service:ConnectionManager:1"
    )
    assert set(service.actions) == {
        "GetProtocolInfo",
        "GetCurrentConnectionIDs",
        "GetCurrentConnectionInfo",
    }
    assert [
        arg.name for arg in service.actions["GetProtocolInfo"].out_arguments()
    ] == ["Source", "Sink"]
    assert [
        arg.name
        for arg in service.actions["GetCurrentConnectionIDs"].out_arguments()
    ] == ["ConnectionIDs"]
    assert [
        arg.name
        for arg in service.actions["GetCurrentConnectionInfo"].out_arguments()
    ] == [
        "RcsID",
        "AVTransportID",
        "ProtocolInfo",
        "PeerConnectionManager",
        "PeerConnectionID",
        "Direction",
        "Status",
    ]


def _registrar() -> MsMediaReceiverRegistrarService:
    return MsMediaReceiverRegistrarService(requester=AiohttpRequester())


def test_ms_registrar_authorization_actions_return_one() -> None:
    service = _registrar()
    for action in ("IsAuthorized", "IsValidated"):
        result: dict[str, Any] = asyncio.run(
            service.async_handle_action(action, DeviceID="device-1")
        )
        assert result["Result"] == 1


def test_ms_registrar_register_device_returns_one() -> None:
    service = _registrar()
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action(
            "RegisterDevice", RegistrationReqMsg="registration"
        )
    )
    assert result["RegistrationRespMsg"] == "1"


def test_ms_registrar_actions_are_discoverable() -> None:
    service = _registrar()
    assert service.SERVICE_DEFINITION.service_type == (
        "urn:microsoft.com:service:X_MS_MediaReceiverRegistrar:1"
    )
    assert set(service.actions) == {
        "IsAuthorized",
        "IsValidated",
        "RegisterDevice",
    }
    assert [
        arg.name for arg in service.actions["IsAuthorized"].out_arguments()
    ] == ["Result"]
    assert [
        arg.name for arg in service.actions["IsValidated"].out_arguments()
    ] == ["Result"]
    assert [
        arg.name for arg in service.actions["RegisterDevice"].out_arguments()
    ] == ["RegistrationRespMsg"]


def test_build_media_server_device_metadata_and_services() -> None:
    catalog = FakeCatalog()
    device_cls = build_media_server_device(
        catalog, friendly_name="Yande.re DLNA", udn=DEVICE_UDN
    )
    assert issubclass(device_cls, UpnpServerDevice)
    definition = device_cls.DEVICE_DEFINITION
    assert definition.device_type == (
        "urn:schemas-upnp-org:device:MediaServer:1"
    )
    assert definition.friendly_name == "Yande.re DLNA"
    assert definition.manufacturer == "Yande.re"
    assert definition.udn == DEVICE_UDN
    assert len(device_cls.SERVICES) == 3
    assert device_cls.EMBEDDED_DEVICES == []


def test_build_media_server_device_binds_catalog() -> None:
    catalog = FakeCatalog()
    device_cls = build_media_server_device(
        catalog, friendly_name="Yande.re DLNA", udn=DEVICE_UDN
    )
    device = device_cls(requester=AiohttpRequester(), base_uri=BASE_URI)
    assert device.base_uri == BASE_URI
    assert set(device.services) == {
        "urn:schemas-upnp-org:service:ContentDirectory:1",
        "urn:schemas-upnp-org:service:ConnectionManager:1",
        "urn:microsoft.com:service:X_MS_MediaReceiverRegistrar:1",
    }
    content = device.service(
        "urn:schemas-upnp-org:service:ContentDirectory:1"
    )
    assert isinstance(content, ContentDirectoryService)
    assert content.catalog is catalog
    assert content.device is device

def test_browse_response_serializes_with_expected_out_args() -> None:
    catalog = FakeCatalog()
    catalog.children["0"] = ([_container(object_id="my-favorites")], 1)
    service = _content_directory(catalog)
    result = _browse(
        service, object_id="0", browse_flag="BrowseDirectChildren"
    )
    assert set(result) == {
        arg.name for arg in service.actions["Browse"].out_arguments()
    }
    response = _create_action_response(service, "Browse", result)
    body = response.body.decode("utf-8")
    assert "<NumberReturned>1</NumberReturned>" in body
    assert "<TotalMatches>1</TotalMatches>" in body
    assert "<UpdateID>42</UpdateID>" in body
    assert "<Result>" in body
    assert "DIDL-Lite" in body


def test_connection_manager_info_serializes_all_out_args() -> None:
    service = _connection_manager()
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetCurrentConnectionInfo", ConnectionID=0)
    )
    response = _create_action_response(
        service, "GetCurrentConnectionInfo", result
    )
    body = response.body.decode("utf-8")
    assert "<RcsID>-1</RcsID>" in body
    assert "<AVTransportID>-1</AVTransportID>" in body
    assert "<PeerConnectionID>-1</PeerConnectionID>" in body
    assert "<Direction>Output</Direction>" in body
    assert "<Status>OK</Status>" in body

def test_connection_manager_protocol_info_serializes_source() -> None:
    service = _connection_manager()
    result: dict[str, Any] = asyncio.run(
        service.async_handle_action("GetProtocolInfo")
    )
    response = _create_action_response(service, "GetProtocolInfo", result)
    body = response.body.decode("utf-8")
    assert "<Source>" + EXPECTED_SOURCE_PROTOCOL_INFO + "</Source>" in body
    assert "<Sink />" in body


def test_ms_registrar_responses_serialize() -> None:
    service = _registrar()
    authorized: dict[str, Any] = asyncio.run(
        service.async_handle_action("IsAuthorized", DeviceID="device-1")
    )
    auth_response = _create_action_response(service, "IsAuthorized", authorized)
    assert "<Result>1</Result>" in auth_response.body.decode("utf-8")
    registered: dict[str, Any] = asyncio.run(
        service.async_handle_action(
            "RegisterDevice", RegistrationReqMsg="registration"
        )
    )
    reg_response = _create_action_response(
        service, "RegisterDevice", registered
    )
    assert "<RegistrationRespMsg>1</RegistrationRespMsg>" in (
        reg_response.body.decode("utf-8")
    )
