"""
DLNA/UPnP 协议服务定义

基于 async-upnp-client 的 UpnpServerService 声明 MediaServer 的三类服务：
- ContentDirectory:1：Browse/Search 映射到 DlnaCatalogService，未知对象 701，内部错误 501；
- ConnectionManager:1：声明图片协议并提供默认连接信息；
- X_MS_MediaReceiverRegistrar:1：兼容 Xbox / Windows Media Player / 部分 Samsung 固件，
  授权与校验恒返回 1。

不实现 GENA 事件、真实 Search 与 SortCriteria；控制/描述 URL 由 UpnpServer 自动注册。
"""

import functools
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from typing import Any

from async_upnp_client.client import UpnpRequester
from async_upnp_client.const import (
    DeviceInfo,
    ServiceInfo,
    StateVariableTypeInfo,
)
from async_upnp_client.exceptions import UpnpActionError
from async_upnp_client.server import (
    UpnpServerDevice,
    UpnpServerService,
    callable_action,
    create_state_var,
)

from src.infrastructure.dlna.didl import didl_xml
from src.services.dlna import DlnaCatalogService, DlnaObjectNotFound

MEDIA_SERVER_DEVICE_TYPE = "urn:schemas-upnp-org:device:MediaServer:1"
CONTENT_DIRECTORY_SERVICE_TYPE = (
    "urn:schemas-upnp-org:service:ContentDirectory:1"
)
CONNECTION_MANAGER_SERVICE_TYPE = (
    "urn:schemas-upnp-org:service:ConnectionManager:1"
)
MEDIA_RECEIVER_REGISTRAR_SERVICE_TYPE = (
    "urn:microsoft.com:service:X_MS_MediaReceiverRegistrar:1"
)
SOURCE_PROTOCOL_INFO = (
    "http-get:*:image/jpeg:*,http-get:*:image/png:*,"
    "http-get:*:image/webp:*,http-get:*:image/gif:*"
)
NO_SUCH_OBJECT_DESC = "No such object"
ACTION_FAILED_DESC = "Action Failed"


class ContentDirectoryService(UpnpServerService):
    """DLNA ContentDirectory：只读浏览目录并兼容 Search。"""

    SERVICE_DEFINITION = ServiceInfo(
        service_id="urn:upnp-org:serviceId:ContentDirectory",
        service_type=CONTENT_DIRECTORY_SERVICE_TYPE,
        control_url="/upnp/control/ContentDirectory",
        event_sub_url="/upnp/event/ContentDirectory",
        scpd_url="/ContentDirectory.xml",
        xml=ET.Element("server_service"),
    )

    STATE_VARIABLE_DEFINITIONS: Mapping[str, StateVariableTypeInfo] = {
        "SearchCapabilities": create_state_var("string"),
        "SortCapabilities": create_state_var("string"),
        "SystemUpdateID": create_state_var("ui4"),
        "A_ARG_TYPE_BrowseFlag": create_state_var(
            "string", allowed=["BrowseMetadata", "BrowseDirectChildren"]
        ),
        "A_ARG_TYPE_Filter": create_state_var("string"),
        "A_ARG_TYPE_ObjectID": create_state_var("string"),
        "A_ARG_TYPE_ContainerID": create_state_var("string"),
        "A_ARG_TYPE_SearchCriteria": create_state_var("string"),
        "A_ARG_TYPE_Count": create_state_var("ui4"),
        "A_ARG_TYPE_Index": create_state_var("ui4"),
        "A_ARG_TYPE_SortCriteria": create_state_var("string"),
        "A_ARG_TYPE_Result": create_state_var("string"),
        "A_ARG_TYPE_UpdateID": create_state_var("ui4"),
    }

    def __init__(
        self, requester: UpnpRequester, catalog: DlnaCatalogService
    ) -> None:
        self.catalog: DlnaCatalogService = catalog
        super().__init__(requester)

    @callable_action(
        name="Browse",
        in_args={
            "BrowseFlag": "A_ARG_TYPE_BrowseFlag",
            "Filter": "A_ARG_TYPE_Filter",
            "ObjectID": "A_ARG_TYPE_ObjectID",
            "StartingIndex": "A_ARG_TYPE_Index",
            "RequestedCount": "A_ARG_TYPE_Count",
            "SortCriteria": "A_ARG_TYPE_SortCriteria",
        },
        out_args={
            "Result": "A_ARG_TYPE_Result",
            "NumberReturned": "A_ARG_TYPE_Count",
            "TotalMatches": "A_ARG_TYPE_Count",
            "UpdateID": "A_ARG_TYPE_UpdateID",
        },
    )
    async def browse(
        self,
        BrowseFlag: str,
        Filter: str,
        ObjectID: str,
        StartingIndex: int,
        RequestedCount: int,
        SortCriteria: str,
    ) -> dict[str, Any]:
        """浏览容器子项或单个对象元数据，返回 DIDL-Lite 与分页信息。"""
        del Filter, SortCriteria
        try:
            if BrowseFlag == "BrowseMetadata":
                objects = [self.catalog.get_object(ObjectID)]
                total = len(objects)
            else:
                objects, total = self.catalog.list_children(
                    ObjectID, StartingIndex, RequestedCount
                )
            result = didl_xml(objects, self.device.base_uri)
            update_id = self.catalog.system_update_id()
        except DlnaObjectNotFound as exc:
            raise UpnpActionError(
                error_code=701, error_desc=NO_SUCH_OBJECT_DESC
            ) from exc
        except Exception as exc:
            raise UpnpActionError(
                error_code=501, error_desc=ACTION_FAILED_DESC
            ) from exc
        return {
            "Result": result,
            "NumberReturned": len(objects),
            "TotalMatches": total,
            "UpdateID": update_id,
        }

    @callable_action(
        name="Search",
        in_args={
            "ContainerID": "A_ARG_TYPE_ContainerID",
            "SearchCriteria": "A_ARG_TYPE_SearchCriteria",
            "Filter": "A_ARG_TYPE_Filter",
            "StartingIndex": "A_ARG_TYPE_Index",
            "RequestedCount": "A_ARG_TYPE_Count",
            "SortCriteria": "A_ARG_TYPE_SortCriteria",
        },
        out_args={
            "Result": "A_ARG_TYPE_Result",
            "NumberReturned": "A_ARG_TYPE_Count",
            "TotalMatches": "A_ARG_TYPE_Count",
            "UpdateID": "A_ARG_TYPE_UpdateID",
        },
    )
    async def search(
        self,
        ContainerID: str,
        SearchCriteria: str,
        Filter: str,
        StartingIndex: int,
        RequestedCount: int,
        SortCriteria: str,
    ) -> dict[str, Any]:
        """兼容 Search：忽略检索条件，按容器子项分页返回。"""
        del SearchCriteria, Filter, SortCriteria
        try:
            objects, total = self.catalog.list_children(
                ContainerID, StartingIndex, RequestedCount
            )
            result = didl_xml(objects, self.device.base_uri)
            update_id = self.catalog.system_update_id()
        except DlnaObjectNotFound as exc:
            raise UpnpActionError(
                error_code=701, error_desc=NO_SUCH_OBJECT_DESC
            ) from exc
        except Exception as exc:
            raise UpnpActionError(
                error_code=501, error_desc=ACTION_FAILED_DESC
            ) from exc
        return {
            "Result": result,
            "NumberReturned": len(objects),
            "TotalMatches": total,
            "UpdateID": update_id,
        }

    @callable_action(
        name="GetSearchCapabilities",
        in_args={},
        out_args={"SearchCaps": "SearchCapabilities"},
    )
    async def get_search_capabilities(self) -> dict[str, Any]:
        """返回空检索能力：Search 仅作兼容，不执行条件过滤。"""
        return {"SearchCaps": ""}

    @callable_action(
        name="GetSortCapabilities",
        in_args={},
        out_args={"SortCaps": "SortCapabilities"},
    )
    async def get_sort_capabilities(self) -> dict[str, Any]:
        """返回空排序能力：不承诺真正的 SortCriteria 排序。"""
        return {"SortCaps": ""}

    @callable_action(
        name="GetSystemUpdateID",
        in_args={},
        out_args={"Id": "SystemUpdateID"},
    )
    async def get_system_update_id(self) -> dict[str, Any]:
        """返回目录轻量指纹，供客户端判断是否需要刷新。"""
        try:
            update_id = self.catalog.system_update_id()
        except DlnaObjectNotFound as exc:
            raise UpnpActionError(
                error_code=701, error_desc=NO_SUCH_OBJECT_DESC
            ) from exc
        except Exception as exc:
            raise UpnpActionError(
                error_code=501, error_desc=ACTION_FAILED_DESC
            ) from exc
        return {"Id": update_id}


class ConnectionManagerService(UpnpServerService):
    """DLNA ConnectionManager：声明图片协议与默认连接信息。"""

    SERVICE_DEFINITION = ServiceInfo(
        service_id="urn:upnp-org:serviceId:ConnectionManager",
        service_type=CONNECTION_MANAGER_SERVICE_TYPE,
        control_url="/upnp/control/ConnectionManager",
        event_sub_url="/upnp/event/ConnectionManager",
        scpd_url="/ConnectionManager.xml",
        xml=ET.Element("server_service"),
    )

    STATE_VARIABLE_DEFINITIONS: Mapping[str, StateVariableTypeInfo] = {
        "SourceProtocolInfo": create_state_var("string"),
        "SinkProtocolInfo": create_state_var("string"),
        "CurrentConnectionIDs": create_state_var("string"),
        "A_ARG_TYPE_ConnectionID": create_state_var("i4"),
        "A_ARG_TYPE_RcsID": create_state_var("i4"),
        "A_ARG_TYPE_AVTransportID": create_state_var("i4"),
        "A_ARG_TYPE_ProtocolInfo": create_state_var("string"),
        "A_ARG_TYPE_ConnectionManager": create_state_var("string"),
        "A_ARG_TYPE_Direction": create_state_var(
            "string", allowed=["Input", "Output"]
        ),
        "A_ARG_TYPE_ConnectionStatus": create_state_var(
            "string",
            allowed=[
                "OK",
                "ContentFormatMismatch",
                "InsufficientBandwidth",
                "UnreliableChannel",
                "Unknown",
            ],
        ),
    }

    def __init__(self, requester: UpnpRequester) -> None:
        super().__init__(requester)

    @callable_action(
        name="GetProtocolInfo",
        in_args={},
        out_args={"Source": "SourceProtocolInfo", "Sink": "SinkProtocolInfo"},
    )
    async def get_protocol_info(self) -> dict[str, Any]:
        """返回本服务器可提供的图片协议（Sink 为空）。"""
        return {"Source": SOURCE_PROTOCOL_INFO, "Sink": ""}

    @callable_action(
        name="GetCurrentConnectionIDs",
        in_args={},
        out_args={"ConnectionIDs": "CurrentConnectionIDs"},
    )
    async def get_current_connection_ids(self) -> dict[str, Any]:
        """返回当前连接 ID 列表：仅默认连接 0。"""
        return {"ConnectionIDs": "0"}

    @callable_action(
        name="GetCurrentConnectionInfo",
        in_args={"ConnectionID": "A_ARG_TYPE_ConnectionID"},
        out_args={
            "RcsID": "A_ARG_TYPE_RcsID",
            "AVTransportID": "A_ARG_TYPE_AVTransportID",
            "ProtocolInfo": "A_ARG_TYPE_ProtocolInfo",
            "PeerConnectionManager": "A_ARG_TYPE_ConnectionManager",
            "PeerConnectionID": "A_ARG_TYPE_ConnectionID",
            "Direction": "A_ARG_TYPE_Direction",
            "Status": "A_ARG_TYPE_ConnectionStatus",
        },
    )
    async def get_current_connection_info(
        self, ConnectionID: int
    ) -> dict[str, Any]:
        """返回默认连接信息。"""
        del ConnectionID
        return {
            "RcsID": -1,
            "AVTransportID": -1,
            "ProtocolInfo": "",
            "PeerConnectionManager": "",
            "PeerConnectionID": -1,
            "Direction": "Output",
            "Status": "OK",
        }


class MsMediaReceiverRegistrarService(UpnpServerService):
    """Microsoft X_MS_MediaReceiverRegistrar：兼容 Xbox/WMP/部分 Samsung 固件。"""

    SERVICE_DEFINITION = ServiceInfo(
        service_id="urn:microsoft.com:serviceId:X_MS_MediaReceiverRegistrar",
        service_type=MEDIA_RECEIVER_REGISTRAR_SERVICE_TYPE,
        control_url="/upnp/control/X_MS_MediaReceiverRegistrar",
        event_sub_url="/upnp/event/X_MS_MediaReceiverRegistrar",
        scpd_url="/X_MS_MediaReceiverRegistrar.xml",
        xml=ET.Element("server_service"),
    )

    STATE_VARIABLE_DEFINITIONS: Mapping[str, StateVariableTypeInfo] = {
        "A_ARG_TYPE_DeviceID": create_state_var("string"),
        "A_ARG_TYPE_Result": create_state_var("int"),
        "A_ARG_TYPE_RegistrationReqMsg": create_state_var("bin.base64"),
        "A_ARG_TYPE_RegistrationRespMsg": create_state_var("bin.base64"),
        "AuthorizationGrantedUpdateID": create_state_var("ui4"),
        "AuthorizationDeniedUpdateID": create_state_var("ui4"),
        "ValidationSucceededUpdateID": create_state_var("ui4"),
        "ValidationRevokedUpdateID": create_state_var("ui4"),
    }

    def __init__(self, requester: UpnpRequester) -> None:
        super().__init__(requester)

    @callable_action(
        name="IsAuthorized",
        in_args={"DeviceID": "A_ARG_TYPE_DeviceID"},
        out_args={"Result": "A_ARG_TYPE_Result"},
    )
    async def is_authorized(self, DeviceID: str) -> dict[str, Any]:
        """始终允许设备访问媒体内容。"""
        del DeviceID
        return {"Result": 1}

    @callable_action(
        name="IsValidated",
        in_args={"DeviceID": "A_ARG_TYPE_DeviceID"},
        out_args={"Result": "A_ARG_TYPE_Result"},
    )
    async def is_validated(self, DeviceID: str) -> dict[str, Any]:
        """始终视为已校验设备。"""
        del DeviceID
        return {"Result": 1}

    @callable_action(
        name="RegisterDevice",
        in_args={"RegistrationReqMsg": "A_ARG_TYPE_RegistrationReqMsg"},
        out_args={"RegistrationRespMsg": "A_ARG_TYPE_RegistrationRespMsg"},
    )
    async def register_device(self, RegistrationReqMsg: str) -> dict[str, Any]:
        """返回固定允许值，不解析注册请求消息。"""
        del RegistrationReqMsg
        return {"RegistrationRespMsg": "1"}


def build_media_server_device(
    catalog: DlnaCatalogService, *, friendly_name: str, udn: str
) -> type[UpnpServerDevice]:
    """生成绑定 catalog 的动态 MediaServer 设备类。"""
    device_definition = DeviceInfo(
        device_type=MEDIA_SERVER_DEVICE_TYPE,
        friendly_name=friendly_name,
        manufacturer="Yande.re",
        manufacturer_url=None,
        model_description="DLNA Media Server",
        model_name="Yande.re Media Server",
        model_number=None,
        model_url=None,
        serial_number=None,
        udn=udn,
        upc=None,
        presentation_url=None,
        url="/device.xml",
        icons=[],
        xml=ET.Element("server_device"),
    )
    return type(
        "MediaServerDevice",
        (UpnpServerDevice,),
        {
            "__module__": __name__,
            "DEVICE_DEFINITION": device_definition,
            "EMBEDDED_DEVICES": [],
            "SERVICES": [
                functools.partial(ContentDirectoryService, catalog=catalog),
                ConnectionManagerService,
                MsMediaReceiverRegistrarService,
            ],
        },
    )
