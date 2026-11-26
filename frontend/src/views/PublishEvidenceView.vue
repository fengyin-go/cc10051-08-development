<template>
  <section class="page" data-module="publish-evidence">
    <header class="page-head">
      <div>
        <h2>发布证据视图 · {{ view?.发布批次 ?? publishId }}</h2>
        <p class="page-desc">
          按来源打开发布证据、复核补证并发起血缘排查；证据版 v{{ view?.证据版 ?? '-' }}，下一单号
          {{ view?.下一单号 ?? '-' }}。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" @click="goBack">返回金记录发布</button>
        <button
          class="btn primary"
          data-testid="claim-all"
          type="button"
          :disabled="!view?.汇总?.待排查记录数"
          @click="claim()"
        >
          领用排查（全部可领用）
        </button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="evidence-error">{{ errorMessage }}</p>
    <p v-if="infoMessage" class="info-text" data-testid="evidence-info">{{ infoMessage }}</p>

    <template v-if="view?.ok">
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">待排查记录数</span>
          <strong class="stat-value" data-testid="stat-pending">{{ view.汇总?.待排查记录数 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已领用</span>
          <strong class="stat-value">{{ view.汇总?.已领用 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">待复核补证</span>
          <strong class="stat-value">{{ view.汇总?.待复核补证 }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">已撤回</span>
          <strong class="stat-value">{{ view.汇总?.已撤回 }}</strong>
        </article>
      </div>

      <section v-for="group in view.来源" :key="group.来源系统" class="panel" :data-testid="`source-${group.来源系统}`">
        <h3>
          {{ group.来源系统 }} · 审核结果：{{ group.审核结果 }}
          <span class="panel-note">
            关系 {{ group.关系数 }} 条 / 已领用 {{ group.已领用 }} / 可领用 {{ group.可领用 }}
          </span>
        </h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>来源批次</th>
              <th>合并任务</th>
              <th>金记录</th>
              <th>登记方式</th>
              <th>复核状态</th>
              <th>关系状态</th>
              <th>领用状态</th>
              <th>登记次数</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="rel in group.relations" :key="rel.id" :data-testid="`evidence-${rel.id}`">
              <td>{{ rel.来源批次 }}</td>
              <td>{{ rel.合并任务 }}</td>
              <td>{{ rel.金记录 }}</td>
              <td>{{ rel.登记方式 }}</td>
              <td>{{ rel.复核状态 }}</td>
              <td>
                {{ rel.关系状态 }}
                <span v-if="rel.撤回原因" class="muted">（{{ rel.撤回原因 }}）</span>
              </td>
              <td>
                {{ rel.领用状态 }}
                <span v-if="rel.领用单号" class="muted">（{{ rel.领用单号 }}）</span>
              </td>
              <td>{{ rel.登记次数 }}</td>
              <td class="row-actions">
                <button
                  v-if="rel.复核状态 === '待复核'"
                  class="link"
                  type="button"
                  :data-testid="`review-confirm-${rel.id}`"
                  @click="review(rel, '确认')"
                >
                  复核确认
                </button>
                <button
                  v-if="rel.复核状态 === '待复核'"
                  class="link"
                  type="button"
                  :data-testid="`review-reject-${rel.id}`"
                  @click="review(rel, '驳回')"
                >
                  驳回
                </button>
                <button
                  v-if="rel.关系状态 === '有效'"
                  class="link"
                  type="button"
                  :data-testid="`withdraw-${rel.id}`"
                  @click="openWithdraw(rel)"
                >
                  撤回
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        <div class="panel-actions">
          <button
            class="btn"
            type="button"
            :disabled="!group.可领用"
            :data-testid="`claim-${group.来源系统}`"
            @click="claim(group.来源系统)"
          >
            领用 {{ group.来源系统 }} 路径排查
          </button>
        </div>
      </section>

      <section class="panel">
        <h3>补登源关系</h3>
        <form class="analysis-form" @submit.prevent="register">
          <label>
            <span>来源系统</span>
            <input v-model="registerForm.来源系统" data-testid="register-source" required placeholder="如 CRM / ERP" />
          </label>
          <label>
            <span>来源批次</span>
            <input v-model="registerForm.来源批次" data-testid="register-batch" required placeholder="如 ERP-2026-09-X" />
          </label>
          <label>
            <span>合并任务ID</span>
            <input v-model="registerForm.合并任务ID" data-testid="register-merge" required placeholder="如 4" />
          </label>
          <label>
            <span>金记录</span>
            <input v-model="registerForm.金记录" data-testid="register-golden" placeholder="留空取合并结果" />
          </label>
          <button class="btn primary" data-testid="register-submit" type="submit">补登</button>
        </form>
        <p class="panel-note">补登的源关系需复核确认补证后，才会发出包含新增路径的排查资格；重复送来的同源关系不增加待排查记录数。</p>
      </section>

      <section v-if="lineage?.ok" class="panel" data-testid="lineage-panel">
        <h3>发布血缘 · 实际受理范围概览</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>上游</th>
              <th>下游</th>
              <th>关系状态</th>
              <th>复核状态</th>
              <th>领用状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(edge, index) in lineage.边" :key="index">
              <td>{{ edge.上游 }}</td>
              <td>{{ edge.下游 }}</td>
              <td>
                {{ edge.关系状态 }}
                <span v-if="edge.撤回原因" class="muted">（{{ edge.撤回原因 }}）</span>
              </td>
              <td>{{ edge.复核状态 || '—' }}</td>
              <td>
                {{ edge.领用状态 || '—' }}
                <span v-if="edge.领用单号" class="muted">（{{ edge.领用单号 }}）</span>
              </td>
            </tr>
          </tbody>
        </table>
        <div class="acceptance">
          <div>
            <h4>已受理（实际排查范围）</h4>
            <ul>
              <li v-for="item in lineage.实际受理范围?.已受理" :key="item.单号">
                {{ item.单号 }}（{{ item.状态 }}，证据版 v{{ item.证据版 }}）：{{ item.关系.join('、') }}
              </li>
            </ul>
            <p v-if="!lineage.实际受理范围?.已受理?.length" class="muted">暂无已受理排查单</p>
          </div>
          <div>
            <h4>待领用（含迟到补证，未计入已排查）</h4>
            <ul>
              <li v-for="item in lineage.实际受理范围?.待领用" :key="item">{{ item }}</li>
            </ul>
            <p v-if="!lineage.实际受理范围?.待领用?.length" class="muted">无</p>
          </div>
          <div>
            <h4>待复核补证</h4>
            <ul>
              <li v-for="item in lineage.实际受理范围?.待复核补证" :key="item">{{ item }}</li>
            </ul>
            <p v-if="!lineage.实际受理范围?.待复核补证?.length" class="muted">无</p>
          </div>
          <div>
            <h4>已撤回（不再用于新排查）</h4>
            <ul>
              <li v-for="item in lineage.实际受理范围?.已撤回" :key="item.关系">
                {{ item.关系 }}：{{ item.撤回原因 }}
              </li>
            </ul>
            <p v-if="!lineage.实际受理范围?.已撤回?.length" class="muted">无</p>
          </div>
        </div>
      </section>

      <section class="panel" data-testid="orders-panel">
        <h3>排查单（血缘证据单）</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>单号</th>
              <th>证据版</th>
              <th>状态</th>
              <th>范围关系数</th>
              <th>创建人</th>
              <th>范围冲突</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="order in view.排查单" :key="order.单号" :data-testid="`order-${order.单号}`">
              <td>{{ order.单号 }}</td>
              <td>v{{ order.证据版 }} / 当前 v{{ order.当前证据版 }}</td>
              <td>{{ order.状态 }}</td>
              <td>{{ order.范围关系数 }}</td>
              <td>{{ order.创建人 }}</td>
              <td>
                <span v-if="order.范围冲突" class="error-text">{{ order.冲突说明 }}</span>
                <span v-else>—</span>
              </td>
              <td class="row-actions">
                <button
                  class="link"
                  type="button"
                  :data-testid="`order-detail-${order.单号}`"
                  @click="openOrder(order.id)"
                >
                  查看当时结果
                </button>
                <button
                  v-if="order.状态 !== '已完成'"
                  class="link"
                  type="button"
                  :data-testid="`order-advance-${order.单号}`"
                  @click="advance(order.id)"
                >
                  推进
                </button>
              </td>
            </tr>
            <tr v-if="!view.排查单?.length">
              <td colspan="7" class="empty-state">暂无排查单，可从上方证据关系领用</td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>

    <div v-if="withdrawTarget" class="modal-backdrop" data-testid="withdraw-modal">
      <form class="modal" @submit.prevent="submitWithdraw">
        <h3>撤回证据关系 {{ withdrawTarget.来源系统 }}/{{ withdrawTarget.来源批次 }}</h3>
        <label class="create-field">
          <span>撤回原因（不再用于新排查的说明）</span>
          <input v-model="withdrawReason" data-testid="withdraw-reason" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="withdrawTarget = null">取消</button>
          <button class="btn primary" data-testid="withdraw-submit" type="submit">确认撤回</button>
        </div>
      </form>
    </div>

    <div v-if="orderDetail?.ok" class="modal-backdrop" data-testid="order-modal">
      <div class="modal">
        <h3>排查单 {{ orderDetail.order?.单号 }} · 当时结果（证据版 v{{ orderDetail.order?.证据版 }}）</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>来源系统</th>
              <th>来源批次</th>
              <th>合并任务</th>
              <th>金记录</th>
              <th>当时关系状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="snap in orderDetail.order?.实际范围" :key="snap.证据ID">
              <td>{{ snap.来源系统 }}</td>
              <td>{{ snap.来源批次 }}</td>
              <td>{{ snap.合并任务 }}</td>
              <td>{{ snap.金记录 }}</td>
              <td>{{ snap.关系状态 }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="orderDetail.撤回说明?.length" class="snapshot-block">
          <h4>撤回说明</h4>
          <p v-for="note in orderDetail.撤回说明" :key="note.关系" class="error-text">
            {{ note.关系 }}：{{ note.撤回原因 }}（{{ note.说明 }}）
          </p>
        </div>
        <div v-if="hasLinks" class="snapshot-block">
          <h4>关联信息（来源登记与读取结果）</h4>
          <pre class="snapshot-json">{{ JSON.stringify(orderDetail.order?.关联信息, null, 2) }}</pre>
        </div>
        <div class="page-actions">
          <button class="btn" type="button" @click="orderDetail = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  advanceInvestigation,
  claimPublishEvidence,
  loadInvestigation,
  loadPublishEvidence,
  loadPublishLineage,
  registerPublishEvidence,
  reviewPublishEvidence,
  withdrawPublishEvidence,
} from '@/api/backend-service'
import type {
  EvidenceRelation,
  InvestigationDetail,
  PublishEvidenceView,
  PublishLineageView,
} from '@/api/backend-service'

const props = defineProps<{ publishId: string }>()
const router = useRouter()
const publishId = Number(props.publishId)

const view = ref<PublishEvidenceView | null>(null)
const lineage = ref<PublishLineageView | null>(null)
const orderDetail = ref<InvestigationDetail | null>(null)
const errorMessage = ref('')
const infoMessage = ref('')
const registerForm = ref({ 来源系统: '', 来源批次: '', 合并任务ID: '', 金记录: '' })
const withdrawTarget = ref<EvidenceRelation | null>(null)
const withdrawReason = ref('')

const hasLinks = computed(
  () => Object.keys(orderDetail.value?.order?.关联信息 ?? {}).length > 0,
)

function goBack() {
  void router.push('/golden_publish')
}

async function reload() {
  errorMessage.value = ''
  try {
    const [evidence, graph] = await Promise.all([
      loadPublishEvidence(publishId),
      loadPublishLineage(publishId),
    ])
    view.value = evidence
    lineage.value = graph
    if (!evidence.ok) errorMessage.value = evidence.message ?? '发布证据读取失败'
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发布证据读取失败'
  }
}

async function run(action: () => Promise<{ ok: boolean; message: string }>) {
  errorMessage.value = ''
  infoMessage.value = ''
  try {
    const result = await action()
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    infoMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function claim(sourceSystem?: string) {
  await run(() =>
    claimPublishEvidence(publishId, sourceSystem ? { 来源系统: sourceSystem } : {}),
  )
}

async function review(rel: EvidenceRelation, decision: string) {
  await run(() => reviewPublishEvidence(publishId, rel.id, decision))
}

function openWithdraw(rel: EvidenceRelation) {
  withdrawTarget.value = rel
  withdrawReason.value = ''
}

async function submitWithdraw() {
  const target = withdrawTarget.value
  if (!target) return
  withdrawTarget.value = null
  await run(() => withdrawPublishEvidence(publishId, target.id, withdrawReason.value))
}

async function register() {
  const form = registerForm.value
  await run(() =>
    registerPublishEvidence(publishId, {
      来源系统: form.来源系统.trim(),
      来源批次: form.来源批次.trim(),
      合并任务ID: Number(form.合并任务ID),
      金记录: form.金记录.trim(),
    }),
  )
  registerForm.value = { 来源系统: '', 来源批次: '', 合并任务ID: '', 金记录: '' }
}

async function openOrder(orderId: number) {
  errorMessage.value = ''
  try {
    orderDetail.value = await loadInvestigation(publishId, orderId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '排查单读取失败'
  }
}

async function advance(orderId: number) {
  await run(() => advanceInvestigation(publishId, orderId))
}

onMounted(reload)
</script>
