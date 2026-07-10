"""分析结果查询接口"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_db
from app.services import crud

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/analysis", tags=["分析结果"])


@router.get("/list")
async def list_analysis(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    status: Optional[str] = Query(None, description="筛选状态: pending/processing/completed/failed"),
    db: AsyncSession = Depends(get_db),
):
    """获取分析记录列表"""
    skip = (page - 1) * page_size
    records = await crud.get_record_list(db, skip=skip, limit=page_size, status=status)
    total = await crud.get_record_count(db, status=status)

    items = []
    for r in records:
        items.append({
            "id": r.id,
            "answerSheetId": r.answer_sheet_id,
            "paperName": r.paper_name,
            "examineeName": r.examinee_name,
            "examineeCode": r.examinee_code,
            "totalScore": r.total_score,
            "realScore": r.real_score,
            "passed": r.real_score >= r.pass_score if r.pass_score else None,
            "useDuration": r.use_duration,
            "analysisStatus": r.analysis_status,
            "hasResult": r.analysis_result is not None,
            "createdAt": r.created_at.isoformat() if r.created_at else None,
            "updatedAt": r.updated_at.isoformat() if r.updated_at else None,
        })

    return {
        "code": 0,
        "data": {
            "items": items,
            "total": total,
            "page": page,
            "pageSize": page_size,
        },
    }


@router.get("/detail/{record_id}")
async def get_analysis_detail(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    """获取单条分析详情"""
    record = await crud.get_record_by_id(db, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")

    return {
        "code": 0,
        "data": {
            "id": record.id,
            "callbackUuid": record.callback_uuid,
            "answerSheetId": record.answer_sheet_id,
            "paperId": record.paper_id,
            "paperName": record.paper_name,
            "userId": record.user_id,
            "examineeCode": record.examinee_code,
            "examineeName": record.examinee_name,
            "totalScore": record.total_score,
            "passScore": record.pass_score,
            "realScore": record.real_score,
            "useDuration": record.use_duration,
            "judged": record.judged,
            "startTime": record.start_time.isoformat() if record.start_time else None,
            "endTime": record.end_time.isoformat() if record.end_time else None,
            "analysisStatus": record.analysis_status,
            "analysisResult": record.analysis_result,
            "analysisError": record.analysis_error,
            "answerDetail": record.answer_detail,
            "rawCallback": record.raw_callback,
            "createdAt": record.created_at.isoformat() if record.created_at else None,
        },
    }
