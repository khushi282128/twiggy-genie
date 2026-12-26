import { useState } from 'react'
import type { FormEvent } from 'react'
import { MapPin, X } from 'lucide-react'
import type { Profile, ProfileInput } from './api'
import { locationError, sameCity, selectDraftCity, supportedCity } from './deliveryCity'

type Props = {
  profile: Profile
  cities: string[]
  cityError: string
  cartItems: number | null
  onRetryCities: () => void
  onClose: () => void
  onSave: (value: ProfileInput) => Promise<void>
}

export default function DeliveryCitySelector({ profile, cities, cityError, cartItems, onRetryCities, onClose, onSave }: Props) {
  const [value, setValue] = useState<ProfileInput>({
    address: profile.address || '', city: profile.city, diet: profile.diet,
    allergens: profile.allergens, default_budget: profile.default_budget,
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const changedCity = !sameCity(profile.city, value.city)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const invalid = locationError(profile, value, cities, cartItems)
    if (invalid) { setError(invalid); return }
    setError(''); setBusy(true)
    try { await onSave(value); onClose() }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not update your location.') }
    finally { setBusy(false) }
  }

  return <div className="checkout-overlay" role="presentation">
    <section className="checkout-dialog location-dialog" role="dialog" aria-modal="true" aria-labelledby="delivery-city-title">
      <div className="checkout-dialog-head"><div><div className="eyebrow"><span className="eyebrow-dot" /> DELIVERY LOCATION</div><h2 id="delivery-city-title">Where are we delivering?</h2></div><button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close delivery location" title="Close delivery location"><X size={20} /></button></div>
      {cityError && <div className="form-error" role="alert">{cityError} <button type="button" className="city-retry" onClick={onRetryCities}>Try again</button></div>}
      {!cityError && cities.length > 0 && !supportedCity(cities, profile.city) && <div className="city-warning" role="status"><MapPin size={16} /><span>We don’t currently deliver to {profile.city}. Please select a supported city.</span></div>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <form className="location-form" onSubmit={submit}>
        <label className="field">Delivery city<select required value={value.city} onChange={event => { setValue(selectDraftCity(value, event.target.value)); setError('') }}><option value="">Select a delivery city</option>{value.city && !cities.includes(value.city) && <option value={value.city} disabled={!supportedCity(cities, value.city)}>{value.city}{cities.length === 0 ? ' (availability unknown)' : supportedCity(cities, value.city) ? '' : ' (not supported)'}</option>}{cities.map(city => <option key={city} value={city}>{city}</option>)}</select></label>
        <label className="field">Delivery address<input required maxLength={500} placeholder="House, street, neighbourhood" value={value.address} onChange={event => setValue({ ...value, address: event.target.value })} /></label>
        {changedCity && <p className="location-note">Enter your delivery address for {value.city}. Your saved location changes only when you save.</p>}
        {changedCity && cartItems !== null && cartItems > 0 && <p className="location-note location-note-warning">Remove the items in your cart before changing city.</p>}
        <div className="checkout-actions"><button className="secondary-button" type="button" disabled={busy} onClick={onClose}>Cancel</button><button className="primary-button" disabled={busy || Boolean(cityError)}>{busy ? 'Saving…' : 'Save location'}</button></div>
      </form>
    </section>
  </div>
}