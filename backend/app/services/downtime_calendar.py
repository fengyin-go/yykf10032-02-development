"""停机日历领域服务：把已确认保养单派生为停机段，并据此判定巡检签到资格。

设计要点
--------
* 只有状态为「已确认」的保养单才会形成停机段；草稿、待确认、已过期都不阻止签到。
* 停机段按设备归集，对外同时给出计划时段和实际上生效的时段。保养负责人可以把
  停机开始时间提前，变更写入 ``_downtime_events`` 审计表并递增版本号。
* 巡检签到按任务自身的计划时间（任务日期 + 开始时间）判定，而不是依赖机器当前
  时间，保证同一份数据在不同环境下的判定结果一致。
* 已经形成的在途签到不会因为停机提前生效而被撤销：``_patrol_checkins`` 中状态为
  「在途」的记录会被标记「受影响」，原任务仍可通过「接续办理」继续完成。
* 设备进入实际停机后，任何新的签到申请都会被拒绝；拒绝记录同样保留，便于追溯。
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, time, timedelta
from typing import Any

from app.store import store

# 内部表使用下划线前缀，避免出现在运营概览的业务模块列表里。
CHECKIN_TABLE = "_patrol_checkins"
EVENT_TABLE = "_downtime_events"

# 同一设备的签到与停机变更必须串行，避免并发时互相覆盖。
_LOCK = threading.RLock()

# 巡检任务在停机结束后这么久之内仍需复查，不直接放行。
_RECHECK_GRACE = timedelta(minutes=30)

_TIME_PATTERN = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{1,2})")
_CLOCK_PATTERN = re.compile(r"(\d{1,2})\s*[时点]\s*(\d{1,2})?\s*分?")
_DATE_PATTERN = re.compile(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")

# 保养单上的时间字段允许几种常见写法，按优先级从具体到笼统匹配。
EARLY_START_FIELDS = (
    "停机开始时间", "停机开始", "提前停机到", "提前开始时间", "开始时间", "开始",
)
END_FIELDS = (
    "停机结束时间", "停机结束", "结束时间", "结束",
)
PLAN_START_FIELDS = ("计划开始时间", "计划开始", "保养开始时间")
PLAN_END_FIELDS = ("计划结束时间", "计划结束", "保养结束时间")

CHECKIN_ALLOWED = "可以巡检"
CHECKIN_RECHECK = "等待复查"
CHECKIN_BLOCKED = "需要重新排班"

ADVANCE_ACTIONS = ("确认停机提前", "提前停机", "停机提前")


# ---------------------------------------------------------------------------
# 时间解析与格式化
# ---------------------------------------------------------------------------

def parse_clock(value: Any) -> time | None:
    """从 13:00 / 13时00分 / 13 点 等写法里解析出时间。"""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.time().replace(second=0, microsecond=0)
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    text = str(value).strip()
    match = _TIME_PATTERN.search(text)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour, minute)
    match = _CLOCK_PATTERN.search(text)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour, minute)
    return None


def parse_date(value: Any) -> datetime | None:
    """解析日期；无法识别时返回 None。"""
    if value is None or value == "":
        return None
    text = str(value).strip()
    match = _DATE_PATTERN.search(text)
    if match:
        year, month, day = (int(part) for part in match.groups())
        try:
            return datetime(year, month, day)
        except ValueError:
            return None
    return None


def combine(day: datetime | None, clock: time | None) -> datetime | None:
    if day is None or clock is None:
        return None
    return datetime.combine(day.date(), clock)


def format_time(value: datetime | None) -> str:
    return value.strftime("%H:%M") if value else ""


def format_moment(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else ""


def first_value(entry: dict[str, Any], fields: tuple[str, ...]) -> Any:
    for field in fields:
        value = entry.get(field)
        if value not in (None, ""):
            return value
    return None


# ---------------------------------------------------------------------------
# 保养单 → 停机段
# ---------------------------------------------------------------------------

def _plan_start_datetime(entry: dict[str, Any]) -> datetime | None:
    """保养单的原计划开始时间：计划开始时间字段，或计划日期里带的时间。"""
    plan_day = parse_date(entry.get("计划日期"))
    plan_clock = parse_clock(first_value(entry, PLAN_START_FIELDS)) or parse_clock(
        entry.get("计划日期")
    )
    return combine(plan_day, plan_clock)


def _maintenance_window(entry: dict[str, Any]) -> tuple[datetime | None, datetime | None]:
    """推算保养单实际生效的停机窗口。

    开始时间优先取保养单上显式填写的「停机开始时间 / 提前停机到」，其次取计划开始
    时间；结束时间取结束时间字段，缺省时按计划日期当天 18:00 估算，避免无限期封锁
    设备。计划日期缺少钟点时按 08:00 兜底，仅用于日历展示。
    """
    plan_day = parse_date(entry.get("计划日期"))
    early_clock = parse_clock(first_value(entry, EARLY_START_FIELDS))
    plan_clock = parse_clock(first_value(entry, PLAN_START_FIELDS)) or parse_clock(
        entry.get("计划日期")
    )
    if plan_clock is None and plan_day is not None:
        plan_clock = time(8, 0)

    end_clock = parse_clock(first_value(entry, END_FIELDS))
    if end_clock is None and plan_day is not None:
        end_clock = parse_clock(entry.get("计划结束时间")) or time(18, 0)

    start = combine(plan_day, early_clock or plan_clock)
    end = combine(plan_day, end_clock)
    # 结束不晚于开始说明跨天，顺延一天。
    if start and end and end <= start:
        end = end + timedelta(days=1)
    return start, end


def confirmed_maintenance(device: Any) -> list[dict[str, Any]]:
    """返回某台设备所有已确认的保养单。"""
    device_key = str(device or "").strip().casefold()
    if not device_key:
        return []
    return [
        row for row in store.rows("maintain_record")
        if row.get("status") == "已确认"
        and str(row.get("设备编号", "")).strip().casefold() == device_key
    ]


def downtime_segments_for_device(device: Any) -> list[dict[str, Any]]:
    """按开始时间排列某台设备的停机段（含内部排序字段）。"""
    segments: list[dict[str, Any]] = []
    for record in confirmed_maintenance(device):
        start, end = _maintenance_window(record)
        planned = _plan_start_datetime(record)
        segments.append(
            {
                "设备编号": record.get("设备编号"),
                "保养单": record.get("id"),
                "保养类型": record.get("保养类型"),
                "保养内容": record.get("保养内容"),
                "保养人员": record.get("保养人员"),
                "停机状态": record.get("停机状态") or "计划停机",
                "状态": record.get("停机状态") or "计划停机",
                "计划开始时间": format_time(planned),
                "开始时间": format_time(start),
                "结束时间": format_time(end),
                "起止": f"{format_time(start)}-{format_time(end)}" if start and end else "待定",
                "版本": int(record.get("停机版本", 1) or 1),
                "提前生效": bool(record.get("停机提前")),
                "_start": start,
                "_end": end,
            }
        )
    segments.sort(key=lambda item: (item["_start"] or datetime.max, item["保养单"] or 0))
    return segments


def _visible(segment: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in segment.items() if not key.startswith("_")}


def _device_name(device_key: str) -> str:
    for row in store.rows("equipment"):
        if str(row.get("设备编号", "")).strip().casefold() == device_key.casefold():
            return str(row.get("设备名称", ""))
    return ""


def build_calendar(device: str | None = None, day: str | None = None) -> dict[str, Any]:
    """生成按设备排列的停机日历视图。

    ``device`` 与 ``day`` 只是展示层的筛选条件，不改变签到判定。
    """
    with _LOCK:
        devices: dict[str, dict[str, Any]] = {}
        for record in store.rows("maintain_record"):
            if record.get("status") != "已确认":
                continue
            key = str(record.get("设备编号", "")).strip()
            if not key:
                continue
            devices.setdefault(
                key, {"设备编号": key, "设备名称": _device_name(key), "segments": []}
            )

        for key, bucket in devices.items():
            bucket["segments"] = downtime_segments_for_device(key)

        buckets = sorted(devices.values(), key=lambda item: item["设备编号"])
        if device:
            needle = str(device).strip().casefold()
            buckets = [
                bucket for bucket in buckets
                if needle in bucket["设备编号"].casefold()
                or needle in str(bucket["设备名称"]).casefold()
            ]
        if day:
            wanted = parse_date(day)
            if wanted is not None:
                buckets = [
                    bucket for bucket in buckets
                    if any(
                        seg["_start"] and seg["_end"]
                        and seg["_start"].date() <= wanted.date() <= seg["_end"].date()
                        for seg in bucket["segments"]
                    )
                ]

        total_segments = 0
        total_minutes = 0
        for bucket in buckets:
            for seg in bucket["segments"]:
                total_segments += 1
                if seg["_start"] and seg["_end"]:
                    total_minutes += int((seg["_end"] - seg["_start"]).total_seconds() // 60)

        return {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "device_count": len(buckets),
            "segment_count": total_segments,
            "total_minutes": total_minutes,
            "devices": [
                {
                    "设备编号": bucket["设备编号"],
                    "设备名称": bucket["设备名称"],
                    "segments": [_visible(seg) for seg in bucket["segments"]],
                }
                for bucket in buckets
            ],
        }


def segment_for_record(entry_id: int) -> dict[str, Any] | None:
    """保养单详情页使用的停机段；未确认的单据给出未生效说明。"""
    record = store.find("maintain_record", entry_id)
    if record is None:
        return None
    start, end = _maintenance_window(record)
    planned = _plan_start_datetime(record)
    segment = {
        "设备编号": record.get("设备编号"),
        "设备名称": _device_name(str(record.get("设备编号", ""))),
        "保养单": record.get("id"),
        "保养类型": record.get("保养类型"),
        "保养内容": record.get("保养内容"),
        "保养状态": record.get("保养状态"),
        "记录状态": record.get("status"),
        "停机状态": record.get("停机状态") or "计划停机",
        "计划开始时间": format_time(planned),
        "开始时间": format_time(start),
        "结束时间": format_time(end),
        "起止": f"{format_time(start)}-{format_time(end)}" if start and end else "待定",
        "版本": int(record.get("停机版本", 1) or 1),
        "提前生效": bool(record.get("停机提前")),
        "生效": record.get("status") == "已确认",
        "events": downtime_events(
            str(record.get("设备编号", "")), record_id=entry_id
        ),
    }
    if not segment["生效"]:
        segment["说明"] = "保养单尚未正式确认，不会形成阻止巡检签到的停机段。"
    elif not start:
        segment["说明"] = "保养单已确认，但缺少计划日期或开始时间，暂无法形成停机段。"
    else:
        segment["说明"] = f"已确认保养单，停机段 {segment['起止']} 会阻止该时段的巡检签到。"
    return segment


# ---------------------------------------------------------------------------
# 巡检任务签到资格
# ---------------------------------------------------------------------------

def _task_day(entry: dict[str, Any]) -> datetime | None:
    return parse_date(entry.get("任务日期"))


def _task_start(entry: dict[str, Any]) -> datetime | None:
    return combine(_task_day(entry), parse_clock(entry.get("开始时间")))


def _find_checkin(task_id: Any) -> dict[str, Any] | None:
    for row in store.rows(CHECKIN_TABLE):
        if int(row.get("task_id", 0)) == int(task_id):
            return row
    return None


def _in_flight(task_id: Any) -> dict[str, Any] | None:
    record = _find_checkin(task_id)
    if record and record.get("result") == "在途":
        return record
    return None


def _record_event(*, task_id: Any, device: str, kind: str, detail: str,
                  checkin_id: Any = None, record_id: Any = None) -> dict[str, Any]:
    rows = store.rows(EVENT_TABLE)
    event = {
        "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
        "事务": kind,
        "任务单号": task_id,
        "保养单号": record_id,
        "签到单号": checkin_id,
        "设备编号": device,
        "说明": detail,
        "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    rows.append(event)
    return event


def evaluate_checkin(task: dict[str, Any]) -> dict[str, Any]:
    """判定巡检任务在自身计划时间是否可签到。

    返回 ``verdict``（可以巡检 / 等待复查 / 需要重新排班）、命中的停机段，
    以及给班组看的说明。
    """
    device = str(task.get("巡检设备", "")).strip()
    moment = _task_start(task)
    segments = downtime_segments_for_device(device)

    result: dict[str, Any] = {
        "task_id": task.get("id"),
        "device": device,
        "device_name": _device_name(device),
        "moment": format_moment(moment),
        "verdict": CHECKIN_ALLOWED,
        "segment": None,
        "segments": [_visible(seg) for seg in segments],
        "message": "",
    }

    if moment is None:
        result["verdict"] = CHECKIN_RECHECK
        result["message"] = "任务缺少任务日期或开始时间，暂不能判定停机凭据，请补齐后重试。"
        return result

    blocking = [
        seg for seg in segments
        if seg["_start"] and seg["_end"] and seg["_start"] <= moment < seg["_end"]
    ]
    if blocking:
        seg = blocking[0]
        result["verdict"] = CHECKIN_BLOCKED
        result["segment"] = _visible(seg)
        result["message"] = (
            f"{result['device_name'] or device} 在 {format_moment(seg['_start'])} 至 "
            f"{format_moment(seg['_end'])} 停机保养（保养单 {seg['保养单']}），"
            f"签到时间 {format_moment(moment)} 落在停机段内，需要重新排班。"
        )
        return result

    recheck = [
        seg for seg in segments
        if seg["_end"] and seg["_end"] <= moment < seg["_end"] + _RECHECK_GRACE
    ]
    if recheck:
        seg = recheck[0]
        result["verdict"] = CHECKIN_RECHECK
        result["segment"] = _visible(seg)
        result["message"] = (
            f"{result['device_name'] or device} 的保养单 {seg['保养单']} 于 "
            f"{format_moment(seg['_end'])} 结束，签到时间 {format_moment(moment)} 仍在复查"
            f"窗口内，请等待保养负责人复查后再巡检。"
        )
        return result

    if segments:
        latest = segments[-1]
        result["message"] = (
            f"{result['device_name'] or device} 在 {format_moment(moment)} 没有生效的停机段，"
            f"可以巡检（最近一次停机段 {latest['起止']}）。"
        )
    else:
        result["message"] = f"{result['device_name'] or device} 没有已确认的停机凭据，可以巡检。"
    return result


def checkin_credentials(task_id: int) -> dict[str, Any]:
    """签到入口的停机凭据：当前资格 + 在途签到状态。"""
    task = store.find("patrol_task", task_id)
    if task is None:
        return {"ok": False, "message": f"任务单 {task_id} 不存在或已归档"}
    with _LOCK:
        assessment = evaluate_checkin(task)
        record = _find_checkin(task_id)
        in_flight = bool(record and record.get("result") == "在途")
        status_allows = task.get("status") in ("草稿", "待签到")
        assessment.update(
            {
                "ok": True,
                "in_flight": in_flight,
                "affected": bool(record and record.get("受影响")),
                "can_checkin": (
                    assessment["verdict"] == CHECKIN_ALLOWED
                    and not in_flight
                    and status_allows
                ),
                "can_resume": in_flight,
                # 在途签到受停机影响时，原任务仍可继续排班到停机结束之后。
                "can_reschedule": (
                    assessment["verdict"] != CHECKIN_ALLOWED
                    and task.get("status") != "已完成"
                ),
                "checkin": record,
                "task_status": task.get("status"),
            }
        )
        if not status_allows and not in_flight:
            assessment["message"] = (
                f"任务单 {task_id} 当前状态为{task.get('status')}，不能重复签到。"
                + assessment["message"]
            )
        if in_flight:
            assessment["message"] = (
                f"任务单 {task_id} 已有在途签到，可以接续办理；"
                + ("停机变更已影响这次签到，请按等待复查处理。" if record.get("受影响") else "")
                + assessment["message"]
            )
        elif record and record.get("result") == "失败":
            assessment["can_checkin"] = False
            assessment["message"] = record.get("message") or assessment["message"]
        return assessment


def attempt_checkin(task_id: int) -> tuple[dict[str, Any] | None, str]:
    """班组提交签到：只有判定为「可以巡检」时才建立在途签到。"""
    task = store.find("patrol_task", task_id)
    if task is None:
        return None, f"任务单 {task_id} 不存在或已归档"
    with _LOCK:
        assessment = evaluate_checkin(task)
        rows = store.rows(CHECKIN_TABLE)
        existing = _find_checkin(task_id)

        if existing and existing.get("result") == "在途":
            return existing, "该任务单已有在途签到，可直接接续办理"

        if assessment["verdict"] == CHECKIN_BLOCKED:
            if existing is None:
                existing = {
                    "id": max((int(item.get("id", 0)) for item in rows), default=0) + 1,
                    "task_id": task_id,
                    "device": assessment["device"],
                    "checked_at": assessment["moment"],
                    "result": "失败",
                    "受影响": False,
                    "checkin_id": None,
                    "message": assessment["message"],
                }
                rows.append(existing)
            else:
                existing.update(
                    {"result": "失败", "checkin_id": None, "受影响": False,
                     "message": assessment["message"]}
                )
            existing["applied_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _record_event(task_id=task_id, device=assessment["device"], kind="签到失败",
                          detail=assessment["message"], checkin_id=existing["id"])
            return None, assessment["message"]

        if assessment["verdict"] == CHECKIN_RECHECK:
            if existing is None:
                existing = {
                    "id": max((int(item.get("id", 0)) for item in rows), default=0) + 1,
                    "task_id": task_id,
                    "device": assessment["device"],
                    "checked_at": assessment["moment"],
                    "result": "待复查",
                    "受影响": True,
                    "checkin_id": None,
                    "message": assessment["message"],
                }
                rows.append(existing)
            existing["applied_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _record_event(task_id=task_id, device=assessment["device"], kind="签到待复查",
                          detail=assessment["message"], checkin_id=existing["id"])
            return None, assessment["message"]

        if existing is None:
            existing = {
                "id": max((int(item.get("id", 0)) for item in rows), default=0) + 1,
                "task_id": task_id,
                "device": assessment["device"],
                "checked_at": assessment["moment"],
                "result": "在途",
                "受影响": False,
                "checkin_id": None,
                "message": "",
            }
            rows.append(existing)
        existing.update(
            {
                "device": assessment["device"],
                "checked_at": assessment["moment"],
                "result": "在途",
                "受影响": False,
                "checkin_id": existing.get("checkin_id") or f"CHK-{existing['id']:04d}",
                "message": assessment["message"],
                "applied_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        _record_event(task_id=task_id, device=assessment["device"], kind="签到成功",
                      detail=assessment["message"], checkin_id=existing["id"])
        return existing, assessment["message"]


def resume_checkin(task_id: int) -> tuple[dict[str, Any] | None, str]:
    """班组接续办理在途签到，返回最新的停机凭据。"""
    task = store.find("patrol_task", task_id)
    if task is None:
        return None, f"任务单 {task_id} 不存在或已归档"
    with _LOCK:
        record = _in_flight(task_id)
        if record is None:
            return None, "该任务单没有在途签到，无法接续办理"
        assessment = evaluate_checkin(task)
        record["checkin_id"] = record.get("checkin_id") or f"CHK-{record['id']:04d}"
        record["resumed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if assessment["verdict"] == CHECKIN_BLOCKED:
            record["受影响"] = True
            message = (
                f"原任务仍可接续办理，但停机段已经生效：{assessment['message']}"
                f" 班组可先完成停机前现场确认，停机期间按等待复查处理。"
            )
        elif assessment["verdict"] == CHECKIN_RECHECK:
            record["受影响"] = True
            message = f"原任务可接续办理，请等待复查：{assessment['message']}"
        else:
            record["受影响"] = False
            message = f"原任务可接续办理，当前停机凭据允许巡检：{assessment['message']}"
        record["message"] = message
        _record_event(task_id=task_id, device=assessment["device"], kind="接续办理",
                      detail=message, checkin_id=record["id"])
        return record, message


def complete_checkin(task_id: int) -> tuple[dict[str, Any] | None, str]:
    """任务提交结果后关闭在途签到。"""
    with _LOCK:
        record = _in_flight(task_id)
        if record is None:
            return None, "该任务单没有在途签到可完成"
        record["result"] = "已完成"
        record["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _record_event(task_id=task_id, device=record.get("device", ""), kind="签到完成",
                      detail="巡检结果已提交，签到关闭", checkin_id=record["id"])
        return record, "在途签到已关闭"


def reschedule_task(task_id: int, start_value: Any = None,
                    end_value: Any = None) -> tuple[dict[str, Any] | None, str]:
    """原任务在停机期间重新排班：把任务挪到停机结束之后，仍由原班组办理。

    不传 ``start_value`` 时自动排到该设备停机段结束后的第一个整点；没有任何停机段
    时保持原时间不变，只把任务恢复为待签到。
    """
    task = store.find("patrol_task", task_id)
    if task is None:
        return None, f"任务单 {task_id} 不存在或已归档"
    if task.get("status") == "已完成":
        return None, f"任务单 {task_id} 已完成，不能再重新排班"
    with _LOCK:
        device = str(task.get("巡检设备", ""))
        segments = downtime_segments_for_device(device)
        start_clock = parse_clock(start_value)
        end_clock = parse_clock(end_value)
        if start_value not in (None, "") and start_clock is None:
            return None, f"无法识别重新排班的开始时间：{start_value}"

        segment = next(
            (seg for seg in segments if seg["_start"] and seg["_end"]
             and seg["_start"] <= (_task_start(task) or seg["_start"]) < seg["_end"]),
            None,
        )
        if start_clock is None:
            if segment is not None:
                start_clock = (segment["_end"] + timedelta(hours=1)).time()
            else:
                start_clock = parse_clock(task.get("开始时间")) or time(9, 0)
        if end_clock is None:
            end_clock = parse_clock(task.get("结束时间")) or (
                (datetime.combine(datetime.today(), start_clock) + timedelta(hours=1)).time()
            )

        task_day = _task_day(task)
        new_start = combine(task_day, start_clock)
        if new_start and segment is not None and segment["_end"] > new_start:
            return None, (
                f"重新排班的时间 {format_time(new_start)} 仍在停机段 {segment['起止']} 内，"
                f"请排到 {format_time(segment['_end'])} 之后"
            )

        task["开始时间"] = format_time(new_start)
        task["结束时间"] = format_time(combine(task_day, end_clock))
        task["任务状态"] = "待签到"
        task["status"] = "待签到"
        task["pending"] = True
        remark = str(task.get("备注说明", "")).strip()
        task["备注说明"] = (
            f"{remark}；已重新排班到 {format_time(new_start)}".strip("；")
        )

        record = _find_checkin(task_id)
        previous_result = record.get("result") if record else None
        if record is not None and record.get("result") != "已完成":
            record["result"] = "已重新排班"
            record["受影响"] = False
            record["message"] = f"原任务已重新排班到 {format_time(new_start)}"
        _record_event(
            task_id=task_id,
            device=device,
            kind="重新排班",
            detail=(
                f"任务单 {task_id} 从 {record.get('checked_at') if record else '原时间'} "
                f"重新排班到 {format_time(new_start)}（原签到结果 {previous_result or '无'}）"
            ),
            checkin_id=record.get("id") if record else None,
        )
        return task, f"任务单已重新排班到 {format_time(new_start)}，仍由原班组办理"


# ---------------------------------------------------------------------------
# 保养负责人：把停机开始时间提前
# ---------------------------------------------------------------------------

def advance_downtime(entry_id: int, to_value: Any = None) -> tuple[dict[str, Any] | None, str]:
    """保养负责人确认停机提前生效。

    ``to_value`` 缺省时读取保养单上已填写的提前停机时间；都为空则按原计划开始时间
    提前一小时处理。时间无法识别时直接拒绝，不猜。
    """
    record = store.find("maintain_record", entry_id)
    if record is None:
        return None, f"保养单 {entry_id} 不存在或已归档"
    if record.get("status") != "已确认":
        return None, "只有已确认的保养单才能形成停机段，当前保养单尚未确认"
    with _LOCK:
        plan_start, _plan_end = _maintenance_window(record)
        target = parse_clock(to_value)
        if target is None and to_value not in (None, ""):
            return None, f"无法识别提前后的停机开始时间：{to_value}"
        if target is None:
            if record.get("停机提前"):
                return None, "保养单已经提前生效，请填写新的停机开始时间（如 13:00）"
            if plan_start is None:
                return None, "保养单缺少计划日期，无法推算停机开始时间"
            target = plan_start.time() - timedelta(hours=1)
        if target is None:
            return None, "保养单缺少计划日期，无法推算停机开始时间"

        plan_day = parse_date(record.get("计划日期"))
        moment = combine(plan_day, target)
        if plan_start is not None and moment is not None and moment >= plan_start:
            return None, (
                f"停机开始时间只能提前，不能延后：当前为 {format_time(plan_start)}，"
                f"请填写更早的时间"
            )
        previous = format_time(plan_start) if plan_start else "未登记"
        record["停机开始时间"] = format_time(moment)
        record["停机状态"] = "提前停机"
        record["停机提前"] = True
        record["停机版本"] = int(record.get("停机版本", 1) or 1) + 1
        remark = str(record.get("备注说明", "")).strip()
        record["备注说明"] = (
            f"{remark}；停机开始时间由 {previous} 提前到 {format_time(moment)}".strip("；")
        )

        event = _record_event(
            task_id=None,
            device=str(record.get("设备编号", "")),
            kind="停机提前",
            detail=f"保养单 {entry_id} 停机开始 {previous} → {format_time(moment)}",
            record_id=entry_id,
        )
        affected = _mark_affected_checkins(str(record.get("设备编号", "")))
        message = f"保养单 {entry_id} 停机开始时间已由 {previous} 提前到 {format_time(moment)}"
        if affected:
            message += f"，{len(affected)} 条在途签到受影响，原任务仍可接续办理"
        return event, message


def _mark_affected_checkins(device: str) -> list[dict[str, Any]]:
    """把落在新停机段内的在途签到标记为受影响，但不撤销签到资格。"""
    affected: list[dict[str, Any]] = []
    device_key = device.strip().casefold()
    for record in store.rows(CHECKIN_TABLE):
        if record.get("result") != "在途":
            continue
        if str(record.get("device", "")).strip().casefold() != device_key:
            continue
        task = store.find("patrol_task", int(record.get("task_id", 0) or 0))
        if task is None:
            continue
        assessment = evaluate_checkin(task)
        if assessment["verdict"] in (CHECKIN_BLOCKED, CHECKIN_RECHECK):
            record["受影响"] = True
            record["message"] = f"停机变更影响了这次签到：{assessment['message']}"
            affected.append(record)
    return affected


def downtime_events(
    device: str | None = None, record_id: int | None = None
) -> list[dict[str, Any]]:
    """停机变更审计流水，按时间倒序；可按设备或保养单过滤。"""
    rows = list(store.rows(EVENT_TABLE))
    if device:
        needle = str(device).strip().casefold()
        rows = [row for row in rows if needle in str(row.get("设备编号", "")).casefold()]
    if record_id is not None:
        rows = [row for row in rows if row.get("保养单号") == record_id]
    return list(reversed(rows))
