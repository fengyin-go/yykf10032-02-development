"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SparePartService(BaseModuleService):
    MODULE = "spare_part"
    ENTITY = "配件"
    OPERATION_TERM = "领用配件"
    LIST_FIELDS = ["配件编号", "配件名称", "适用设备", "现有数量", "安全余量", "存放位置", "最近盘点", "备注说明"]
    REQUIRED_FIELDS = ["配件编号", "配件名称", "适用设备"]
    STATUS_ORDER = ["草稿", "正常", "待补充", "已停用"]
    ACTION_RULES = {"领用配件": "正常", "申请补充": "待补充", "停用配件": "已停用"}
    NEGATIVE_ACTIONS = ["停用配件"]
