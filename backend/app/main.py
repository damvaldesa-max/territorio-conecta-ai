import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import admin, auth, companies, curriculum, linkage, territory
from app.core.config import get_settings
from app.core.logging import setup_logging

setup_logging()
log = logging.getLogger("app")
settings = get_settings()

app = FastAPI(title="Territorio Conecta AI — API", version="0.1.0",
              description="Plataforma de vinculación territorial, empresarial y curricular.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, territory.router, companies.router, curriculum.router, linkage.router, admin.router):
    app.include_router(r, prefix="/api")


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Error no controlado en %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Error interno del servidor. Revise los registros."})


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}
