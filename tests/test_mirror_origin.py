import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("mirror_server", Path(__file__).parents[1] / "ops" / "pi-mirror" / "mirror_server.py")
mirror = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirror)


def test_only_exact_origins_may_write():
    assert f"http://localhost:{mirror.PORT}" in mirror.ALLOWED_ORIGINS
    for bad in (f"http://localhost.example.com:{mirror.PORT}", "http://127.0.0.1.example.com", "https://other.ts.net:8444", ""):
        assert bad not in mirror.ALLOWED_ORIGINS
