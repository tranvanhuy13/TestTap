/** Monotonic clock; opening a page never starts activity. */
export class ActiveTime {
  private previous: number
  private lastInteraction = -Infinity
  private activeStart = Infinity
  constructor(now: number) { this.previous = now }
  interact(now: number) {
    if (now - this.lastInteraction >= 60_000) this.activeStart = now
    this.lastInteraction = now
  }
  sample(now: number, eligible: boolean) {
    const start = Math.max(this.previous, this.activeStart)
    const end = Math.min(now, this.lastInteraction + 60_000)
    this.previous = now
    // Long timer suspensions and network gaps are discarded, never replayed.
    return eligible && now - start <= 15_000 ? Math.max(0, end - start) / 1000 : 0
  }
  reset(now: number) {
    this.previous = now
    this.lastInteraction = -Infinity
    this.activeStart = Infinity
  }
  active(now: number) { return now < this.lastInteraction + 60_000 }
  inactiveSeconds(now: number) { return Math.min(15, Math.max(0, now - this.lastInteraction - 60_000) / 1000) }
}
