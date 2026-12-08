export type MatchStatus = 'OPEN' | 'CONFIRMED' | 'EXPIRED'
export type ParticipationStatus = 'PENDING_PAYMENT' | 'PAID' | 'RELEASED'
export type PaymentStatus = 'PENDING' | 'SUCCESS' | 'FAILED' | 'REFUNDED'

export type Match = {
  id: string; title: string; facility_id: string; facility_name: string; city: string; is_sample: boolean
  starts_at: string; ends_at: string; cutoff_at: string; server_now: string; status: MatchStatus
  capacity: number; minimum_players: number; held_count: number; paid_count: number; remaining_places: number
  accepting_joins: boolean; payment_mode: 'MOCK'; total_price_kzt: number; price_per_player_kzt: number; needs_review?: boolean
}
export type Participation = {
  participation_id: string; participation_status: ParticipationStatus; payment_id: string; payment_status: PaymentStatus
  match_id: string; match_status: MatchStatus; amount_kzt: number; can_leave: boolean
  held_count: number; paid_count: number; booking_id?: string; joined_at: string; released_at: string | null
}
export type HistoryParticipation = Participation & { match_title: string; facility_name: string; starts_at: string }
export type Payment = Participation & {
  provider: 'MOCK'; simulation_enabled: boolean; failure_reason: string; settled_at: string | null
}
export type ResultPage<T> = { count: number; next: string | null; previous: string | null; results: T[] }
