import { atom, read, update } from 'claude-code'
import type { Register, SessionCost, SessionRateLimit } from 'claude-code'

const line = atom({ plugin: 'statusline', key: 'line' } as const, null)

const left = (limits: SessionRateLimit[], kind: string, label: string) => {
  const w = limits.find(l => l.kind === kind)
  return w ? ` | ${label} left: ${Math.max(0, Math.round(100 - w.percentUsed))}%` : ''
}

const compose = (model: string, cost: SessionCost | undefined, limits: SessionRateLimit[]) =>
  `${model} | Session: $${(Math.round((cost?.usd ?? 0) * 100) / 100).toString()}` +
  left(limits, 'five_hour', '5h') +
  left(limits, 'seven_day', '7d')

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const r = await next(e)
    const [model, usage] = await Promise.all([$.session.model(), $.session.usage()])
    await update($, line, () => compose(model, usage.cost, usage.rateLimits))
    return r
  })

  on('session.measure', async ($, e, next) => {
    const r = await next(e)
    const model = await $.session.model()
    await update($, line, () => compose(model, e.cost, e.rateLimits))
    return r
  })

  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    const text = await read($, line)
    return text === null ? next(e) : next({ ...e, props: { ...e.props, text } })
  })
}
