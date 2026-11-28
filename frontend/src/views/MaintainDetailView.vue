<template>
  <section class="page" data-testid="maintain-detail-page">
    <header class="page-head">
      <div>
        <h2>保养详情 · 停机凭据</h2>
        <p class="page-desc">
          已确认的保养单会形成停机段；停机开始时间可提前，提前后的时段以本页为准。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink to="/maintain_record" class="btn">返回保养记录</RouterLink>
        <RouterLink to="/downtime-calendar" class="btn">查看停机日历</RouterLink>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="maintain-detail-error">{{ errorMessage }}</p>

    <template v-if="detail">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">设备</span>
          <strong class="stat-value">{{ detail.设备名称 || detail.设备编号 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">停机段</span>
          <strong class="stat-value" data-testid="maintain-detail-range">{{ detail.起止 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">是否形成停机段</span>
          <strong class="stat-value" data-testid="maintain-detail-effective">
            {{ detail.生效 ? '已生效' : '未生效' }}
          </strong>
        </article>
      </div>

      <dl class="downtime-detail">
        <div><dt>保养单</dt><dd data-testid="maintain-detail-id">{{ detail.保养单 }}</dd></div>
        <div><dt>保养类型</dt><dd>{{ detail.保养类型 }}</dd></div>
        <div><dt>保养内容</dt><dd>{{ detail.保养内容 || '—' }}</dd></div>
        <div><dt>保养单状态</dt><dd data-testid="maintain-detail-record-status">{{ detail.记录状态 }}</dd></div>
        <div><dt>停机状态</dt><dd data-testid="maintain-detail-status">{{ detail.停机状态 }}</dd></div>
        <div><dt>计划开始</dt><dd>{{ detail.计划开始时间 || '—' }}</dd></div>
        <div><dt>停机开始（提前后）</dt><dd data-testid="maintain-detail-start">{{ detail.开始时间 || '—' }}</dd></div>
        <div><dt>停机结束</dt><dd data-testid="maintain-detail-end">{{ detail.结束时间 || '—' }}</dd></div>
        <div>
          <dt>版本</dt>
          <dd data-testid="maintain-detail-version">
            v{{ detail.版本 }}{{ detail.提前生效 ? '（已提前生效）' : '' }}
          </dd>
        </div>
      </dl>

      <p class="downtime-note" data-testid="maintain-detail-note">{{ detail.说明 }}</p>

      <form class="advance-form" @submit.prevent="submitAdvance">
        <label>
          <span>停机提前到</span>
          <input
            v-model="advanceTime"
            :data-testid="`advance-time-${detail.保养单}`"
            placeholder="如 13:00"
          />
        </label>
        <button
          class="btn primary"
          type="submit"
          :data-testid="`advance-submit-${detail.保养单}`"
          :disabled="detail.记录状态 !== '已确认' || submitting"
        >
          {{ submitting ? '提交中…' : '确认停机提前' }}
        </button>
        <span v-if="detail.记录状态 !== '已确认'" class="downtime-note">
          只有已确认的保养单才能确认停机提前
        </span>
      </form>

      <h3>停机变更流水</h3>
      <ul v-if="detail.events.length" class="flow-list" data-testid="maintain-detail-events">
        <li v-for="event in detail.events" :key="event.id" class="flow-item">
          <span class="flow-direction">{{ event.事务 }}</span>
          <span class="flow-desc">{{ event.时间 }} · {{ event.说明 }}</span>
        </li>
      </ul>
      <p v-else class="empty-state" data-testid="maintain-detail-no-events">暂无停机变更记录</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { loadMaintainDowntime, runAction } from '@/api/backend-service'
import type { MaintainDowntime } from '@/api/backend-service'

const route = useRoute()
const detail = ref<MaintainDowntime | null>(null)
const advanceTime = ref('')
const submitting = ref(false)
const errorMessage = ref('')

const entryId = Number(route.params.id)

async function reload() {
  try {
    detail.value = await loadMaintainDowntime(entryId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '停机凭据读取失败'
  }
}

async function submitAdvance() {
  if (!detail.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await runAction('maintain_record', entryId, '确认停机提前', advanceTime.value.trim())
    if (!result.ok) throw new Error(result.message)
    advanceTime.value = ''
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '确认停机提前失败'
  } finally {
    submitting.value = false
  }
}

onMounted(reload)
</script>
