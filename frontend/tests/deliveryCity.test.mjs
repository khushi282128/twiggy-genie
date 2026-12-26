import assert from 'node:assert/strict'
import { test } from 'node:test'
import { locationError, sameCity, selectDraftCity, supportedCity } from '../src/deliveryCity.ts'

const cities = ['Bengaluru', 'Mumbai']
const profile = { user_id: 'user', address: 'Old address, Noida', city: 'Noida', diet: 'veg', allergens: ['peanut'], default_budget: 500 }
const draft = { address: profile.address, city: profile.city, diet: profile.diet, allergens: profile.allergens, default_budget: profile.default_budget }

test('unsupported saved cities are not silently replaced', () => {
  assert.equal(supportedCity(cities, 'Noida'), false)
  assert.equal(locationError(profile, draft, cities, 0), 'Please select a supported delivery city.')
  assert.equal(draft.city, 'Noida')
  assert.equal(sameCity(' Bengaluru ', 'bengaluru'), true)
})

test('changing city clears the old address and preserves preferences', () => {
  const changed = selectDraftCity(draft, 'Bengaluru')
  assert.equal(changed.city, 'Bengaluru')
  assert.equal(changed.address, '')
  assert.deepEqual(changed.allergens, ['peanut'])
  assert.equal(changed.default_budget, 500)
  assert.match(locationError(profile, changed, cities, 0), /address/i)
  assert.equal(selectDraftCity({ ...draft, city: '' }, 'Mumbai').address, draft.address)
})

test('city changes require a checked, empty cart', () => {
  const changed = { ...selectDraftCity(draft, 'Bengaluru'), address: 'New address, Bengaluru' }
  assert.match(locationError(profile, changed, cities, null), /cart could not be checked/i)
  assert.match(locationError(profile, changed, cities, 1), /remove the items/i)
  assert.equal(locationError(profile, changed, cities, 0), null)
})