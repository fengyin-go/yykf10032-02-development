"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PatrolRouteService(BaseModuleService):
    MODULE = "patrol_route"
    ENTITY = "路线"
    OPERATION_TERM = "确认路线"
    LIST_FIELDS = ["路线名称", "覆盖区域", "巡检点位", "顺序编号", "预计耗时", "危险提示", "最近更新", "备注说明"]
    REQUIRED_FIELDS = ["路线名称", "覆盖区域", "巡检点位"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已停用"]
    ACTION_RULES = {"确认路线": "已确认", "调整点位": "待确认", "停用路线": "已停用"}
    NEGATIVE_ACTIONS = ["停用路线"]
