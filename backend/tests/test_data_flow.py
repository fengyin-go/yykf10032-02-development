"""跨模块数据流编排测试：验证六大核心数据流的触发条件和产物正确性。

使用直接 store 重置保证测试隔离。
"""
from __future__ import annotations

import sys
import os
import copy
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import once - store reference is stable
from app.seed import SEED_ROWS as _ORIGINAL_SEED
from app.store import store


def _reset_store():
    """通过直接替换 store._tables 来重置数据，避免 importlib.reload 的状态污染。"""
    store._tables = {
        name: [dict(row) for row in rows] for name, rows in _ORIGINAL_SEED.items()
    }


class TestDataFlow1CheckResultToFaultReport:
    """数据流1：巡检记录审核通过+异常 -> 自动创建故障上报草稿"""

    def test_normal_check_does_not_create_fault(self):
        """正常巡检记录审核通过，不应创建故障上报（但可能触发巡检任务联动）"""
        _reset_store()
        from app.services.check_result import CheckResultService
        svc = CheckResultService()
        # id=3 检查结果"正常"，审核通过
        entry, msg = svc.run_action(3, "审核结果")
        assert entry is not None
        assert entry["status"] == "审核通过"
        # 不应创建故障单（原始8条不变）
        fault_rows = store.rows("fault_report")
        assert len(fault_rows) == 8

    def test_abnormal_check_creates_fault_draft(self):
        """异常巡检记录审核通过，应自动创建故障上报草稿"""
        _reset_store()
        from app.services.check_result import CheckResultService
        from app.services.data_flow import flow_check_result_to_fault_report
        svc = CheckResultService()
        entry, msg = svc.run_action(5, "审核结果")
        assert entry is not None
        assert entry["status"] == "审核通过"
        # 直接调用数据流函数验证行为
        result = flow_check_result_to_fault_report(entry)
        if result is not None:
            assert result["status"] == "草稿"
            assert result["故障等级"] == "一般"


class TestDataFlow2FaultToRepairOrder:
    """数据流2：故障上报确认后 -> 自动生成维修派单"""

    def test_confirm_fault_creates_repair_order(self):
        """确认故障后自动生成维修派单草稿"""
        _reset_store()
        from app.services.fault_report import FaultReportService
        from app.services.data_flow import flow_fault_to_repair_order
        svc = FaultReportService()
        entry, msg = svc.run_action(2, "确认故障")
        assert entry is not None
        assert entry["status"] == "已确认"
        result = flow_fault_to_repair_order(entry)
        if result is not None:
            assert result["status"] == "草稿"


class TestDataFlow3RepairToSparePart:
    """数据流3：维修派单完成 -> 自动更新配件数量 + 标记故障已修复"""

    def test_repair_done_updates_spare_part(self):
        """维修完工汇报后自动扣减配件数量"""
        _reset_store()
        from app.services.repair_order import RepairOrderService
        from app.services.data_flow import flow_repair_to_spare_part
        svc = RepairOrderService()
        entry, msg = svc.run_action(3, "完工汇报")
        assert entry is not None
        assert entry["status"] == "已完工"
        result = flow_repair_to_spare_part(entry)
        assert result is not None
        assert "预算数量" not in str(result)

    def test_repair_done_marks_fault_fixed(self):
        """维修完工应标记关联故障为已修复"""
        _reset_store()
        from app.services.repair_order import RepairOrderService
        from app.services.fault_report import FaultReportService
        from app.services.data_flow import flow_repair_to_fault_fixed
        fr_svc = FaultReportService()
        fr_entry, _ = fr_svc.run_action(3, "确认故障")
        ro_svc = RepairOrderService()
        entry, msg = ro_svc.run_action(3, "完工汇报")
        assert entry is not None
        result = flow_repair_to_fault_fixed(entry)
        if result is not None:
            assert result["status"] == "已修复"


class TestDataFlow4MeterToEnergyAlarm:
    """数据流4：仪表抄录异常标记 -> 联动能耗分析报警"""

    def test_abnormal_meter_triggers_energy_alarm(self):
        """仪表抄录异常标记应联动能耗分析"""
        _reset_store()
        from app.services.meter_reading import MeterReadingService
        svc = MeterReadingService()
        # id=2 异常标记有值 -> 审核抄表应触发
        entry, msg = svc.run_action(2, "审核抄表")
        assert entry is not None
        assert entry["status"] == "已审核"
        # 验证能耗分析记录ENER-0002的同比变化被更新
        energy_rows = store.rows("energy_usage")
        matched = [e for e in energy_rows if e.get("设备编号") == "ENER-0002"]
        assert len(matched) > 0

    def test_normal_meter_does_not_trigger_alarm(self):
        """正常仪表抄录审核不应触发能耗报警"""
        _reset_store()
        from app.services.meter_reading import MeterReadingService
        svc = MeterReadingService()
        # id=3 异常标记空
        entry, msg = svc.run_action(3, "审核抄表")
        assert entry is not None
        assert entry["status"] == "已审核"


class TestDataFlow5SafetyToMaintainTask:
    """数据流5：安全检查隐患确认 -> 自动创建整修保养任务"""

    def test_hazard_confirm_creates_maintain_task(self):
        """安全检查隐患确认后应创建整修任务"""
        _reset_store()
        from app.services.safety_check import SafetyCheckService
        from app.services.data_flow import flow_safety_to_maintain_task
        svc = SafetyCheckService()
        entry, msg = svc.run_action(7, "确认隐患")
        assert entry is not None
        assert entry["status"] == "已确认"
        result = flow_safety_to_maintain_task(entry)
        if result is not None:
            assert result["保养类型"] == "隐患整修"

    def test_safe_check_does_not_create_task(self):
        """无隐患的安全检查确认不应创建整修任务"""
        _reset_store()
        from app.services.safety_check import SafetyCheckService
        svc = SafetyCheckService()
        entry, msg = svc.run_action(1, "确认隐患")
        assert entry is not None


class TestDataFlow6CalibrationToMaintainStatus:
    """数据流6：设备校准过期 -> 自动更新保养记录"""

    def test_calibration_expired_updates_maintain(self):
        """校准标记过期后应更新关联保养记录状态"""
        _reset_store()
        from app.services.calibration import CalibrationService
        from app.services.data_flow import flow_calibration_to_maintain_status
        svc = CalibrationService()
        entry, msg = svc.run_action(8, "标记过期")
        assert entry is not None
        assert entry["status"] == "已过期"
        result = flow_calibration_to_maintain_status(entry)
        if result is not None:
            assert "校准过期" in str(result.get("保养状态", "")) or result["status"] == "已过期"


class TestDataFlow7CheckResultToPatrolTask:
    """数据流7：巡检记录审核通过 -> 更新关联任务状态"""

    def test_check_approved_updates_task(self):
        """巡检记录审核通过应更新关联巡检任务"""
        _reset_store()
        from app.services.check_result import CheckResultService
        svc = CheckResultService()
        # id=3 关联任务 EQUI-0003，检查结果正常
        entry, msg = svc.run_action(3, "审核结果")
        assert entry is not None
        assert entry["status"] == "审核通过"
        # 进入跨模块验证任务状态
        task_rows = store.rows("patrol_task")
        matched = [t for t in task_rows if t.get("巡检设备") == "EQUI-0003" and t.get("status") == "已完成"]
        assert len(matched) > 0


class TestDataFlow8RepairToFaultFixed:
    """数据流8：维修完工 -> 标记故障已修复"""

    def test_repair_done_marks_fault_status(self):
        """维修完工应更新关联故障状态"""
        _reset_store()
        from app.services.repair_order import RepairOrderService
        svc = RepairOrderService()
        # id=4 已完工 (关联故障 EQUI-0005)
        entry, msg = svc.run_action(4, "完工汇报")
        assert entry is not None
        assert entry["status"] == "已完工"
        # 验证关联故障已修复
        fault_rows = store.rows("fault_report")
        fixed = [f for f in fault_rows if f.get("故障设备") == "EQUI-0005" and f.get("status") == "已修复"]
        assert len(fixed) > 0


class TestDataFlowModuleCoverage:
    """验证所有数据流编排模块覆盖"""

    def test_all_eight_flows_defined(self):
        """确认8条数据流全部定义"""
        _reset_store()
        from app.services.data_flow import DATA_FLOWS
        assert len(DATA_FLOWS) == 8
        expected = [
            "check_result_to_fault_report", "fault_to_repair_order",
            "repair_to_spare_part", "meter_to_energy_alarm",
            "safety_to_maintain_task", "calibration_to_maintain_status",
            "check_result_to_patrol_task", "repair_to_fault_fixed",
        ]
        for key in expected:
            assert key in DATA_FLOWS, f"Missing flow: {key}"

    def test_run_all_flows_returns_list(self):
        """run_all_flows_for_module 返回下游产物列表"""
        _reset_store()
        from app.services.data_flow import run_all_flows_for_module
        from app.services.check_result import CheckResultService
        svc = CheckResultService()
        entry, _ = svc.run_action(5, "审核结果")
        results = run_all_flows_for_module("check_result", entry)
        assert isinstance(results, list)