"""青速云 API 服务 - 调用青速云开放接口获取数据

认证方式（JWT 签名）：
  每个请求都需要携带 factoryCode（组织编号）和 sign（JWT签名）。
  sign 使用 secretKey 对 queryTime + userCode 做 HS256 JWT 签名生成。

  参考文档：https://www.qingsuyun.com/docs/api/
"""
import time
import json
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx
import jwt

from app.config import settings

logger = logging.getLogger(__name__)


class QingsuyunService:
    """青速云开放API调用封装"""

    def __init__(self):
        self.base_url = settings.qingsuyun_api_base
        self.factory_code = settings.qingsuyun_factory_code
        self.secret_key = settings.qingsuyun_secret_key
        self.user_code = settings.qingsuyun_user_code

    def _generate_sign(self, user_code: str = "") -> str:
        """生成 JWT 签名

        按照青速云 API 规范：
        - 算法: HS256
        - claims:
            - queryTime: 当前时间戳（毫秒）
            - userCode: 用户账号（如手机号/管理员账号）
        - 密钥: secretKey（UTF-8 字节）

        Args:
            user_code: 用户账号，留空则使用配置中的 qingsuyun_user_code
        """
        if not user_code:
            user_code = self.user_code or "admin"
        payload = {
            "queryTime": int(time.time() * 1000),
            "userCode": user_code,
        }
        sign = jwt.encode(
            payload,
            self.secret_key.encode("utf-8"),
            algorithm="HS256",
        )
        return sign

    async def _get(self, path: str, params: dict = None, user_code: str = "") -> dict:
        """发送 GET 请求到青速云 API

        青速云 API 请求格式:
        GET https://endpoint/{path}?factoryCode=xx&sign=xx&参数...
        """
        if params is None:
            params = {}
        sign = self._generate_sign(user_code)
        query_params = {
            "factoryCode": self.factory_code,
            "sign": sign,
            **params,
        }
        url = f"{self.base_url}{path}"
        logger.debug(f"请求青速云 API: {url}")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, params=query_params)
            resp.raise_for_status()
            return resp.json()

    async def _post(self, path: str, data: dict = None, user_code: str = "") -> dict:
        """发送 POST 请求到青速云 API"""
        if data is None:
            data = {}
        sign = self._generate_sign(user_code)
        query_params = {
            "factoryCode": self.factory_code,
            "sign": sign,
        }
        url = f"{self.base_url}{path}"
        logger.debug(f"POST 请求青速云 API: {url}")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, params=query_params, json=data)
            resp.raise_for_status()
            return resp.json()

    async def get_exam_list(self, page_num: int = 1, page_size: int = 20) -> dict:
        """获取考试/试卷列表

        接口: GET /site/api/openApi/examList
        """
        return await self._get("/site/api/openApi/examList", {
            "pageNum": str(page_num),
            "pageSize": str(page_size),
        })

    async def get_exam_score_list(
        self, paper_id: str, page_num: int = 1, page_size: int = 20
    ) -> dict:
        """获取某张试卷的所有考生成绩

        接口: GET /site/api/openApi/examScoreList
        """
        return await self._get("/site/api/openApi/examScoreList", {
            "paperId": paper_id,
            "pageNum": str(page_num),
            "pageSize": str(page_size),
        })

    async def get_paper_ability_analysis(self, paper_id: str) -> dict:
        """获取试卷能力分析（知识点分析）

        接口: POST /site/api/openApi/paper/stats/ability
        """
        return await self._post("/site/api/openApi/paper/stats/ability", {
            "paperId": paper_id,
        })

    async def get_paper_questions(self, paper_id: str) -> Optional[list]:
        """获取试卷题目列表（含选项和正确答案）

        接口: GET /site/api/openApi/paperQuestion

        Args:
            paper_id: 试卷ID

        Returns:
            题目列表，每个题目包含 questionId, questionType, questionContent,
            jsonData(选项), rightAnswers(正确答案), score(分数)
        """
        try:
            result = await self._get(
                "/site/api/openApi/paperQuestion",
                {"paperId": paper_id},
            )
            code = result.get("code", "")
            if str(code) == "200":
                body = result.get("body", [])
                if isinstance(body, str):
                    body = json.loads(body)
                return body
            else:
                logger.warning(f"获取试卷题目失败: code={code}")
        except Exception as e:
            logger.warning(f"获取试卷题目异常: {e}")
        return None

    async def get_paper_answers(self, paper_id: str) -> Optional[list]:
        """获取某场考试所有考生的答案

        接口: GET /site/api/openApi/paperAnswer

        Args:
            paper_id: 试卷ID

        Returns:
            考生答案列表，每个元素包含 userInfo 和 examResult(每道题的答案)
        """
        try:
            result = await self._get(
                "/site/api/openApi/paperAnswer",
                {"paperId": paper_id},
            )
            code = result.get("code", "")
            if str(code) == "200":
                body = result.get("body", [])
                if isinstance(body, str):
                    body = json.loads(body)
                return body
            else:
                logger.warning(f"获取考生答案失败: code={code}")
        except Exception as e:
            logger.warning(f"获取考生答案异常: {e}")
        return None

    async def build_exam_detail(self, paper_id: str, user_id: str = "", answer_sheet_id: str = "") -> Optional[dict]:
        """组合试卷题目和考生答案，构建完整的答题详情

        将 paperQuestion（题目+正确答案）和 paperAnswer（用户答案）
        按 paperQuestionId 匹配，组装成结构化的答题数据。
        同时返回匹配到的用户信息（姓名、自定义字段等）。

        Args:
            paper_id: 试卷ID
            user_id: 用户ID（在回调的 eventBody.userId 中）
            answer_sheet_id: 答卷ID（在回调的 eventBody.id 中）

        Returns:
            包含答题详情和用户信息的 dict
        """
        # 1. 获取试卷题目
        questions = await self.get_paper_questions(paper_id)
        if not questions:
            logger.warning(f"未获取到试卷题目: paperId={paper_id}")
            return None

        # 构建题目Map: questionId -> question
        question_map = {}
        for q in questions:
            qid = q.get("questionId", "")
            if qid:
                question_map[qid] = q

        # 2. 获取考生答案
        answers_data = await self.get_paper_answers(paper_id)
        if not answers_data:
            logger.warning(f"未获取到考生答案: paperId={paper_id}")
            return {
                "questions": [{
                    "questionContent": q.get("questionContent", ""),
                    "questionType": self._qtype_name(str(q.get("questionType", ""))),
                    "options": q.get("jsonData", {}),
                    "score": q.get("score", 0),
                    "rightAnswers": q.get("rightAnswers", ""),
                    "userAnswer": None,
                    "realScore": None,
                    "isCorrect": None,
                } for q in questions],
                "totalQuestions": len(questions),
                "correctCount": 0,
                "wrongCount": 0,
            }

        # 3. 找到对应用户的答案（优先按 userId，其次 answer_sheet_id，最后按第一个）
        matched_entry = None
        matched_user_info = None
        user_answers = None

        for entry in answers_data:
            uinfo = entry.get("userInfo", {})
            uid = uinfo.get("userId", "")
            aid = uinfo.get("answerId", "")
            if user_id and (uid == user_id or aid == user_id):
                matched_entry = entry
                matched_user_info = uinfo
                user_answers = entry.get("examResult", [])
                logger.info(f"按userId匹配到用户: userId={uid}")
                break
            if answer_sheet_id and aid == answer_sheet_id:
                matched_entry = entry
                matched_user_info = uinfo
                user_answers = entry.get("examResult", [])
                logger.info(f"按answerSheetId匹配到用户: answerId={aid}")
                break

        if not user_answers:
            if answers_data:
                matched_entry = answers_data[0]
                matched_user_info = matched_entry.get("userInfo", {})
                user_answers = matched_entry.get("examResult", [])
                logger.info(f"未匹配到指定用户，使用第一个用户的答案")

        # 构建用户答案Map: sortIndex -> answer
        answer_map = {}
        if user_answers:
            for ans in user_answers:
                sidx = ans.get("sortIndex", "")
                if sidx or sidx == 0:
                    answer_map[str(sidx)] = ans

        # 4. 组装完整数据
        detail_questions = []
        correct_count = 0
        wrong_count = 0

        for q in questions:
            qid = q.get("questionId", "")
            qtype = self._qtype_name(str(q.get("questionType", "")))
            right_answer = q.get("rightAnswers", "")
            q_score = float(q.get("score", 0) or 0)
            q_sort = q.get("sortIndex", "")

            # 按sortIndex匹配用户答案
            user_ans = answer_map.get(str(q_sort), {}) if q_sort else {}
            user_answer = user_ans.get("answerContent")
            real_score = user_ans.get("realScore")
            if real_score is not None:
                real_score = float(real_score)

            # 判断对错
            is_correct = None
            if user_answer is not None and right_answer:
                is_correct = str(user_answer) == str(right_answer)
            elif real_score is not None:
                is_correct = real_score > 0

            item = {
                "questionContent": q.get("questionContent", ""),
                "questionType": qtype,
                "options": q.get("jsonData", {}),
                "score": q_score,
                "rightAnswers": right_answer,
                "userAnswer": user_answer,
                "realScore": real_score,
                "isCorrect": is_correct,
            }
            detail_questions.append(item)

            if is_correct is True:
                correct_count += 1
            elif is_correct is False:
                wrong_count += 1

        return {
            "totalQuestions": len(questions),
            "correctCount": correct_count,
            "wrongCount": wrong_count,
            "questions": detail_questions,
            "matchedUserInfo": matched_user_info,
        }

    @staticmethod
    def _qtype_name(t: str) -> str:
        """题型ID转名称"""
        mapping = {
            "0": "组合题", "1": "单选题", "2": "多选题",
            "3": "填空题", "4": "判断题", "5": "简答题",
        }
        return mapping.get(t, f"类型{t}")

    async def get_paper_random_rule(self, paper_id: str) -> dict:
        """获取随机试卷抽题规则

        接口: GET /site/api/openApi/paperRandomRule
        """
        return await self._get("/site/api/openApi/paperRandomRule", {
            "paperId": paper_id,
        })

    def verify_callback_signature(self, callback_data: dict) -> bool:
        """验证回调请求的签名

        回调数据中包含 secretKey 字段，
        校验是否与配置的密钥一致。
        """
        received_key = callback_data.get("secretKey", "")
        return received_key == self.secret_key


# 全局单例
qingsuyun_service = QingsuyunService()
