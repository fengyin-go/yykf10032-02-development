"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MaintainRecordService(BaseModuleService):
    MODULE = "maintain_record"
    ENTITY = "保养单"
    OPERATION_TERM = "确认保养"
    LIST_FIELDS = ["设备编号", "保养类型", "保养内容", "计划日期", "完成日期", "保养人员", "保养状态", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "保养类型", "保养内容"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已过期"]
    ACTION_RULES = {"确认保养": "已确认", "申请延期": "待确认", "标记过期": "已过期"}
    NEGATIVE_ACTIONS = []
