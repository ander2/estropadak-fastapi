import asyncio
import logging
from contextlib import asynccontextmanager

import httpx

from fastapi import FastAPI, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.common.auth import access_security, check_couchdb_credentials
from app.config import check_required_settings, DEFAULT_LOGGER
from app.dao.db_connection import CouchDBError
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


@api.exception_handler(CouchDBError)
async def couchdb_exception_handler(request, exc: CouchDBError):
    """Database errors no endpoint handled: pass on 404 and 409, report anything else as 502."""
    if exc.status_code in (status.HTTP_404_NOT_FOUND, status.HTTP_409_CONFLICT):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.reason})
    logger.error("CouchDB error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=status.HTTP_502_BAD_GATEWAY, content={"detail": "Database error"})


@api.get("/")
async def root():
    return {"message": "estropadak API"}


@api.post("/auth")
async def auth(login: Login):
    try:
        valid = await check_couchdb_credentials(login.username, login.password)
    except httpx.HTTPError as e:
        logger.error("Cannot reach CouchDB to check credentials: %s", e)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Cannot reach the database")
    if not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    subject = {"username": login.username, "role": "user"}
    return {"access_token": access_security.create_access_token(subject=subject)}


@api.get('/active_year')
async def active_year_get() -> int:
    return await asyncio.to_thread(get_active_year)
