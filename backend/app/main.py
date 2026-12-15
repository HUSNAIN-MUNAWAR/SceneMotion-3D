from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from backend.app.core.config import get_settings
from backend.app.api.video_api import router as video_router
from backend.app.api.jobs_api import router as jobs_router
from backend.app.api.artifacts_api import router as artifacts_router
from backend.app.api.experiments_api import router as experiments_router
from backend.app.api.config_api import router as config_router
from backend.app.services.demo_runs import hydrate_completed_runs
from vision_core.depth.provider_registry import DepthProviderRegistry

settings = get_settings()
app = FastAPI(title="SceneMotion 3D API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok", "service": "SceneMotion 3D", "dependencies": {"opencv": "required", "redis": "optional"}}


@app.get("/ready", tags=["health"])
@app.get("/api/ready", tags=["health"])
def readiness():
    configured_provider = get_settings().depth_provider
    checks = {
        "output_dir": get_settings().output_dir.is_dir(),
        "sample_dir": get_settings().sample_dir.is_dir(),
        "depth_provider": False,
    }
    try:
        DepthProviderRegistry().create(configured_provider)
        # These adapters require a trusted depth input that the upload API does
        # not accept, so construction alone must not make the service ready.
        checks["depth_provider"] = str(configured_provider).lower() not in {"external", "rgbd"}
    except (KeyError, RuntimeError, TypeError):
        pass
    if not all(checks.values()):
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "service": "SceneMotion 3D", "checks": checks}


app.include_router(video_router)
app.include_router(jobs_router)
app.include_router(artifacts_router)

app.include_router(experiments_router)
app.include_router(config_router)
hydrate_completed_runs()
