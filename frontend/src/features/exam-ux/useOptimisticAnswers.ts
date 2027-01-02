import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../../lib/api'
import { AnswerSaveQueue } from './answerQueue'
import type { AnswerQueueSnapshot, FlushResult } from './answerQueue'

export interface UseOptimisticAnswersOptions {
  attemptId: string
  initialAnswers: Record<string, string>
  onConflict: () => void
}

export interface UseOptimisticAnswersResult extends AnswerQueueSnapshot {
  select: (questionId: string, optionId: string) => void
  retryFailed: () => Promise<void>
  flushForSubmit: () => Promise<FlushResult>
}

export function useOptimisticAnswers({
  attemptId,
  initialAnswers,
  onConflict,
}: UseOptimisticAnswersOptions): UseOptimisticAnswersResult {
  const onConflictRef = useRef(onConflict)
  onConflictRef.current = onConflict

  const queueRef = useRef<{ attemptId: string; queue: AnswerSaveQueue } | null>(null)
  const [snapshot, setSnapshot] = useState<AnswerQueueSnapshot>(() => ({
    answers: { ...initialAnswers },
    saving: false,
    pendingCount: 0,
    failedCount: 0,
    saveError: '',
    conflicted: false,
  }))

  if (!queueRef.current || queueRef.current.attemptId !== attemptId) {
    const queue = new AnswerSaveQueue({
      initialAnswers,
      save: (questionId, optionId) => api.answer(attemptId, questionId, optionId),
      isConflict: error => error instanceof ApiError && error.status === 409,
      onChange: next => setSnapshot(next),
      onConflict: () => onConflictRef.current(),
    })
    queueRef.current = { attemptId, queue }
  }

  const queue = queueRef.current.queue

  useEffect(() => {
    queue.attach()
    setSnapshot(queue.getSnapshot())
    return () => {
      queue.detach()
    }
  }, [queue])

  const select = useCallback((questionId: string, optionId: string) => {
    queue.select(questionId, optionId)
  }, [queue])

  const retryFailed = useCallback(() => queue.retryFailed(), [queue])
  const flushForSubmit = useCallback(() => queue.flushForSubmit(), [queue])

  return {
    ...snapshot,
    select,
    retryFailed,
    flushForSubmit,
  }
}
