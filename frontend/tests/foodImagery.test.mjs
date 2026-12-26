import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { test } from 'node:test'
import { dishPhoto, restaurantPhoto } from '../src/photoMap.ts'
import map from '../public/images/image-map.json' with { type: 'json' }

test('selects stable cuisine-specific representative photos', () => {
  assert.equal(restaurantPhoto(map, 'Chinese', 'R003'), restaurantPhoto(map, 'Chinese', 'R003'))
  assert.match(restaurantPhoto(map, 'Chinese', 'R003'), /^\/images\/.*\.webp$/)
  assert.match(restaurantPhoto(map, 'North Indian', 'R009'), /^\/images\/.*\.webp$/)
  assert.match(restaurantPhoto(map, 'Street Food', 'R005'), /^\/images\/.*\.webp$/)
})

test('matches exact dish names then base portions before cuisine fallback', () => {
  assert.equal(dishPhoto(map, 'Veg Hakka Noodles (Combo)', 'Chinese', 'R003'), '/images/veg-hakka-noodles.webp')
  assert.equal(dishPhoto(map, 'Chilli Paneer', 'Chinese', 'R003'), '/images/chilli-paneer.webp')
  assert.equal(dishPhoto(map, 'Medu Vada', 'South Indian', 'R001'), '/images/medu-vada.webp')
  assert.equal(dishPhoto(map, 'Rasmalai', 'Desserts', 'R007'), '/images/rasmalai.webp')
  assert.equal(dishPhoto(map, 'Vada Pav', 'Street Food', 'R005'), '/images/vada-pav.webp')
  assert.equal(dishPhoto(map, 'Paneer Biryani', 'Biryani', 'R004'), '/images/paneer-biryani.webp')
  assert.equal(dishPhoto(map, 'Veg Thali (Coastal)', 'Seafood', 'R015'), '/images/veg-thali.webp')
  assert.equal(dishPhoto(map, 'Unknown dish', 'Chinese', 'R003'), restaurantPhoto(map, 'Chinese', 'R003'))
})

test('all cuisine and dish map references are local WebP files', () => {
  const refs = [
    ...Object.values(map.cuisineImages).flat(),
    ...Object.values(map.dishImages),
    ...Object.values(map.baseDishImages),
  ]
  for (const path of new Set(refs)) {
    assert.equal(path.endsWith('.webp'), true, path)
    assert.equal(existsSync(new URL(`../public${path}`, import.meta.url)), true, path)
  }
})

test('all supplied restaurant and dish records resolve to local photos', () => {
  const restaurants = JSON.parse(readFileSync(new URL('../../data/restaurants.json', import.meta.url), 'utf8'))
  const dishes = JSON.parse(readFileSync(new URL('../../data/dishes.json', import.meta.url), 'utf8'))
  const byId = new Map(restaurants.map(restaurant => [restaurant.id, restaurant]))
  for (const restaurant of restaurants) {
    const path = restaurantPhoto(map, restaurant.cuisine, restaurant.id)
    assert.equal(existsSync(new URL(`../public${path}`, import.meta.url)), true, path)
  }
  for (const dish of dishes) {
    const restaurant = byId.get(dish.restaurant_id)
    assert.ok(restaurant, dish.restaurant_id)
    const path = dishPhoto(map, dish.name, restaurant.cuisine, restaurant.id)
    assert.equal(existsSync(new URL(`../public${path}`, import.meta.url)), true, path)
  }
})