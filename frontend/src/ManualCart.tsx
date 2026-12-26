import { ArrowRight, CircleAlert, Clock3, MapPin, Minus, Plus, RefreshCw, ShieldCheck, ShoppingBag, Trash2, UtensilsCrossed, X } from 'lucide-react'
import type { Cart, CartItem, Order, Profile } from './api'

type Props = {
  profile: Profile
  cart: Cart | null
  open: boolean
  disabled: boolean
  error: string
  order: Order | null
  orderId: string | null
  orderError: string
  cancelOpen: boolean
  onClose: () => void
  onRefresh: () => void
  onAddress: () => void
  onChange: (item: CartItem, quantity: number) => void
  onReview: () => void
  onOrderRefresh: () => void
  onCancelToggle: (value: boolean) => void
  onCancelOrder: () => void
}

const money = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

export default function ManualCart(props: Props) {
  const { profile, cart, order, orderId } = props
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) || 0
  const eta = cart?.items.length ? Math.max(...cart.items.map(item => item.dish.delivery_eta_minutes)) : null
  return <aside className={`cart-panel ${props.open ? 'cart-panel-open' : ''}`}>
    <div className="cart-heading"><div><div className="eyebrow"><span className="eyebrow-dot" /> THE GOOD PART</div><h2>Your cart <span>{count}</span></h2></div><div className="cart-heading-actions"><button className="icon-button" onClick={props.onRefresh} title="Refresh cart" aria-label="Refresh cart"><RefreshCw size={17} /></button><button className="icon-button cart-close" onClick={props.onClose} title="Close cart" aria-label="Close cart"><X size={19} /></button></div></div>
    <div className="cart-location"><span className="location-icon"><MapPin size={16} /></span><span><small>DELIVERING TO</small><strong>{profile.address?.split(',')[0] || 'your place'}, {profile.city}</strong></span><button onClick={props.onAddress} title="Edit delivery address" aria-label="Edit delivery address"><ArrowRight size={16} /></button></div>
    <div className="cart-body">
      {props.error && <div className="inline-error" role="alert"><CircleAlert size={16} /> {props.error}</div>}
      {cart?.items.length ? <><div className="cart-section-label">YOUR PICKS <span>{cart.items.length} {cart.items.length === 1 ? 'ITEM' : 'ITEMS'}</span></div><div className="cart-items">{cart.items.map(item => <div className="cart-item" key={item.dish_id}><div className="dish-placeholder"><UtensilsCrossed size={19} /></div><div className="cart-item-info"><strong>{item.name}</strong><small>{money(item.unit_price)} each</small><div className="quantity-control"><button disabled={props.disabled} title={`Remove one ${item.name}`} aria-label={`Remove one ${item.name}`} onClick={() => props.onChange(item, item.quantity - 1)}><Minus size={13} /></button><span>{item.quantity}</span><button disabled={props.disabled || item.quantity >= 99} title={`Add one ${item.name}`} aria-label={`Add one ${item.name}`} onClick={() => props.onChange(item, item.quantity + 1)}><Plus size={13} /></button></div><button className="remove-cart-item" disabled={props.disabled} onClick={() => props.onChange(item, 0)}><Trash2 size={12} /> Remove</button></div><strong className="line-total">{money(item.line_total)}</strong></div>)}</div><div className="bill"><div><span>Items total</span><span>{money(cart.total)}</span></div><div><span>Budget limit</span><span>{money(cart.budget_limit)}</span></div><div className="bill-total"><strong>Estimated total</strong><strong>{money(cart.total)}</strong></div></div><div className="eta-row"><Clock3 size={17} /><span><strong>{eta} min</strong> estimated delivery</span><span>↗</span></div><button className="primary-button checkout-button" disabled={props.disabled} onClick={props.onReview}>Review my order <ArrowRight size={17} /></button></> : <div className="cart-empty"><div className="empty-bag"><ShoppingBag size={31} strokeWidth={1.4} /><span>✦</span></div><h3>Nothing in here yet.</h3><p>Choose something delicious from a restaurant to get started.</p></div>}
      {orderId && <div className="order-section"><div className="cart-section-label">YOUR ORDER <span>SIMULATED</span></div>{props.orderError && <div className="inline-error" role="alert">{props.orderError}</div>}{order ? <div className="order-content"><div className="order-status"><span className="status-dot" /><strong>{order.status.replaceAll('_', ' ')}</strong><button className="icon-button" title="Refresh order" aria-label="Refresh order" onClick={props.onOrderRefresh}><RefreshCw size={15} /></button></div><p>{order.restaurant_name} · {money(order.total)}</p><p>{order.items.map(item => `${item.quantity} × ${item.dish_name}`).join(', ')}</p>{!['DELIVERED', 'CANCELLED', 'OUT_FOR_DELIVERY'].includes(order.status) && (props.cancelOpen ? <div className="cancel-actions"><span>Cancel this order?</span><button onClick={props.onCancelOrder}>Yes, cancel</button><button onClick={() => props.onCancelToggle(false)}>Keep order</button></div> : <button className="cancel-order" onClick={() => props.onCancelToggle(true)}>Cancel order</button>)}</div> : <p className="muted">Loading your order…</p>}</div>}
    </div>
    <div className="cart-footer"><div><span className="cart-footer-icon"><ShieldCheck size={17} /></span><span><strong>Made for your kind of hungry.</strong><small>Your preferences come first.</small></span></div><span className="footer-spark">✳</span></div>
  </aside>
}