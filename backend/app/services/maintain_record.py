"""保养记录领域服务：只允许正式确认的保养单形成停机段，并支持停机开始时间提前生效。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.downtime_calendar import (
    ADVANCE_ACTIONS,
    advance_downtime,
    build_calendar,
    downtime_segments_for_device,
    segment_for_record,
)

# 「确认保养」动作一到手，停机段就立即生效；列表里把这些列一起带出，便于核对。
DOWNTIME_FIELDS = ["停机状态", "停机开始时间", "停机版本"]


class MaintainRecordService(BaseModuleService):
    MODULE = "maintain_record"
    ENTITY = "保养单"
    OPERATION_TERM = "确认保养"
    LIST_FIELDS = ["设备编号", "保养类型", "保养内容", "计划日期", "完成日期", "保养人员", "保养状态", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "保养类型", "保养内容"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已过期"]
    ACTION_RULES = {"确认保养": "已确认", "申请延期": "待确认", "标记过期": "已过期"}
    NEGATIVE_ACTIONS = []

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is not None:
            # 新建的保养单默认只是计划停机，未确认前不阻止巡检签到。
            if not entry.get("停机状态"):
                entry["停机状态"] = "计划停机"
            entry.setdefault("停机版本", 1)
            entry.setdefault("停机提前", False)
        return entry, missing

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        if action in ADVANCE_ACTIONS:
            event, message = advance_downtime(entry_id, remark)
            if event is None:
                return None, message
            return self.get_entry(entry_id), message

        entry, message = super().run_action(entry_id, action, remark)
        if entry is None:
            return entry, message
        if action == "确认保养":
            if not entry.get("停机状态"):
                entry["停机状态"] = "计划停机"
            entry.setdefault("停机版本", 1)
            segments = downtime_segments_for_device(entry.get("设备编号"))
            if segments:
                message += f"，已形成停机段 {segments[0]['起止']}，巡检签到将按此核对"
        elif action in ("申请延期", "标记过期"):
            entry["停机状态"] = "计划停机" if action == "申请延期" else "已取消停机"
        return entry, message

    def calendar(self, device: str | None = None, day: str | None = None) -> dict[str, Any]:
        """停机日历视图的数据源，按设备排列并列出起止时间。"""
        return build_calendar(device=device, day=day)

    def downtime(self, entry_id: int) -> dict[str, Any] | None:
        """保养单详情页的停机凭据。"""
        return segment_for_record(entry_id)

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        calendar = build_calendar()
        snapshot["downtime"] = {
            "devices": calendar["device_count"],
            "segments": calendar["segment_count"],
            "total_minutes": calendar["total_minutes"],
        }
        return snapshot
