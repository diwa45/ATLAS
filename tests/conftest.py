"""Default to temporary storage for every offline test, including agent audit logs."""
import pytest


@pytest.fixture(autouse=True)
def default_test_storage(tmp_path, monkeypatch):
    monkeypatch.setenv('ATLAS_DB_PATH', str(tmp_path / 'default-test.db'))
