import { createRouter, createWebHistory } from 'vue-router'

import DowntimeCalendarView from '@/views/DowntimeCalendarView.vue'
import MaintainDetailView from '@/views/MaintainDetailView.vue'
import Overview from '@/views/Overview.vue'
import PatrolCheckinView from '@/views/PatrolCheckinView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/downtime-calendar', name: 'downtime-calendar', component: DowntimeCalendarView },
    { path: '/maintain_record/:id/detail', name: 'maintain-detail', component: MaintainDetailView },
    { path: '/patrol_task/:id/checkin', name: 'patrol-checkin', component: PatrolCheckinView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
