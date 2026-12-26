import { useState } from 'react'
import { ArrowLeft, ArrowRight, Check, Leaf, MapPin, ShieldCheck } from 'lucide-react'
import type { FormEvent } from 'react'
import type { Diet, Profile, ProfileInput } from './api'
import { locationError, selectDraftCity, supportedCity } from './deliveryCity'

const diets: { value: Diet; label: string }[] = [
  { value: 'veg', label: 'Vegetarian' }, { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' }, { value: 'nonveg', label: 'Non-vegetarian' },
]
const allergens = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish']

export const initialProfile: ProfileInput = { address: '', city: '', diet: 'veg', allergens: [], default_budget: 500 }
const labelAllergen = (value: string) => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())

export function Brand({ light = false }: { light?: boolean }) {
  return <div className={`brand ${light ? 'brand-light' : ''}`}><span className="brand-mark"><Leaf size={19} strokeWidth={2.2} /></span><span>twiggy<span className="brand-genie">genie</span><small>YOUR FOOD, SORTED.</small></span></div>
}

function Preferences({ value, onChange, cities }: { value: ProfileInput; onChange: (value: ProfileInput) => void; cities: string[] }) {
  const [extras, setExtras] = useState(value.allergens.filter(item => !allergens.includes(item)).join(', '))
  function toggleAllergen(item: string) {
    onChange({ ...value, allergens: value.allergens.includes(item) ? value.allergens.filter(x => x !== item) : [...value.allergens, item] })
  }
  return <div className="preferences">
    <div className="form-grid">
      <label className="field field-wide">Delivery address<input required maxLength={500} placeholder="House, street, neighbourhood" value={value.address} onChange={event => onChange({ ...value, address: event.target.value })} />{value.city && !value.address && <span className="subtle">Enter a delivery address for {value.city}.</span>}</label>
      <label className="field">City<select required value={value.city} onChange={event => onChange(selectDraftCity(value, event.target.value))}><option value="">Select a delivery city</option>{value.city && !cities.includes(value.city) && <option value={value.city} disabled={!supportedCity(cities, value.city)}>{value.city}{cities.length === 0 ? ' (availability unknown)' : supportedCity(cities, value.city) ? '' : ' (not supported)'}</option>}{cities.map(city => <option key={city} value={city}>{city}</option>)}</select></label>
      <label className="field">Default budget <span className="subtle">per order</span><div className="input-prefix"><span>₹</span><input aria-label="Default budget in rupees" type="number" min="1" step="1" required value={value.default_budget} onChange={event => onChange({ ...value, default_budget: Number(event.target.value) })} /></div></label>
    </div>
    <fieldset className="preference-field"><legend>How do you eat?</legend><div className="choice-grid">{diets.map(diet => <label className={`choice ${value.diet === diet.value ? 'choice-selected' : ''}`} key={diet.value}><input type="radio" name="diet" value={diet.value} checked={value.diet === diet.value} onChange={() => onChange({ ...value, diet: diet.value })} /><span>{diet.label}</span>{value.diet === diet.value && <Check size={15} />}</label>)}</div></fieldset>
    <fieldset className="preference-field"><legend>Allergies <span className="subtle">select all that apply</span></legend><div className="allergen-grid">{allergens.map(item => <label key={item} className={`allergen ${value.allergens.includes(item) ? 'allergen-selected' : ''}`}><input type="checkbox" checked={value.allergens.includes(item)} onChange={() => toggleAllergen(item)} />{labelAllergen(item)}</label>)}</div></fieldset>
    <label className="field other-allergens">Other allergens <span className="subtle">comma separated</span><input placeholder="e.g. sesame" value={extras} onChange={event => { setExtras(event.target.value); onChange({ ...value, allergens: [...value.allergens.filter(item => allergens.includes(item)), ...event.target.value.split(',').map(item => item.trim().toLowerCase()).filter(Boolean)] }) }} /></label>
  </div>
}

type AuthProps = { onSubmit: (mode: 'login' | 'signup', email: string, password: string, profile: ProfileInput) => Promise<void>; sessionMessage: string; cities: string[]; cityError: string; onRetryCities: () => void }

export function Auth({ onSubmit, sessionMessage, cities, cityError, onRetryCities }: AuthProps) {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState<ProfileInput>(initialProfile)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (mode === 'signup') {
      const error = locationError(null, profile, cities, 0)
      if (error || profile.default_budget < 1) { setError(error || 'Please enter a valid budget.'); return }
    }
    setBusy(true); setError('')
    try { await onSubmit(mode, email, password, profile) }
    catch (err) { setError(err instanceof Error ? err.message : 'Something went wrong.') }
    finally { setBusy(false) }
  }
  return <main className="auth-page">
    <section className="auth-form-side"><div className="auth-top"><Brand /><div className="auth-top-right">GOOD FOOD, GOOD MOOD <span>✦</span></div></div>
      <div className={`auth-content ${mode === 'signup' ? 'auth-content-wide' : ''}`}>
        <div className="eyebrow"><span className="eyebrow-dot" /> A LITTLE HELP FOR THE HUNGRY</div>
        <h1>{mode === 'login' ? <>Good to see<br /><em>you again.</em></> : <>Let’s get to<br /><em>know you.</em></>}</h1>
        <p className="auth-intro">{mode === 'login' ? 'Your next great meal is just a conversation away.' : 'A few details, and Genie can find food that fits you.'}</p>
        <div className="auth-tabs" role="tablist" aria-label="Account"><button type="button" role="tab" aria-selected={mode === 'login'} className={mode === 'login' ? 'active' : ''} onClick={() => { setMode('login'); setError('') }}>Sign in</button><button type="button" role="tab" aria-selected={mode === 'signup'} className={mode === 'signup' ? 'active' : ''} onClick={() => { setMode('signup'); setError('') }}>Create account</button></div>
        {(sessionMessage || error) && <div className="form-error" role="alert">{error || sessionMessage}</div>}
        <form onSubmit={submit} className="account-form"><label className="field">Email address<input type="email" autoComplete="email" required maxLength={320} placeholder="you@example.com" value={email} onChange={event => setEmail(event.target.value)} /></label><label className="field">Password<input type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} required minLength={mode === 'signup' ? 8 : undefined} maxLength={128} placeholder={mode === 'signup' ? 'At least 8 characters' : 'Enter your password'} value={password} onChange={event => setPassword(event.target.value)} /></label>
          {mode === 'signup' && <>{cityError && <div className="form-error" role="alert">{cityError} <button type="button" className="city-retry" onClick={onRetryCities}>Try again</button></div>}<Preferences value={profile} onChange={setProfile} cities={cities} /></>}
          <button className="primary-button auth-submit" disabled={busy}>{busy ? 'One moment…' : mode === 'login' ? 'Sign in to Genie' : 'Create my account'}<ArrowRight size={17} /></button>
        </form>
        <p className="auth-foot"><ShieldCheck size={15} /> Your preferences stay yours.</p>
      </div><div className="auth-bottom">MADE FOR YOUR EVERYDAY CRAVINGS <span>© TWIGGY GENIE</span></div>
    </section>
    <aside className="auth-image-side"><img src="https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=1400&q=85" alt="A colourful bowl of fresh food" /><div className="auth-image-overlay" /><div className="auth-image-copy"><div className="image-tag"><MapPin size={14} /> MADE FOR INDIA</div><h2>Less deciding.<br /><em>More delicious.</em></h2><p>A little more time for the good part.</p></div><div className="auth-image-number">01 / THE GOOD PART</div></aside>
  </main>
}

export function ProfileScreen({ profile, onBack, onSave, cities, cartItems, cityError, onRetryCities }: { profile: Profile; onBack: () => void; onSave: (value: ProfileInput) => Promise<void>; cities: string[]; cartItems: number | null; cityError: string; onRetryCities: () => void }) {
  const [value, setValue] = useState<ProfileInput>({ address: profile.address || '', city: profile.city, diet: profile.diet, allergens: profile.allergens, default_budget: profile.default_budget })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('')
    const invalid = locationError(profile, value, cities, cartItems)
    if (invalid) { setError(invalid); return }
    setBusy(true)
    try { await onSave(value) } catch (err) { setError(err instanceof Error ? err.message : 'Could not save your profile.') } finally { setBusy(false) }
  }
  return <section className="profile-screen"><button className="text-back" onClick={onBack}><ArrowLeft size={16} /> Back to chat</button><div className="eyebrow"><span className="eyebrow-dot" /> YOUR PREFERENCES</div><h1>Your food, your way.</h1><p className="section-copy">The little details that make every order feel right.</p><form className="profile-form" onSubmit={submit}>{cityError && <div className="form-error" role="alert">{cityError} <button type="button" className="city-retry" onClick={onRetryCities}>Try again</button></div>}{error && <div className="form-error" role="alert">{error}</div>}<Preferences value={value} onChange={setValue} cities={cities} /><div className="profile-actions"><button className="secondary-button" type="button" onClick={onBack}>Cancel</button><button className="primary-button" disabled={busy}>{busy ? 'Saving…' : 'Save preferences'} <ArrowRight size={16} /></button></div></form></section>
}