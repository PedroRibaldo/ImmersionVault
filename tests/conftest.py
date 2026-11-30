import pytest

from immersionvault.db import schema


@pytest.fixture
def conn():
    c = schema.connect(":memory:")
    yield c
    c.close()
