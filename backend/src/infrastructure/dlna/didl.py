"""
DLNA DIDL-Lite 序列化

手写字符串序列化，供 SOAP Browse 响应直接嵌入 Result 文本：
- 文本只转义 &、<、>；属性优先选用值中不存在的引号作定界符，避免通用 XML
  序列化器的 &quot;/&#34; 引号实体（Samsung 简化解析器敏感）；
- protocolInfo 固定 DLNA.ORG_OP=01，按媒体 converted 标记输出 CI=0/1；
- 根节点保留 dc/upnp/dlna/sec 命名空间，且不带 XML 声明。
"""

from collections.abc import Sequence

from src.services.dlna import DlnaContainer, DlnaImage

DIDL_NS = "urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
DC_NS = "http://purl.org/dc/elements/1.1/"
UPNP_NS = "urn:schemas-upnp-org:metadata-1-0/upnp/"
DLNA_NS = "urn:schemas-dlna-org:metadata-1-0/"
SEC_NS = "http://www.sec.co.kr/dlna"
IMAGE_UPNP_CLASS = "object.item.imageItem.photo"
DLNA_OP = "DLNA.ORG_OP=01"
DLNA_FLAGS_IMAGE = "00f00000000000000000000000000000"


def xml_text(value: str) -> str:
    """转义 XML 文本节点：只替换 &、<、>，引号保持原样。"""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def xml_attr(value: str) -> str:
    """转义 XML 属性值，供调用方自行选择引号定界符。

    只转义 &、<、>。值中只有一种引号时保持原样，调用方可选用另一种引号作定界符；
    两种引号同时存在时用十六进制字符引用 &#x22; 转义双引号，避免 Samsung 解析器
    敏感的 &quot;/&#34;。
    """
    escaped = (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    if '"' in escaped and "'" in escaped:
        escaped = escaped.replace('"', "&#x22;")
    return escaped


def _attr(name: str, value: str) -> str:
    """渲染 name=value 属性，优先使用值中不存在的引号作定界符。"""
    escaped = xml_attr(value)
    quote = "'" if '"' in escaped else '"'
    return f" {name}={quote}{escaped}{quote}"


def _protocol_info(mime_type: str, converted: bool) -> str:
    """生成图片 res 的 protocolInfo；不声明 DLNA.ORG_PN。"""
    ci = "1" if converted else "0"
    return (
        f"http-get:*:{mime_type}:"
        f"{DLNA_OP};DLNA.ORG_CI={ci};DLNA.ORG_FLAGS={DLNA_FLAGS_IMAGE}"
    )


def _container_xml(obj: DlnaContainer) -> str:
    """序列化一个 DIDL-Lite container 元素。"""
    attrs = (
        _attr("id", obj.object_id)
        + _attr("parentID", obj.parent_id)
        + ' restricted="1" searchable="1"'
    )
    if obj.child_count is not None:
        attrs += _attr("childCount", str(obj.child_count))
    return (
        f"<container{attrs}>"
        f"<dc:title>{xml_text(obj.title)}</dc:title>"
        f"<upnp:class>{xml_text(obj.upnp_class)}</upnp:class>"
        "</container>"
    )


def _item_xml(obj: DlnaImage, base_uri: str) -> str:
    """序列化一个 DIDL-Lite image item 元素。"""
    media = obj.media
    media_url = base_uri + media.url_path
    album_art_url = base_uri + obj.album_art_uri
    date_xml = (
        f"<dc:date>{xml_text(obj.date)}</dc:date>" if obj.date else ""
    )
    res_attrs = _attr(
        "protocolInfo", _protocol_info(media.mime_type, media.converted)
    )
    if media.size is not None:
        res_attrs += _attr("size", str(media.size))
    return (
        "<item"
        + _attr("id", obj.object_id)
        + _attr("parentID", obj.parent_id)
        + ' restricted="1"'
        + ">"
        + f"<dc:title>{xml_text(obj.title)}</dc:title>"
        + date_xml
        + f"<upnp:class>{IMAGE_UPNP_CLASS}</upnp:class>"
        + f"<res{res_attrs}>{xml_text(media_url)}</res>"
        + f"<upnp:albumArtURI>{xml_text(album_art_url)}</upnp:albumArtURI>"
        + "</item>"
    )


def didl_xml(
    objects: Sequence[DlnaContainer | DlnaImage], base_uri: str
) -> str:
    """把容器/图片对象序列化为不带 XML 声明的 DIDL-Lite 字符串。"""
    base = base_uri.rstrip("/")
    parts: list[str] = []
    for obj in objects:
        if isinstance(obj, DlnaContainer):
            parts.append(_container_xml(obj))
        elif isinstance(obj, DlnaImage):
            parts.append(_item_xml(obj, base))
        else:
            raise TypeError(f"Unsupported DIDL object: {type(obj).__name__}")
    body = "".join(parts)
    return (
        f'<DIDL-Lite xmlns="{DIDL_NS}" xmlns:dc="{DC_NS}" '
        f'xmlns:upnp="{UPNP_NS}" xmlns:dlna="{DLNA_NS}" '
        f'xmlns:sec="{SEC_NS}">{body}</DIDL-Lite>'
    )
