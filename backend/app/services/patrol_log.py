"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PatrolLogService(BaseModuleService):
    MODULE = "patrol_log"
    ENTITY = "日志"
    OPERATION_TERM = "签认日志"
    LIST_FIELDS = ["值班日期", "值班人员", "本班事项", "异常处置", "交接事项", "待跟进项", "值班状态", "备注说明"]
    REQUIRED_FIELDS = ["值班日期", "值班人员", "本班事项"]
    STATUS_ORDER = ["草稿", "待签认", "已签认", "已归档"]
    ACTION_RULES = {"签认日志": "已签认", "补充事项": "草稿", "归档日志": "已归档"}
    NEGATIVE_ACTIONS = []
