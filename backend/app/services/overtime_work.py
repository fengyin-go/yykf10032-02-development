"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class OvertimeWorkService(BaseModuleService):
    MODULE = "overtime_work"
    ENTITY = "加班单"
    OPERATION_TERM = "批准加班"
    LIST_FIELDS = ["申请人", "加班事由", "加班日期", "起止时间", "审核人员", "批复意见", "调休安排", "备注说明"]
    REQUIRED_FIELDS = ["申请人", "加班事由", "加班日期"]
    STATUS_ORDER = ["草稿", "待批准", "已批准", "已调休"]
    ACTION_RULES = {"批准加班": "已批准", "退回申请": "草稿", "安排调休": "已调休"}
    NEGATIVE_ACTIONS = []
