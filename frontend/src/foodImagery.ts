const cuisineImages: Record<string, readonly [string, string]> = {
  biryani: ['biryani-rice.svg', 'biryani-pot.svg'],
  chinese: ['chinese-noodles.svg', 'chinese-rice.svg'],
  desserts: ['dessert-gulab.svg', 'dessert-brownie.svg'],
  healthy: ['healthy-salad.svg', 'healthy-bowl.svg'],
  'north indian': ['north-paneer.svg', 'north-thali.svg'],
  seafood: ['seafood-fish.svg', 'seafood-prawn.svg'],
  'south indian': ['south-dosa.svg', 'south-idli.svg'],
  'street food': ['street-pav.svg', 'street-chaat.svg'],
}

const dishRules: Array<[RegExp, string]> = [
  [/biryani/i, 'biryani-rice.svg'],
  [/hakka|noodles/i, 'chinese-noodles.svg'],
  [/fried rice/i, 'chinese-rice.svg'],
  [/manchurian|kung pao|chilli paneer/i, 'chinese-stirfry.svg'],
  [/dosa/i, 'south-dosa.svg'],
  [/idli|sambar/i, 'south-idli.svg'],
  [/medu vada/i, 'south-vada.svg'],
  [/salad|sprouts/i, 'healthy-salad.svg'],
  [/khichdi|quinoa|grilled chicken bowl/i, 'healthy-bowl.svg'],
  [/thali|paratha|bhature|jeera rice/i, 'north-thali.svg'],
  [/dal makhani/i, 'north-dal.svg'],
  [/paneer|butter chicken|rogan josh/i, 'north-paneer.svg'],
  [/pani puri|bhel puri|chaat/i, 'street-chaat.svg'],
  [/vada pav|dabeli/i, 'street-vada.svg'],
  [/pav bhaji|kathi roll/i, 'street-pav.svg'],
  [/rasmalai/i, 'dessert-rasmalai.svg'],
  [/gulab jamun|custard/i, 'dessert-gulab.svg'],
  [/brownie|chikki/i, 'dessert-brownie.svg'],
  [/fish/i, 'seafood-fish.svg'],
  [/prawn|crab/i, 'seafood-prawn.svg'],
]

function asset(name: string): string {
  return `/food/${name}`
}

export function restaurantIllustration(cuisine: string, restaurantId: string): string {
  const choices = cuisineImages[cuisine.trim().toLowerCase()] ?? cuisineImages.healthy
  const index = [...restaurantId].reduce((sum, character) => sum + character.charCodeAt(0), 0) % choices.length
  return asset(choices[index])
}

export function dishIllustration(name: string, cuisine: string, restaurantId: string): string {
  const matched = dishRules.find(([pattern]) => pattern.test(name))
  return matched ? asset(matched[1]) : restaurantIllustration(cuisine, restaurantId)
}