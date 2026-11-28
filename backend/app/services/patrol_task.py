"""巡检任务领域服务：签到/恢复前先核对停机日历，班组据此知道能否巡检。"""
from __future__ import annotations

from typing import Any

from app.store import store
from app.services.base import BaseModuleService
from app.services.downtime_calendar import (
    checkin_credentials,
    attempt_checkin,
    complete_checkin,
    evaluate_checkin,
    reschedule_task,
    resume_checkin,
)

# 面板里给这三种动作保留入口：签到走停机校验，恢复用于接续在途签到，重新排班把任务挪出停机段。
CHECKIN_ACTION = "签到巡检"
RESUME_ACTION = "恢复巡检"
RESCHEDULE_ACTION = "重新排班"


class PatrolTaskService(BaseModuleService):
    MODULE = "patrol_task"
    ENTITY = "任务单"
    OPERATION_TERM = "签到巡检"
    LIST_FIELDS = ["关联计划", "巡检设备", "任务日期", "执行人员", "开始时间", "结束时间", "任务状态", "备注说明"]
    REQUIRED_FIELDS = ["关联计划", "巡检设备", "任务日期"]
    STATUS_ORDER = ["草稿", "待签到", "巡检中", "已完成"]
    ACTION_RULES = {"签到巡检": "巡检中", "申请延期": "待签到", "提交结果": "已完成"}
    NEGATIVE_ACTIONS = []

    def run_action(
        self, entry_id: int, action: str, remark: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        if action == CHECKIN_ACTION:
            return self._check_in(entry_id)
        if action == RESUME_ACTION:
            return self._resume(entry_id)
        if action == RESCHEDULE_ACTION:
            return reschedule_task(entry_id, remark)
        entry, message = super().run_action(entry_id, action, remark)
        if entry is not None and action == "提交结果":
            closed, closed_message = complete_checkin(entry_id)
            if closed is not None:
                message += f"，{closed_message}"
        return entry, message

    def _check_in(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        task = self.get_entry(entry_id)
        if task is None:
            return None, f"任务单 {entry_id} 不存在或已归档"
        if task.get("status") not in ("草稿", "待签到"):
            return None, f"任务单 {entry_id} 当前状态为{task.get('status')}，不能重复签到"
        checkin, message = attempt_checkin(entry_id)
        if checkin is None:
            return None, message
        task["status"] = "巡检中"
        task["pending"] = False
        task["任务状态"] = "执行中"
        task["签到单号"] = checkin.get("checkin_id")
        task["停机凭据"] = message
        task["签到结果"] = "签到成功"
        return task, f"任务单已签到巡检（停机凭据：{message}）"

    def _resume(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        task = self.get_entry(entry_id)
        if task is None:
            return None, f"任务单 {entry_id} 不存在或已归档"
        checkin, message = resume_checkin(entry_id)
        if checkin is None:
            return None, message
        task["任务状态"] = "执行中" if task.get("status") != "已完成" else task.get("任务状态")
        task["签到单号"] = checkin.get("checkin_id")
        task["停机凭据"] = message
        task["签到结果"] = "受停机变更影响" if checkin.get("受影响") else "在途签到"
        return task, message

    def checkin_credential(self, entry_id: int) -> dict[str, Any]:
        """签到入口读取的停机凭据。"""
        return checkin_credentials(entry_id)

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        pending = [
            row for row in store.rows(self.MODULE)
            if row.get("status") in ("草稿", "待签到")
        ]
        snapshot["checkin"] = {
            "pending_tasks": len(pending),
            "credentials": {
                str(row.get("id")): evaluate_checkin(row)["verdict"] for row in pending
            },
        }
        return snapshot
