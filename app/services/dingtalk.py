"""钉钉群机器人 - 发送分析结果到群消息"""
import json
import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class DingTalkService:
    """钉钉群机器人封装"""

    def __init__(self):
        self.webhook_url = settings.dingtalk_webhook_url
        self.webhook_map: dict = {}
        if settings.dingtalk_webhook_map:
            try:
                self.webhook_map = json.loads(settings.dingtalk_webhook_map)
            except json.JSONDecodeError:
                logger.error(f"钉钉Webhook映射解析失败: {settings.dingtalk_webhook_map}")

    def _get_webhook(self, paper_name: str = "") -> str:
        """根据试卷名称匹配对应的Webhook地址

        遍历 webhook_map，如果 paper_name 包含某个关键词，返回对应的 webhook；
        否则返回默认 webhook。
        """
        if paper_name and self.webhook_map:
            for keyword, url in self.webhook_map.items():
                if keyword in paper_name:
                    logger.info(f"试卷 '{paper_name}' 匹配到关键词 '{keyword}'，使用指定群Webhook")
                    return url
        return self.webhook_url

    async def _send_markdown_to(self, webhook: str, title: str, markdown_text: str) -> bool:
        """向指定 webhook 发送 Markdown 消息"""
        if not webhook:
            logger.warning("钉钉Webhook未配置，跳过消息发送")
            return False

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": markdown_text,
            },
        }

        async with httpx.AsyncClient(timeout=10) as client:
            try:
                resp = await client.post(webhook, json=payload)
                result = resp.json()
                if result.get("errcode") == 0:
                    logger.info("钉钉Markdown消息发送成功")
                    return True
                else:
                    logger.error(f"钉钉Markdown消息发送失败: {result}")
                    return False
            except Exception as e:
                logger.error(f"钉钉Markdown消息发送异常: {e}")
                return False

    async def send_message(self, content: str, paper_name: str = "") -> bool:
        """发送文本消息到钉钉群"""
        webhook = self._get_webhook(paper_name)
        if not webhook:
            logger.warning("钉钉Webhook未配置，跳过消息发送")
            return False

        payload = {
            "msgtype": "text",
            "text": {"content": content},
        }

        async with httpx.AsyncClient(timeout=10) as client:
            try:
                resp = await client.post(webhook, json=payload)
                result = resp.json()
                if result.get("errcode") == 0:
                    logger.info("钉钉消息发送成功")
                    return True
                else:
                    logger.error(f"钉钉消息发送失败: {result}")
                    return False
            except Exception as e:
                logger.error(f"钉钉消息发送异常: {e}")
                return False

    async def send_markdown(self, title: str, markdown_text: str, paper_name: str = "") -> bool:
        """发送Markdown消息到钉钉群"""
        webhook = self._get_webhook(paper_name)
        return await self._send_markdown_to(webhook, title, markdown_text)

    async def write_analysis_result(self, analysis_data: dict) -> bool:
        """将分析结果发送到钉钉群

        Args:
            analysis_data: 包含姓名、岗位、联系方式、得分、评级、交叉验证率、paperName 等

        Returns:
            是否发送成功
        """
        name = analysis_data.get("examineeName", "") or ""
        position = analysis_data.get("position", "") or ""
        phone = analysis_data.get("examineeCode", "") or ""
        score = analysis_data.get("realScore", "") or ""
        grade = analysis_data.get("grade", "") or ""
        cross_rate = analysis_data.get("crossRate", "") or ""
        report_url = analysis_data.get("reportUrl", "")
        paper_name = analysis_data.get("paperName", "") or ""

        markdown = f"""### 📊 新试卷分析结果

姓名：{name or "（待补充）"}

面试岗位：{position or "（待补充）"}

联系方式：{phone or "（待补充）"}

得分：{score or "（待补充）"}

综合评级：{grade or "（待补充）"}

交叉验证正确率：{cross_rate or "（待补充）"}
**⏰ 时间：** {analysis_data.get("analysisTime", "")}
"""
        if report_url:
            markdown += f"\n**[📎 下载Word分析报告]({report_url})**\n"

        markdown += "\n---\n*由青速云↔Dify桥接服务自动发送*"

        return await self.send_markdown(
            title=f"分析结果: {name} - {score}",
            markdown_text=markdown,
            paper_name=paper_name,
        )


# 全局实例
dingtalk_service = DingTalkService()