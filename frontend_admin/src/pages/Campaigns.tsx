import { useEffect, useState, type FormEvent } from 'react'
import { FilterSelect, Pager, SortTh, TableCard, TableEmpty, Toolbar } from '@/components/DataTable'
import { MonthDayPicker } from '@/components/InteractiveFields'
import { TagCell, useTagMap } from '@/components/TagEditor'
import { Button, FieldLabel, Input, Modal, PageHeader, Toggle } from '@/components/ui'
import { usePagedList } from '@/hooks/usePagedList'
import { api, ApiError } from '@/lib/api'
import { cachedGet } from '@/lib/query'
import { cn } from '@/lib/utils'

type GrantMode = 'code' | 'register' | 'calendar' | 'invite' | 'discount' | 'rank_reward'

type Campaign = {
  id: number
  code: string
  title: string
  gift_minutes: number
  product_id: number | null
  product_title: string | null
  product_kind: string | null
  grant_mode: GrantMode
  calendar_md: string
  invite_reward_invitee?: boolean
  invitee_product_id?: number | null
  legacy?: boolean
  is_demo?: boolean
  enabled: boolean
}

type Product = { id: number; title: string; kind: string }

const selectCls = 'w-full rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm'

const MODE_LABEL: Record<string, string> = {
  code: '券码领取',
  register: '注册赠送',
  calendar: '节日定期',
  invite: '邀请奖励',
  discount: '折扣（预留）',
  rank_reward: '排行奖励（预留）',
}

const ENABLED_MODES: GrantMode[] = ['code', 'register', 'calendar', 'invite']

function grantContent(c: Campaign) {
  if (c.product_title) return c.product_title
  if (c.legacy || (c.gift_minutes > 0 && !c.product_id)) return '遗留分钟'
  return '—'
}

function modeHint(mode: GrantMode) {
  if (mode === 'code') return '用户在端内输入券码领取'
  if (mode === 'register') return '新用户注册成功后自动发放'
  if (mode === 'calendar') return '每年指定月日对全站用户各发一次'
  if (mode === 'invite') return '被邀请人完成注册后发放奖励'
  return '本期不可用'
}

async function campaignApi<T>(path: string, init?: RequestInit): Promise<T> {
  const campaignsPath = path.replace(/^\/api\/admin\/coupons/, '/api/admin/campaigns')
  try {
    return await api<T>(campaignsPath, init)
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
      const couponsPath = path.replace(/^\/api\/admin\/campaigns/, '/api/admin/coupons')
      return api<T>(couponsPath, init)
    }
    throw e
  }
}

export function CampaignsPage() {
  const [listPath, setListPath] = useState('/api/admin/campaigns')
  const list = usePagedList<Campaign>(listPath, { key: 'id', order: 'desc' })
  const tagMap = useTagMap('campaign', list.items.map((x) => x.id))

  useEffect(() => {
    if (list.error && listPath === '/api/admin/campaigns') {
      setListPath('/api/admin/coupons')
    }
  }, [list.error, listPath])
  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<GrantMode>('code')
  const [code, setCode] = useState('')
  const [title, setTitle] = useState('')
  const [calendarMd, setCalendarMd] = useState('01-01')
  const [productId, setProductId] = useState('')
  const [inviteRewardInvitee, setInviteRewardInvitee] = useState(false)
  const [products, setProducts] = useState<Product[]>([])
  const [formError, setFormError] = useState('')

  useEffect(() => {
    cachedGet<{ items: Product[] }>('/api/admin/products')
      .then((d) =>
        setProducts((d.items || []).filter((p) => p.kind === 'session_pack' || p.kind === 'subscription')),
      )
      .catch(() => {})
  }, [])

  function resetForm() {
    setMode('code')
    setCode('')
    setTitle('')
    setCalendarMd('01-01')
    setProductId('')
    setInviteRewardInvitee(false)
    setFormError('')
  }

  async function create(e: FormEvent) {
    e.preventDefault()
    if (!ENABLED_MODES.includes(mode)) {
      setFormError('该活动类型本期不可用')
      return
    }
    setFormError('')
    try {
      await campaignApi('/api/admin/campaigns', {
        method: 'POST',
        body: JSON.stringify({
          grant_mode: mode,
          code: mode === 'code' ? code : code || undefined,
          title,
          calendar_md: mode === 'calendar' ? calendarMd : '',
          product_id: Number(productId),
          invite_reward_invitee: mode === 'invite' ? inviteRewardInvitee : false,
          gift_minutes: 0,
          enabled: true,
        }),
      })
      setOpen(false)
      resetForm()
      await list.reload()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : '创建失败')
    }
  }

  async function toggle(c: Campaign, enabled: boolean) {
    await campaignApi(`/api/admin/campaigns/${c.id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        code: c.code,
        title: c.title,
        product_id: c.product_id,
        grant_mode: c.grant_mode,
        calendar_md: c.calendar_md,
        invite_reward_invitee: c.invite_reward_invitee,
        enabled,
      }),
    })
    await list.reload()
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="活动"
        description="券码领取、注册 / 节日定期赠送，或邀请奖励。"
        actions={
          <Button
            onClick={() => {
              resetForm()
              setOpen(true)
            }}
          >
            新建
          </Button>
        }
      />
      <Toolbar
        q={list.q}
        onQ={(v) => {
          list.setQ(v)
          list.setPage(1)
        }}
        placeholder="券码 / 标题"
        onRefresh={() => void list.reload()}
        refreshing={list.loading}
      >
        <FilterSelect
          value={list.filters.enabled || ''}
          onChange={(e) => list.setFilter('enabled', e.target.value)}
        >
          <option value="">启用状态</option>
          <option value="true">启用</option>
          <option value="false">停用</option>
        </FilterSelect>
      </Toolbar>
      <TableCard
        headers={
          <>
            <th className="px-2 py-2">发放方式</th>
            <SortTh label="标识" col="code" sort={list.sort} onSort={list.onSort} />
            <SortTh label="标题" col="title" sort={list.sort} onSort={list.onSort} />
            <th className="px-2 py-2">发放内容</th>
            <th className="px-2 py-2">标签</th>
            <th className="px-2 py-2">启用</th>
          </>
        }
        footer={<Pager page={list.page} pageSize={list.pageSize} total={list.total} onPage={list.setPage} />}
      >
        {list.items.map((c) => {
          const g = (c.grant_mode || 'code') as GrantMode
          return (
            <tr key={c.id} className="border-b border-slate-100">
              <td className="px-2 py-2">
                <div className="flex items-center gap-1.5 text-sm">
                  {MODE_LABEL[g] || g}
                  {c.is_demo ? (
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">示例</span>
                  ) : null}
                </div>
                {g === 'calendar' && c.calendar_md ? (
                  <div className="text-xs text-[var(--muted)]">每年 {c.calendar_md}</div>
                ) : null}
                {g === 'invite' && c.invite_reward_invitee ? (
                  <div className="text-xs text-[var(--muted)]">含被邀请人奖励</div>
                ) : null}
              </td>
              <td className="px-2 py-2 font-mono text-xs">{c.code || '—'}</td>
              <td className="px-2 py-2">{c.title}</td>
              <td className="px-2 py-2">{grantContent(c)}</td>
              <td className="px-2 py-2">
                <TagCell subject="campaign" id={c.id} tags={tagMap.map[String(c.id)]} onChange={(id, tags) => tagMap.setFor(id, tags)} />
              </td>
              <td className="px-2 py-2">
                <Toggle checked={c.enabled} onCheckedChange={(v) => void toggle(c, v)} />
              </td>
            </tr>
          )
        })}
        {!list.items.length ? (
          <TableEmpty colSpan={6} loading={list.loading} error={list.error} empty="暂无活动" />
        ) : null}
      </TableCard>
      <Modal open={open} onOpenChange={setOpen} title="新建活动">
        <form className="space-y-3" onSubmit={(e) => void create(e)}>
          <div>
            <FieldLabel>发放方式</FieldLabel>
            <select
              className={selectCls}
              value={mode}
              onChange={(e) => setMode(e.target.value as GrantMode)}
            >
              <option value="code">券码领取</option>
              <option value="register">注册赠送</option>
              <option value="calendar">节日定期</option>
              <option value="invite">邀请奖励</option>
              <option value="discount" disabled>
                折扣（预留）
              </option>
              <option value="rank_reward" disabled>
                排行奖励（预留）
              </option>
            </select>
            <p className={cn('mt-1 text-xs', ENABLED_MODES.includes(mode) ? 'text-[var(--muted)]' : 'text-amber-700')}>
              {modeHint(mode)}
            </p>
          </div>
          {mode === 'code' ? (
            <div>
              <FieldLabel>券码</FieldLabel>
              <Input value={code} onChange={(e) => setCode(e.target.value)} required />
            </div>
          ) : null}
          {mode === 'calendar' ? <MonthDayPicker value={calendarMd} onChange={setCalendarMd} /> : null}
          <div>
            <FieldLabel>标题</FieldLabel>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div>
            <FieldLabel>发放内容（天卡 / 订阅）</FieldLabel>
            <select
              className={selectCls}
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              required
            >
              <option value="">选择商品</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}（{p.kind === 'subscription' ? '订阅' : '天卡'}）
                </option>
              ))}
            </select>
          </div>
          {mode === 'invite' ? (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={inviteRewardInvitee}
                onChange={(e) => setInviteRewardInvitee(e.target.checked)}
              />
              同时奖励被邀请人（invite_reward_invitee）
            </label>
          ) : null}
          {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
          <Button type="submit" className="w-full" disabled={!ENABLED_MODES.includes(mode)}>
            创建
          </Button>
        </form>
      </Modal>
    </div>
  )
}
