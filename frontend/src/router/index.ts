import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import PublishEvidenceView from '@/views/PublishEvidenceView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    {
      path: '/golden_publish/:publishId/evidence',
      name: 'publish-evidence',
      component: PublishEvidenceView,
      props: true,
    },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
