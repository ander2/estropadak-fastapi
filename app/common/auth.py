"""JWT authentication shared by the app and its routers."""
from typing import Annotated

import httpx
from fastapi import Security
from fastapi_jwt import JwtAccessBearer, JwtAuthorizationCredentials

from app.config import JWT_SECRET_KEY, config

access_security = JwtAccessBearer(secret_key=JWT_SECRET_KEY, auto_error=True)

# Add `credentials: Credentials` to an endpoint to require a valid access token.
Credentials = Annotated[JwtAuthorizationCredentials, Security(access_security)]


async def check_couchdb_credentials(username: str, password: str) -> bool:
    """True if CouchDB accepts these credentials. Raises httpx.HTTPError if it cannot be reached."""
    async with httpx.AsyncClient(base_url=config['COUCHDB'].rstrip('/'), timeout=10.0) as client:
        response = await client.post('/_session', data={'name': username, 'password': password})
    return response.status_code == 200 and response.json().get('ok') is True
