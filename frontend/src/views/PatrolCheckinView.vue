<template>
  <section class="page" data-testid="checkin-page">
    <header class="page-head">
      <div>
        <h2>巡检签到入口</h2>
        <p class="page-desc">
          签到前先核对停机凭据：只有判定为「可以巡检」才受理签到；停机期间需要重新排班，
          停机刚结束时等待复查。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink to="/patrol_task" class="btn">返回巡检任务</RouterLink>
        <RouterLink to="/downtime-calendar" class="btn">查看停机日历</RouterLink>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="checkin-error">{{ errorMessage }}</p>

    <template v-if="credential">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">任务单</span>
          <strong class="stat-value" data-testid="checkin-task-id">{{ credential.task_id }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">巡检设备</span>
          <strong class="stat-value" data-testid="checkin-device">
            {{ credential.device_name || credential.device }}
          </strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">计划签到时间</span>
          <strong class="stat-value" data-testid="checkin-moment">{{ credential.moment || '—' }}</strong>
        </article>
      </div>

      <p
        class="credential-verdict"
        :class="verdictClass"
        :data-testid="`checkin-verdict-${credential.task_id}`"
      >
        {{ credential.verdict }}
      </p>
      <p class="downtime-note" data-testid="checkin-message">{{ credential.message }}</p>

      <dl class="downtime-detail">
        <div><dt>任务状态</dt><dd data-testid="checkin-task-status">{{ credential.task_status }}</dd></div>
        <div><dt>在途签到</dt><dd data-testid="checkin-in-flight">{{ credential.in_flight ? '有' : '无' }}</dd></div>
        <div><dt>受停机变更影响</dt><dd data-testid="checkin-affected">{{ credential.affected ? '是' : '否' }}</dd></div>
      </dl>

      <h3>该设备的停机段（仅已确认保养单）</h3>
      <table v-if="credential.segments.length" class="data-table">
        <thead>
          <tr><th>保养单</th><th>保养类型</th><th>保养内容</th><th>停机状态</th><th>起止时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="segment in credential.segments" :key="String(segment.保养单)">
            <td>{{ segment.保养单 }}</td>
            <td>{{ segment.保养类型 }}</td>
            <td>{{ segment.保养内容 }}</td>
            <td>{{ segment.状态 }}</td>
            <td>{{ segment.起止 }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="empty-state" data-testid="checkin-no-segment">该设备没有已确认的停机段</p>

      <div class="page-actions checkin-actions">
        <button
          class="btn primary"
          type="button"
          :data-testid="`checkin-submit-${credential.task_id}`"
          :disabled="submitting"
          @click="submitCheckin"
        >
          提交签到
        </button>
        <button
          class="btn"
          type="button"
          :data-testid="`checkin-resume-${credential.task_id}`"
          :disabled="submitting"
          @click="submitResume"
        >
          接续办理
        </button>
        <label class="reschedule-field">
          <span>重新排班到</span>
          <input
            v-model="rescheduleTime"
            :data-testid="`reschedule-time-${credential.task_id}`"
            placeholder="如 19:00"
          />
        </label>
        <button
          class="btn"
          type="button"
          :data-testid="`checkin-reschedule-${credential.task_id}`"
          :disabled="submitting"
          @click="submitReschedule"
        >
          重新排班
        </button>      </div>
      <p v-if="lastMessage" class="downtime-note" data-testid="checkin-last-message">{{ lastMessage }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { loadCheckinCredential, rescheduleTask, resumeCheckin, runAction } from '@/api/backend-service'
import type { CheckinCredential } from '@/api/backend-service'

const route = useRoute()
const credential = ref<CheckinCredential | null>(null)
const errorMessage = ref('')
const lastMessage = ref('')
const rescheduleTime = ref('')
const submitting = ref(false)

const taskId = Number(route.params.id)
const verdictClass = computed(() => {
  const verdict = credential.value?.verdict ?? ''
  if (verdict === '可以巡检' || verdict === '在途签到') return 'verdict-ok'
  if (verdict === '等待复查') return 'verdict-wait'
  return 'verdict-block'
})

async function reload() {
  try {
    credential.value = await loadCheckinCredential(taskId)
  } catch (error) {
    credential.value = null
    errorMessage.value = error instanceof Error ? error.message : '签到停机凭据读取失败'
  }
}

async function finish(promise: Promise<{ ok: boolean; message: string }>) {
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await promise
    lastMessage.value = result.message
    await reload()
    if (!result.ok) throw new Error(result.message)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  } finally {
    submitting.value = false
  }
}

function submitCheckin() {
  void finish(runAction('patrol_task', taskId, '签到巡检'))
}

function submitResume() {
  void finish(resumeCheckin(taskId))
}

function submitReschedule() {
  void finish(rescheduleTask(taskId, rescheduleTime.value.trim()))
}

onMounted(reload)
</script>
