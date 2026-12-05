from types import SimpleNamespace

import pytest
from starlette.requests import Request


@pytest.fixture
def request_factory():
    """Create a Starlette Request with a configurable method and endpoint name."""

    def factory(method: str = "GET", endpoint_name: str = "test_endpoint") -> Request:
        def endpoint():
            pass

        endpoint.__name__ = endpoint_name

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": "/test",
            "raw_path": b"/test",
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "server": ("test", 80),
            "client": ("127.0.0.1", 12345),
            "app": None,
            "router": None,
            "endpoint": endpoint,
            "path_params": {},
        }

        return Request(scope)

    return factory


@pytest.fixture
def workspace_user_factory():
    """Create a lightweight workspace user for permission policy tests."""

    def factory(role, permissions=None):
        return SimpleNamespace(
            role=role,
            permissions=permissions if permissions is not None else [],
        )

    return factory


@pytest.fixture
def module_permission_factory():
    """Create a lightweight module permission for permission policy tests."""

    def factory(
        module,
        permission,
        is_deleted=False,
    ):
        return SimpleNamespace(
            module=module,
            permission=permission,
            is_deleted=is_deleted,
        )

    return factory
