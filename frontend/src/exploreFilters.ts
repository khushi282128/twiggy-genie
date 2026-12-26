import type { Dish } from './api'

export type Filters = { cuisine: string; diet: string; maxPrice: string; minRating: string; maxEta: string }
export const emptyFilters: Filters = { cuisine: '', diet: '', maxPrice: '', minRating: '', maxEta: '' }

export function filterQuery(filters: Filters): string {
  const params = new URLSearchParams()
  if (filters.cuisine) params.set('cuisine', filters.cuisine)
  if (filters.diet) params.set('dish_type', filters.diet === 'jain' ? 'veg' : filters.diet)
  if (filters.maxPrice) params.set('max_price', filters.maxPrice)
  if (filters.minRating) params.set('min_rating', filters.minRating)
  if (filters.maxEta) params.set('max_delivery_eta', String(Number(filters.maxEta) - 1))
  const query = params.toString()
  return query ? `?${query}` : ''
}

export function matchesDiet(dish: Dish, diet: string): boolean {
  return diet !== 'jain' || (dish.veg_type === 'veg' && dish.jain_friendly)
}