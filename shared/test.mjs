import test from 'node:test'
import assert from 'node:assert/strict'
import { SessionScheduler } from './scheduler.mjs'
const queue = n => new SessionScheduler(n, {full:'queue full',timeout:'timeout'})

test('independent admission budgets include uploads and are released only once', () => {
  for (const [q, capacity] of [[queue(4), 12], [queue(2), 10]]) {
    assert(q instanceof SessionScheduler)
    const uploads = Array.from({length:capacity}, () => q.admit())
    assert(uploads.every(leave => typeof leave === 'function'))
    assert.equal(q.admit(), null)
    const leave = uploads.pop()
    leave()
    uploads.push(q.admit())
    leave()
    assert.equal(q.admit(), null)
    for (const done of uploads) done()
  }
})

test('identical session keys and saturated queues remain independent across adapters', async () => {
  const signal = new AbortController().signal
  const firstPool = queue(4), secondPool = queue(2)
  const groups = [[firstPool, 4, 'queue full'], [secondPool, 2, 'queue full']]
  const active = [], waiting = []
  for (const [q, limit, full] of groups) {
    const slots = []
    for (let i=0; i<limit; i++) {
      const slot = await q.acquire('session-'+i, signal)
      assert.equal(slot.queued, false)
      slots.push(slot)
    }
    active.push(slots)
    waiting.push(Array.from({length:8}, (_,i) => q.acquire('waiting-'+i, signal)))
    assert.equal((await q.acquire('overflow', signal)).error, full)
  }
  active[0].pop().release()
  assert.equal(firstPool.queue.length, 7)
  assert.equal(secondPool.queue.length, 8)
  for (const slots of active) for (const slot of slots) slot.release()
  for (const batch of waiting) for (const entry of batch) {
    const slot = await entry
    assert(slot.queued)
    slot.release()
  }
  for (const [q] of groups) assert.equal(q.queue.length + q.active.size, 0)
})

test('unknown sessions serialize and abort without consuming another position', async () => {
  for (const q of [queue(4), queue(2)]) {
    const c = new AbortController()
    const first = await q.acquire(undefined, c.signal)
    const next = q.acquire('malformed key', c.signal)
    assert.equal(q.queue.length, 1)
    c.abort()
    assert.equal((await next).error, 'cancelled')
    assert.equal((await q.acquire('session-X', c.signal)).error, 'cancelled')
    assert.equal(q.active.size, 1)
    first.release()
    assert.equal(q.queue.length + q.active.size, 0)
  }
})
