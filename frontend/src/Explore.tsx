import { useEffect, useState } from 'react'
import type { SyntheticEvent } from 'react'
import { ArrowLeft, ArrowRight, Clock3, Filter, Flame, Minus, Plus, Search, ShoppingBag, Star, Trash2, UtensilsCrossed } from 'lucide-react'
import { request } from './api'
import type { Cart, Dish, Menu, Profile, Restaurant, RestaurantSearch } from './api'
import { emptyFilters, filterQuery, matchesDiet } from './exploreFilters'
import type { Filters } from './exploreFilters'
import { dishPhoto, loadPhotoMap, restaurantPhoto } from './photoMap'
import type { PhotoMap } from './photoMap'
import './explore.css'

type Props = {
  token: string
  profile: Profile
  cart: Cart | null
  disabled: boolean
  actionError: string
  unsupportedCity: boolean
  onSelectCity: () => void
  onChangeDish: (dish: Dish, quantity: number) => void
  onError: (error: unknown) => string
  onCheckout: () => void
}

const cuisines = ['Biryani', 'Chinese', 'Desserts', 'Healthy', 'North Indian', 'Seafood', 'South Indian', 'Street Food']
const money = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

function imageFallback(event: SyntheticEvent<HTMLImageElement>) {
  event.currentTarget.style.visibility = 'hidden'
}

function DishCard({ dish, cuisine, restaurantId, photoMap, cart, disabled, onChange }: { dish: Dish; cuisine: string; restaurantId: string; photoMap: PhotoMap | null; cart: Cart | null; disabled: boolean; onChange: (dish: Dish, quantity: number) => void }) {
  const item = cart?.items.find(entry => entry.dish_id === dish.id)
  return <article className="menu-dish">
    <div className="menu-dish-main">
      <div className="dish-tags"><span className={`diet-indicator ${dish.veg_type === 'nonveg' ? 'diet-nonveg' : dish.veg_type === 'egg' ? 'diet-egg' : ''}`} aria-label={dish.veg_type} />{dish.jain_friendly && <span className="jain-tag">JAIN FRIENDLY</span>}</div>
      <h3>{dish.name}</h3><div className="menu-price">{money(dish.price)}</div>
      <div className="dish-details"><span><Flame size={13} /> Spice {dish.spice_level}/5</span><span><Clock3 size={13} /> {dish.delivery_eta_minutes} min</span></div>
      <p className="allergen-note">{dish.allergens.length ? `Contains: ${dish.allergens.map(item => item.replaceAll('_', ' ')).join(', ')}` : 'No listed allergens'}</p>
    </div>
    <div className="menu-dish-side"><div className="menu-dish-image"><span className="food-image-fallback"><UtensilsCrossed size={19} /></span>{photoMap && <img src={dishPhoto(photoMap, dish.name, cuisine, restaurantId)} alt="Representative food photograph" loading="lazy" decoding="async" onError={imageFallback} />}</div><div className="dish-controls">{item ? <div className="explore-stepper"><button title={`Remove one ${dish.name}`} aria-label={`Remove one ${dish.name}`} disabled={disabled} onClick={() => onChange(dish, item.quantity - 1)}><Minus size={15} /></button><strong>{item.quantity}</strong><button title={`Add one ${dish.name}`} aria-label={`Add one ${dish.name}`} disabled={disabled || item.quantity >= 99} onClick={() => onChange(dish, item.quantity + 1)}><Plus size={15} /></button></div> : <button className="add-dish" disabled={disabled} onClick={() => onChange(dish, 1)}>ADD <Plus size={15} /></button>}{item && <button className="remove-dish" disabled={disabled} title={`Remove ${dish.name}`} aria-label={`Remove ${dish.name}`} onClick={() => onChange(dish, 0)}><Trash2 size={14} /> Remove</button>}</div></div>
  </article>
}

export default function Explore({ token, profile, cart, disabled, actionError, unsupportedCity, onSelectCity, onChangeDish, onError, onCheckout }: Props) {
  const [filters, setFilters] = useState<Filters>(emptyFilters)
  const [query, setQuery] = useState('')
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [selected, setSelected] = useState<Restaurant | null>(null)
  const [menu, setMenu] = useState<Menu | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [photoMap, setPhotoMap] = useState<PhotoMap | null>(null)

  useEffect(() => {
    let active = true
    loadPhotoMap()
      .then(map => { if (active) setPhotoMap(map) })
      .catch(() => { if (active) setPhotoMap(null) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (unsupportedCity) { setRestaurants([]); setLoading(false); return }
    let active = true
    setLoading(true); setError('')
    request<RestaurantSearch>(`/restaurants/search${filterQuery(filters)}`, { token })
      .then(result => {
        if (!active) return
        setRestaurants(result.results.map(restaurant => ({ ...restaurant, dishes: restaurant.dishes.filter(dish => matchesDiet(dish, filters.diet)) })).filter(restaurant => restaurant.dishes.length > 0))
      })
      .catch(reason => { if (active) setError(onError(reason)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, profile.city, filters, unsupportedCity])

  useEffect(() => {
    if (!selected || unsupportedCity) return
    let active = true
    setLoading(true); setError(''); setMenu(null)
    request<Menu>(`/restaurants/${encodeURIComponent(selected.id)}/menu${filterQuery(filters)}`, { token })
      .then(result => { if (active) setMenu({ ...result, dishes: result.dishes.filter(dish => matchesDiet(dish, filters.diet)) }) })
      .catch(reason => { if (active) setError(onError(reason)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, selected, filters, unsupportedCity])

  if (unsupportedCity) return <section className="explore-panel"><div className="explore-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> DELIVERY LOCATION</div><h1>Choose where to explore.</h1><p>We don’t currently deliver to {profile.city}.</p></div></div><div className="explore-content"><div className="city-warning" role="status"><span>Please select a supported delivery city to see restaurants.</span></div><button className="primary-button" onClick={onSelectCity}>Choose a delivery city <ArrowRight size={16} /></button></div></section>

  const visible = restaurants.filter(restaurant => `${restaurant.name} ${restaurant.cuisine}`.toLowerCase().includes(query.trim().toLowerCase()))
  return <section className="explore-panel">
    {actionError && <div className="explore-action-error inline-error" role="alert">{actionError}</div>}
    {selected ? <>
      <div className="explore-menu-header"><button className="text-back explore-back" onClick={() => { setSelected(null); setMenu(null); setError('') }}><ArrowLeft size={16} /> All restaurants</button><div className="eyebrow"><span className="eyebrow-dot" /> {selected.cuisine.toUpperCase()} · {selected.city.toUpperCase()}</div><h1>{selected.name}</h1><p><Star size={15} fill="currentColor" /> {selected.rating.toFixed(1)} <span>·</span> {selected.cuisine} <span>·</span> {selected.city}</p></div>
      <div className="explore-scroll"><div className="menu-content"><div className="menu-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> SOMETHING GOOD AWAITS</div><h2>The menu</h2></div><span>{menu?.dishes.length ?? 0} DISHES</span></div><p className="menu-disclaimer">Representative photos, not actual restaurant photos. Allergens shown are those listed in the catalogue; please check with the restaurant for cross-contamination.</p>{error && <div className="inline-error" role="alert">{error}</div>}{loading ? <div className="explore-loading">Finding the good stuff…</div> : menu?.dishes.length ? <div className="menu-list">{menu.dishes.map(dish => <DishCard key={dish.id} dish={dish} cuisine={selected.cuisine} restaurantId={selected.id} photoMap={photoMap} cart={cart} disabled={disabled} onChange={onChangeDish} />)}</div> : <div className="explore-empty"><UtensilsCrossed size={24} /><h3>No matching dishes</h3><p>Try adjusting your filters to see other options.</p></div>}</div></div>
    </> : <>
      <div className="explore-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> GOOD FOOD IS CLOSE BY</div><h1>Find your next favourite.</h1><p>Explore restaurants delivering to {profile.city}.</p></div><span className="explore-heading-mark"><UtensilsCrossed size={21} /></span></div>
      <div className="explore-filters"><label className="explore-search"><Search size={18} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search restaurants or cuisines" aria-label="Search restaurants or cuisines" /></label><div className="filter-row"><span className="filter-label"><Filter size={14} /> FILTERS</span><label><span className="sr-only">Cuisine</span><select value={filters.cuisine} onChange={event => setFilters({ ...filters, cuisine: event.target.value })}><option value="">All cuisines</option>{cuisines.map(cuisine => <option key={cuisine}>{cuisine}</option>)}</select></label><label><span className="sr-only">Dietary preference</span><select value={filters.diet} onChange={event => setFilters({ ...filters, diet: event.target.value })}><option value="">All diets</option><option value="veg">Vegetarian</option><option value="jain">Jain friendly</option><option value="egg">Egg dishes</option><option value="nonveg">Non-vegetarian</option></select></label><label><span className="sr-only">Maximum dish price</span><select value={filters.maxPrice} onChange={event => setFilters({ ...filters, maxPrice: event.target.value })}><option value="">Any price</option><option value="150">Up to ₹150</option><option value="300">Up to ₹300</option><option value="500">Up to ₹500</option></select></label><label><span className="sr-only">Minimum restaurant rating</span><select value={filters.minRating} onChange={event => setFilters({ ...filters, minRating: event.target.value })}><option value="">Any rating</option><option value="3">3.0+ stars</option><option value="4">4.0+ stars</option><option value="4.5">4.5+ stars</option></select></label><label><span className="sr-only">Maximum delivery time</span><select value={filters.maxEta} onChange={event => setFilters({ ...filters, maxEta: event.target.value })}><option value="">Any delivery time</option><option value="30">Under 30 min</option><option value="45">Under 45 min</option><option value="60">Under 60 min</option></select></label>{Object.values(filters).some(Boolean) && <button className="clear-filters" onClick={() => setFilters(emptyFilters)}>Clear</button>}</div></div>
      <div className="explore-scroll"><div className="explore-content"><div className="explore-list-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> FRESH FINDS</div><h2>Restaurants for you</h2></div><span>{visible.length} {visible.length === 1 ? 'PLACE' : 'PLACES'}</span></div><p className="image-disclaimer">Representative photos, not actual restaurant photos. Results respect your saved preferences. <a href="/images/credits.html" target="_blank" rel="noreferrer">Photo credits</a></p>{error && <div className="inline-error" role="alert">{error}</div>}{loading ? <div className="explore-loading">Looking for delicious things…</div> : visible.length ? <div className="restaurant-grid">{visible.map(restaurant => <button key={restaurant.id} className="restaurant-card" onClick={() => { setSelected(restaurant); setError('') }}><div className="restaurant-image"><span className="food-image-fallback"><UtensilsCrossed size={24} /></span>{photoMap && <img src={restaurantPhoto(photoMap, restaurant.cuisine, restaurant.id)} alt="Representative food photograph" loading="lazy" decoding="async" onError={imageFallback} />}<span className="restaurant-image-label">{restaurant.cuisine}</span></div><div className="restaurant-card-body"><div className="restaurant-title"><strong>{restaurant.name}</strong><ArrowRight size={16} /></div><p>{restaurant.cuisine} · {restaurant.city}</p><div className="restaurant-meta"><span><Star size={13} fill="currentColor" /> {restaurant.rating.toFixed(1)}</span><span><Clock3 size={13} /> From {Math.min(...restaurant.dishes.map(dish => dish.delivery_eta_minutes))} min</span><span>From {money(Math.min(...restaurant.dishes.map(dish => dish.price)))}</span></div></div></button>)}</div> : <div className="explore-empty"><Search size={24} /><h3>No restaurants found</h3><p>Try another search or adjust your filters.</p></div>}</div></div>
    </>}
    {cart && cart.items.length > 0 && <button className="explore-cart-bar" disabled={disabled} onClick={onCheckout}><ShoppingBag size={17} /><span>{cart.items.reduce((sum, item) => sum + item.quantity, 0)} items · {money(cart.total)}</span><strong>Review cart <ArrowRight size={16} /></strong></button>}
  </section>
}