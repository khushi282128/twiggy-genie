import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight, Check, ChevronDown, CircleAlert, Clock3, LogOut, MapPin, Menu,
  MessageCircle, Minus, Plus, RefreshCw, Send, Settings2, ShieldCheck, Store,
  ShoppingBag, Sparkles, UtensilsCrossed, X,
} from 'lucide-react'
import type { FormEvent } from 'react'
import { Auth, Brand, ProfileScreen } from './Account'
import Explore from './Explore'
import ManualCart from './ManualCart'
import ManualCheckout from './ManualCheckout'
import DeliveryCitySelector from './DeliveryCitySelector'
import { nextCheckoutStep } from './checkout'
import { locationError, sameCity, supportedCity } from './deliveryCity'
import type { ManualPreview } from './checkout'
import { ApiError, request, streamChat } from './api'
import type { Cart, ChatEvent, Order, OrderPreview, Profile, ProfileInput } from './api'
import './dashboard.css'

type Message = { id: string; role: 'user' | 'assistant' | 'tool'; text: string; status?: string }
type Conversation = { id: string; title: string; messages: Message[]; approval: 'preview' | 'high' | null }
type AuthResponse = { access_token: string }

const prompts = [
  { title: 'Something spicy', detail: 'A little heat, please', text: 'Find me something spicy under 300', image: 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=240&q=80' },
  { title: 'A light lunch', detail: 'Fresh & satisfying', text: 'Find me a light vegetarian lunch', image: 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=240&q=80' },
  { title: 'Comfort food', detail: 'The good kind of cozy', text: 'Find me some comforting food', image: 'https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=240&q=80' },
]
const toolLabels: Record<string, string> = {
  search_restaurants: 'Searching restaurants', get_menu: 'Checking the menu', add_to_cart: 'Adding to your cart',
  update_cart_item: 'Updating your cart', remove_cart_item: 'Updating your cart', view_cart: 'Checking your cart',
  preview_order: 'Preparing your preview', place_order: 'Placing your order', track_order: 'Checking your order',
  cancel_order: 'Cancelling your order',
}
const money = (amount: number) => `₹${amount.toLocaleString('en-IN')}`
const newConversation = (): Conversation => ({ id: crypto.randomUUID(), title: 'New conversation', messages: [], approval: null })
const safeText = (text: string) => text
  .replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g, '[hidden]')
  .replace(/\bconfirmation[_ -]?id\s*[:=]\s*[\w-]+/gi, 'confirmation: [hidden]')
  .replace(/\bOrder\s+[0-9a-f]{8}-[0-9a-f-]{27,}\s*:/gi, 'Order:')
  .replace(/\s*\((?:D\d{4}|R\d{3})\)/gi, '')

export default function Dashboard() {
  const [token, setToken] = useState<string | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [sessionMessage, setSessionMessage] = useState('')
  const [cities, setCities] = useState<string[]>([])
  const [cityError, setCityError] = useState('')
  const [cityRetry, setCityRetry] = useState(0)
  const [locationOpen, setLocationOpen] = useState(false)
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState('')
  const [cart, setCart] = useState<Cart | null>(null)
  const [cartError, setCartError] = useState('')
  const [order, setOrder] = useState<Order | null>(null)
  const [orderId, setOrderId] = useState<string | null>(null)
  const [orderError, setOrderError] = useState('')
  const [cancelOpen, setCancelOpen] = useState(false)
  const [view, setView] = useState<'chat' | 'explore' | 'profile'>('chat')
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [cartOpen, setCartOpen] = useState(false)
  const [manualPreview, setManualPreview] = useState<ManualPreview | null>(null)
  const [manualBusy, setManualBusy] = useState(false)
  const [manualError, setManualError] = useState('')
  const busyRef = useRef(false)
  const manualBusyRef = useRef(false)
  const cartRequestRef = useRef(0)
  const tokenRef = useRef<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const active = conversations.find(conversation => conversation.id === activeId)

  useEffect(() => {
    let active = true
    request<string[]>('/restaurants/cities')
      .then(result => { if (active) { setCities(result); setCityError(result.length ? '' : 'No delivery cities are available.') } })
      .catch(() => { if (active) setCityError('Could not load delivery cities.') })
    return () => { active = false }
  }, [cityRetry])

  function retryCities() { setCityRetry(previous => previous + 1) }

  function signOut(message = '') {
    cartRequestRef.current += 1
    tokenRef.current = null
    setToken(null); setProfile(null); setConversations([]); setActiveId(''); setCart(null)
    setOrder(null); setOrderId(null); setSessionMessage(message); setView('chat'); setInput(''); setCartError(''); setOrderError(''); setManualPreview(null); setManualError('')
    setMenuOpen(false); setCartOpen(false); setLocationOpen(false)
  }

  function handleError(error: unknown): string {
    if (error instanceof ApiError && error.status === 401) {
      signOut('Your session expired. Please sign in again.')
      return 'Your session expired. Please sign in again.'
    }
    return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
  }

  async function authenticate(mode: 'login' | 'signup', email: string, password: string, preferences: ProfileInput) {
    try {
      const body = mode === 'login' ? { email, password } : { email, password, ...preferences }
      const auth = await request<AuthResponse>(`/auth/${mode}`, { method: 'POST', body })
      const [nextProfile, nextCart] = await Promise.all([
        request<Profile>('/profile', { token: auth.access_token }),
        request<Cart>('/cart', { token: auth.access_token }),
      ])
      const conversation = newConversation()
      tokenRef.current = auth.access_token
      setToken(auth.access_token); setProfile(nextProfile); setCart(nextCart)
      setConversations([conversation]); setActiveId(conversation.id); setSessionMessage('')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) throw new Error('Email or password is incorrect.')
      throw error
    }
  }

  async function saveProfile(value: ProfileInput, keepView = false) {
    if (!token || !profile) return
    if (manualBusyRef.current || busyRef.current) throw new Error('Please wait for the current action to finish.')
    manualBusyRef.current = true; setManualBusy(true)
    try {
      let cartItems = cart ? cart.items.length : null
      if (!sameCity(profile.city, value.city)) {
        const latestCart = await request<Cart>('/cart', { token })
        cartItems = latestCart.items.length
        cartRequestRef.current += 1
        if (tokenRef.current === token) setCart(latestCart)
      }
      const invalid = locationError(profile, value, cities, cartItems)
      if (invalid) throw new Error(invalid)
      const updated = await request<Profile>('/profile', { method: 'PUT', token, body: value })
      setProfile(updated); if (!keepView) setView('chat'); setManualPreview(null)
      setConversations(previous => previous.map(conversation => ({ ...conversation, approval: null })))
      await refreshCart(token)
    } catch (error) { throw new Error(handleError(error)) }
    finally { manualBusyRef.current = false; setManualBusy(false) }
  }

  async function refreshCart(currentToken: string) {
    const requestId = ++cartRequestRef.current
    try { const nextCart = await request<Cart>('/cart', { token: currentToken }); if (tokenRef.current === currentToken && requestId === cartRequestRef.current) { setCart(nextCart); setCartError('') } }
    catch (error) { if (tokenRef.current === currentToken && requestId === cartRequestRef.current) setCartError(handleError(error)) }
  }

  function cartChanged(updated: Cart, currentToken: string) {
    if (tokenRef.current !== currentToken) return
    cartRequestRef.current += 1
    setCart(updated); setCartError(''); setManualPreview(null); setManualError('')
    setConversations(previous => previous.map(conversation => ({ ...conversation, approval: null })))
  }

  function switchView(next: 'chat' | 'explore' | 'profile') {
    if (busyRef.current || manualBusyRef.current) return
    setView(next); setMenuOpen(false); setManualPreview(null); setManualError('')
    if (token) void refreshCart(token)
  }

  async function changeManualQuantity(dishId: string, quantity: number) {
    if (!token || manualBusyRef.current || busyRef.current) return
    const existing = cart?.items.find(item => item.dish_id === dishId)
    if (quantity === 0 && !existing) return
    manualBusyRef.current = true; setManualBusy(true); setManualError('')
    try {
      const path = existing ? `/cart/items/${encodeURIComponent(dishId)}` : '/cart/items'
      const method = quantity === 0 ? 'DELETE' : existing ? 'PATCH' : 'POST'
      const body = quantity === 0 ? undefined : existing ? { quantity } : { dish_id: dishId, quantity }
      const updated = await request<Cart>(path, {
        token, method, body,
      })
      cartChanged(updated, token)
    } catch (error) { if (tokenRef.current === token) setManualError(handleError(error)) }
    finally { manualBusyRef.current = false; setManualBusy(false) }
  }

  async function openManualPreview() {
    if (!token || !cart?.items.length || manualBusyRef.current || busyRef.current) return
    manualBusyRef.current = true; setManualBusy(true); setManualError(''); setCartOpen(false)
    try {
      const preview = await request<OrderPreview>('/orders/preview', { token, method: 'POST', body: {} })
      const latest = await request<Cart>('/cart', { token })
      if (tokenRef.current !== token) return
      const previewItems = preview.items.map(item => `${item.dish_id}:${item.quantity}:${item.unit_price}`).sort().join('|')
      const cartItems = latest.items.map(item => `${item.dish_id}:${item.quantity}:${item.unit_price}`).sort().join('|')
      if (previewItems !== cartItems || preview.total !== latest.total) throw new Error('Your cart changed. Please review it again.')
      cartRequestRef.current += 1; setCart(latest)
      setManualPreview({ preview, cartVersion: latest.version, secondApproval: false })
    } catch (error) { if (tokenRef.current === token) setManualError(handleError(error)) }
    finally { manualBusyRef.current = false; setManualBusy(false) }
  }

  async function confirmManualOrder() {
    if (!token || !manualPreview || manualBusyRef.current || busyRef.current) return
    const nextStep = nextCheckoutStep(manualPreview, cart?.version, Date.now())
    if (nextStep === 'expired') {
      setManualPreview(null); setManualError('Your preview expired or the cart changed. Please review it again.'); return
    }
    if (nextStep === 'second') {
      setManualPreview({ ...manualPreview, secondApproval: true }); return
    }
    manualBusyRef.current = true; setManualBusy(true); setManualError('')
    const confirmationId = manualPreview.preview.confirmation_id
    try {
      if (manualPreview.preview.requires_second_confirmation) {
        await request('/orders/confirm-high-value', { token, method: 'POST', body: { confirmation_id: confirmationId } })
      }
      const placed = await request<Order>('/orders', { token, method: 'POST', body: { confirmation_id: confirmationId } })
      if (tokenRef.current !== token) return
      setOrder(placed); setOrderId(placed.id); setManualPreview(null)
      setConversations(previous => previous.map(conversation => ({ ...conversation, approval: null })))
      await refreshCart(token)
    } catch (error) {
      if (tokenRef.current === token) {
        setManualPreview(null)
        setManualError(error instanceof ApiError ? handleError(error) : 'The order status is unknown. Check before trying again.')
        await refreshCart(token)
      }
    } finally { manualBusyRef.current = false; setManualBusy(false) }
  }

  async function refreshOrder(currentToken: string, id: string) {
    try { const nextOrder = await request<Order>(`/orders/${encodeURIComponent(id)}`, { token: currentToken }); if (tokenRef.current === currentToken) { setOrder(nextOrder); setOrderError('') } }
    catch (error) { if (tokenRef.current === currentToken) setOrderError(handleError(error)) }
  }

  useEffect(() => {
    if (!token || !orderId || (order && ['DELIVERED', 'CANCELLED'].includes(order.status))) return
    const timer = window.setInterval(() => { void refreshOrder(token, orderId) }, 20000)
    return () => window.clearInterval(timer)
  }, [token, orderId, order?.status])

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [active?.messages, busy])

  function updateConversation(id: string, update: (conversation: Conversation) => Conversation) {
    setConversations(previous => previous.map(conversation => conversation.id === id ? update(conversation) : conversation))
  }

  function addConversation() {
    if (busyRef.current || manualBusyRef.current) return
    const conversation = newConversation()
    setConversations(previous => [conversation, ...previous]); setActiveId(conversation.id)
    setView('chat'); setMenuOpen(false); setManualPreview(null)
    if (token) void refreshCart(token)
  }

  async function sendMessage(raw: string) {
    const message = raw.trim()
    if (!message || !token || !activeId || busyRef.current || manualBusyRef.current) return
    busyRef.current = true; setBusy(true); setInput('')
    const conversationId = activeId
    const assistantId = crypto.randomUUID()
    let responseText = ''
    let previewCompleted = false
    let toolWasPlace = false
    updateConversation(conversationId, conversation => ({ ...conversation, approval: null, title: conversation.messages.length ? conversation.title : safeText(message).slice(0, 30), messages: [...conversation.messages, { id: crypto.randomUUID(), role: 'user', text: safeText(message) }, { id: assistantId, role: 'assistant', text: '' }] }))
    try {
      await streamChat(token, conversationId, message, (name: string, event: ChatEvent) => {
        if (name === 'tool') {
          const label = toolLabels[event.name || ''] || 'Updating your request'
          if (event.name === 'preview_order' && event.status === 'completed') previewCompleted = true
          if (event.name === 'place_order' && event.status === 'completed') toolWasPlace = true
          updateConversation(conversationId, conversation => {
            const placeholder = conversation.messages.find(item => item.id === assistantId)
            return { ...conversation, messages: [...conversation.messages.filter(item => item.id !== assistantId), { id: crypto.randomUUID(), role: 'tool', text: label, status: event.status }, ...(placeholder ? [placeholder] : [])] }
          })
          if (event.status === 'completed' && ['add_to_cart', 'update_cart_item', 'remove_cart_item', 'place_order'].includes(event.name || '')) {
            setConversations(previous => previous.map(conversation => ({ ...conversation, approval: null })))
            void refreshCart(token)
          }
        }
        if (name === 'text' && typeof event.text === 'string') {
          responseText += event.text
          const foundOrder = responseText.match(/\bOrder\s+([0-9a-f]{8}-[0-9a-f-]{27,})\s*:\s*(?:PLACED|ACCEPTED|PREPARING|OUT_FOR_DELIVERY|DELIVERED|CANCELLED)/i)
          if (foundOrder && toolWasPlace) { setOrderId(foundOrder[1]); void refreshOrder(token, foundOrder[1]) }
          const displayed = safeText(responseText)
          const approval = previewCompleted && /Place this order\? Reply yes to confirm\./i.test(responseText) ? 'preview' : /^This order costs INR \d+, above INR 2000\. Reply yes again/i.test(responseText) ? 'high' : null
          updateConversation(conversationId, conversation => ({ ...conversation, approval, messages: conversation.messages.map(item => item.id === assistantId ? { ...item, text: displayed } : item) }))
        }
        if (name === 'error') {
          const errorMessage = safeText(event.message || 'The request could not be completed. Check your cart before trying again.')
          updateConversation(conversationId, conversation => ({ ...conversation, messages: conversation.messages.map(item => item.id === assistantId ? { ...item, text: errorMessage } : item) }))
        }
      })
    } catch (error) {
      const errorMessage = handleError(error)
      updateConversation(conversationId, conversation => ({ ...conversation, messages: conversation.messages.map(item => item.id === assistantId ? { ...item, text: errorMessage } : item) }))
    } finally {
      await refreshCart(token)
      busyRef.current = false; setBusy(false)
    }
  }

  async function cancelOrder() {
    if (!token || !orderId || manualBusyRef.current || busyRef.current) return
    manualBusyRef.current = true; setManualBusy(true)
    try {
      const result = await request<{ order: Order }>(`/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST', token })
      setOrder(result.order); setCancelOpen(false); setOrderError('')
    } catch (error) { setOrderError(handleError(error)) }
    finally { manualBusyRef.current = false; setManualBusy(false) }
  }

  function submit(event: FormEvent) { event.preventDefault(); void sendMessage(input) }
  const eta = cart?.items.length ? Math.max(...cart.items.map(item => item.dish.delivery_eta_minutes)) : null
  const firstName = profile?.address?.split(',')[0] || 'your place'

  if (!token || !profile) return <Auth onSubmit={authenticate} sessionMessage={sessionMessage} cities={cities} cityError={cityError} onRetryCities={retryCities} />

  return <div className="app-shell">
    {(menuOpen || cartOpen) && <button className="mobile-scrim" aria-label="Close panel" onClick={() => { setMenuOpen(false); setCartOpen(false) }} />}
    <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`}>
      <div className="sidebar-head"><Brand light /><button className="icon-button sidebar-close" title="Close navigation" aria-label="Close navigation" onClick={() => setMenuOpen(false)}><X size={19} /></button></div>
      <button className="new-chat" disabled={busy || manualBusy} onClick={addConversation}><Plus size={17} /> New conversation <span>↗</span></button>
      <div className="sidebar-label">YOUR SPACE <span>✦</span></div>
      <button className={`side-link ${view === 'explore' ? 'side-link-active' : ''}`} disabled={busy || manualBusy} onClick={() => switchView('explore')}><Store size={17} /> Explore Restaurants <span className="side-link-dot" /></button>
      <button className={`side-link ${view === 'chat' ? 'side-link-active' : ''}`} disabled={busy || manualBusy} onClick={() => switchView('chat')}><MessageCircle size={17} /> Ask Genie <span className="side-link-dot" /></button>
      <button className={`side-link ${view === 'profile' ? 'side-link-active' : ''}`} disabled={busy || manualBusy} onClick={() => switchView('profile')}><Settings2 size={17} /> My preferences</button>
      <div className="sidebar-label conversations-label">CONVERSATIONS</div>
      <div className="conversation-list">{conversations.map(conversation => <button key={conversation.id} disabled={busy || manualBusy} className={`conversation-link ${activeId === conversation.id && view === 'chat' ? 'conversation-active' : ''}`} onClick={() => { setActiveId(conversation.id); switchView('chat') }}><span className="conversation-bullet" /> <span>{conversation.title}</span></button>)}</div>
      <div className="sidebar-bottom"><div className="sidebar-note"><Sparkles size={16} /><span>A little less scrolling.<br /><strong>A lot more yum.</strong></span></div><button className="sidebar-profile" disabled={busy || manualBusy} onClick={() => switchView('profile')}><span className="avatar">{profile.city.charAt(0)}</span><span className="sidebar-profile-text"><strong>My account</strong><small>{profile.city}</small></span><ChevronDown size={16} /></button><button className="signout-link" disabled={busy || manualBusy} onClick={() => signOut()}><LogOut size={15} /> Sign out</button></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="icon-button mobile-menu" onClick={() => setMenuOpen(true)} title="Open navigation" aria-label="Open navigation"><Menu size={21} /></button><span className="topbar-breadcrumb">YOUR SPACE <span>/</span> <strong>{view === 'chat' ? 'ASK GENIE' : view === 'explore' ? 'EXPLORE RESTAURANTS' : 'PREFERENCES'}</strong></span></div><div className="topbar-right"><button className="delivery-location" disabled={busy || manualBusy} onClick={() => setLocationOpen(true)} title="Change delivery city and address" aria-label={`Delivery city ${profile.city}${cities.length > 0 && !supportedCity(cities, profile.city) ? ', not supported' : ''}. Change location`}><MapPin size={15} /><span>Delivering to <strong>{profile.city}</strong>{cities.length > 0 && !supportedCity(cities, profile.city) && <small className="unsupported-label">Not supported</small>}</span><ChevronDown size={14} /></button><button className="top-avatar" disabled={busy || manualBusy} onClick={() => switchView('profile')} title="Edit profile" aria-label="Edit profile">{profile.city.charAt(0)}</button><button className="icon-button mobile-cart" onClick={() => setCartOpen(true)} title="Open cart" aria-label="Open cart"><ShoppingBag size={20} />{Boolean(cart?.items.length) && <i />}</button></div></header>
      {view === 'profile' ? <ProfileScreen profile={profile} onBack={() => setView('chat')} onSave={saveProfile} cities={cities} cartItems={cart ? cart.items.length : null} cityError={cityError} onRetryCities={retryCities} /> : <div className="chat-layout">
        {view === 'explore' ? <Explore key={profile.city} token={token} profile={profile} cart={cart} disabled={busy || manualBusy} actionError={manualError || cartError || cityError} unsupportedCity={cities.length > 0 && !supportedCity(cities, profile.city)} onSelectCity={() => setLocationOpen(true)} onChangeDish={(dish, quantity) => void changeManualQuantity(dish.id, quantity)} onError={handleError} onCheckout={() => void openManualPreview()} /> : <section className="chat-panel"><div className="chat-header"><div><div className="eyebrow"><span className="eyebrow-dot" /> YOUR PERSONAL FOOD ASSISTANT</div><h1>What are we craving?</h1><p>Tell Genie what sounds good. We’ll take it from there.</p></div><div className="header-stamp"><Sparkles size={15} /> MADE FOR YOU</div></div>
          <div className="chat-scroll"><div className="chat-content">
            <div className="date-divider"><span /> TODAY <span /></div>
            <div className="message-row"><div className="genie-avatar"><Sparkles size={17} /></div><div className="message-body"><div className="message-meta"><strong>Genie</strong><span>HERE FOR THE GOOD STUFF</span></div><div className="assistant-bubble"><p>Hey there! What sounds good today?</p><p>Tell me what you’re in the mood for, and I’ll find something that fits.</p><span className="bubble-sparkle">✳</span></div><div className="quick-label">NEED A LITTLE INSPIRATION? <span>↓</span></div><div className="prompt-list">{prompts.map(prompt => <button key={prompt.title} onClick={() => void sendMessage(prompt.text)} disabled={busy} className="prompt-card"><img src={prompt.image} alt="" /><span><strong>{prompt.title}</strong><small>{prompt.detail}</small></span><ArrowRight size={16} /></button>)}</div></div></div>
            {active?.messages.map(item => item.role === 'tool' ? <div className="tool-event" key={item.id}><span className={`tool-status ${item.status === 'rejected' ? 'tool-rejected' : ''}`}><Check size={12} /></span>{item.text}<small>{item.status === 'rejected' ? 'Not completed' : 'Done'}</small></div> : item.role === 'user' ? <div className="user-message" key={item.id}><div>{item.text}</div><span>YOU</span></div> : <div className="message-row response-row" key={item.id}><div className="genie-avatar"><Sparkles size={17} /></div><div className="message-body"><div className="message-meta"><strong>Genie</strong><span>JUST NOW</span></div><div className="assistant-bubble response-bubble">{item.text || (busy ? <span className="thinking"><i /><i /><i /></span> : 'Ready when you are.')}</div></div></div>)}
            {active?.approval && !busy && <div className="approval-actions"><button className="primary-button" onClick={() => void sendMessage('yes')}><Check size={16} /> {active.approval === 'high' ? 'Yes, confirm amount' : 'Yes, place my order'}</button><button className="secondary-button" onClick={() => void sendMessage('no')}>No, not yet</button></div>}
            <div ref={bottomRef} />
          </div></div>
          <div className="composer-wrap"><form className="composer" onSubmit={submit}><Sparkles size={18} className="composer-icon" /><input aria-label="Message Genie" value={input} onChange={event => setInput(event.target.value)} placeholder="Tell Genie what sounds good…" maxLength={4000} disabled={busy} /><button type="submit" title="Send message" aria-label="Send message" disabled={busy || !input.trim()}><Send size={17} /></button></form><div className="composer-note"><span><ShieldCheck size={13} /> Your preferences are always considered</span><span>GENIE IS HERE TO HELP ✦</span></div></div>
        </section>}
        {view === 'explore' ? <ManualCart profile={profile} cart={cart} open={cartOpen} disabled={busy || manualBusy} error={manualError || cartError} order={order} orderId={orderId} orderError={orderError} cancelOpen={cancelOpen} onClose={() => setCartOpen(false)} onRefresh={() => void refreshCart(token)} onAddress={() => { switchView('profile'); setCartOpen(false) }} onChange={(item, quantity) => void changeManualQuantity(item.dish_id, quantity)} onReview={() => void openManualPreview()} onOrderRefresh={() => { if (orderId) void refreshOrder(token, orderId) }} onCancelToggle={setCancelOpen} onCancelOrder={() => void cancelOrder()} /> : <aside className={`cart-panel ${cartOpen ? 'cart-panel-open' : ''}`}><div className="cart-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> THE GOOD PART</div><h2>Your cart <span>{cart?.items.reduce((sum, item) => sum + item.quantity, 0) || 0}</span></h2></div><div className="cart-heading-actions"><button className="icon-button" onClick={() => void refreshCart(token)} title="Refresh cart" aria-label="Refresh cart"><RefreshCw size={17} /></button><button className="icon-button cart-close" onClick={() => setCartOpen(false)} title="Close cart" aria-label="Close cart"><X size={19} /></button></div></div>
          <div className="cart-location"><span className="location-icon"><MapPin size={16} /></span><span><small>DELIVERING TO</small><strong>{firstName}, {profile.city}</strong></span><button onClick={() => { setView('profile'); setCartOpen(false) }} title="Edit delivery address" aria-label="Edit delivery address"><ArrowRight size={16} /></button></div>
          <div className="cart-body">{cartError && <div className="inline-error" role="alert"><CircleAlert size={16} /> {cartError}</div>}{cart?.items.length ? <><div className="cart-section-label">YOUR PICKS <span>{cart.items.length} {cart.items.length === 1 ? 'ITEM' : 'ITEMS'}</span></div><div className="cart-items">{cart.items.map(item => <div className="cart-item" key={item.dish_id}><div className="dish-placeholder"><UtensilsCrossed size={19} /></div><div className="cart-item-info"><strong>{item.name}</strong><small>{money(item.unit_price)} each</small><div className="quantity-control"><button disabled={busy} title={`Remove one ${item.name}`} aria-label={`Remove one ${item.name}`} onClick={() => void sendMessage(item.quantity === 1 ? `Remove ${item.name} from my cart` : `Change ${item.name} quantity to ${item.quantity - 1}`)}><Minus size={13} /></button><span>{item.quantity}</span><button disabled={busy} title={`Add one ${item.name}`} aria-label={`Add one ${item.name}`} onClick={() => void sendMessage(`Change ${item.name} quantity to ${item.quantity + 1}`)}><Plus size={13} /></button></div></div><strong className="line-total">{money(item.line_total)}</strong></div>)}</div><div className="bill"><div><span>Items total</span><span>{money(cart.total)}</span></div><div><span>Budget limit</span><span>{money(cart.budget_limit)}</span></div><div className="bill-total"><strong>Estimated total</strong><strong>{money(cart.total)}</strong></div></div><div className="eta-row"><Clock3 size={17} /><span><strong>{eta} min</strong> estimated delivery</span><span>↗</span></div><button className="primary-button checkout-button" disabled={busy} onClick={() => { setCartOpen(false); void sendMessage('Preview my order') }}>Review my order <ArrowRight size={17} /></button></> : <div className="cart-empty"><div className="empty-bag"><ShoppingBag size={31} strokeWidth={1.4} /><span>✦</span></div><h3>Nothing in here yet.</h3><p>Good food is just a chat away. Let Genie find you something lovely.</p><button className="text-action" onClick={() => { setCartOpen(false); document.querySelector<HTMLInputElement>('.composer input')?.focus() }}>Find something good <ArrowRight size={15} /></button></div>}
            {orderId && <div className="order-section"><div className="cart-section-label">YOUR ORDER <span>SIMULATED</span></div>{orderError && <div className="inline-error">{orderError}</div>}{order ? <div className="order-content"><div className="order-status"><span className="status-dot" /><strong>{order.status.replaceAll('_', ' ')}</strong><button className="icon-button" title="Refresh order" aria-label="Refresh order" onClick={() => void refreshOrder(token, orderId)}><RefreshCw size={15} /></button></div><p>{order.restaurant_name} · {money(order.total)}</p><p>{order.items.map(item => `${item.quantity} × ${item.dish_name}`).join(', ')}</p>{!['DELIVERED', 'CANCELLED', 'OUT_FOR_DELIVERY'].includes(order.status) && (cancelOpen ? <div className="cancel-actions"><span>Cancel this order?</span><button onClick={() => void cancelOrder()}>Yes, cancel</button><button onClick={() => setCancelOpen(false)}>Keep order</button></div> : <button className="cancel-order" onClick={() => setCancelOpen(true)}>Cancel order</button>)}</div> : <p className="muted">Loading your order…</p>}</div>}
          </div><div className="cart-footer"><div><span className="cart-footer-icon"><ShieldCheck size={17} /></span><span><strong>Made for your kind of hungry.</strong><small>Your preferences come first.</small></span></div><span className="footer-spark">✳</span></div>
        </aside>}
      </div>}
    </main>
    {manualPreview && <ManualCheckout preview={manualPreview.preview} secondApproval={manualPreview.secondApproval} busy={manualBusy} onClose={() => setManualPreview(null)} onConfirm={() => void confirmManualOrder()} />}
    {locationOpen && <DeliveryCitySelector profile={profile} cities={cities} cityError={cityError} cartItems={cart ? cart.items.length : null} onRetryCities={retryCities} onClose={() => setLocationOpen(false)} onSave={value => saveProfile(value, true)} />}
  </div>
}