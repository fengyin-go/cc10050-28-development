/** 发布对账单接口：指标发布的登记、核对、确认、复验与口径比对。 */
import { request } from './client'

export type ReceiptSummary = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  发布凭据: string
  审计窗口: string
  站点名称: string
  暂存命中: string
  确认命中: string
  发布回执: string
}

export type ReceiptPage = {
  items: ReceiptSummary[]
  total: number
  page: number
  size: number
}

export type ReceiptVersion = {
  版本: number
  命中数: number
  样本标记: string[]
  证据: string
  状态: string
  提交时间: string
  确认时间: string
}

export type ReceiptChange = {
  时间: string
  内容: string
  原因: string
}

export type ReceiptAck = {
  接受命中: number
  发布凭据: string
  确认时间: string
  写入站点: string
  口径: string
}

export type ReceiptDetail = ReceiptSummary & {
  解析模板: string
  样本标记: string
  首次确认值: number | null
  回执: ReceiptAck | null
  versions: ReceiptVersion[]
  变更记录: ReceiptChange[]
  版本数: number
  样本分页: { items: string[]; total: number; page: number; size: number }
}

export type PublishResult = {
  ok: boolean
  message: string
  entry?: ReceiptDetail
  replayed?: boolean
  conflict?: boolean
}

export type VerifyResult = {
  ok: boolean
  message: string
  发布凭据: string
  审计窗口: string
  接收历史: { 版本: number; 命中数: number; 状态: string; 证据: string; 提交时间: string }[]
  第一次确认值: number | null
  当前确认命中: string | null
  后续修订: { 版本: number; 命中数: number; 状态: string; 证据: string; 提交时间: string }[]
  复验: {
    确认版本: number
    确认时样本标记: string[]
    复算分子: number
    确认命中: number
    口径一致: boolean
  } | null
}

export type DiffResult = {
  ok: boolean
  message: string
  口径对比: { 项目: string; 对账单: string; 实际发布: string; 原因: string }[]
  变更记录: ReceiptChange[]
  实际发布: {
    站点名称: string
    解析量: string
    暂存解析量: string
    发布凭据: string
    命中汇总: string
  } | null
}

async function parseJson<T>(response: Response): Promise<T> {
  const data = (await response.json()) as T & { detail?: string }
  if (!response.ok) {
    throw new Error(data.detail ?? `接口返回 ${response.status}`)
  }
  return data
}

export async function publishReceipt(payload: {
  发布凭据: string
  审计窗口: string
  站点名称: string
  解析模板: string
  命中样本: string[]
  证据说明: string
}): Promise<PublishResult> {
  const response = await request('/api/audit-publish/publish', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await parseJson<PublishResult>(response)
}

export async function listReceipts(
  filters: Record<string, string> = {},
  page = 1,
  size = 20,
): Promise<ReceiptPage> {
  const query = new URLSearchParams({ ...filters, page: String(page), size: String(size) })
  const response = await request(`/api/audit-publish/receipts?${query}`)
  return await parseJson<ReceiptPage>(response)
}

export async function getReceipt(id: number, samplePage = 1, sampleSize = 5): Promise<ReceiptDetail> {
  const response = await request(
    `/api/audit-publish/receipts/${id}?sample_page=${samplePage}&sample_size=${sampleSize}`,
  )
  return await parseJson<ReceiptDetail>(response)
}

export async function confirmReceipt(id: number, version?: number): Promise<PublishResult> {
  const response = await request(`/api/audit-publish/receipts/${id}/confirm`, {
    method: 'POST',
    body: JSON.stringify(version ? { 版本: version } : {}),
  })
  return await parseJson<PublishResult>(response)
}

export async function supplementReceipt(
  id: number,
  samples: string[],
  evidence: string,
): Promise<PublishResult> {
  const response = await request(`/api/audit-publish/receipts/${id}/supplement`, {
    method: 'POST',
    body: JSON.stringify({ 命中样本: samples, 证据说明: evidence }),
  })
  return await parseJson<PublishResult>(response)
}

export async function verifyReceipt(id: number): Promise<VerifyResult> {
  const response = await request(`/api/audit-publish/receipts/${id}/verify`)
  return await parseJson<VerifyResult>(response)
}

export async function diffReceipt(id: number): Promise<DiffResult> {
  const response = await request(`/api/audit-publish/receipts/${id}/diff`)
  return await parseJson<DiffResult>(response)
}
