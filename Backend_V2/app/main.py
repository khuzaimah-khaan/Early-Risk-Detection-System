from fastapi import FastAPI

from app.api.project import router as project_router
from app.api.document import router as document_router
from app.api.risk_assessment import router as risk_router

app = FastAPI(
    title="Early Risk Detection System",
    description="Software Project Risk Assessment and Decision Support System",
    version="1.0.0"
)

app.include_router(project_router)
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