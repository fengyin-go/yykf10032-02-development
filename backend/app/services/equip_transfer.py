"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EquipTransferService(BaseModuleService):
    MODULE = "equip_transfer"
    ENTITY = "调拨单"
    OPERATION_TERM = "确认接收"
    LIST_FIELDS = ["设备编号", "调出部门", "调入部门", "调拨原因", "申请日期", "调拨状态", "接收确认", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "调出部门", "调入部门"]
    STATUS_ORDER = ["草稿", "待接收", "已接收", "已退回"]
    ACTION_RULES = {"确认接收": "已接收", "退回设备": "草稿", "完成调拨": "已接收"}
    NEGATIVE_ACTIONS = []
