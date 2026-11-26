import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import ReceiptsView from '@/views/ReceiptsView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 发布对账单走专用工作台，放在动态模块路由之前避免被抢占。
    { path: '/publish_receipt', name: 'publish_receipt', component: ReceiptsView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
