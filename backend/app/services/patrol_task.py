"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PatrolTaskService(BaseModuleService):
    MODULE = "patrol_task"
    ENTITY = "任务单"
    OPERATION_TERM = "签到巡检"
    LIST_FIELDS = ["关联计划", "巡检设备", "任务日期", "执行人员", "开始时间", "结束时间", "任务状态", "备注说明"]
    REQUIRED_FIELDS = ["关联计划", "巡检设备", "任务日期"]
    STATUS_ORDER = ["草稿", "待签到", "巡检中", "已完成"]
    ACTION_RULES = {"签到巡检": "巡检中", "申请延期": "待签到", "提交结果": "已完成"}
    NEGATIVE_ACTIONS = []
