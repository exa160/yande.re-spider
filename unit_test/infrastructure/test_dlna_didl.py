"""DLNA DIDL-Lite 序列化测试（Task 5）。"""

from pathlib import Path
import xml.etree.ElementTree as ET

from src.infrastructure.dlna.didl import didl_xml, xml_attr, xml_text
from src.services.dlna import DlnaContainer, DlnaImage, DlnaMedia

BASE_URI = "http://192.168.1.2:8200"
NS_DIDL = "urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
NS_DC = "http://purl.org/dc/elements/1.1/"
NS_UPNP = "urn:schemas-upnp-org:metadata-1-0/upnp/"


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


def test_container_and_item_didl() -> None:
    xml = didl_xml([_container(), _image()], BASE_URI)
    assert '<container id="folder:1" parentID="0"' in xml
    assert "object.container.storageFolder" in xml
    assert '<item id="item:1:10"' in xml
    assert "object.item.imageItem.photo" in xml
    assert "http-get:*:image/jpeg:DLNA.ORG_OP=01" in xml
    assert "DLNA.ORG_CI=1" in xml
    assert "http://192.168.1.2:8200/thumbnail/10.jpg" in xml


def test_didl_namespaces_and_escaping() -> None:
    xml = didl_xml([_container()], BASE_URI)
    assert "xmlns:dc=" in xml and "xmlns:upnp=" in xml
    assert "xmlns:dlna=" in xml and "xmlns:sec=" in xml
    assert xml_attr("A & B") == "A &amp; B"
    assert xml_text("A < B") == "A &lt; B"


def test_didl_root_namespace_uris() -> None:
    xml = didl_xml([_container()], BASE_URI)
    assert f'xmlns="{NS_DIDL}"' in xml
    assert f'xmlns:dc="{NS_DC}"' in xml
    assert f'xmlns:upnp="{NS_UPNP}"' in xml
    assert 'xmlns:dlna="urn:schemas-dlna-org:metadata-1-0/"' in xml
    assert 'xmlns:sec="http://www.sec.co.kr/dlna"' in xml


def test_xml_text_escapes_only_markup_and_not_quotes() -> None:
    assert xml_text("A & B > C") == "A &amp; B &gt; C"
    assert xml_text("&lt;") == "&amp;lt;"
    assert xml_text('"quoted" and \'single\'') == '"quoted" and \'single\''


def test_xml_attr_avoids_generic_quote_entities() -> None:
    assert xml_attr('say "hi"') == 'say "hi"'
    assert xml_attr("it's") == "it's"
    assert xml_attr("a\"b'c") == "a&#x22;b'c"


def test_attr_delimiter_prefers_absent_quote() -> None:
    double_only = didl_xml([_container(object_id='a"b')], BASE_URI)
    assert '<container id=\'a"b\' parentID="0"' in double_only
    assert "&quot;" not in double_only
    assert "&#34;" not in double_only

    single_only = didl_xml([_container(object_id="a'b")], BASE_URI)
    assert '<container id="a\'b" parentID="0"' in single_only

    both = didl_xml([_container(object_id="a\"b'c")], BASE_URI)
    assert '<container id="a&#x22;b\'c" parentID="0"' in both
    assert "&quot;" not in both
    assert "&#34;" not in both


def test_container_child_count_omitted_when_none() -> None:
    xml = didl_xml([_container(child_count=None)], BASE_URI)
    assert "childCount" not in xml


def test_container_child_count_included_when_present() -> None:
    zero = didl_xml([_container(child_count=0)], BASE_URI)
    assert 'childCount="0"' in zero
    many = didl_xml([_container(child_count=7)], BASE_URI)
    assert 'childCount="7"' in many


def test_root_container_class_and_attributes() -> None:
    root = _container(
        object_id="0",
        parent_id="-1",
        title="Yande",
        upnp_class="object.container",
        child_count=3,
    )
    xml = didl_xml([root], BASE_URI)
    assert (
        '<container id="0" parentID="-1" restricted="1" searchable="1" '
        'childCount="3">'
    ) in xml
    assert "<dc:title>Yande</dc:title>" in xml
    assert "<upnp:class>object.container</upnp:class>" in xml


def test_item_fields_and_protocol_info() -> None:
    xml = didl_xml([_image()], BASE_URI)
    assert '<item id="item:1:10" parentID="folder:1" restricted="1">' in xml
    assert "<dc:title>yande-10</dc:title>" in xml
    assert "<dc:date>2024-01-02T03:04:05</dc:date>" in xml
    assert "<upnp:class>object.item.imageItem.photo</upnp:class>" in xml
    assert (
        '<res protocolInfo="http-get:*:image/jpeg:DLNA.ORG_OP=01;'
        'DLNA.ORG_CI=1;DLNA.ORG_FLAGS=00f00000000000000000000000000000" '
        'size="1234">http://192.168.1.2:8200/media/10.jpg</res>'
    ) in xml
    assert (
        "<upnp:albumArtURI>http://192.168.1.2:8200/thumbnail/10.jpg"
        "</upnp:albumArtURI>"
    ) in xml


def test_original_media_uses_ci_zero() -> None:
    media = _media(
        url_path="/media/10.png",
        mime_type="image/png",
        converted=False,
        size=98765,
    )
    xml = didl_xml([_image(media=media)], BASE_URI)
    assert (
        "http-get:*:image/png:DLNA.ORG_OP=01;DLNA.ORG_CI=0;"
        "DLNA.ORG_FLAGS=00f00000000000000000000000000000"
    ) in xml
    assert "DLNA.ORG_CI=1" not in xml
    assert "http://192.168.1.2:8200/media/10.png" in xml


def test_res_size_is_optional() -> None:
    preview = _media(size=None, needs_generation=True)
    xml = didl_xml([_image(media=preview)], BASE_URI)
    assert "size=" not in xml
    assert "DLNA.ORG_CI=1" in xml

    original = _media(converted=False, size=12345)
    xml = didl_xml([_image(media=original)], BASE_URI)
    assert 'size="12345"' in xml


def test_date_omitted_when_none() -> None:
    xml = didl_xml([_image(date=None)], BASE_URI)
    assert "<dc:date" not in xml


def test_titles_with_quotes_and_chinese_are_well_formed() -> None:
    container = _container(title='收藏夹 "A" & <B>')
    image = _image(title='yande "10" 中文')
    xml = didl_xml([container, image], BASE_URI)
    assert '收藏夹 "A" &amp; &lt;B&gt;' in xml
    assert 'yande "10" 中文' in xml
    assert "&quot;" not in xml
    assert "&#34;" not in xml
    root = ET.fromstring(xml)
    titles = [el.text for el in root.iter(f"{{{NS_DC}}}title")]
    assert titles == ['收藏夹 "A" & <B>', 'yande "10" 中文']


def test_base_uri_trailing_slash_is_normalized() -> None:
    xml = didl_xml([_image()], "http://192.168.1.2:8200/")
    assert "http://192.168.1.2:8200/media/10.jpg" in xml
    assert "http://192.168.1.2:8200/thumbnail/10.jpg" in xml
    assert "8200//" not in xml


def test_empty_objects_and_no_xml_declaration() -> None:
    xml = didl_xml([], BASE_URI)
    assert xml.startswith("<DIDL-Lite ")
    assert not xml.startswith("<?xml")
    assert xml.endswith("</DIDL-Lite>")
    assert ET.fromstring(xml).tag == f"{{{NS_DIDL}}}DIDL-Lite"


def test_didl_well_formed_fields_and_attributes() -> None:
    xml = didl_xml([_container(), _image()], BASE_URI)
    root = ET.fromstring(xml)
    children = list(root)
    assert [child.tag for child in children] == [
        f"{{{NS_DIDL}}}container",
        f"{{{NS_DIDL}}}item",
    ]

    container, item = children
    assert container.attrib == {
        "id": "folder:1",
        "parentID": "0",
        "restricted": "1",
        "searchable": "1",
        "childCount": "2",
    }
    assert container.find(f"{{{NS_DC}}}title").text == "Favorites"
    assert (
        container.find(f"{{{NS_UPNP}}}class").text
        == "object.container.storageFolder"
    )

    assert item.attrib == {
        "id": "item:1:10",
        "parentID": "folder:1",
        "restricted": "1",
    }
    assert item.find(f"{{{NS_DC}}}title").text == "yande-10"
    assert item.find(f"{{{NS_DC}}}date").text == "2024-01-02T03:04:05"
    assert (
        item.find(f"{{{NS_UPNP}}}class").text
        == "object.item.imageItem.photo"
    )
    res = item.find(f"{{{NS_DIDL}}}res")
    assert res.attrib == {
        "protocolInfo": (
            "http-get:*:image/jpeg:DLNA.ORG_OP=01;DLNA.ORG_CI=1;"
            "DLNA.ORG_FLAGS=00f00000000000000000000000000000"
        ),
        "size": "1234",
    }
    assert res.text == "http://192.168.1.2:8200/media/10.jpg"
    assert (
        item.find(f"{{{NS_UPNP}}}albumArtURI").text
        == "http://192.168.1.2:8200/thumbnail/10.jpg"
    )
