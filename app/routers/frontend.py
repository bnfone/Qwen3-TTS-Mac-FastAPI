"""
Serves the frontend SPA (index.html) for all non-API routes.
"""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter(tags=["Frontend"])

FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend"
INDEX_HTML = FRONTEND_DIR / "index.html"


@router.get("/", summary="Frontend SPA", include_in_schema=False)
async def serve_frontend():
    if INDEX_HTML.exists():
        return FileResponse(str(INDEX_HTML))
    return HTMLResponse("<h1>Frontend not found</h1><p>Run the setup to install the frontend.</p>", status_code=500)
