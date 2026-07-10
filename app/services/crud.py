"""数据库 CRUD 操作"""
import json
import logging
from datetime import datetime
from typing import Optional, List

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.database import AnswerSheetRecord

logger = logging.getLogger(__name__)


async def create_record(
    db: AsyncSession,
    callback_data: dict,
) -> AnswerSheetRecord:
    """创建回调记录"""
    event_body = callback_data.get("eventBody", {})

    # 时间戳转换
    def ts_to_dt(ts):
        if ts:
            try:
                return datetime.fromtimestamp(ts / 1000)
            except (TypeError, OSError):
                return None
        return None

    record = AnswerSheetRecord(
        callback_uuid=callback_data.get("uuid"),
        answer_sheet_id=event_body.get("id"),
        paper_id=event_body.get("paperId"),
        paper_name=event_body.get("paperName"),
        user_id=event_body.get("userId"),
        examinee_code=event_body.get("examineeCode"),
        examinee_name=event_body.get("examineeName"),
        total_score=event_body.get("totalScore"),
        pass_score=event_body.get("passScore"),
        real_score=event_body.get("realScore"),
        use_duration=event_body.get("useDuration"),
        judged=event_body.get("judged"),
        start_time=ts_to_dt(event_body.get("startTime")),
        end_time=ts_to_dt(event_body.get("endTime")),
        raw_callback=callback_data,
        analysis_status="pending",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    logger.info(f"已保存回调记录: {record.answer_sheet_id}")
    return record


async def update_record_user_info(
    db: AsyncSession,
    record_id: int,
    examinee_name: Optional[str] = None,
    examinee_code: Optional[str] = None,
    user_id: Optional[str] = None,
):
    """更新记录中的用户信息"""
    record = await db.get(AnswerSheetRecord, record_id)
    if not record:
        logger.warning(f"记录不存在: {record_id}")
        return
    if examinee_name is not None:
        record.examinee_name = examinee_name
    if examinee_code is not None:
        record.examinee_code = examinee_code
    if user_id is not None:
        record.user_id = user_id
    await db.commit()
    logger.info(f"已更新用户信息: record_id={record_id}, name={examinee_name}, code={examinee_code}")


async def update_analysis_result(
    db: AsyncSession,
    record_id: int,
    result: dict,
    answer_detail: Optional[dict] = None,
):
    """更新分析结果"""
    record = await db.get(AnswerSheetRecord, record_id)
    if not record:
        logger.warning(f"记录不存在: {record_id}")
        return

    record.analysis_result = result
    if answer_detail:
        record.answer_detail = answer_detail
    record.analysis_status = "completed"
    await db.commit()
    logger.info(f"已更新分析结果: {record_id}")


async def update_analysis_error(
    db: AsyncSession,
    record_id: int,
    error: str,
):
    """更新分析错误"""
    record = await db.get(AnswerSheetRecord, record_id)
    if not record:
        return
    record.analysis_status = "failed"
    record.analysis_error = error
    await db.commit()


async def get_record_list(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 20,
    status: Optional[str] = None,
) -> List[AnswerSheetRecord]:
    """获取分析记录列表"""
    query = select(AnswerSheetRecord).order_by(desc(AnswerSheetRecord.created_at))

    if status:
        query = query.where(AnswerSheetRecord.analysis_status == status)

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


async def get_record_by_id(
    db: AsyncSession,
    record_id: int,
) -> Optional[AnswerSheetRecord]:
    """根据ID获取记录"""
    return await db.get(AnswerSheetRecord, record_id)


async def get_record_count(
    db: AsyncSession,
    status: Optional[str] = None,
) -> int:
    """获取记录总数"""
    query = select(AnswerSheetRecord)
    if status:
        query = query.where(AnswerSheetRecord.analysis_status == status)
    result = await db.execute(query)
    return len(result.scalars().all())
