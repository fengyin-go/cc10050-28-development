<template>
  <section class="page" data-module="publish_receipt">
    <header class="page-head">
      <div>
        <h2>发布对账单</h2>
        <p class="page-desc">
          留存每次指标发布的命中明细、审计窗口与发布凭据；值班员核对后确认，采集量指标按签收结果更新对应站点。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-publish" type="button" @click="openPublish">
          登记指标发布
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出对账单清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">对账单总数</span>
        <strong class="stat-value">{{ total }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已确认发布</span>
        <strong class="stat-value">{{ rows.filter((r) => r.status === '已确认').length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待确认与修订</span>
        <strong class="stat-value">{{ rows.filter((r) => r.status !== '已确认').length }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th>发布凭据</th>
          <th>审计窗口</th>
          <th>站点名称</th>
          <th>暂存命中</th>
          <th>确认命中</th>
          <th>发布回执</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id" :data-testid="`row-${row.id}`" :data-status="row.status">
          <td>{{ row.发布凭据 }}</td>
          <td>{{ row.审计窗口 }}</td>
          <td>{{ row.站点名称 }}</td>
          <td>{{ row.暂存命中 }}</td>
          <td>{{ row.确认命中 || '—' }}</td>
          <td>{{ row.发布回执 || '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`detail-${row.id}`" @click="openDetail(row.id)">
              核对明细
            </button>
            <button class="link" type="button" :data-testid="`confirm-${row.id}`" @click="confirmRow(row.id)">
              确认发布
            </button>
            <button class="link" type="button" :data-testid="`verify-${row.id}`" @click="openVerify(row.id)">
              复验分子
            </button>
            <button class="link" type="button" :data-testid="`diff-${row.id}`" @click="openDiff(row.id)">
              比对口径
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td colspan="8" class="empty-state">暂无对账单，可先登记指标发布</td>
        </tr>
      </tbody>
    </table>

    <footer class="page-foot">
      <span>共 {{ total }} 条发布对账单记录</span>
      <span v-if="actionMessage" class="action-message">{{ actionMessage }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>

    <!-- 登记指标发布 -->
    <div v-if="showPublish" class="modal-backdrop" data-testid="publish-modal">
      <form class="modal" @submit.prevent="submitPublish">
        <h3>登记指标发布</h3>
        <label class="create-field">
          <span>发布凭据（同一身份重投不叠加）</span>
          <input v-model="publishForm.发布凭据" data-testid="publish-发布凭据" required />
        </label>
        <label class="create-field">
          <span>审计窗口</span>
          <input v-model="publishForm.审计窗口" data-testid="publish-审计窗口" placeholder="如 2026-11-26 10:00~11:00" required />
        </label>
        <label class="create-field">
          <span>站点名称</span>
          <input v-model="publishForm.站点名称" data-testid="publish-站点名称" required />
        </label>
        <label class="create-field">
          <span>解析模板</span>
          <input v-model="publishForm.解析模板" data-testid="publish-解析模板" />
        </label>
        <label class="create-field">
          <span>命中样本（逗号或换行分隔）</span>
          <input v-model="publishForm.命中样本" data-testid="publish-命中样本" placeholder="SMP-001,SMP-002" required />
        </label>
        <label class="create-field">
          <span>证据说明</span>
          <input v-model="publishForm.证据说明" data-testid="publish-证据说明" placeholder="首次发布 / 修订原因" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showPublish = false">取消</button>
          <button class="btn primary" data-testid="submit-publish" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 对账单明细：命中样本分页核对 + 补报同窗口样本 -->
    <div v-if="detail" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal">
        <h3>对账单明细 · {{ detail.发布凭据 }}</h3>
        <p class="detail-line">
          审计窗口：{{ detail.审计窗口 }}　站点：{{ detail.站点名称 }}　解析模板：{{ detail.解析模板 || '—' }}
        </p>
        <p class="detail-line">
          暂存命中：{{ detail.暂存命中 }}　确认命中：{{ detail.确认命中 || '—' }}　状态：{{ detail.status }}
        </p>
        <p v-if="detail.回执" class="detail-line" data-testid="detail-ack">
          发布回执：{{ detail.回执.写入站点 }} 已签收 {{ detail.回执.接受命中 }} 次命中（{{ detail.回执.口径 }}，{{ detail.回执.确认时间 }}）
        </p>

        <h4>版本与证据</h4>
        <table class="data-table">
          <thead>
            <tr><th>版本</th><th>命中数</th><th>状态</th><th>证据</th><th>确认时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="v in detail.versions" :key="v.版本" :data-testid="`version-${v.版本}`">
              <td>{{ v.版本 }}</td>
              <td>{{ v.命中数 }}</td>
              <td>{{ v.状态 }}</td>
              <td>{{ v.证据 }}</td>
              <td>{{ v.确认时间 || '—' }}</td>
            </tr>
          </tbody>
        </table>

        <h4>本轮命中样本（第 {{ detail.样本分页.page }} 页 / 共 {{ detail.样本分页.total }} 条）</h4>
        <p class="sample-list" data-testid="sample-page">
          <span v-for="m in detail.样本分页.items" :key="m" class="sample-tag">{{ m }}</span>
          <span v-if="!detail.样本分页.items.length" class="empty-state">暂无样本</span>
        </p>
        <div class="page-actions">
          <button class="btn" type="button" :disabled="detail.样本分页.page <= 1" data-testid="sample-prev" @click="turnSamplePage(-1)">
            上一页
          </button>
          <button
            class="btn"
            type="button"
            :disabled="detail.样本分页.page * detail.样本分页.size >= detail.样本分页.total"
            data-testid="sample-next"
            @click="turnSamplePage(1)"
          >
            下一页
          </button>
        </div>

        <h4>补报同窗口样本</h4>
        <form class="supplement-form" @submit.prevent="submitSupplement">
          <input v-model="supplementSamples" data-testid="supplement-samples" placeholder="样本标记，逗号分隔" />
          <input v-model="supplementReason" data-testid="supplement-reason" placeholder="补报原因（作为修订独立证据）" />
          <button class="btn" data-testid="submit-supplement" type="submit">补报</button>
        </form>

        <h4>变更记录</h4>
        <ul class="change-list" data-testid="change-list">
          <li v-for="(c, i) in detail.变更记录" :key="i">{{ c.时间 }}　{{ c.内容 }}　原因：{{ c.原因 }}</li>
        </ul>

        <div class="page-actions">
          <button class="btn primary" type="button" data-testid="detail-confirm" @click="confirmRow(detail.id)">
            确认发布
          </button>
          <button class="btn" type="button" @click="closeDetail">关闭</button>
        </div>
      </div>
    </div>

    <!-- 复验结果 -->
    <div v-if="verifyResult" class="modal-backdrop" data-testid="verify-modal">
      <div class="modal">
        <h3>复验分子 · {{ verifyResult.发布凭据 }}</h3>
        <p class="detail-line">审计窗口：{{ verifyResult.审计窗口 }}</p>
        <p class="detail-line" data-testid="verify-first">第一次确认值：{{ verifyResult.第一次确认值 ?? '—' }}</p>
        <p class="detail-line">当前确认命中：{{ verifyResult.当前确认命中 ?? '—' }}</p>
        <template v-if="verifyResult.复验">
          <p class="detail-line" data-testid="verify-recompute">
            复算分子：{{ verifyResult.复验.复算分子 }}（确认版本 {{ verifyResult.复验.确认版本 }}，
            {{ verifyResult.复验.口径一致 ? '与确认口径一致' : '与确认口径不一致' }}）
          </p>
          <p class="detail-line">确认时样本标记：{{ verifyResult.复验.确认时样本标记.join('、') }}</p>
        </template>
        <h4>先前接收数据</h4>
        <table class="data-table">
          <thead><tr><th>版本</th><th>命中数</th><th>状态</th><th>证据</th></tr></thead>
          <tbody>
            <tr v-for="v in verifyResult.接收历史" :key="v.版本">
              <td>{{ v.版本 }}</td><td>{{ v.命中数 }}</td><td>{{ v.状态 }}</td><td>{{ v.证据 }}</td>
            </tr>
          </tbody>
        </table>
        <h4>后续修订</h4>
        <p v-if="!verifyResult.后续修订.length" class="detail-line">无后续修订</p>
        <table v-else class="data-table">
          <thead><tr><th>版本</th><th>命中数</th><th>状态</th><th>证据</th></tr></thead>
          <tbody>
            <tr v-for="v in verifyResult.后续修订" :key="v.版本">
              <td>{{ v.版本 }}</td><td>{{ v.命中数 }}</td><td>{{ v.状态 }}</td><td>{{ v.证据 }}</td>
            </tr>
          </tbody>
        </table>
        <div class="page-actions">
          <button class="btn" type="button" @click="verifyResult = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- 口径比对 -->
    <div v-if="diffResult" class="modal-backdrop" data-testid="diff-modal">
      <div class="modal">
        <h3>比对口径</h3>
        <h4>实际发布口径 vs 页面审阅明细</h4>
        <table class="data-table" data-testid="diff-table">
          <thead><tr><th>项目</th><th>对账单</th><th>实际发布</th><th>原因</th></tr></thead>
          <tbody>
            <tr v-for="(row, i) in diffResult.口径对比" :key="i">
              <td>{{ row.项目 }}</td><td>{{ row.对账单 }}</td><td>{{ row.实际发布 }}</td><td>{{ row.原因 }}</td>
            </tr>
          </tbody>
        </table>
        <template v-if="diffResult.实际发布">
          <p class="detail-line">
            指标侧：解析量 {{ diffResult.实际发布.解析量 }}，暂存 {{ diffResult.实际发布.暂存解析量 }}，
            凭据 {{ diffResult.实际发布.发布凭据 || '—' }}，汇总 {{ diffResult.实际发布.命中汇总 || '—' }}
          </p>
        </template>
        <h4>变更记录（变化均标出原因）</h4>
        <ul class="change-list">
          <li v-for="(c, i) in diffResult.变更记录" :key="i">{{ c.时间 }}　{{ c.内容 }}　原因：{{ c.原因 }}</li>
        </ul>
        <div class="page-actions">
          <button class="btn" type="button" @click="diffResult = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { downloadEntries } from '@/api/backend-service'
import {
  confirmReceipt,
  diffReceipt,
  getReceipt,
  listReceipts,
  publishReceipt,
  supplementReceipt,
  verifyReceipt,
} from '@/api/receipts'
import type { DiffResult, ReceiptDetail, ReceiptSummary, VerifyResult } from '@/api/receipts'

const filterFields = ['发布凭据', '审计窗口', '站点名称']
const rows = ref<ReceiptSummary[]>([])
const total = ref(0)
const filters = ref<Record<string, string>>({})
const errorMessage = ref('')
const actionMessage = ref('')

const showPublish = ref(false)
const submitting = ref(false)
const publishForm = ref({
  发布凭据: '',
  审计窗口: '',
  站点名称: '',
  解析模板: '',
  命中样本: '',
  证据说明: '',
})

const detail = ref<ReceiptDetail | null>(null)
const supplementSamples = ref('')
const supplementReason = ref('')
const verifyResult = ref<VerifyResult | null>(null)
const diffResult = ref<DiffResult | null>(null)

function splitSamples(raw: string): string[] {
  return raw
    .split(/[,，;；\s\n]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listReceipts(filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '对账单读取失败'
  }
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries('publish_receipt', filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openPublish() {
  publishForm.value = { 发布凭据: '', 审计窗口: '', 站点名称: '', 解析模板: '', 命中样本: '', 证据说明: '' }
  errorMessage.value = ''
  showPublish.value = true
}

async function submitPublish() {
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await publishReceipt({
      ...publishForm.value,
      命中样本: splitSamples(publishForm.value.命中样本),
    })
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    showPublish.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    submitting.value = false
  }
}

async function openDetail(id: number, samplePage = 1) {
  errorMessage.value = ''
  supplementSamples.value = ''
  supplementReason.value = ''
  try {
    detail.value = await getReceipt(id, samplePage)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '明细读取失败'
  }
}

async function turnSamplePage(step: number) {
  if (!detail.value) return
  await openDetail(detail.value.id, detail.value.样本分页.page + step)
}

function closeDetail() {
  detail.value = null
  void reload()
}

async function submitSupplement() {
  if (!detail.value) return
  errorMessage.value = ''
  try {
    const result = await supplementReceipt(
      detail.value.id,
      splitSamples(supplementSamples.value),
      supplementReason.value.trim() || '补报同窗口样本',
    )
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    await openDetail(detail.value.id)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补报失败'
  }
}

async function confirmRow(id: number) {
  errorMessage.value = ''
  try {
    const result = await confirmReceipt(id)
    if (!result.ok) throw new Error(result.message)
    actionMessage.value = result.message
    if (detail.value?.id === id) await openDetail(id)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '确认失败'
  }
}

async function openVerify(id: number) {
  errorMessage.value = ''
  try {
    verifyResult.value = await verifyReceipt(id)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '复验失败'
  }
}

async function openDiff(id: number) {
  errorMessage.value = ''
  try {
    diffResult.value = await diffReceipt(id)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '比对失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.detail-line {
  font-size: 13px;
  margin: 4px 0;
}
.sample-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sample-tag {
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 2px 6px;
  font-size: 12px;
  background: #f8fafc;
}
.supplement-form {
  display: flex;
  gap: 8px;
}
.supplement-form input {
  flex: 1;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 13px;
}
.change-list {
  font-size: 12px;
  color: var(--muted);
  padding-left: 16px;
  max-height: 120px;
  overflow-y: auto;
}
.action-message {
  color: #15803d;
}
h4 {
  margin: 12px 0 6px;
  font-size: 13px;
}
</style>
