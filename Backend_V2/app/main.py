import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.project import router as project_router
from app.api.document import router as document_router
from app.api.risk_assessment import router as risk_router
from app.api.v1 import router as v1_router
from app.core import config
from app.db.database import SessionLocal, engine
from app.db.migrate import migrate
from app.models.assessment import AssessmentRun

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("erd")


@asynccontextmanager
async def lifespan(_: FastAPI):
    for change in migrate(engine):
        logger.info("database: %s", change)
    with SessionLocal() as db:          # runs interrupted by a restart can never finish
        db.query(AssessmentRun).filter(AssessmentRun.status.in_(("PENDING", "PROCESSING"))).update(
            {"status": "FAILED", "error": "The server restarted while this assessment was running."})
        db.commit()
    yield


app = FastAPI(
    title="Early Risk Detection System",
    description="Software Project Risk Assessment and Decision Support System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def hide_internal_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)


# added after the error handler so that error responses also carry CORS headers
app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["GET", "POST", "PUT", "DELETE"],
                   allow_headers=["Content-Type"])


@app.exception_handler(RequestValidationError)
async def readable_validation_errors(_: Request, error: RequestValidationError):
    detail = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}" for e in error.errors())
    return JSONResponse({"detail": detail}, status_code=422)


app.include_router(v1_router)
app.include_router(project_router)        # earlier un-versioned routes, kept for compatibility
app.include_router(document_router)
app.include_router(risk_router)


@app.get("/")
def home():
    return {
        "message": "Early Risk Detection System Backend is running!"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "message": "Backend is running successfully"
    }
