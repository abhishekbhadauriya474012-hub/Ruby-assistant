"""Ruby Personal AI Assistant - Main Application"""

import logging
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from ruby.config.settings import get_settings
from ruby.database.connection import get_database_manager
from ruby.database.redis import get_redis_manager
from ruby.core.exceptions import RubyError


# Configure logging
def setup_logging():
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.logging.level.upper()),
        format='{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}',
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    
    # Reduce noise from third-party libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info("Starting Ruby Personal AI Assistant")
    
    # Initialize database
    db_manager = get_database_manager()
    try:
        await db_manager.create_all()
        logger.info("Database tables created/verified")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    # Test Redis connection
    redis_manager = get_redis_manager()
    try:
        await redis_manager.ping()
        logger.info("Redis connection verified")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
    
    logger.info("Ruby startup complete")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Ruby")
    await db_manager.close()
    await redis_manager.close()
    logger.info("Ruby shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    
    app = FastAPI(
        title="Ruby Personal AI Assistant",
        description="Personal AI Assistant API",
        version=settings.app.version,
        lifespan=lifespan,
        docs_url="/docs" if settings.app.debug else None,
        redoc_url="/redoc" if settings.app.debug else None,
    )
    
    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Exception handlers
    @app.exception_handler(RubyError)
    async def ruby_error_handler(request: Request, exc: RubyError):
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict()
        )
    
    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": {"field_errors": exc.errors()}
                }
            }
        )
    
    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An internal error occurred",
                    "details": {}
                }
            }
        )
    
    # Health check endpoint
    @app.get("/health")
    async def health_check():
        db_manager = get_database_manager()
        redis_manager = get_redis_manager()
        
        db_healthy = False
        redis_healthy = False
        
        try:
            async with db_manager.session() as session:
                await session.execute("SELECT 1")
            db_healthy = True
        except Exception:
            pass
        
        try:
            redis_healthy = await redis_manager.ping()
        except Exception:
            pass
        
        return {
            "status": "healthy" if db_healthy and redis_healthy else "degraded",
            "version": settings.app.version,
            "database": "connected" if db_healthy else "disconnected",
            "redis": "connected" if redis_healthy else "disconnected",
        }
    
    @app.get("/health/ready")
    async def readiness_check():
        """Kubernetes-style readiness check."""
        db_manager = get_database_manager()
        redis_manager = get_redis_manager()
        
        db_healthy = False
        redis_healthy = False
        
        try:
            async with db_manager.session() as session:
                await session.execute("SELECT 1")
            db_healthy = True
        except Exception:
            pass
        
        try:
            redis_healthy = await redis_manager.ping()
        except Exception:
            pass
        
        if not db_healthy or not redis_healthy:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "not_ready",
                    "database": "connected" if db_healthy else "disconnected",
                    "redis": "connected" if redis_healthy else "disconnected",
                }
            )
        
        return {"status": "ready"}
    
    # Include routers
    from ruby.app.auth.router import router as auth_router
    from ruby.app.tasks.router import router as tasks_router
    from ruby.app.permissions.router import router as permissions_router
    from ruby.app.capabilities.router import router as capabilities_router
    from ruby.app.devices.router import router as devices_router
    from ruby.app.memory.router import router as memory_router
    from ruby.app.events.router import router as events_router
    from ruby.app.notifications.router import router as notifications_router
    from ruby.app.tools.router import router as tools_router
    
    api_prefix = settings.api.prefix
    
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(tasks_router, prefix=api_prefix)
    app.include_router(permissions_router, prefix=api_prefix)
    app.include_router(capabilities_router, prefix=api_prefix)
    app.include_router(devices_router, prefix=api_prefix)
    app.include_router(memory_router, prefix=api_prefix)
    app.include_router(events_router, prefix=api_prefix)
    app.include_router(notifications_router, prefix=api_prefix)
    app.include_router(tools_router, prefix=api_prefix)
    
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(
        "ruby.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=settings.app.debug,
        log_config=None,
    )