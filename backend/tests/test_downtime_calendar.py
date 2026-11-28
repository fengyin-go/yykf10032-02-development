"""停机日历与巡检签到资格测试。

覆盖：只有已确认保养单形成停机段、按设备排列的日历视图、签到/恢复的三种判定、
停机提前与并发、在途签到被变更影响后的接续办理与重新排班。
"""
from __future__ import annotations

import copy
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _reset_store() -> None:
    """重置领域服务实际使用的 store。

    其他测试文件会 importlib.reload 重建 store，导致已注册服务与模块各自持有不同
    实例；这里统一指回同一个 store 并灌回一份干净的 seed 数据。
    """
    import app.seed
    import app.store
    import app.services.base as base
    import app.services.data_flow as data_flow
    import app.services.downtime_calendar as calendar

    shared = base.store
    shared._tables = {
        name: [copy.deepcopy(row) for row in rows]
        for name, rows in app.seed.SEED_ROWS.items()
    }
    app.store.store = shared
    calendar.store = shared
    data_flow.store = shared


def _services():
    from app.services import service_for
    return service_for("maintain_record"), service_for("patrol_task")


class TestDowntimeSegments:
    def test_only_confirmed_maintenance_forms_segment(self):
        _reset_store()
        maintain, _ = _services()
        calendar = maintain.calendar(device="PUMP-0017")
        assert calendar["segment_count"] == 1
        segment = calendar["devices"][0]["segments"][0]
        assert segment["保养单"] == 9
        assert segment["起止"] == "14:00-18:00"

    def test_pending_maintenance_does_not_block(self):
        _reset_store()
        from app.services.downtime_calendar import evaluate_checkin
        # 保养单 10 仍为待确认，同一设备的任务 13:30 不应因它被拦。
        task = {"id": 99, "巡检设备": "PUMP-0017", "任务日期": "2026-11-28", "开始时间": "13:30"}
        assert evaluate_checkin(task)["verdict"] == "可以巡检"

    def test_calendar_groups_by_device_and_lists_start_end(self):
        _reset_store()
        maintain, _ = _services()
        calendar = maintain.calendar()
        devices = {item["设备编号"]: item for item in calendar["devices"]}
        assert "PUMP-0017" in devices
        pump = devices["PUMP-0017"]["segments"][0]
        assert pump["开始时间"] == "14:00"
        assert pump["结束时间"] == "18:00"
        assert pump["设备编号"] == "PUMP-0017"

    def test_expired_maintenance_not_in_calendar(self):
        _reset_store()
        maintain, _ = _services()
        entry, message = maintain.run_action(8, "确认保养")
        assert entry is not None
        assert "停机段" in message
        calendar = maintain.calendar(device="MAIN-0008")
        assert calendar["segment_count"] == 1
        maintain.run_action(8, "标记过期")
        calendar = maintain.calendar(device="MAIN-0008")
        assert calendar["segment_count"] == 0


class TestCheckinCredential:
    def test_allowed_before_planned_downtime(self):
        _reset_store()
        _, patrol = _services()
        credential = patrol.checkin_credential(9)
        assert credential["verdict"] == "可以巡检"
        assert credential["can_checkin"] is True
        assert credential["can_resume"] is False

    def test_blocked_inside_downtime(self):
        _reset_store()
        _, patrol = _services()
        credential = patrol.checkin_credential(10)
        assert credential["verdict"] == "需要重新排班"
        assert credential["can_checkin"] is False

    def test_recheck_right_after_downtime(self):
        _reset_store()
        from app.services.downtime_calendar import evaluate_checkin
        task = {"id": 100, "巡检设备": "PUMP-0017", "任务日期": "2026-11-28", "开始时间": "18:10"}
        assert evaluate_checkin(task)["verdict"] == "等待复查"

    def test_allowed_after_recheck_window(self):
        _reset_store()
        from app.services.downtime_calendar import evaluate_checkin
        task = {"id": 101, "巡检设备": "PUMP-0017", "任务日期": "2026-11-28", "开始时间": "18:40"}
        assert evaluate_checkin(task)["verdict"] == "可以巡检"

    def test_checkin_fails_after_downtime_starts(self):
        _reset_store()
        maintain, patrol = _services()
        entry, _ = patrol.run_action(9, "签到巡检")
        assert entry is not None
        maintain.run_action(9, "确认停机提前", "13:00")
        failed, message = patrol.run_action(10, "签到巡检")
        assert failed is None
        assert "停机段内" in message

    def test_failed_checkin_does_not_create_qualification(self):
        _reset_store()
        maintain, patrol = _services()
        maintain.run_action(9, "确认停机提前", "13:00")
        patrol.run_action(10, "签到巡检")
        credential = patrol.checkin_credential(10)
        assert credential["can_checkin"] is False
        assert credential["can_resume"] is False
        assert credential["checkin"]["result"] == "失败"


class TestAdvanceDowntime:
    def test_advance_updates_segment_and_version(self):
        _reset_store()
        maintain, _ = _services()
        _, message = maintain.run_action(9, "确认停机提前", "13:00")
        assert "14:00" in message and "13:00" in message
        detail = maintain.downtime(9)
        assert detail["开始时间"] == "13:00"
        assert detail["起止"] == "13:00-18:00"
        assert detail["提前生效"] is True
        assert detail["版本"] == 2

    def test_advance_rejected_for_unconfirmed(self):
        _reset_store()
        maintain, _ = _services()
        entry, message = maintain.run_action(10, "确认停机提前", "13:00")
        assert entry is None
        assert "已确认" in message

    def test_advance_cannot_delay_start(self):
        _reset_store()
        maintain, _ = _services()
        entry, message = maintain.run_action(9, "确认停机提前", "15:00")
        assert entry is None
        assert "只能提前" in message
        assert maintain.downtime(9)["开始时间"] == "14:00"

    def test_second_advance_must_be_earlier_than_current(self):
        _reset_store()
        maintain, _ = _services()
        maintain.run_action(9, "确认停机提前", "13:00")
        entry, message = maintain.run_action(9, "确认停机提前", "13:30")
        assert entry is None
        assert "只能提前" in message
        entry, message = maintain.run_action(9, "确认停机提前", "12:30")
        assert entry is not None
        assert maintain.downtime(9)["起止"] == "12:30-18:00"
        assert maintain.downtime(9)["版本"] == 3

    def test_postpone_removes_segment(self):
        _reset_store()
        maintain, _ = _services()
        maintain.run_action(9, "申请延期")
        assert maintain.calendar(device="PUMP-0017")["segment_count"] == 0
        maintain.run_action(9, "确认保养")
        maintain.run_action(9, "标记过期")
        assert maintain.calendar(device="PUMP-0017")["segment_count"] == 0

    def test_advance_keeps_in_flight_qualification(self):
        _reset_store()
        maintain, patrol = _services()
        patrol.run_action(9, "签到巡检")
        _, message = maintain.run_action(9, "确认停机提前", "13:00")
        assert "1 条在途签到受影响" in message
        credential = patrol.checkin_credential(9)
        assert credential["in_flight"] is True
        assert credential["affected"] is True
        assert credential["can_resume"] is True

    def test_resume_after_advance_keeps_task(self):
        _reset_store()
        maintain, patrol = _services()
        patrol.run_action(9, "签到巡检")
        maintain.run_action(9, "确认停机提前", "13:00")
        entry, message = patrol.run_action(9, "恢复巡检")
        assert entry is not None
        assert "接续办理" in message
        assert entry["签到结果"] == "受停机变更影响"

    def test_reschedule_moves_task_out_of_downtime(self):
        _reset_store()
        maintain, patrol = _services()
        maintain.run_action(9, "确认停机提前", "13:00")
        entry, message = patrol.run_action(9, "重新排班", "19:00")
        assert entry is not None
        assert entry["开始时间"] == "19:00"
        assert entry["status"] == "待签到"
        assert patrol.checkin_credential(9)["verdict"] == "可以巡检"

    def test_reschedule_into_downtime_rejected(self):
        _reset_store()
        maintain, patrol = _services()
        maintain.run_action(9, "确认停机提前", "13:00")
        entry, message = patrol.run_action(9, "重新排班", "15:00")
        assert entry is None
        assert "停机段" in message


class TestConcurrentCheckinAndAdvance:
    def test_concurrent_checkin_and_advance_are_consistent(self):
        """13:00 签到与停机提前到 13:00 并发：两种顺序都必须留下明确凭据。"""
        for _ in range(20):
            _reset_store()
            maintain, patrol = _services()
            results: dict[str, object] = {}

            def do_checkin():
                results["checkin"] = patrol.run_action(9, "签到巡检")

            def do_advance():
                results["advance"] = maintain.run_action(9, "确认停机提前", "13:00")

            threads = [threading.Thread(target=do_checkin), threading.Thread(target=do_advance)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            checkin_entry, _ = results["checkin"]
            advance_entry, _ = results["advance"]
            assert advance_entry is not None
            credential = patrol.checkin_credential(9)
            if checkin_entry is not None:
                # 签到先成功：在途签到必须被标记受影响，且仍可接续办理
                assert credential["can_resume"] is True
                assert credential["affected"] is True
            else:
                # 停机先生效：签到被拒绝，不能形成新的签到资格
                assert credential["can_checkin"] is False
                assert credential["can_resume"] is False


class TestSeedScenario:
    def test_pump_17_scenario_seed(self):
        _reset_store()
        maintain, patrol = _services()
        detail = maintain.downtime(9)
        assert detail["设备名称"] == "17号泵"
        assert detail["起止"] == "14:00-18:00"
        task = patrol.get_entry(9)
        assert task["巡检设备"] == "PUMP-0017"
        assert task["开始时间"] == "13:00"
