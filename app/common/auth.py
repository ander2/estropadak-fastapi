"""JWT authentication shared by the app and its routers."""
from typing import Annotated

from fastapi import Security
from fastapi_jwt import JwtAccessBearer, JwtAuthorizationCredentials

from app.config import JWT_SECRET_KEY

access_security = JwtAccessBearer(secret_key=JWT_SECRET_KEY, auto_error=True)

# Add `credentials: Credentials` to an endpoint to require a valid access token.
Credentials = Annotated[JwtAuthorizationCredentials, Security(access_security)]
