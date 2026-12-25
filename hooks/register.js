// Reports the subscription limits to `bin/claude-usage record` after every model response,
// and shows the line that it prints. It only observes: every event is passed on unchanged.

const REDRAW_EVERY = 30_000

let line = ''
let queue = Promise.resolve()
const known = new Map()

const numbers = window => `${window.percentUsed} ${window.resetsAt}`

// Runs outside the hooks, one at a time. Inside a hook, Esc would abort it with an error.
function record($, readWindows) {
  queue = queue.then(async () => {
    let shown
    try {
      const windows = await readWindows()
      const { exitCode, stdout } = await $.process.run([`${$.plugin.root}/bin/claude-usage`, 'record'], {
        cwd: $.plugin.root,
        stdin: JSON.stringify({ session_id: await $.session.id(), windows }),
        timeoutMs: 10_000,
      })
      shown = exitCode === 0 ? stdout.trimEnd() : 'usage: cannot record (is Python 3.9 or later installed?)'
    } catch (error) {
      shown = `usage: cannot record (${error.message})`
    }
    if (shown !== line) {
      line = shown
      $.ui.invalidate('ui.render')
    }
  })
  return queue
}

function report(limits, isConfirmed) {
  const windows = {}
  for (const window of limits) {
    if (!window.resetsAt) continue
    windows[window.kind] = {
      used_percentage: window.percentUsed,
      resets_at: Math.round(Date.parse(window.resetsAt) / 1000),
      confirmed: isConfirmed(window),
    }
    known.set(window.kind, numbers(window))
  }
  return windows
}

export function register(on) {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    if (e.surface === 'terminal') {
      // Only for the display: other sessions' numbers, and readings that turn stale.
      const redraw = () => record($, () => ({}))
      redraw()
      $.clock.every(REDRAW_EVERY, redraw)
    }
    return started
  })

  // Every model request, a subagent's too. This is what proves that the numbers are current.
  on('turn.step', async function* ($, e, next) {
    const result = yield* next(e)
    if (result.usage) {
      record($, async () => report((await $.session.usage()).rateLimits, () => true))
    }
    return result
  })

  // Also fires right after launch, with numbers of unknown age. So this confirms only a
  // window whose numbers changed while the session was running.
  on('session.measure', ($, e, next) => {
    const isNew = window => known.get(window.kind) !== numbers(window)
    const changed = e.rateLimits.filter(isNew)
    if (changed.length > 0) {
      const windows = report(changed, window => known.has(window.kind))
      record($, () => windows)
    }
    return next(e)
  })

  // Below the person's own status line, if they have one.
  on('ui.render', { component: 'StatusLine' }, ($, e, next) => {
    const text = [e.props.text, line].filter(Boolean).join('\n')
    return next(text ? { ...e, props: { ...e.props, text } } : e)
  })

  on('session.end', async ($, e, next) => {
    await queue
    return next(e)
  })
}
