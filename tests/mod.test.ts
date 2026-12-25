import { expect, mock, test } from 'claude-code/testing'

const RESET = '2030-01-01T10:00:00.000Z'
const window = (percentUsed: number, kind = 'five_hour') => ({ kind, percentUsed, resetsAt: RESET })

// Stands for Claude Code beneath the mod. Collects what the mod gives to `claude-usage record`.
function engine(on: any, options: { fails?: boolean } = {}) {
  const world = { limits: [] as any[], saved: [] as any[] }
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('session.end', () => ({ sessionId: 's1' }))
  on('session.id', () => ({ value: 's1' }))
  on('session.measure', (_: any, e: any) => ({ changed: e.changed }))
  on('session.usage', () => ({ value: { startedAt: 0, context: {}, rateLimits: world.limits } }))
  on('turn.step', async function* (_: any, e: any) {
    return { turnId: e.turnId, index: e.index, answer: '', toolUses: [], usage: { input_tokens: 1, output_tokens: 1 } }
  })
  on('process.run', (_: any, e: any) => {
    if (options.fails) throw new Error('no python')
    const sent = JSON.parse(e.init?.stdin ?? e.stdin)
    if (Object.keys(sent.windows).length > 0) world.saved.push(sent)
    return { value: { exitCode: 0, stdout: '5h 7%\n', stderr: '' } }
  })
  return world
}

const measure = ($: any, limits: any[]) =>
  $.session.measure({ context: {}, rateLimits: limits, changed: ['rateLimits'] })
async function step($: any, agentId?: string) {
  const stream = $.turn.step({ turnId: 't', index: 0, model: 'm', messageCount: 1, agentId })
  for await (const _ of stream) {
  }
}
const end = ($: any) => $.session.end({ reason: 'other' })
const confirmed = (world: any) =>
  world.saved.map((sent: any) => [sent.windows.five_hour?.used_percentage, sent.windows.five_hour?.confirmed])

test('numbers from launch are unconfirmed, a response confirms them', async ($: any, on: any) => {
  const world = engine(on)
  world.limits = [window(7)]
  await measure($, world.limits)
  await step($)
  await end($)
  expect(confirmed(world)).toEqual([[7, false], [7, true]])
  expect(world.saved[0].session_id).toBe('s1')
  expect(world.saved[0].windows.five_hour.resets_at).toBe(Date.parse(RESET) / 1000)
})

test("a subagent's response counts too", async ($: any, on: any) => {
  const world = engine(on)
  world.limits = [window(9)]
  await step($, 'agent-1')
  await end($)
  expect(confirmed(world)).toEqual([[9, true]])
})

test('a number that moves is confirmed, the one that did not is not sent', async ($: any, on: any) => {
  const world = engine(on)
  await measure($, [window(7), window(3, 'seven_day')])
  await measure($, [window(7), window(3, 'seven_day')])
  await measure($, [window(8), window(3, 'seven_day')])
  await end($)
  expect(confirmed(world)).toEqual([[7, false], [8, true]])
  expect(Object.keys(world.saved[1].windows)).toEqual(['five_hour'])
})

test('without a subscription nothing is saved', async ($: any, on: any) => {
  const world = engine(on)
  await step($)
  await end($)
  expect(world.saved).toEqual([])
})

test('a failing recorder does not disturb the turn', async ($: any, on: any) => {
  const world = engine(on, { fails: true })
  world.limits = [window(7)]
  await step($)
  await end($)
})

test('the line goes below an existing status line, and redraws on a timer', async ($: any, on: any) => {
  const world = engine(on)
  const clock = mock.clock(on)
  on('ui.render', { component: 'StatusLine' }, ($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return h(Text, {}, e.props.text ?? 'nothing')
  })
  const drawn = async (text: string | null) => {
    const props = { text, isManaged: false, isWorking: false, maxRows: 5, columns: 80 }
    const ui = await $.ui.mount({ plugin: 'usage-watch', surface: 'terminal', component: 'StatusLine', props })
    const found = JSON.stringify(await ui.find({ type: 'Text' }))
    await ui.unmount()
    return found
  }
  expect(await drawn(null)).toContain('nothing')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.advance(30_000)
  await end($)
  expect(await drawn('mine')).toContain('mine\\n5h 7%')
  expect(await drawn(null)).toContain('5h 7%')
  expect(world.saved).toEqual([])
})
