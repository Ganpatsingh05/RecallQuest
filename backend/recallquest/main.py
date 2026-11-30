from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import router
from .config import DEMO_ENABLED

app = FastAPI(title="RecallQuest", version="1.0.0", root_path_in_servers=False,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(router, prefix="/api")


@app.middleware("http")
async def api_headers(request: Request, call_next):
    if request.method in {"POST", "PATCH", "DELETE"} and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Cross-site requests are not accepted."}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/config")
def client_config():
    return {"demo_enabled": DEMO_ENABLED}
