import type { Profile, ProfileInput } from './api'

export function sameCity(first: string, second: string): boolean {
  return first.trim().toLocaleLowerCase() === second.trim().toLocaleLowerCase()
}

export function supportedCity(cities: string[], city: string): boolean {
  return cities.some(candidate => sameCity(candidate, city))
}

export function selectDraftCity(value: ProfileInput, city: string): ProfileInput {
  return { ...value, city, address: value.city && !sameCity(value.city, city) ? '' : value.address }
}

export function locationError(
  original: Profile | null,
  value: ProfileInput,
  cities: string[],
  cartItems: number | null,
): string | null {
  if (!supportedCity(cities, value.city)) return 'Please select a supported delivery city.'
  if (!value.address.trim()) return 'Please enter a delivery address for your selected city.'
  if (original && !sameCity(original.city, value.city)) {
    if (cartItems === null) return 'Your cart could not be checked. Please refresh it before changing city.'
    if (cartItems > 0) return 'Remove the items in your cart before changing your delivery city.'
  }
  return null
}