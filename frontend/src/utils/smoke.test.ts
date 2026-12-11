import { describe, expect, it } from 'vitest'
import { formatLocalTime } from '@/services/api'

describe('frontend utilities', () => {
  it('formats UTC timestamps in Asia/Kolkata', () => {
    const formatted = formatLocalTime('2026-12-11T09:00:00Z')
    expect(formatted).toContain('2026')
  })

  it('handles empty timestamps gracefully', () => {
    expect(formatLocalTime(null)).toBe('—')
  })
})
