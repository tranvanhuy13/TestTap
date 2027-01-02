export interface AnswerQueueSnapshot {
  answers: Record<string, string>
  saving: boolean
  pendingCount: number
  failedCount: number
  saveError: string
  conflicted: boolean
}

export interface FlushResult {
  ok: boolean
  conflict: boolean
  failedCount: number
  error: string
}

export interface AnswerQueueOptions {
  initialAnswers: Record<string, string>
  save: (questionId: string, optionId: string) => Promise<unknown>
  isConflict?: (error: unknown) => boolean
  formatError?: (error: unknown, failedCount: number) => string
  onChange?: (snapshot: AnswerQueueSnapshot) => void
  onConflict?: () => void
}

function defaultFormatError(error: unknown, failedCount: number): string {
  const message = error instanceof Error && error.message ? error.message : 'Không thể lưu lựa chọn.'
  if (failedCount > 1) {
    return `${message} Có ${failedCount} lựa chọn chưa lưu được; hãy kiểm tra kết nối rồi thử lưu lại.`
  }
  return `${message} Lựa chọn mới chưa được lưu; hãy kiểm tra kết nối rồi thử lưu lại.`
}

function defaultIsConflict(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'status' in error && (error as { status?: unknown }).status === 409
}

/**
 * Serializes per-attempt answer saves with latest-wins deduplication per question.
 * Keeps UI state optimistic while ensuring flushForSubmit() awaits/retries before grading.
 */
export class AnswerSaveQueue {
  private answers: Record<string, string>
  private confirmed: Record<string, string>
  private pending = new Map<string, string>()
  private failed = new Map<string, string>()
  private inFlight: { questionId: string; optionId: string } | null = null
  private drainPromise: Promise<void> | null = null
  private lastError = ''
  private conflicted = false
  private detached = false
  private readonly save: AnswerQueueOptions['save']
  private readonly isConflict: (error: unknown) => boolean
  private readonly formatError: (error: unknown, failedCount: number) => string
  private readonly onChange?: (snapshot: AnswerQueueSnapshot) => void
  private readonly onConflict?: () => void

  constructor(options: AnswerQueueOptions) {
    this.answers = { ...options.initialAnswers }
    this.confirmed = { ...options.initialAnswers }
    this.save = options.save
    this.isConflict = options.isConflict ?? defaultIsConflict
    this.formatError = options.formatError ?? defaultFormatError
    this.onChange = options.onChange
    this.onConflict = options.onConflict
  }

  getSnapshot(): AnswerQueueSnapshot {
    const pendingCount = this.pending.size + (this.inFlight ? 1 : 0)
    return {
      answers: { ...this.answers },
      saving: pendingCount > 0,
      pendingCount,
      failedCount: this.failed.size,
      saveError: this.failed.size > 0 ? this.lastError : '',
      conflicted: this.conflicted,
    }
  }

  select(questionId: string, optionId: string): void {
    if (this.conflicted) return
    this.answers = { ...this.answers, [questionId]: optionId }
    this.failed.delete(questionId)
    if (this.failed.size === 0) this.lastError = ''

    if (this.inFlight && this.inFlight.questionId === questionId) {
      if (this.inFlight.optionId === optionId) {
        this.pending.delete(questionId)
      } else {
        this.pending.set(questionId, optionId)
      }
    } else if (this.confirmed[questionId] === optionId) {
      this.pending.delete(questionId)
    } else {
      this.pending.set(questionId, optionId)
    }

    this.emit()
    void this.startDrain()
  }

  retryFailed(): Promise<void> {
    if (this.conflicted || this.failed.size === 0) {
      return this.drainPromise ?? Promise.resolve()
    }
    for (const [questionId, optionId] of this.failed.entries()) {
      if (!this.pending.has(questionId) && this.inFlight?.questionId !== questionId && this.answers[questionId] === optionId) {
        this.pending.set(questionId, optionId)
      }
    }
    this.failed.clear()
    this.lastError = ''
    this.emit()
    return this.startDrain()
  }

  async flushForSubmit(): Promise<FlushResult> {
    if (this.conflicted) {
      return { ok: false, conflict: true, failedCount: 0, error: '' }
    }
    while (this.drainPromise || this.pending.size > 0) {
      await (this.drainPromise ?? this.startDrain())
    }
    if (this.conflicted) {
      return { ok: false, conflict: true, failedCount: 0, error: '' }
    }
    if (this.failed.size > 0) {
      await this.retryFailed()
      while (this.drainPromise || this.pending.size > 0) {
        await (this.drainPromise ?? this.startDrain())
      }
    }
    if (this.conflicted) {
      return { ok: false, conflict: true, failedCount: 0, error: '' }
    }
    if (this.failed.size > 0) {
      const failedCount = this.failed.size
      const error = this.lastError || `Còn ${failedCount} lựa chọn chưa lưu được lên máy chủ. Hãy kiểm tra kết nối rồi thử nộp lại.`
      return { ok: false, conflict: false, failedCount, error }
    }
    return { ok: true, conflict: false, failedCount: 0, error: '' }
  }

  attach(): void {
    this.detached = false
  }

  detach(): void {
    this.detached = true
  }

  private emit(): void {
    if (!this.detached) this.onChange?.(this.getSnapshot())
  }

  private startDrain(): Promise<void> {
    if (this.drainPromise) return this.drainPromise
    if (this.conflicted || this.pending.size === 0) return Promise.resolve()
    const promise = this.runDrain()
    this.drainPromise = promise
    return promise
  }

  private async runDrain(): Promise<void> {
    try {
      while (!this.conflicted && this.pending.size > 0) {
        const next = this.pending.entries().next()
        if (next.done) break
        const [questionId, optionId] = next.value
        this.pending.delete(questionId)
        if (this.answers[questionId] !== optionId) continue

        this.inFlight = { questionId, optionId }
        this.emit()
        try {
          await this.save(questionId, optionId)
          this.confirmed[questionId] = optionId
          if (this.failed.get(questionId) === optionId) this.failed.delete(questionId)
          if (this.failed.size === 0) this.lastError = ''
        } catch (error) {
          if (this.isConflict(error)) {
            this.conflicted = true
            this.pending.clear()
            this.failed.clear()
            this.lastError = ''
            this.inFlight = null
            this.emit()
            if (!this.detached) this.onConflict?.()
            return
          }
          if (!this.pending.has(questionId) && this.answers[questionId] === optionId) {
            this.failed.set(questionId, optionId)
            this.lastError = this.formatError(error, this.failed.size)
          }
        } finally {
          this.inFlight = null
          if (!this.conflicted) this.emit()
        }
      }
    } finally {
      this.inFlight = null
      this.drainPromise = null
      if (!this.conflicted && this.pending.size > 0) {
        void this.startDrain()
      }
    }
  }
}
