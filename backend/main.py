from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from config import get_settings
from logging_config import setup_logging
from api.datasets import router as datasets_router
from api.advisor import router as advisor_router
from api.analytics import router as analytics_router
from api.intelligence import router as intelligence_router

settings = get_settings()
logger = setup_logging()

app = FastAPI(
    title=settings.api_title,
    version=settings.api_version,
    debug=settings.debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(datasets_router)
app.include_router(analytics_router)
app.include_router(advisor_router)
app.include_router(intelligence_router)


@app.on_event("startup")
async def startup_event():
    logger.info("Starting Financial Advisor API")
    logger.info(f"Environment: {settings.env}")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down Financial Advisor API")


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "Financial Advisor API",
        "version": settings.api_version,
    }


@app.get("/health/live")
async def liveness():
    return {"status": "alive"}


@app.get("/health/ready")
async def readiness():
    return {"status": "ready"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_config=None,
    )
