export type Taxonomy = { slug: string; name: string }
export type Lookup = Taxonomy & { id: number }
export type Facility = {
  id: string
  name: string
  city: Taxonomy
  sports: Taxonomy[]
  address: string
  hourly_price_kzt: number
  cover_photo_url: string | null
  is_sample: boolean
}
export type Detail = Facility & {
  description: string
  photos: { url: string; alt_text: string }[]
  latitude: number | null
  longitude: number | null
  amenities: string[]
  opens_at: string
  closes_at: string
}
export type Status = 'PENDING' | 'APPROVED' | 'REJECTED'
export type OwnedFacility = Detail & {
  city_id: number
  sport_ids: number[]
  is_active: boolean
  verification_status: Status
  review_reason: string
}
export type SlotState = 'AVAILABLE' | 'BOOKED' | 'OWNER_BLOCK' | 'MATCH_HOLD' | 'PAST' | 'UNAVAILABLE'
export const stateLabels: Record<SlotState, string> = {
  AVAILABLE: 'Available',
  BOOKED: 'Reserved',
  OWNER_BLOCK: 'Blocked',
  MATCH_HOLD: 'Match hold',
  PAST: 'Past',
  UNAVAILABLE: 'Withdrawn',
}
export type Slot = {
  id: string
  starts_at: string
  ends_at: string
  duration_minutes: number
  total_price_kzt: number
  availability: SlotState
  bookable: boolean
}
export type OwnerSlot = Slot & { is_published: boolean; price_override_kzt: number | null }
export type Block = { id: string; starts_at: string; ends_at: string; slot_id: string | null; reason: string }
export type Calendar<T extends Slot = Slot> = { facility_id: string; date: string; timezone: string; slots: T[] }
export type OwnerCalendar = Calendar<OwnerSlot> & { blocks: Block[] }
export type Page = { count: number; results: Facility[]; next: string | null; previous: string | null }
