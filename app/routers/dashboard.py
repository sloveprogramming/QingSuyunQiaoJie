"""Dashboard 路由"""
import logging
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["看板"])


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    """显示分析结果看板"""
    template_path = Path(__file__).parent.parent / "templates" / "dashboard.html"
    html = template_path.read_text(encoding="utf-8")
    return HTMLResponse(content=html)
