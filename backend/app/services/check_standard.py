"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CheckStandardService(BaseModuleService):
    MODULE = "check_standard"
    ENTITY = "标准单"
    OPERATION_TERM = "确认标准"
    LIST_FIELDS = ["标准名称", "适用设备", "检查项目", "合格指标", "检查频率", "修订日期", "发布状态", "备注说明"]
    REQUIRED_FIELDS = ["标准名称", "适用设备", "检查项目"]
    STATUS_ORDER = ["草稿", "待确认", "已发布", "已废止"]
    ACTION_RULES = {"确认标准": "已发布", "修订标准": "草稿", "废止标准": "已废止"}
    NEGATIVE_ACTIONS = []
