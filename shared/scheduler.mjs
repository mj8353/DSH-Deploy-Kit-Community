import { createHash } from 'node:crypto'

const WAITING = 8
const WAIT_MS = 5 * 60_000
export const validSession = id => typeof id === 'string' && /^[A-Za-z0-9_-]{8,64}$/.test(id)

// Each adapter creates its own instance. No global pool, user data or I/O.
export class SessionScheduler {
  active = new Set()
  queue = []
  #admitted = 0
  #limit
  #full
  #timeout

  constructor(limit, {full, timeout}) {
    if (!Number.isSafeInteger(limit) || limit < 1) throw Error('bad_parallel_limit')
    this.#limit = limit
    this.#full = full
    this.#timeout = timeout
  }

  // Reserve before buffering a request body. Validation and login can still
  // fail before acquire(), so admission and execution have separate lifetimes.
  admit() {
    if (this.#admitted >= this.#limit + WAITING) return null
    this.#admitted++
    let done = false
    return () => {
      if (done) return
      done = true
      this.#admitted--
    }
  }

  #grant(key, queued, wait) {
    this.active.add(key)
    let released = false
    return {queued, wait, release: () => {
      if (released) return
      released = true
      this.active.delete(key)
      // Oldest eligible first. A blocked chat cannot stall unrelated chats.
      while (this.active.size < this.#limit) {
        const next = this.queue.find(job => !this.active.has(job.key))
        if (!next) break
        next.start()
      }
    }}
  }

  async acquire(session, signal) {
    if (signal.aborted) return {error:'cancelled'}
    // Missing and malformed keys share one serial lane.
    const key = validSession(session) ? createHash('sha256').update(session).digest('hex') : null
    if (this.active.size < this.#limit && !this.active.has(key)) return this.#grant(key, false, 0)
    if (this.queue.length >= WAITING) return {error:this.#full}

    return new Promise(resolve => {
      const since = performance.now()
      const cancel = () => finish('cancelled')
      const job = {key, start: () => finish()}
      const timer = setTimeout(() => finish(this.#timeout), WAIT_MS).unref()
      const finish = error => {
        const index = this.queue.indexOf(job)
        if (index < 0) return
        this.queue.splice(index, 1)
        clearTimeout(timer)
        signal.removeEventListener('abort', cancel)
        const elapsed = performance.now() - since
        if (signal.aborted) error = 'cancelled'
        else if (elapsed >= WAIT_MS) error = this.#timeout
        resolve(error ? {error} : this.#grant(key, true, Math.round(elapsed)))
      }
      this.queue.push(job)
      signal.addEventListener('abort', cancel, {once:true})
    })
  }
}
