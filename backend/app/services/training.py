"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TrainingService(BaseModuleService):
    MODULE = "training"
    ENTITY = "培训记录"
    OPERATION_TERM = "签认培训"
    LIST_FIELDS = ["培训主题", "培训对象", "培训日期", "培训讲师", "参训人员", "考核成绩", "是否合格", "备注说明"]
    REQUIRED_FIELDS = ["培训主题", "培训对象", "培训日期"]
    STATUS_ORDER = ["草稿", "待签认", "已签认", "已归档"]
    ACTION_RULES = {"签认培训": "已签认", "补考安排": "待签认", "归档记录": "已归档"}
    NEGATIVE_ACTIONS = []
