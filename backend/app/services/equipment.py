"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EquipmentService(BaseModuleService):
    MODULE = "equipment"
    ENTITY = "设备"
    OPERATION_TERM = "确认台账"
    LIST_FIELDS = ["设备编号", "设备名称", "规格型号", "安装位置", "所属部门", "投用日期", "设备状态", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "设备名称", "规格型号"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已报废"]
    ACTION_RULES = {"确认台账": "已确认", "更新信息": "已确认", "报废设备": "已报废"}
    NEGATIVE_ACTIONS = []
