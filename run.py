"""应用启动入口"""
import uvicorn
from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.port,
        reload=False,  # 生产环境关闭 reload
        log_level="info",
    )
