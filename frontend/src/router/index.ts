import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import CloseoutBoard from '@/views/CloseoutBoard.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/closeout', name: 'closeout', component: CloseoutBoard },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
