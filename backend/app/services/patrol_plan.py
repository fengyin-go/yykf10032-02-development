"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PatrolPlanService(BaseModuleService):
    MODULE = "patrol_plan"
    ENTITY = "计划单"
    OPERATION_TERM = "确认计划"
    LIST_FIELDS = ["巡检区域", "巡检周期", "负责班组", "计划开始", "计划结束", "巡检内容", "标准要求", "备注说明"]
    REQUIRED_FIELDS = ["巡检区域", "巡检周期", "负责班组"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已终止"]
    ACTION_RULES = {"确认计划": "已确认", "调整周期": "待确认", "终止计划": "已终止"}
    NEGATIVE_ACTIONS = []
