"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ToolsBorrowService(BaseModuleService):
    MODULE = "tools_borrow"
    ENTITY = "借用单"
    OPERATION_TERM = "批准借用"
    LIST_FIELDS = ["工具名称", "工具编号", "借用人员", "借用日期", "计划归还", "实际归还", "工具状态", "备注说明"]
    REQUIRED_FIELDS = ["工具名称", "工具编号", "借用人员"]
    STATUS_ORDER = ["草稿", "待批准", "已借出", "已归还"]
    ACTION_RULES = {"批准借用": "已借出", "申请延期": "草稿", "确认归还": "已归还"}
    NEGATIVE_ACTIONS = []
