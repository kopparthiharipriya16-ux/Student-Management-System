
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.admin import setup_admin
from app.config import settings
from app.database import create_db_and_tables
from app.routers.auth import router as auth_router
from app.routers.hod import router as hod_router
from app.routers.management import router as management_router
from app.routers.mentor import router as mentor_router
from app.routers.register import router as register_router
from app.routers.student import router as student_router
from app.routers.trainer import router as trainer_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    lifespan=lifespan,
)


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

if STATIC_DIR.exists():
    app.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static",
    )


app.include_router(auth_router)
app.include_router(register_router)
app.include_router(hod_router)
app.include_router(management_router)
app.include_router(mentor_router)
app.include_router(trainer_router)
app.include_router(student_router)

setup_admin(app)


@app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request,
    exc: HTTPException,
):
    if exc.status_code == 303:
        return RedirectResponse(
            url=exc.headers.get("Location", "/login"),
            status_code=303,
        )

    if exc.status_code == 403:
        return HTMLResponse(
            content=str(exc.detail),
            status_code=403,
        )

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def home():
    return RedirectResponse("/login", status_code=303)
