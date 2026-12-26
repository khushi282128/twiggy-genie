import { createParser } from 'eventsource-parser'

export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'
export type Profile = { user_id: string; address: string | null; city: string; diet: Diet; allergens: string[]; default_budget: number }
export type ProfileInput = Omit<Profile, 'user_id'> & { address: string }
export type Dish = {
  id: string; restaurant_id: string; name: string; veg_type: 'veg' | 'egg' | 'nonveg'
  jain_friendly: boolean; spice_level: number; allergens: string[]; price: number
  prep_minutes: number; rating: number; delivery_eta_minutes: number
}
export type Restaurant = { id: string; name: string; city: string; cuisine: string; rating: number; price_band: number; dishes: Dish[] }
export type RestaurantSearch = { count: number; message: string; results: Restaurant[] }
export type Menu = { id: string; name: string; city: string; cuisine: string; rating: number; message: string; dishes: Dish[] }
export type CartItem = { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number; dish: { delivery_eta_minutes: number } }
export type Cart = { restaurant_id: string | null; version: number; budget_limit: number; total: number; items: CartItem[] }
export type Order = { id: string; restaurant_name: string; total: number; status: string; estimated_eta_minutes: number; items: { dish_name: string; quantity: number; line_total: number }[] }
export type OrderPreview = {
  restaurant_id: string; restaurant_name: string; total: number; estimated_eta_minutes: number
  confirmation_id: string; expires_at: string; requires_second_confirmation: boolean
  items: { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }[]
}
export type ChatEvent = { type?: string; text?: string; message?: string; name?: string; status?: string; conversation_id?: string }

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

async function checked(response: Response): Promise<Response> {
  if (!response.ok) {
    let message = response.status === 401 ? 'Your session has expired. Please sign in again.' : 'Something went wrong. Please try again.'
    try {
      const body = await response.json() as { detail?: unknown }
      if (typeof body.detail === 'string' && response.status !== 401) message = body.detail
    } catch { }
    throw new ApiError(response.status, message)
  }
  return response
}

export async function request<T>(path: string, options: { token?: string; method?: string; body?: unknown } = {}): Promise<T> {
  const response = await checked(await fetch(`/api${path}`, {
    method: options.method || 'GET',
    headers: {
      ...(options.token ? { Authorization: `Bearer ${options.token}` } : {}),
      ...(options.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  }))
  return response.json() as Promise<T>
}

export async function readChatStream(stream: ReadableStream<Uint8Array>, onEvent: (name: string, data: ChatEvent) => void): Promise<void> {
  const decoder = new TextDecoder()
  let completed = false
  const parser = createParser({
    maxBufferSize: 1_000_000,
    onError: () => { throw new Error('The chat stream returned an invalid event.') },
    onEvent(event) {
      if (!event.event || !['conversation', 'tool', 'text', 'error', 'done'].includes(event.event)) return
      let payload: ChatEvent
      try { payload = JSON.parse(event.data) as ChatEvent }
      catch { throw new Error('The chat stream returned an invalid event.') }
      if (event.event === 'done') completed = true
      onEvent(event.event, payload)
    },
  })
  const reader = stream.getReader()
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      parser.feed(decoder.decode(value, { stream: true }))
    }
    parser.feed(decoder.decode())
    if (!completed) throw new Error('The connection ended before the reply completed. Check your cart before trying again.')
  } finally { reader.releaseLock() }
}

export async function streamChat(token: string, conversationId: string, message: string, onEvent: (name: string, data: ChatEvent) => void): Promise<void> {
  const response = await checked(await fetch('/api/chat', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ conversation_id: conversationId, turn_id: crypto.randomUUID(), message }),
  }))
  if (!response.body) throw new Error('The chat connection could not be opened.')
  await readChatStream(response.body, onEvent)
}