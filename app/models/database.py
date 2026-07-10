"""数据库模型"""
import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, JSON
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.ext.asyncio import create_async_engine
from app.config import settings


class Base(DeclarativeBase):
    pass


class AnswerSheetRecord(Base):
    """答卷回调记录"""
    __tablename__ = "answer_sheet_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # 青速云回调数据
    callback_uuid = Column(String(64), unique=True, index=True, comment="回调事件唯一标识")
    answer_sheet_id = Column(String(64), index=True, comment="答卷ID")
    paper_id = Column(String(64), comment="试卷ID")
    paper_name = Column(String(256), comment="试卷名称")
    user_id = Column(String(64), comment="用户ID")
    examinee_code = Column(String(64), comment="用户账号")
    examinee_name = Column(String(128), comment="用户姓名")
    total_score = Column(Float, comment="试卷总分")
    pass_score = Column(Float, comment="及格分")
    real_score = Column(Float, comment="实际得分")
    use_duration = Column(Integer, comment="用时(秒)")
    judged = Column(Integer, comment="是否已判卷")
    start_time = Column(DateTime, comment="开始时间")
    end_time = Column(DateTime, comment="结束时间")

    # 青速云原始回调完整数据
    raw_callback = Column(JSON, comment="原始回调数据")

    # Dify分析状态: pending / processing / completed / failed
    analysis_status = Column(String(32), default="pending", index=True, comment="分析状态")
    analysis_result = Column(JSON, nullable=True, comment="Dify分析结果")
    analysis_error = Column(Text, nullable=True, comment="分析错误信息")

    # 详细答案数据（从青速云API获取）
    answer_detail = Column(JSON, nullable=True, comment="答题详细内容")

    created_at = Column(DateTime, default=datetime.datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow, comment="更新时间")


async def init_db():
    """异步初始化数据库（创建表）"""
    engine = create_async_engine(settings.database_url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
