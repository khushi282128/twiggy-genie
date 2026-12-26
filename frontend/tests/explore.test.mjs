import assert from 'node:assert/strict'
import { test } from 'node:test'
import { emptyFilters, filterQuery, matchesDiet } from '../src/exploreFilters.ts'
import { nextCheckoutStep } from '../src/checkout.ts'

test('combines restaurant filters and makes under-30 ETA strict', () => {
  const query = new URLSearchParams(filterQuery({ ...emptyFilters, cuisine: 'South Indian', diet: 'jain', maxPrice: '300', minRating: '4', maxEta: '30' }))
  assert.equal(query.get('cuisine'), 'South Indian')
  assert.equal(query.get('dish_type'), 'veg')
  assert.equal(query.get('max_price'), '300')
  assert.equal(query.get('min_rating'), '4')
  assert.equal(query.get('max_delivery_eta'), '29')
  assert.equal(matchesDiet({ veg_type: 'veg', jain_friendly: true }, 'jain'), true)
  assert.equal(matchesDiet({ veg_type: 'veg', jain_friendly: false }, 'jain'), false)
})

test('manual checkout requires a current preview and separate high-value confirmation', () => {
  const preview = { preview: { expires_at: '2030-01-01T00:00:00Z', requires_second_confirmation: true }, cartVersion: 4, secondApproval: false }
  const now = Date.parse('2029-01-01T00:00:00Z')
  assert.equal(nextCheckoutStep(preview, 4, now), 'second')
  assert.equal(nextCheckoutStep({ ...preview, secondApproval: true }, 4, now), 'place')
  assert.equal(nextCheckoutStep(preview, 5, now), 'expired')
  assert.equal(nextCheckoutStep(preview, 4, Date.parse('2030-01-01T00:00:00Z')), 'expired')
  assert.equal(nextCheckoutStep({ ...preview, preview: { ...preview.preview, expires_at: 'invalid' } }, 4, now), 'expired')
})