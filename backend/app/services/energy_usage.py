"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EnergyUsageService(BaseModuleService):
    MODULE = "energy_usage"
    ENTITY = "能耗记录"
    OPERATION_TERM = "签认能耗"
    LIST_FIELDS = ["设备编号", "用电度数", "用气立方", "用水吨数", "统计区间", "记录人员", "同比变化", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "用电度数", "用气立方"]
    STATUS_ORDER = ["草稿", "待签认", "已签认", "已报审"]
    ACTION_RULES = {"签认能耗": "已签认", "申报异常": "待签认", "上报审核": "已报审"}
    NEGATIVE_ACTIONS = []
