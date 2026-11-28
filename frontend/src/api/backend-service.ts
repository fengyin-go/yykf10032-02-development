import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  remark?: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, remark }),
  })
  return await response.json()
}

export type DowntimeSegment = {
  设备编号: string
  保养单: number
  保养类型: string
  保养内容: string
  保养人员: string
  状态: string
  计划开始时间: string
  开始时间: string
  结束时间: string
  起止: string
  版本: number
  提前生效: boolean
}

export type DowntimeCalendar = {
  generated_at: string
  device_count: number
  segment_count: number
  total_minutes: number
  devices: { 设备编号: string; 设备名称: string; segments: DowntimeSegment[] }[]
}

export async function loadDowntimeCalendar(
  filters: { device?: string; day?: string } = {},
): Promise<DowntimeCalendar> {
  const query = new URLSearchParams(
    Object.entries(filters).filter(([, value]) => value) as [string, string][],
  ).toString()
  const response = await request(`/api/downtime-calendar?${query}`)
  if (!response.ok) throw new Error('停机日历读取失败')
  return await response.json()
}

export type MaintainDowntime = {
  设备编号: string
  设备名称: string
  保养单: number
  保养类型: string
  保养内容: string
  保养状态: string
  记录状态: string
  停机状态: string
  计划开始时间: string
  开始时间: string
  结束时间: string
  起止: string
  版本: number
  提前生效: boolean
  生效: boolean
  说明: string
  events: { id: number; 事务: string; 说明: string; 时间: string }[]
}

export async function loadMaintainDowntime(id: number): Promise<MaintainDowntime> {
  const response = await request(`/api/maintain_record/${id}/downtime`)
  if (!response.ok) throw new Error('停机凭据读取失败')
  return await response.json()
}

export type CheckinCredential = {
  ok: boolean
  task_id: number
  device: string
  device_name: string
  moment: string
  verdict: string
  message: string
  in_flight: boolean
  affected: boolean
  can_checkin: boolean
  can_resume: boolean
  task_status: string
  segments: DowntimeSegment[]
}

export async function loadCheckinCredential(taskId: number): Promise<CheckinCredential> {
  const response = await request(`/api/patrol_task/${taskId}/checkin-credential`)
  if (!response.ok) throw new Error('签到停机凭据读取失败')
  return await response.json()
}

export async function resumeCheckin(taskId: number): Promise<ActionResult> {
  const response = await request(`/api/patrol_task/${taskId}/resume`, { method: 'POST' })
  return await response.json()
}

export async function rescheduleTask(taskId: number, start?: string): Promise<ActionResult> {
  const response = await request(`/api/patrol_task/${taskId}/reschedule`, {
    method: 'POST',
    body: JSON.stringify({ remark: start }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
