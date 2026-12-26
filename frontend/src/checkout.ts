import type { OrderPreview } from './api'

export type ManualPreview = { preview: OrderPreview; cartVersion: number; secondApproval: boolean }

export function nextCheckoutStep(preview: ManualPreview, cartVersion: number | undefined, now: number): 'expired' | 'second' | 'place' {
  const expiresAt = Date.parse(preview.preview.expires_at)
  if (!Number.isFinite(expiresAt) || now >= expiresAt || cartVersion !== preview.cartVersion) return 'expired'
  if (preview.preview.requires_second_confirmation && !preview.secondApproval) return 'second'
  return 'place'
}