import http.client
import json
import logging
import urllib
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.common.auth import access_security
from app.config import check_required_settings, config, DEFAULT_LOGGER
from .models.login import Login
from .routes.estatistikak import router as estatistikak_router
from .routes.estropadak import router as estropadak_router
from .routes.emaitzak import router as emaitzak_router
from .routes.sailkapenak import router as sailkapenak_router
from .routes.taldeak import router as taldeak_router
from .routes.years import router as year_router
from .dao.years import get_active_year


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Without a JWT secret anyone could forge tokens; refuse to start.
    check_required_settings()
    yield


api = FastAPI(root_path='/api', lifespan=lifespan)
logger = logging.getLogger(DEFAULT_LOGGER)

api.include_router(estatistikak_router)
api.include_router(estropadak_router)
api.include_router(emaitzak_router)
api.include_router(sailkapenak_router)
api.include_router(taldeak_router)
api.include_router(year_router)


@api.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    """Overrides FastAPI default status code for validation errors from 422 to 400."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=jsonable_encoder({"detail": exc.errors(), "body": exc.body}),
    )


@api.get("/")
async def root():
    return {"message": "estropadak API"}


@api.post("/auth")
async def auth(login: Login):
    params = urllib.parse.urlencode({
        "username": login.username,
        "password": login.password
    })
    headers = {
        "Content-type": "application/x-www-form-urlencoded",
        "Accept": "text/plain"
    }
    host = config['COUCHDB_HOST']
    port = int(config['COUCHDB_PORT'])
    conn = http.client.HTTPConnection(host, port)
    conn.request("POST", "/_session", params, headers)
    response = conn.getresponse()
    if response.status == 200:
        res = json.loads(response.read())
        if 'error' in res:
            return {}
        else:
            subject = {"username": login.username, "role": "user"}
            access_token = access_security.create_access_token(subject=subject)
            return {"access_token": access_token}
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

@api.get('/active_year')
async def active_year_get() -> int:
    try:
        return get_active_year()
    except Exception as e:
        logger.error(f"Cannot retrieve active year:{e}")
        raise RuntimeError(e)
