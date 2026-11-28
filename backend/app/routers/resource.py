"""统一资源接口：查询、导出、登记和动作按模块 key 分派到领域服务，含跨模块数据流管理。"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult, RemarkPayload
from app.services import service_for
from app.services.data_flow import DATA_FLOWS

router = APIRouter(prefix="/api", tags=["业务资源"])


def require_service(module: str):
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return service


@router.get("/downtime-calendar", response_model=dict)
def downtime_calendar(
    device: str | None = Query(default=None),
    day: str | None = Query(default=None),
) -> dict[str, Any]:
    """停机日历：按设备排列已确认保养单形成的停机段，列出起止时间。

    必须注册在 ``/{module}`` 之前，否则会被动态模块路径抢先匹配。
    """
    service = require_service("maintain_record")
    return service.calendar(device=device, day=day)


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, total = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, _ = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *service.LIST_FIELDS, "status"])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in service.LIST_FIELDS),
                  item.get("status", "")]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    entry, missing = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message=f"{service.ENTITY}已登记", entry=entry)


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    entry, message = service.run_action(
        entry_id, payload.action.strip(), payload.remark)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


# ======== 停机日历与巡检签到资格 ========

@router.get("/downtime-calendar", response_model=dict)
def downtime_calendar(
    device: str | None = Query(default=None),
    day: str | None = Query(default=None),
) -> dict[str, Any]:
    """停机日历：按设备排列已确认保养单形成的停机段，列出起止时间。"""
    service = require_service("maintain_record")
    return service.calendar(device=device, day=day)


@router.get("/{module}/{entry_id}/downtime", response_model=dict)
def entry_downtime(module: str, entry_id: int) -> dict[str, Any]:
    """保养单的停机凭据：是否已形成停机段、实际生效的起止时间与变更流水。"""
    if module != "maintain_record":
        raise HTTPException(status_code=404, detail=f"{module} 没有停机凭据")
    service = require_service(module)
    segment = service.downtime(entry_id)
    if segment is None:
        raise HTTPException(status_code=404, detail=f"保养单 {entry_id} 不存在或已归档")
    return segment


@router.get("/{module}/{entry_id}/checkin-credential", response_model=dict)
def entry_checkin_credential(module: str, entry_id: int) -> dict[str, Any]:
    """巡检任务签到入口的停机凭据：可以巡检 / 等待复查 / 需要重新排班。"""
    if module != "patrol_task":
        raise HTTPException(status_code=404, detail=f"{module} 没有签到凭据")
    service = require_service(module)
    credential = service.checkin_credential(entry_id)
    if not credential.get("ok"):
        raise HTTPException(status_code=404, detail=credential.get("message", "任务单不存在"))
    return credential


@router.post("/{module}/{entry_id}/resume", response_model=ActionResult)
def entry_resume(module: str, entry_id: int) -> ActionResult:
    """在途签到受停机变更影响时，班组接续办理原任务。"""
    if module != "patrol_task":
        return ActionResult(ok=False, message=f"{module} 不支持接续办理")
    service = require_service(module)
    entry, message = service.run_action(entry_id, "恢复巡检")
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{module}/{entry_id}/reschedule", response_model=ActionResult)
def entry_reschedule(
    module: str, entry_id: int, payload: RemarkPayload | None = None
) -> ActionResult:
    """原任务受停机影响时重新排班：remark 可写新的开始时间，如 19:00。"""
    if module != "patrol_task":
        return ActionResult(ok=False, message=f"{module} 不支持重新排班")
    service = require_service(module)
    entry, message = service.run_action(
        entry_id, "重新排班", payload.remark if payload else None)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


# ======== 跨模块数据流接口 ========

@router.get("/data-flows", response_model=list[dict])
def list_data_flows() -> list[dict[str, Any]]:
    """列出所有跨模块数据流定义。"""
    return [
        {"key": key, "name": flow["name"], "desc": flow["desc"],
         "source": flow["source"], "target": flow["target"]}
        for key, flow in DATA_FLOWS.items()
    ]


@router.get("/data-flows/{flow_key}", response_model=dict)
def get_data_flow(flow_key: str) -> dict[str, Any]:
    """查看单条数据流的详情。"""
    flow = DATA_FLOWS.get(flow_key)
    if flow is None:
        raise HTTPException(status_code=404, detail=f"数据流 {flow_key} 不存在")
    return {"key": flow_key, "name": flow["name"], "desc": flow["desc"],
            "source": flow["source"], "target": flow["target"]}


@router.post("/data-flows/{flow_key}/dry-run", response_model=ActionResult)
def dry_run_data_flow(flow_key: str, payload: dict[str, Any]) -> ActionResult:
    """对指定数据流执行干跑（不修改 store，仅返回理论结果描述）。"""
    flow = DATA_FLOWS.get(flow_key)
    if flow is None:
        return ActionResult(ok=False, message=f"数据流 {flow_key} 不存在")
    return ActionResult(
        ok=True,
        message=f"数据流「{flow['name']}」干跑完成：{flow['desc']}",
        entry={"source_module": flow["source"], "target_module": flow["target"],
               "input_entity_id": payload.get("entry_id")})
