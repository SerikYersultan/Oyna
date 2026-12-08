export type Period = 'upcoming' | 'completed' | 'cancelled'
export type BookingVenue = {
  name: string
  address: string
  city: string
  cover_photo_url: string | null
  is_sample: boolean
}
export type Booking = {
  id: string
  type: 'PRIVATE' | 'GROUP'
  match_id: string | null
  status: 'CONFIRMED' | 'CANCELLED'
  period: Period
  facility_id: string
  slot_id: string
  starts_at: string
  ends_at: string
  duration_minutes: number
  total_price_kzt: number
  can_cancel: boolean
  cancel_until: string | null
  created_at: string
  cancelled_at: string | null
  facility: BookingVenue
}
export type OwnerBooking = Booking & { player_display_name: string | null }
export type BookingPage<T extends Booking = Booking> = {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}
