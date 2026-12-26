import { AlertCircle, ArrowRight, Clock3, ShieldCheck, X } from 'lucide-react'
import type { OrderPreview } from './api'

type Props = {
  preview: OrderPreview
  secondApproval: boolean
  busy: boolean
  onConfirm: () => void
  onClose: () => void
}

const money = (amount: number) => `₹${amount.toLocaleString('en-IN')}`

export default function ManualCheckout({ preview, secondApproval, busy, onConfirm, onClose }: Props) {
  return <div className="checkout-overlay" role="presentation">
    <section className="checkout-dialog" role="dialog" aria-modal="true" aria-labelledby="checkout-title">
      <div className="checkout-dialog-head"><div><div className="eyebrow"><span className="eyebrow-dot" /> BEFORE YOU ORDER</div><h2 id="checkout-title">Your order preview</h2></div><button className="icon-button" disabled={busy} onClick={onClose} aria-label="Close order preview" title="Close order preview"><X size={20} /></button></div>
      <div className="checkout-restaurant"><span className="checkout-restaurant-icon"><ShieldCheck size={18} /></span><span><small>ORDERING FROM</small><strong>{preview.restaurant_name}</strong></span></div>
      <div className="checkout-items">{preview.items.map(item => <div className="checkout-item" key={item.dish_id}><span><strong>{item.name}</strong><small>{item.quantity} × {money(item.unit_price)}</small></span><strong>{money(item.line_total)}</strong></div>)}</div>
      <div className="checkout-total"><span>Order total</span><strong>{money(preview.total)}</strong></div>
      <div className="checkout-eta"><Clock3 size={16} /> Estimated delivery: {preview.estimated_eta_minutes} min</div>
      {secondApproval ? <div className="checkout-warning" role="alert"><AlertCircle size={18} /><span>This order is above ₹2,000. Please confirm this amount once more before placing it.</span></div> : <p className="checkout-hint">Please review the items and total before confirming.</p>}
      <div className="checkout-actions"><button className="secondary-button" disabled={busy} onClick={onClose}>Not yet</button><button className="primary-button" disabled={busy} onClick={onConfirm}>{busy ? 'One moment…' : secondApproval ? 'Yes, confirm amount' : preview.requires_second_confirmation ? 'Continue to confirm' : 'Confirm order'} <ArrowRight size={16} /></button></div>
    </section>
  </div>
}