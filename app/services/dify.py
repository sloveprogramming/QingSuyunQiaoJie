"""Dify API 服务 - 支持工作流(Workflow)、对话(Chat)、文本生成(Completion)三种应用类型"""
import json
import logging
from typing import Optional, Literal

import httpx
from app.config import settings

logger = logging.getLogger(__name__)

# Dify 应用类型
AppType = Literal["workflow", "chat", "completion"]


class DifyService:
    """Dify API 调用封装

    支持的Dify应用类型及对应API端点:
    - workflow: POST /v1/workflows/run
    - chat:     POST /v1/chat-messages
    - completion: POST /v1/completion-messages
    """

    def __init__(self):
        self.base_url = settings.dify_api_url  # 例如: http://118.89.91.40
        self.api_key = settings.dify_api_key
        self.input_variable = settings.dify_input_variable
        self.response_mode = settings.dify_response_mode
        self.app_type: AppType = settings.dify_app_type

        # 根据应用类型选择正确的端点
        self._endpoints = {
            "workflow": "/v1/workflows/run",
            "chat": "/v1/chat-messages",
            "completion": "/v1/completion-messages",
        }

    @property
    def api_url(self) -> str:
        """获取完整的API URL"""
        endpoint = self._endpoints.get(self.app_type, "/v1/chat-messages")
        # 如果 base_url 已经包含 /v1/... 路径，直接使用
        if "/v1/" in self.base_url and not self.base_url.endswith("/"):
            return self.base_url
        return f"{self.base_url.rstrip('/')}{endpoint}"

    async def run_analysis(self, exam_data: dict, user_id: str = "qingsuyun") -> Optional[dict]:
        """调用Dify进行试卷分析

        Args:
            exam_data: 试卷分析数据（包含试卷信息、题目、答案等）
            user_id: 用户标识

        Returns:
            分析结果 dict，失败时返回 {"error": "..."}
        """
        if not self.api_key:
            logger.error("Dify API Key 未配置！")
            return {"error": "Dify API Key 未配置"}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        # 将数据转为 JSON 字符串
        exam_data_json = json.dumps(exam_data, ensure_ascii=True)

        # 根据应用类型构建请求体
        if self.app_type == "workflow":
            payload = {
                "inputs": {self.input_variable: exam_data_json},
                "response_mode": self.response_mode,
                "user": user_id,
            }
        elif self.app_type == "completion":
            payload = {
                "inputs": {},
                "query": f"请分析以下考试数据：\n{exam_data_json}",
                "response_mode": self.response_mode,
                "user": user_id,
            }
        else:  # chat (默认)
            payload = {
                "inputs": {},
                "query": f"请分析以下考试数据：\n{exam_data_json}",
                "response_mode": self.response_mode,
                "user": user_id,
            }

        actual_url = self.api_url
        logger.info(f"调用 Dify API [{self.app_type}]: {actual_url}")
        logger.info(f"请求体(前300字): {json.dumps(payload, ensure_ascii=False)[:300]}")

        async with httpx.AsyncClient(timeout=180) as client:  # 3分钟超时
            try:
                resp = await client.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                )

                # 检查HTTP错误
                if resp.status_code >= 400:
                    error_body = resp.text[:500]
                    logger.error(f"Dify API 错误 ({resp.status_code}): {error_body}")
                    logger.error(f"请求URL: {actual_url}")
                    logger.error(f"请求体: {json.dumps(payload, ensure_ascii=False)[:500]}")
                    return {"error": f"Dify API 错误 ({resp.status_code}): {error_body}"}

                result = resp.json()
                logger.info(f"Dify API 调用成功")

                # 根据应用类型解析返回结果
                return self._parse_response(result)

            except httpx.TimeoutException:
                logger.error("Dify API 调用超时")
                return {"error": "Dify API 调用超时，请检查 Dify 是否正常运行"}
            except httpx.ConnectError as e:
                logger.error(f"Dify 连接失败: {e}")
                return {"error": f"Dify 连接失败: {e}"}
            except Exception as e:
                logger.error(f"Dify 调用异常: {e}")
                return {"error": str(e)}

    def _parse_response(self, result: dict) -> dict:
        """解析Dify返回结果，统一输出格式"""
        if self.app_type == "workflow":
            # workflow 模式: data.outputs 中包含结果
            outputs = result.get("data", {}).get("outputs", {})
            # 如果 outputs 含单个字段（如 analysis_result），直接返回其内容
            return outputs or result

        elif self.app_type == "completion":
            # completion 模式: answer 字段
            answer = result.get("answer", "")
            return {
                "analysis_text": answer,
                "raw_response": result,
            }

        else:  # chat
            # chat 模式: answer 字段包含回复
            answer = result.get("answer", "")
            return {
                "analysis_text": answer,
                "conversation_id": result.get("conversation_id"),
                "raw_response": result,
            }


# 全局实例
dify_service = DifyService()
