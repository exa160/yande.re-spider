from fastapi import FastAPI

from src.api import APILoader


def test_registry_router_from_file_registers_generic_response_model():
    """动态加载的路由模块需登记 sys.modules，Pydantic 2.14 才能解析 BaseResponse[...]。"""
    app = FastAPI()
    loader = APILoader()
    file_path = loader.base_path / "v1" / "config.py"

    loader.registry_router_from_file(app, file_path)

    paths = app.openapi()["paths"]
    assert "/api/v1/config" in paths
    assert "/api/v1/config/dlna" in paths
