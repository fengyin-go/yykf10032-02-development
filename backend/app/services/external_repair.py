"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ExternalRepairService(BaseModuleService):
    MODULE = "external_repair"
    ENTITY = "委外单"
    OPERATION_TERM = "验收修理"
    LIST_FIELDS = ["委外设备", "故障描述", "委外厂商", "送修日期", "预计取回", "修理报价", "验收结论", "备注说明"]
    REQUIRED_FIELDS = ["委外设备", "故障描述", "委外厂商"]
    STATUS_ORDER = ["草稿", "待验收", "验收通过", "验收不通过"]
    ACTION_RULES = {"验收修理": "验收通过", "退回重修": "草稿", "结算费用": "待验收"}
    NEGATIVE_ACTIONS = []
