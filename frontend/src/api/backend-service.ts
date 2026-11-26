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
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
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

// ---- 发布证据与血缘排查 ----

export type EvidenceRelation = {
  id: number
  来源系统: string
  来源批次: string
  合并任务ID: number
  合并任务: string
  金记录: string
  登记方式: string
  复核状态: string
  关系状态: string
  撤回原因: string
  领用状态: string
  领用单号: string
  登记次数: number
  登记时间: string
}

export type EvidenceSourceGroup = {
  来源系统: string
  审核结果: string
  关系数: number
  已领用: number
  可领用: number
  待复核: number
  relations: EvidenceRelation[]
}

export type InvestigationSummary = {
  id: number
  单号: string
  证据版: number
  当前证据版: number
  状态: string
  范围关系数: number
  创建人: string
  创建时间: string
  范围冲突: boolean
  冲突说明: string
  未覆盖关系: { 关系: string; 领用状态: string; 领用单号: string }[]
}

export type PublishEvidenceView = {
  ok: boolean
  message?: string
  发布批次ID?: number
  发布批次?: string
  实体编码?: string
  批次状态?: string
  版本标识?: string
  证据版?: number
  下一单号?: string
  来源?: EvidenceSourceGroup[]
  汇总?: Record<string, number>
  排查单?: InvestigationSummary[]
}

export type PublishLineageView = {
  ok: boolean
  message?: string
  发布批次?: string
  证据版?: number
  节点?: { id: string; 类型: string }[]
  边?: {
    上游: string
    下游: string
    关系状态: string
    复核状态: string
    领用状态: string
    领用单号: string
    撤回原因: string
  }[]
  登记血缘边?: { 血缘边标识: string; 上游节点: string; 下游节点: string; status: string }[]
  实际受理范围?: {
    已受理: { 单号: string; 状态: string; 证据版: number; 关系: string[] }[]
    待领用: string[]
    待复核补证: string[]
    已撤回: { 关系: string; 撤回原因: string }[]
  }
  血缘证据单预览?: { 下一单号: string; 可领用关系数: number; 可领用关系: string[] }
}

export type InvestigationDetail = {
  ok: boolean
  message?: string
  order?: {
    id: number
    单号: string
    发布批次: string
    证据版: number
    实际范围: {
      证据ID: number
      来源系统: string
      来源批次: string
      合并任务: string
      金记录: string
      关系状态: string
      复核状态: string
      快照时间: string
    }[]
    状态: string
    创建人: string
    创建时间: string
    关联信息: Record<string, unknown>
  }
  summary?: InvestigationSummary
  撤回说明?: { 关系: string; 撤回原因: string; 说明: string }[]
}

export async function loadPublishEvidence(publishId: number): Promise<PublishEvidenceView> {
  const response = await request(`/api/golden_publish/${publishId}/evidence`)
  return await response.json()
}

export async function loadPublishLineage(publishId: number): Promise<PublishLineageView> {
  const response = await request(`/api/golden_publish/${publishId}/lineage`)
  return await response.json()
}

export async function claimPublishEvidence(
  publishId: number,
  payload: { 来源系统?: string; 操作人?: string },
): Promise<ActionResult> {
  const response = await request(`/api/golden_publish/${publishId}/evidence/claim`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

export async function registerPublishEvidence(
  publishId: number,
  payload: { 来源系统: string; 来源批次: string; 合并任务ID: number; 金记录?: string; 操作人?: string },
): Promise<ActionResult> {
  const response = await request(`/api/golden_publish/${publishId}/evidence/register`, {
    method: 'POST',
    body: JSON.stringify({ 登记方式: '补登', ...payload }),
  })
  return await response.json()
}

export async function reviewPublishEvidence(
  publishId: number,
  evidenceId: number,
  结论: string,
): Promise<ActionResult> {
  const response = await request(`/api/golden_publish/${publishId}/evidence/${evidenceId}/review`, {
    method: 'POST',
    body: JSON.stringify({ 结论 }),
  })
  return await response.json()
}

export async function withdrawPublishEvidence(
  publishId: number,
  evidenceId: number,
  原因: string,
): Promise<ActionResult> {
  const response = await request(`/api/golden_publish/${publishId}/evidence/${evidenceId}/withdraw`, {
    method: 'POST',
    body: JSON.stringify({ 原因 }),
  })
  return await response.json()
}

export async function loadInvestigation(
  publishId: number,
  orderId: number,
): Promise<InvestigationDetail> {
  const response = await request(`/api/golden_publish/${publishId}/investigations/${orderId}`)
  return await response.json()
}

export async function advanceInvestigation(
  publishId: number,
  orderId: number,
): Promise<ActionResult> {
  const response = await request(`/api/golden_publish/${publishId}/investigations/${orderId}/advance`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
  return await response.json()
}

export async function claimMergeInvestigation(
  mergeId: number,
  payload: { 发布批次ID?: number; 操作人?: string },
): Promise<ActionResult> {
  const response = await request(`/api/golden_merge/${mergeId}/claim-investigation`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}
