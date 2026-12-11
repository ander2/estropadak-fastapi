import os

# Sign test tokens with a known key; set before app.config is imported.
os.environ.setdefault('JWT_SECRET_KEY', 'test-secret')

import pytest


@pytest.fixture()
def credentials():
    return dict(username='test_api', password='test_api_pass')
