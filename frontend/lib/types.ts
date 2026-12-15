export interface PricingPhase {
  id: string;
  phase_type: "EARLY_BIRD" | "FIXED";
  price: number;
  is_enabled: boolean;
  quota_limit: number | null;
  sold_count: number;
  requires_access_code?: boolean;
}

export interface TicketTier {
  id: string;
  code: "SINGLE" | "COUPLE" | "GROUP_5";
  name: string;
  description: string;
  admits_count: number;
  max_per_order: number;
  active_phase: {
    id: string;
    phase_type: "EARLY_BIRD" | "FIXED";
    price: number;
    quota_limit: number | null;
    sold_count: number;
  } | null;
  phases: PricingPhase[];
}

export interface TicketCategory {
  id: string;
  code: "VIP" | "STANDARD";
  name: string;
  description: string;
  perks: string[];
  tiers: TicketTier[];
}

export interface VenueContactInfo {
  hosted_by: string;
  contact_phone: string;
  contact_email: string;
  schedule_label: string;
  map_query: string;
  latitude: string;
  longitude: string;
  google_maps_url: string;
}

export interface EventCatalog {
  id: string;
  title: string;
  slug: string;
  subtitle: string;
  description: string;
  venue: string;
  venue_address: string;
  start_time: string;
  end_time: string;
  booking_open_at: string;
  booking_close_at: string;
  total_capacity: number;
  allow_online: boolean;
  allow_offline: boolean;
  gate_validation_enabled: boolean;
  food_validation_enabled: boolean;
  event_setup_confirmed: boolean;
  logo_url: string;
  banner_url: string;
  early_bird_global: {
    enabled: boolean;
    require_access_code: boolean;
  };
  convenience_fee: {
    enabled: boolean;
    type: "PERCENTAGE" | "FLAT";
    value: number;
  };
  venue_contact?: VenueContactInfo;
  categories: TicketCategory[];
}

export interface GuestTicket {
  id: string;
  event_id: string;
  booking_id: string;
  booking_ref: string;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string;
  total_amount: number;
  ticket_code: string;
  qr_token: string;
  admits_total: number;
  admits_used: number;
  status: "ISSUED" | "PARTIALLY_USED" | "GATE_VALIDATED" | "CANCELLED";
  event_title: string;
  event_venue: string;
  event_venue_address?: string | null;
  event_start_time: string;
  venue_contact?: VenueContactInfo;
  items: {
    quantity: number;
    unit_price: number;
    line_total: number;
    tier_name: string;
    admits_count: number;
    category_code: string;
    phase_type: string;
  }[];
  checkins: {
    headcount_entered: number;
    method: string;
    gate_location: string;
    scanned_at: string;
  }[];
}
