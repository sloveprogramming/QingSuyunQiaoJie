"""应用配置"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # 青速云
    qingsuyun_factory_code: str = ""
    qingsuyun_secret_key: str = ""
    qingsuyun_user_code: str = "admin"
    qingsuyun_api_base: str = "https://api2.qingsuyun.com"

    # Dify
    dify_api_url: str = "http://118.89.91.40"
    dify_api_key: str = ""
    dify_app_type: str = "chat"
    dify_input_variable: str = "exam_data"
    dify_response_mode: str = "blocking"

    # 钉钉群机器人
    dingtalk_webhook_url: str = ""  # 默认群机器人Webhook地址
    # 按试卷名称关键词匹配不同群的Webhook，JSON格式: {"关键词": "webhook_url", ...}
    # 例: {"战友": "https://oapi.dingtalk.com/robot/send?access_token=xxx"}
    dingtalk_webhook_map: str = ""

    # 服务
    port: int = 8088
    database_url: str = "sqlite+aiosqlite:///./data/analysis.db"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()