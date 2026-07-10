"""接收青速云考试回调"""
import asyncio
import json
import logging
import re
from datetime import datetime

from fastapi import APIRouter, Request

from app.deps import async_session_factory
from app.services.crud import create_record, update_analysis_result, update_analysis_error
from app.services.qingsuyun import qingsuyun_service
from app.services.dify import dify_service
from app.services.dingtalk import dingtalk_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["回调"])


def _build_exam_data(event_body: dict, answer_detail: dict = None) -> dict:
    """构建要发送给 Dify 分析的完整考试数据"""
    # 提取采集信息（用户答题前填写的姓名、岗位等）
    collection = event_body.get("collection", [])
    collect_info = {}
    if collection:
        for item in collection:
            fname = item.get("fieldName", "")
            val = item.get("answerContent", "")
            if fname:
                collect_info[fname] = val

    exam_data = {
        "paperId": event_body.get("paperId"),
        "paperName": event_body.get("paperName"),
        "examineeName": event_body.get("examineeName"),
        "examineeCode": event_body.get("examineeCode"),
        "totalScore": event_body.get("totalScore"),
        "passScore": event_body.get("passScore"),
        "realScore": event_body.get("realScore"),
        "useDuration": event_body.get("useDuration", 0),
        "judged": event_body.get("judged"),
        "startTime": event_body.get("startTime"),
        "endTime": event_body.get("endTime"),
        "analysisTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "collectionInfo": collect_info if collect_info else None,
    }
    if answer_detail:
        exam_data["answerDetail"] = answer_detail
    total = event_body.get("totalScore", 0) or 0
    score = event_body.get("realScore", 0) or 0
    passed = event_body.get("passScore", 0) or 0
    exam_data["passed"] = score >= passed if passed else None
    return exam_data


@router.post("/callback")
async def handle_callback(request: Request):
    """接收青速云考试交卷回调

    流程:
      1. 校验签名
      2. 保存记录到数据库
      3. 返回 "success"（快速响应）
      4. 后台异步调用 Dify 分析
    """
    try:
        body = await request.json()
    except Exception as e:
        logger.error(f"解析回调请求体失败: {e}")
        return "success"

    logger.info(f"收到青速云回调: uuid={body.get('uuid')}, type={body.get('type')}")

    if body.get("type") != "answerSheet":
        logger.warning(f"忽略非答卷回调: {body.get('type')}")
        return "success"

    # 校验 secretKey（只记录警告，不阻断）
    if qingsuyun_service.secret_key:
        if not qingsuyun_service.verify_callback_signature(body):
            logger.warning(f"回调签名校验失败: {body.get('uuid')}")

    record_id = None
    async with async_session_factory() as db:
        try:
            record = await create_record(db, body)
            record_id = record.id
            logger.info(f"记录已保存: id={record_id}")
        except Exception as e:
            logger.error(f"保存回调记录失败: {e}")

    if record_id:
        # 使用 create_task 确保后台任务在正确的事件循环中运行
        event_body = body.get("eventBody", {})
        task = asyncio.create_task(process_exam_async(record_id, event_body))
        # 保存引用防止被 GC
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    return "success"


# 保存后台任务引用，防止被垃圾回收
_background_tasks = set()


async def process_exam_async(record_id: int, event_body: dict):
    """后台异步处理考试分析

    1. 尝试获取青速云答题详情（含用户信息）
    2. 调用 Dify API 分析
    3. 保存分析结果
    """
    logger.info(f"开始后台分析: record_id={record_id}")

    async with async_session_factory() as db:
        try:
            # 1. 获取完整的答题详情（题目+用户答案+正确答案+用户信息）
            answer_detail = None
            user_name = None
            paper_id = event_body.get("paperId")
            user_id = event_body.get("userId")
            answer_sheet_id = event_body.get("id")

            if paper_id:
                answer_detail = await qingsuyun_service.build_exam_detail(paper_id, user_id, answer_sheet_id)
                if answer_detail and answer_detail.get("questions"):
                    logger.info(f"获取答题详情成功: paperId={paper_id}, "
                                f"共{answer_detail.get('totalQuestions')}题, "
                                f"正确{answer_detail.get('correctCount')}题, "
                                f"错误{answer_detail.get('wrongCount')}题")
                    # 提取用户信息
                    matched_user_info = answer_detail.get("matchedUserInfo")
                    if matched_user_info:
                        user_name = matched_user_info.get("userName") or matched_user_info.get("name")
                        user_code = matched_user_info.get("userCode") or matched_user_info.get("mobile")
                        logger.info(f"匹配到用户信息: name={user_name}, code={user_code}, "
                                    f"全部字段={json.dumps(matched_user_info, ensure_ascii=False)[:500]}")
                        from app.services.crud import update_record_user_info
                        await update_record_user_info(
                            db, record_id,
                            examinee_name=user_name or event_body.get("examineeName"),
                            examinee_code=user_code or event_body.get("examineeCode"),
                            user_id=matched_user_info.get("userId") or event_body.get("userId"),
                        )
                else:
                    logger.warning(f"获取答题详情为空，将只用基础数据分析")
            else:
                logger.warning(f"缺少paperId，无法获取答题详情")

            # 2. 构建数据并调用 Dify
            exam_data = _build_exam_data(event_body, answer_detail)
            logger.info(f"调用 Dify 分析: record_id={record_id}")
            analysis_result = await dify_service.run_analysis(
                exam_data=exam_data,
                user_id=event_body.get("userId") or "qingsuyun",
            )

            # 3. 保存分析结果
            if analysis_result and "error" not in analysis_result:
                await update_analysis_result(db, record_id, analysis_result, answer_detail)
                logger.info(f"Dify 分析完成: record_id={record_id}")

                # 4. 异步写入钉钉表格
                try:
                    await write_to_dingtalk(record_id, event_body, exam_data, analysis_result)
                except Exception as e:
                    logger.error(f"写入钉钉表格异常: {e}")
            else:
                error_msg = analysis_result.get("error", "Dify 返回为空") if analysis_result else "Dify 返回为空"
                await update_analysis_error(db, record_id, error_msg)
                logger.error(f"Dify 分析失败: {error_msg}")

        except Exception as e:
            logger.exception(f"后台分析异常: {e}")
            try:
                await update_analysis_error(db, record_id, str(e))
            except Exception:
                pass


async def write_to_dingtalk(record_id: int, event_body: dict, exam_data: dict, analysis_result: dict):
    """将分析结果发送到钉钉群"""
    from app.services.crud import get_record_by_id

    async with async_session_factory() as db:
        record = await get_record_by_id(db, record_id)
        if not record:
            return

    # 从原始回调中提取采集信息（用户答题前填写的姓名、岗位等）
    examinee_name = ""
    position = ""
    phone = ""
    raw_cb = record.raw_callback
    if raw_cb:
        if isinstance(raw_cb, str):
            raw_cb = json.loads(raw_cb)
        eb = raw_cb.get("eventBody", {})
        collection = eb.get("collection", [])
        for item in collection:
            fname = item.get("fieldName", "")
            val = item.get("answerContent", "")
            if "姓名" in fname:
                examinee_name = val
            elif "岗位" in fname:
                position = val
            elif "手机" in fname or "电话" in fname or "联系" in fname:
                phone = val

    # 从Dify分析报告中提取评级、交叉验证率
    # 得分用回调的真实分数，Dify的分数可能不准
    analysis_text = (analysis_result.get("analysis_text") or "")
    callback_score = exam_data.get("realScore", 0)
    callback_total = exam_data.get("totalScore", 24)

    def extract(pattern):
        m = re.search(pattern, analysis_text)
        return m.group(1).strip() if m else ""

    grade = extract(r'综合评级[：:]\s*(.+)')
    cross_rate = extract(r'交叉验证得分\s*\|\s*(\d+/\d+)') or extract(r'问卷作答逻辑匹配度[：:]\s*(\d+/\d+)')

    # 提取Word报告链接
    report_url = ""
    url_match = re.search(r'(https?://[^\s")]+\.docx[^\s")]*)', analysis_text)
    if url_match:
        report_url = url_match.group(1).split(")")[0].split("）")[0]

    dingtalk_data = {
        "examineeName": examinee_name,
        "position": position,
        "examineeCode": phone,
        "realScore": f"{callback_score}/{callback_total}",
        "grade": grade,
        "crossRate": cross_rate,
        "reportUrl": report_url,
        "paperName": exam_data.get("paperName", ""),
        "analysisTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    logger.info(f"发送钉钉消息: name={dingtalk_data['examineeName']}, score={dingtalk_data['realScore']}, grade={grade}")
    success = await dingtalk_service.write_analysis_result(dingtalk_data)
    if success:
        logger.info(f"钉钉消息发送成功: record_id={record_id}")
    else:
        logger.warning(f"钉钉消息发送失败: record_id={record_id}")