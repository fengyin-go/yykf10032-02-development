<template>
  <section class="page downtime-page" data-testid="downtime-page">
    <header class="page-head">
      <div>
        <h2>停机日历</h2>
        <p class="page-desc">
          按设备排列已正式确认保养单形成的停机段，巡检班组签到前在此核对停机凭据。
          未确认的保养单不会进入日历。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="downtime-refresh" type="button" @click="reload">
          刷新日历
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">停机设备</span>
        <strong class="stat-value" data-testid="downtime-device-count">{{ calendar.device_count }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">停机段</span>
        <strong class="stat-value" data-testid="downtime-segment-count">{{ calendar.segment_count }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">停机总时长（分钟）</span>
        <strong class="stat-value">{{ calendar.total_minutes }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>设备</span>
        <input v-model="deviceFilter" data-testid="downtime-filter-device" placeholder="按设备编号或名称检索" />
      </label>
      <label class="filter-item">
        <span>日期</span>
        <input v-model="dayFilter" data-testid="downtime-filter-day" placeholder="如 2026-11-28" />
      </label>
      <button class="btn" data-testid="downtime-query" type="submit">查询</button>
      <button class="btn ghost" data-testid="downtime-reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <p v-if="errorMessage" class="error-text" data-testid="downtime-error">{{ errorMessage }}</p>

    <div v-for="device in calendar.devices" :key="device.设备编号" class="downtime-device" :data-testid="`downtime-device-${device.设备编号}`">
      <h3 class="downtime-device-head">
        <span>{{ device.设备名称 || '未登记名称' }}</span>
        <code>{{ device.设备编号 }}</code>
        <span class="flow-badge">{{ device.segments.length }} 段停机</span>
      </h3>
      <table class="data-table">
        <thead>
          <tr>
            <th>保养单</th>
            <th>保养类型</th>
            <th>保养内容</th>
            <th>保养人员</th>
            <th>停机状态</th>
            <th>计划开始</th>
            <th>停机开始</th>
            <th>停机结束</th>
            <th>起止时间</th>
            <th>版本</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="segment in device.segments"
            :key="`${device.设备编号}-${segment.保养单}`"
            :data-testid="`downtime-segment-${device.设备编号}-${segment.保养单}`"
          >
            <td>
              <RouterLink :to="`/maintain_record/${segment.保养单}/detail`" class="link">
                保养单 {{ segment.保养单 }}
              </RouterLink>
            </td>
            <td>{{ segment.保养类型 }}</td>
            <td>{{ segment.保养内容 }}</td>
            <td>{{ segment.保养人员 || '—' }}</td>
            <td>
              <span class="seg-status" :class="{ advanced: segment.提前生效 }">{{ segment.状态 }}</span>
            </td>
            <td>{{ segment.计划开始时间 || '—' }}</td>
            <td>{{ segment.开始时间 || '—' }}</td>
            <td>{{ segment.结束时间 || '—' }}</td>
            <td>{{ segment.起止 }}</td>
            <td>v{{ segment.版本 }}</td>
          </tr>
          <tr v-if="!device.segments.length">
            <td colspan="10" class="empty-state">该设备暂无已确认的停机段</td>
          </tr>
        </tbody>
      </table>
    </div>

    <p v-if="!calendar.devices.length" class="empty-state" data-testid="downtime-empty">
      暂无已确认保养单形成的停机段
    </p>

    <footer class="page-foot">
      <span>生成时间：{{ calendar.generated_at || '—' }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { loadDowntimeCalendar } from '@/api/backend-service'
import type { DowntimeCalendar } from '@/api/backend-service'

const calendar = ref<DowntimeCalendar>({
  generated_at: '',
  device_count: 0,
  segment_count: 0,
  total_minutes: 0,
  devices: [],
})
const deviceFilter = ref('')
const dayFilter = ref('')
const errorMessage = ref('')

async function reload() {
  errorMessage.value = ''
  try {
    calendar.value = await loadDowntimeCalendar({
      device: deviceFilter.value.trim(),
      day: dayFilter.value.trim(),
    })
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '停机日历读取失败'
  }
}

function resetFilters() {
  deviceFilter.value = ''
  dayFilter.value = ''
  void reload()
}

onMounted(reload)
</script>
