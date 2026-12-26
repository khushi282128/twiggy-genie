export type PhotoMap = {
  cuisineImages: Record<string, string[]>
  dishImages: Record<string, string>
  baseDishImages: Record<string, string>
  credits: string
}

export async function loadPhotoMap(): Promise<PhotoMap> {
  const response = await fetch('/images/image-map.json', { cache: 'force-cache' })
  if (!response.ok) throw new Error('Photo map could not be loaded.')
  return response.json() as Promise<PhotoMap>
}

export function restaurantPhoto(map: PhotoMap, cuisine: string, restaurantId: string): string {
  const choices = map.cuisineImages[cuisine]
  if (!choices?.length) {
    return map.dishImages['Sprouts Chaat'] || map.cuisineImages.Healthy?.[0] || '/images/sprouts-chaat.webp'
  }
  const index = [...restaurantId].reduce((sum, character) => sum + character.charCodeAt(0), 0) % choices.length
  return choices[index]
}

export function dishPhoto(map: PhotoMap, dishName: string, cuisine: string, restaurantId: string): string {
  if (map.dishImages[dishName]) return map.dishImages[dishName]
  const base = dishName
    .replace(/\s+(Combo|Large|Regular|Special)$/i, '')
    .replace(/^(.*)\s+(Combo|Large|Regular|Special)$/i, '$1')
  if (map.baseDishImages[base]) return map.baseDishImages[base]
  if (map.baseDishImages[dishName]) return map.baseDishImages[dishName]
  return restaurantPhoto(map, cuisine, restaurantId)
}
