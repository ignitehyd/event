"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, BarChart3, Check, Download, IndianRupee, LifeBuoy, LogOut, MapPin, Menu, PanelLeftClose, PanelLeftOpen, QrCode, RefreshCw, Shield, Tag, Utensils, Users, Wallet, X } from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { supabase } from "@/lib/supabase";
import { apiDownload, apiFetch } from "@/lib/api";
import { getStaffLandingPath } from "@/lib/staff-navigation";

interface PricingRow {
  id: string;
  category_code: string;
  tier_name: string;
  phase_type: "EARLY_BIRD" | "FIXED";
  price: number;
  is_enabled: boolean;
  quota_limit: number | null;
  sold_count: number;
}

interface DashboardMetrics {
  paid_bookings: number;
  payment_review_count: number;
  total_revenue: number;
  offline_bookings: number;
  offline_revenue: number;
  total_passes: number;
  total_admits_sold: number;
  total_checked_in: number;
  total_food_claimed: number;
}

interface AdminBooking {
  id: string;
  booking_ref: string;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string;
  status: string;
  payment_method: string | null;
  total_amount: number | string;
  created_at: string;
  ticket_code: string | null;
  admits_total: number | null;
  admits_used: number | null;
  food_claimed?: number | null;
  ticket_status: string | null;
  tier_summary?: string | null;
  tier_names?: string[];
  category_codes?: string[];
}

interface AdminAuditLog {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string;
  metadata: Record<string, unknown> | string | null;
  created_at: string;
  actor_name: string | null;
}

interface StaffProfile {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  is_active: boolean;
  roles: string[];
}

interface EventStaffAssignment {
  user_id: string;
  role_name: string;
}

const STAFF_ROLE_OPTIONS = [
  "SUPER_ADMIN",
  "ADMIN",
  "EVENT_MANAGER",
  "OFFLINE_COLLECTOR",
  "GATE_STAFF",
  "FOOD_STAFF",
];
const EVENT_ROLE_OPTIONS = ["EVENT_MANAGER", "OFFLINE_COLLECTOR", "GATE_STAFF", "FOOD_STAFF"];

interface EventDraft {
  title: string;
  subtitle: string;
  description: string;
  venue: string;
  venue_address: string;
  start_time: string;
  end_time: string;
  booking_open_at: string;
  booking_close_at: string;
  total_capacity: string;
  allow_online: boolean;
  allow_offline: boolean;
  gate_validation_enabled: boolean;
  food_validation_enabled: boolean;
  status: string;
}

interface AdminEvent {
  id: string;
  title: string;
  slug: string;
  subtitle: string | null;
  description: string | null;
  venue: string;
  venue_address: string | null;
  start_time: string;
  end_time: string;
  booking_open_at: string;
  booking_close_at: string;
  total_capacity: number;
  allow_online: boolean;
  allow_offline: boolean;
  gate_validation_enabled: boolean;
  food_validation_enabled: boolean;
  setup_confirmed: boolean;
  status: string;
}

interface PaymentReview {
  payment_id: string;
  booking_id: string;
  booking_ref: string;
  buyer_name: string;
  buyer_email: string;
  amount: number | string;
  currency: string;
  updated_at: string;
}

interface FinanceReport {
  bookings: number;
  revenue: number;
  online_revenue: number;
  offline_revenue: number;
  daily: { report_date: string; payment_method: string; booking_count: number; revenue: number }[];
  collectors: { staff_id: string | null; staff_name: string | null; email: string | null; booking_count: number; collected: number }[];
}

interface SettlementRow {
  id: string;
  amount: number | string;
  currency: string;
  settlement_date: string;
  reference: string;
  notes: string | null;
  created_at: string;
  creator_name: string | null;
  reversed_at: string | null;
  reversal_reason: string | null;
}

interface OperationReportRow {
  id?: string;
  booking_id?: string;
  booking_ref: string;
  buyer_name: string;
  buyer_email: string;
  ticket_code: string | null;
  created_at?: string;
  scanned_at?: string;
  claimed_at?: string;
  headcount_entered?: number;
  quantity?: number;
  method?: string;
  gate_location?: string | null;
  counter?: string | null;
  staff_name?: string | null;
  booking_status?: string;
  ticket_status?: string | null;
  admits_total?: number | null;
  admits_used?: number | null;
  food_claimed?: number | null;
}

interface OperationsReportResponse {
  attendees?: OperationReportRow[];
  gate_entries?: OperationReportRow[];
  food_claims?: OperationReportRow[];
  total: number;
}

interface SupportRequestRow {
  id: string;
  ticket_number: string;
  requester_name: string;
  requester_email: string;
  requester_phone?: string | null;
  booking_ref?: string | null;
  category: string;
  subject: string;
  description: string;
  status: "OPEN" | "UNDER_PROCESS" | "RESOLVED";
  admin_response?: string | null;
  created_at: string;
}

interface VenueContactSettings {
  hosted_by: string;
  contact_phone: string;
  contact_email: string;
  schedule_label: string;
  map_query: string;
  latitude: string;
  longitude: string;
  google_maps_url: string;
}

interface VenueContactDraft extends VenueContactSettings {
  venue: string;
  venue_address: string;
}

interface AdminBootstrapResponse {
  me: { id: string; roles: string[] };
  events: AdminEvent[];
  active_event_id: string;
  metrics: DashboardMetrics;
  pricing_phases: PricingRow[];
  settings: { early_bird_global?: { enabled: boolean }; venue_contact?: VenueContactSettings };
  bookings: AdminBooking[];
  audit_logs: AdminAuditLog[];
  finance: FinanceReport;
  payment_reviews: PaymentReview[];
  settlements: SettlementRow[];
  staff: StaffProfile[];
  assignments: EventStaffAssignment[];
}

type PortalSection = "overview" | "bookings" | "activity" | "event" | "pricing" | "team" | "finance" | "operations" | "support";
type OperationsReportKind = "attendees" | "gate-entries" | "food-claims";

function toLocalDateTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function formatDateTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-IN");
}

function TicketCodeCell({ ticketCode, ticketStatus }: { ticketCode: string | null; ticketStatus: string | null | undefined }) {
  return (
    <td className="bg-amber-500/10 px-3 py-3 text-center">
      <div className="font-mono text-sm font-extrabold tracking-widest text-amber-300">
        {ticketCode || "—"}
      </div>
      {ticketStatus && (
        <div className="mt-1 text-[10px] font-semibold text-zinc-500">{ticketStatus}</div>
      )}
    </td>
  );
}

function ValidationTickCell({
  used,
  total,
  validatedLabel,
  pendingTitle,
  validatedTitlePrefix,
}: {
  used: number;
  total: number;
  validatedLabel: string;
  pendingTitle: string;
  validatedTitlePrefix: string;
}) {
  const isValidated = used > 0;
  return (
    <td className="px-3 py-3 text-center">
      {isValidated ? (
        <div
          className="inline-flex items-center gap-1 font-bold text-emerald-400"
          title={`${validatedTitlePrefix} (${used}/${total})`}
        >
          <Check className="h-4 w-4 stroke-[2.75]" aria-hidden="true" />
          <span className="sr-only">{validatedLabel}</span>
          {total > 1 && <span className="text-[11px]">{used}/{total}</span>}
        </div>
      ) : (
        <span className="text-zinc-500" title={pendingTitle}>—</span>
      )}
    </td>
  );
}

type KpiTone = "amber" | "emerald" | "rose" | "teal" | "indigo" | "orange";

const KPI_TONE_STYLES: Record<KpiTone, {
  bar: string;
  bgEnd: string;
  circleBg: string;
  iconColor: string;
  stroke: string;
  subColor: string;
}> = {
  amber: {
    bar: "#f59e0b",
    bgEnd: "#fdecc8",
    circleBg: "#fef0c7",
    iconColor: "#b45309",
    stroke: "#f59e0b",
    subColor: "#059669",
  },
  emerald: {
    bar: "#10b981",
    bgEnd: "#d1fae5",
    circleBg: "#dcfce7",
    iconColor: "#047857",
    stroke: "#10b981",
    subColor: "#059669",
  },
  rose: {
    bar: "#f43f5e",
    bgEnd: "#ffe4e6",
    circleBg: "#ffe4e6",
    iconColor: "#be123c",
    stroke: "#f43f5e",
    subColor: "#be123c",
  },
  teal: {
    bar: "#14b8a6",
    bgEnd: "#ccfbf1",
    circleBg: "#ccfbf1",
    iconColor: "#0f766e",
    stroke: "#14b8a6",
    subColor: "#0f766e",
  },
  indigo: {
    bar: "#6366f1",
    bgEnd: "#e0e7ff",
    circleBg: "#e0e7ff",
    iconColor: "#4338ca",
    stroke: "#6366f1",
    subColor: "#4338ca",
  },
  orange: {
    bar: "#f97316",
    bgEnd: "#ffedd5",
    circleBg: "#ffedd5",
    iconColor: "#c2410c",
    stroke: "#f97316",
    subColor: "#c2410c",
  },
};

function KpiStatCard({
  label,
  value,
  subText,
  icon: Icon,
  tone = "amber",
  compact = false,
}: {
  label: string;
  value: string | number;
  subText?: string;
  icon: typeof BarChart3;
  tone?: KpiTone;
  compact?: boolean;
}) {
  const style = KPI_TONE_STYLES[tone];

  return (
    <div
      className="relative overflow-hidden rounded-[18px] pl-[7px] shadow-[0_10px_28px_rgba(23,34,30,0.07)]"
      style={{ backgroundColor: style.bar }}
    >
      <div
        className={`relative flex items-center gap-4 overflow-hidden rounded-[14px] border border-black/5 ${
          compact ? "px-4 py-4" : "px-5 py-5"
        }`}
        style={{
          background: `linear-gradient(135deg, #ffffff 0%, #fffdf8 54%, ${style.bgEnd} 100%)`,
        }}
      >
        <div
          className={`relative z-10 flex shrink-0 items-center justify-center rounded-full ${
            compact ? "h-11 w-11" : "h-12 w-12"
          }`}
          style={{ backgroundColor: style.circleBg, color: style.iconColor }}
        >
          <Icon aria-hidden="true" className={compact ? "h-5 w-5" : "h-6 w-6"} />
        </div>

        <div className="relative z-10 min-w-0 flex-1">
          <div className="truncate text-xs font-semibold text-[#475569]">{label}</div>
          <div className={`mt-0.5 truncate font-black tracking-tight tabular-nums text-[#0f172a] ${compact ? "text-xl" : "text-2xl"}`}>
            {value}
          </div>
          {subText && (
            <div className="mt-1 truncate text-[11px] font-bold" style={{ color: style.subColor }}>
              {subText}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function AdminDashboardPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [eventId, setEventId] = useState<string | null>(null);
  const [events, setEvents] = useState<AdminEvent[]>([]);
  const [currentUserId, setCurrentUserId] = useState<string | null>(null);
  const [newEventDraft, setNewEventDraft] = useState({
    title: "",
    slug: "",
    venue: "",
    start_time: "2026-12-31T19:00",
    end_time: "2027-01-01T01:30",
    booking_open_at: "2026-12-01T00:00",
    booking_close_at: "2026-12-31T23:30",
    total_capacity: "5000",
  });
  const [eventDraft, setEventDraft] = useState<EventDraft | null>(null);
  const [venueContactDraft, setVenueContactDraft] = useState<VenueContactDraft | null>(null);
  const [venueContactSaving, setVenueContactSaving] = useState(false);
  const [eventSetupConfirmed, setEventSetupConfirmed] = useState(false);
  const [roles, setRoles] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [bookings, setBookings] = useState<AdminBooking[]>([]);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLog[]>([]);
  const [portalSection, setPortalSection] = useState<PortalSection>("overview");
  const [recordSearch, setRecordSearch] = useState("");
  const [bookingStatusFilter, setBookingStatusFilter] = useState("ALL");
  const [bookingTierFilter, setBookingTierFilter] = useState("ALL");
  const [bookingGateFilter, setBookingGateFilter] = useState<"ALL" | "VALIDATED" | "PENDING">("ALL");
  const [bookingFoodFilter, setBookingFoodFilter] = useState<"ALL" | "REDEEMED" | "PENDING">("ALL");
  const [recordsError, setRecordsError] = useState<string | null>(null);
  const [pricing, setPricing] = useState<PricingRow[]>([]);
  const [priceEdits, setPriceEdits] = useState<Record<string, string>>({});
  const [earlyBirdGlobal, setEarlyBirdGlobal] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [staffProfiles, setStaffProfiles] = useState<StaffProfile[]>([]);
  const [staffRoleDrafts, setStaffRoleDrafts] = useState<Record<string, string[]>>({});
  const [staffAssignments, setStaffAssignments] = useState<EventStaffAssignment[]>([]);
  const [staffDraft, setStaffDraft] = useState({ email: "", full_name: "", phone: "", password: "" });
  const [staffDraftRoles, setStaffDraftRoles] = useState<string[]>(["GATE_STAFF"]);
  const [staffBusy, setStaffBusy] = useState(false);
  const [financeReport, setFinanceReport] = useState<FinanceReport | null>(null);
  const [paymentReviews, setPaymentReviews] = useState<PaymentReview[]>([]);
  const [settlements, setSettlements] = useState<SettlementRow[]>([]);
  const [settlementDraft, setSettlementDraft] = useState({ amount: "", settlement_date: new Date().toISOString().slice(0, 10), reference: "", notes: "" });
  const [operationsReportKind, setOperationsReportKind] = useState<OperationsReportKind>("attendees");
  const [operationsRows, setOperationsRows] = useState<OperationReportRow[]>([]);
  const [operationsTotal, setOperationsTotal] = useState(0);
  const [operationsOffset, setOperationsOffset] = useState(0);
  const [operationsBusy, setOperationsBusy] = useState(false);
  const [supportRequests, setSupportRequests] = useState<SupportRequestRow[]>([]);
  const [supportFilter, setSupportFilter] = useState<"ALL" | "OPEN" | "UNDER_PROCESS" | "RESOLVED">("ALL");
  const [supportReplyDrafts, setSupportReplyDrafts] = useState<Record<string, string>>({});
  const [supportBusyId, setSupportBusyId] = useState<string | null>(null);
  const [sidebarWidth, setSidebarWidth] = useState(256);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const resizingRef = useRef(false);

  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => {
      try {
        const savedWidth = Number(window.localStorage.getItem("ignite_admin_sidebar_width"));
        if (Number.isFinite(savedWidth) && savedWidth >= 200 && savedWidth <= 380) {
          setSidebarWidth(savedWidth);
        }
        if (window.localStorage.getItem("ignite_admin_sidebar_collapsed") === "1") {
          setSidebarCollapsed(true);
        }
      } catch {
        // ignore storage errors
      }
    });
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  useEffect(() => {
    const onPointerMove = (event: PointerEvent) => {
      if (!resizingRef.current) return;
      const next = Math.min(380, Math.max(200, Math.round(event.clientX)));
      setSidebarWidth(next);
    };
    const onPointerUp = () => {
      if (!resizingRef.current) return;
      resizingRef.current = false;
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      try {
        setSidebarWidth((current) => {
          window.localStorage.setItem("ignite_admin_sidebar_width", String(current));
          return current;
        });
      } catch {
        // ignore storage errors
      }
    };
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileMenuOpen]);

  const toggleSidebarCollapsed = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("ignite_admin_sidebar_collapsed", next ? "1" : "0");
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  const loadData = useCallback(async (accessToken: string, requestedEventId: string | undefined, _staffRoles?: string[]) => {
    const query = requestedEventId ? `?event_id=${encodeURIComponent(requestedEventId)}` : "";
    const boot = await apiFetch<AdminBootstrapResponse>(`/admin/bootstrap${query}`, {}, accessToken);
    if (boot.events.length === 0) throw new Error("No events are assigned to this staff account.");

    setEvents(boot.events);
    const event = boot.events.find((item) => item.id === boot.active_event_id) ?? boot.events[0];
    setCurrentUserId(boot.me.id);
    setRoles(boot.me.roles);
    setEventId(event.id);
    setEventSetupConfirmed(event.setup_confirmed);
    setEventDraft({
      title: event.title,
      subtitle: event.subtitle ?? "",
      description: event.description ?? "",
      venue: event.venue,
      venue_address: event.venue_address ?? "",
      start_time: toLocalDateTime(event.start_time),
      end_time: toLocalDateTime(event.end_time),
      booking_open_at: toLocalDateTime(event.booking_open_at),
      booking_close_at: toLocalDateTime(event.booking_close_at),
      total_capacity: String(event.total_capacity),
      allow_online: event.allow_online,
      allow_offline: event.allow_offline,
      gate_validation_enabled: event.gate_validation_enabled,
      food_validation_enabled: event.food_validation_enabled,
      status: event.status,
    });
    const vc = boot.settings?.venue_contact;
    setVenueContactDraft({
      venue: event.venue,
      venue_address: event.venue_address ?? "",
      hosted_by: vc?.hosted_by ?? "IGNITE.HYD × EESAREKKADA",
      contact_phone: vc?.contact_phone ?? "+91 63052 77053",
      contact_email: vc?.contact_email ?? "contact@ignitehyd.in",
      schedule_label: vc?.schedule_label ?? "",
      map_query: vc?.map_query ?? "",
      latitude: vc?.latitude ?? "",
      longitude: vc?.longitude ?? "",
      google_maps_url: vc?.google_maps_url ?? "",
    });
    setMetrics(boot.metrics);
    setPricing(boot.pricing_phases);
    setEarlyBirdGlobal(Boolean(boot.settings?.early_bird_global?.enabled ?? true));
    const edits: Record<string, string> = {};
    for (const row of boot.pricing_phases) {
      edits[row.id] = String(row.price);
    }
    setPriceEdits(edits);
    setBookings(boot.bookings);
    setAuditLogs(boot.audit_logs);
    setFinanceReport(boot.finance);
    setPaymentReviews(boot.payment_reviews);
    setSettlements(boot.settlements);
    if (boot.me.roles.includes("SUPER_ADMIN")) {
      setStaffProfiles(boot.staff);
      setStaffRoleDrafts(Object.fromEntries(boot.staff.map((profile) => [profile.id, profile.roles])));
      setStaffAssignments(boot.assignments);
    }
    setRecordsError(null);
  }, []);

  useEffect(() => {
    const { data: authListener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session?.access_token) {
        setToken(session.access_token);
      }
    });
    supabase.auth.getSession().then(async ({ data }) => {
      const accessToken = data.session?.access_token;
      if (!accessToken) {
        router.push("/auth/login");
        return;
      }
      setToken(accessToken);
      try {
        await loadData(accessToken, undefined);
      } catch (err) {
        try {
          const me = await apiFetch<{ roles: string[] }>("/auth/me", {}, accessToken);
          const landingPath = getStaffLandingPath(me.roles);
          if (landingPath !== "/admin") {
            router.replace(landingPath);
            return;
          }
          setStatusMsg(err instanceof Error ? `Admin data failed to load: ${err.message}` : "Admin data failed to load.");
        } catch {
          router.push("/auth/login");
          return;
        }
      } finally {
        setLoading(false);
      }
    });
    return () => {
      authListener.subscription.unsubscribe();
    };
  }, [router, loadData]);

  const isSuperAdmin = roles.includes("SUPER_ADMIN");
  const isAdmin = isSuperAdmin || roles.includes("ADMIN");
  const portalTitle = roles.length === 0
    ? "Staff Operations Portal"
    : isSuperAdmin
      ? "Super Admin Control Room"
      : roles.includes("ADMIN")
        ? "Administrator Portal"
        : "Event Manager Portal";
  const portalTabs: { id: PortalSection; label: string; icon: typeof BarChart3 }[] = [
    { id: "overview", label: "Overview", icon: BarChart3 },
    { id: "bookings", label: "Bookings & reports", icon: Users },
    { id: "operations", label: "Attendee operations", icon: QrCode },
    { id: "finance", label: "Finance & settlements", icon: Wallet },
    { id: "activity", label: "Audit activity", icon: Shield },
    ...(isAdmin ? [{ id: "event" as const, label: "Event controls", icon: RefreshCw }] : []),
    ...(isAdmin ? [{ id: "support" as const, label: "Support requests", icon: LifeBuoy }] : []),
    { id: "pricing", label: "Ticket pricing", icon: Tag },
    ...(isSuperAdmin ? [{ id: "team" as const, label: "Staff & access", icon: Users }] : []),
  ];

  const loadSupportRequests = async (
    accessToken: string,
    filter: "ALL" | "OPEN" | "UNDER_PROCESS" | "RESOLVED" = supportFilter
  ) => {
    const q = filter === "ALL" ? "" : `?status=${filter}`;
    const res = await apiFetch<{ requests: SupportRequestRow[] }>(`/admin/support${q}`, {}, accessToken);
    setSupportRequests(res.requests);
    setSupportReplyDrafts((prev) => {
      const next = { ...prev };
      for (const r of res.requests) {
        if (next[r.id] === undefined) next[r.id] = r.admin_response ?? "";
      }
      return next;
    });
  };

  useEffect(() => {
    if (!token || !isAdmin || portalSection !== "support") return;
    let active = true;
    const q = supportFilter === "ALL" ? "" : `?status=${supportFilter}`;
    apiFetch<{ requests: SupportRequestRow[] }>(`/admin/support${q}`, {}, token)
      .then((res) => {
        if (!active) return;
        setSupportRequests(res.requests);
        setSupportReplyDrafts((prev) => {
          const next = { ...prev };
          for (const r of res.requests) {
            if (next[r.id] === undefined) next[r.id] = r.admin_response ?? "";
          }
          return next;
        });
      })
      .catch((err) => {
        if (active) {
          setStatusMsg(err instanceof Error ? err.message : "Could not load support requests.");
        }
      });
    return () => {
      active = false;
    };
  }, [token, isAdmin, portalSection, supportFilter]);

  const handleUpdateSupport = async (reqId: string, nextStatus: "UNDER_PROCESS" | "RESOLVED") => {
    if (!token) return;
    setSupportBusyId(reqId);
    setStatusMsg(null);
    try {
      const updated = await apiFetch<SupportRequestRow & { email_sent?: boolean }>(
        `/admin/support/${reqId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            status: nextStatus,
            admin_response: supportReplyDrafts[reqId] ?? "",
            send_email: true,
          }),
        },
        token
      );
      setSupportRequests((prev) => prev.map((r) => (r.id === reqId ? updated : r)));
      setStatusMsg(`Support ticket ${updated.ticket_number} marked ${nextStatus.replace("_", " ")} and user notified via email.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to update support ticket.");
    } finally {
      setSupportBusyId(null);
    }
  };
  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setStaffBusy(true);
    setStatusMsg(null);
    try {
      await apiFetch(
        "/admin/staff",
        {
          method: "POST",
          body: JSON.stringify({ ...staffDraft, roles: staffDraftRoles }),
        },
        token
      );
      setStaffDraft({ email: "", full_name: "", phone: "", password: "" });
      const { staff } = await apiFetch<{ staff: StaffProfile[] }>("/admin/staff", {}, token);
      setStaffProfiles(staff);
      setStatusMsg("Staff account created. Share its temporary password securely.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not create the staff account.");
    } finally {
      setStaffBusy(false);
    }
  };

  const handleSaveStaffAssignments = async () => {
    if (!token || !eventId) return;
    setStaffBusy(true);
    setStatusMsg(null);
    try {
      const result = await apiFetch<{ assignments: EventStaffAssignment[] }>(
        `/admin/events/${eventId}/staff`,
        {
          method: "PUT",
          body: JSON.stringify({ assignments: staffAssignments }),
        },
        token
      );
      setStaffAssignments(result.assignments);
      setStatusMsg("Event staff assignments saved.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not save event staff assignments.");
    } finally {
      setStaffBusy(false);
    }
  };

  const handleSaveStaffRoles = async (profile: StaffProfile) => {
    if (!token) return;
    const nextRoles = staffRoleDrafts[profile.id] ?? profile.roles;
    if (nextRoles.length === 0) {
      setStatusMsg("Each staff account must keep at least one role.");
      return;
    }
    setStaffBusy(true);
    setStatusMsg(null);
    try {
      const result = await apiFetch<{ roles: string[] }>(
        `/admin/staff/${profile.id}/roles`,
        { method: "PATCH", body: JSON.stringify({ roles: nextRoles }) },
        token
      );
      setStaffProfiles((current) => current.map((item) => item.id === profile.id ? { ...item, roles: result.roles } : item));
      setStaffRoleDrafts((current) => ({ ...current, [profile.id]: result.roles }));
      setStatusMsg(`Updated roles for ${profile.full_name}.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not update staff roles.");
    } finally {
      setStaffBusy(false);
    }
  };

  const handleSavePhase = async (phase: PricingRow, toggleEnabled?: boolean) => {
    if (!token) return;
    setStatusMsg(null);
    const nextPrice = Number(priceEdits[phase.id] ?? phase.price);
    const nextEnabled = toggleEnabled !== undefined ? toggleEnabled : Boolean(phase.is_enabled);
    try {
      await apiFetch(
        `/admin/pricing/${phase.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ price: nextPrice, is_enabled: nextEnabled }),
        },
        token
      );
      await loadData(token, eventId ?? undefined, roles);
      setStatusMsg(`Updated ${phase.tier_name} (${phase.phase_type}) successfully.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to update pricing.");
    }
  };

  const handleToggleGlobalEarlyBird = async () => {
    if (!token) return;
    const next = !earlyBirdGlobal;
    await apiFetch(
      "/admin/settings/early-bird",
      {
        method: "PUT",
        body: JSON.stringify({ enabled: next, require_access_code: false }),
      },
      token
    );
    setEarlyBirdGlobal(next);
    setStatusMsg(`Global Early Bird access ${next ? "ENABLED" : "DISABLED"}.`);
  };

  const handleToggleEventSetup = async () => {
    if (!token || !eventId) return;
    const next = !eventSetupConfirmed;
    if (
      next &&
      !window.confirm(
        "Confirm that the event schedule, venue, ticket tiers, and prices have been verified by the organizer?"
      )
    ) {
      return;
    }
    setStatusMsg(null);
    try {
      await apiFetch(
        `/admin/events/${eventId}/setup-confirmation`,
        { method: "PUT", body: JSON.stringify({ confirmed: next }) },
        token
      );
      setEventSetupConfirmed(next);
      setStatusMsg(next ? "Event setup confirmed; ticket sales are enabled." : "Event confirmation removed; ticket sales are paused.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not update event confirmation.");
    }
  };

  const handleSaveVenueContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !eventId || !venueContactDraft) return;
    setVenueContactSaving(true);
    setStatusMsg(null);
    try {
      const saved = await apiFetch<{ event: AdminEvent; venue_contact: VenueContactSettings }>(
        `/admin/events/${eventId}/venue-contact`,
        {
          method: "PUT",
          body: JSON.stringify(venueContactDraft),
        },
        token
      );
      setEvents((prev) => prev.map((ev) => (ev.id === eventId ? saved.event : ev)));
      setEventDraft((prev) =>
        prev
          ? {
              ...prev,
              venue: saved.event.venue,
              venue_address: saved.event.venue_address ?? "",
            }
          : prev
      );
      setVenueContactDraft({
        venue: saved.event.venue,
        venue_address: saved.event.venue_address ?? "",
        ...saved.venue_contact,
      });
      setStatusMsg("Venue, Google Maps location, and contact details updated live.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not save venue and contact details.");
    } finally {
      setVenueContactSaving(false);
    }
  };

  const handleSaveEvent = async () => {
    if (!token || !eventId || !eventDraft) return;
    setStatusMsg(null);
    try {
      await apiFetch(
        `/admin/events/${eventId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            title: eventDraft.title,
            subtitle: eventDraft.subtitle,
            description: eventDraft.description,
            venue: eventDraft.venue,
            venue_address: eventDraft.venue_address,
            start_time: new Date(eventDraft.start_time).toISOString(),
            end_time: new Date(eventDraft.end_time).toISOString(),
            booking_open_at: new Date(eventDraft.booking_open_at).toISOString(),
            booking_close_at: new Date(eventDraft.booking_close_at).toISOString(),
            total_capacity: Number(eventDraft.total_capacity),
            allow_online: eventDraft.allow_online,
            allow_offline: eventDraft.allow_offline,
            gate_validation_enabled: eventDraft.gate_validation_enabled,
            food_validation_enabled: eventDraft.food_validation_enabled,
            status: eventDraft.status,
          }),
        },
        token
      );
      await loadData(token, eventId ?? undefined, roles);
      setStatusMsg("Event details saved. Sales were paused and need fresh Super Admin confirmation.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not save event details.");
    }
  };

  const handleSelectEvent = async (nextEventId: string) => {
    if (!token) return;
    setLoading(true);
    setStatusMsg(null);
    try {
      await loadData(token, nextEventId, roles);
      if (portalSection === "operations") {
        await loadOperationsReport(operationsReportKind, 0, nextEventId);
      }
      setOperationsOffset(0);
    } catch (err) {
      setStatusMsg(err instanceof Error ? `Event data failed to load: ${err.message}` : "Event data failed to load.");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !eventId) return;
    setStaffBusy(true);
    setStatusMsg(null);
    try {
      const created = await apiFetch<AdminEvent>(
        "/admin/events",
        {
          method: "POST",
          body: JSON.stringify({
            ...newEventDraft,
            total_capacity: Number(newEventDraft.total_capacity),
            template_event_id: eventId,
            start_time: new Date(newEventDraft.start_time).toISOString(),
            end_time: new Date(newEventDraft.end_time).toISOString(),
            booking_open_at: new Date(newEventDraft.booking_open_at).toISOString(),
            booking_close_at: new Date(newEventDraft.booking_close_at).toISOString(),
          }),
        },
        token
      );
      await loadData(token, created.id, roles);
      setPortalSection("event");
      setStatusMsg("Event created as a draft with a copy of the selected ticket catalog. Review its prices and publish when ready.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not create the event.");
    } finally {
      setStaffBusy(false);
    }
  };

  const handleResendTicket = async (booking: AdminBooking) => {
    if (!token) return;
    setStatusMsg(null);
    try {
      await apiFetch(
        `/admin/bookings/${booking.id}/resend-ticket-email`,
        { method: "POST" },
        token
      );
      setStatusMsg(`Ticket email resent to ${booking.buyer_email}.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Ticket email resend failed.");
    }
  };

  const handleReconcilePayment = async (payment: PaymentReview) => {
    if (!token) return;
    setStatusMsg(null);
    try {
      const result = await apiFetch<{ reconciled: boolean; message?: string; ticket_code?: string }>(
        `/admin/payments/${payment.payment_id}/reconcile`,
        { method: "POST" },
        token
      );
      setStatusMsg(result.message ?? `Payment verified. Ticket ${result.ticket_code ?? "issued"} is ready.`);
      await loadData(token, eventId ?? undefined, roles);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Payment reconciliation failed.");
    }
  };

  const handleCreateSettlement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !eventId) return;
    setStaffBusy(true);
    setStatusMsg(null);
    try {
      await apiFetch(
        `/admin/finance/events/${eventId}/settlements`,
        {
          method: "POST",
          body: JSON.stringify({
            ...settlementDraft,
            amount: Number(settlementDraft.amount),
          }),
        },
        token
      );
      setSettlementDraft({ amount: "", settlement_date: new Date().toISOString().slice(0, 10), reference: "", notes: "" });
      await loadData(token, eventId, roles);
      setStatusMsg("Settlement recorded and added to the audit ledger.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not record the settlement.");
    } finally {
      setStaffBusy(false);
    }
  };

  const handleReverseSettlement = async (settlement: SettlementRow) => {
    if (!token) return;
    const reason = window.prompt(`Why are you reversing settlement ${settlement.reference}?`);
    if (!reason) return;
    setStatusMsg(null);
    try {
      await apiFetch(
        `/admin/finance/settlements/${settlement.id}/reverse`,
        { method: "POST", body: JSON.stringify({ reason }) },
        token
      );
      await loadData(token, eventId ?? undefined, roles);
      setStatusMsg("Settlement reversed. Its original record remains in the audit ledger.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not reverse the settlement.");
    }
  };

  const downloadSettlementReceipt = async (settlement: SettlementRow) => {
    if (!token) return;
    try {
      const blob = await apiDownload(`/admin/finance/settlements/${settlement.id}/receipt`, token);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `ignite-settlement-${settlement.id}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Settlement receipt download failed.");
    }
  };

  const loadOperationsReport = async (
    kind: OperationsReportKind,
    offset: number,
    reportEventId: string | null = eventId,
    searchText = recordSearch,
    accessTokenOverride?: string
  ) => {
    const activeToken = accessTokenOverride ?? token;
    if (!activeToken || !reportEventId) return;
    setOperationsBusy(true);
    try {
      const params = new URLSearchParams({
        event_id: reportEventId,
        limit: "25",
        offset: String(offset),
      });
      if (searchText.trim()) params.set("search", searchText.trim());
      const response = await apiFetch<OperationsReportResponse>(
        `/admin/reports/${kind}?${params.toString()}`,
        {},
        activeToken
      );
      const rows = kind === "attendees"
        ? response.attendees
        : kind === "gate-entries"
          ? response.gate_entries
          : response.food_claims;
      setOperationsRows(rows ?? []);
      setOperationsTotal(response.total);
      setOperationsOffset(offset);
    } catch (err) {
      setStatusMsg(err instanceof Error ? `Report failed to load: ${err.message}` : "Report failed to load.");
    } finally {
      setOperationsBusy(false);
    }
  };

  const handleRefresh = async () => {
    if (refreshing || loading) return;
    setRefreshing(true);
    setStatusMsg(null);
    try {
      const { data } = await supabase.auth.getSession();
      const activeToken = data.session?.access_token ?? token;
      if (!activeToken) {
        router.push("/auth/login");
        return;
      }
      if (activeToken !== token) {
        setToken(activeToken);
      }
      await loadData(activeToken, eventId ?? undefined, roles);
      if (portalSection === "operations") {
        await loadOperationsReport(operationsReportKind, operationsOffset, eventId, recordSearch, activeToken);
      } else if (portalSection === "support" && isAdmin) {
        await loadSupportRequests(activeToken, supportFilter);
      }
      setStatusMsg(
        `Refreshed at ${new Date().toLocaleTimeString("en-IN", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })}.`
      );
    } catch (err) {
      setStatusMsg(err instanceof Error ? `Refresh failed: ${err.message}` : "Refresh failed.");
    } finally {
      setRefreshing(false);
    }
  };

  const handleSignOut = async () => {
    await supabase.auth.signOut();
    router.push("/auth/login");
  };

  const buildBookingExportQuery = (offlineOnly = false) => {
    const params = new URLSearchParams();
    if (eventId) params.set("event_id", eventId);
    if (offlineOnly) params.set("offline_only", "true");
    if (recordSearch.trim()) params.set("search", recordSearch.trim());
    if (bookingStatusFilter !== "ALL") params.set("booking_status", bookingStatusFilter);
    if (bookingTierFilter !== "ALL") params.set("tier_filter", bookingTierFilter);
    if (bookingGateFilter !== "ALL") params.set("gate_status", bookingGateFilter);
    if (bookingFoodFilter !== "ALL") params.set("food_status", bookingFoodFilter);
    const qs = params.toString();
    return qs ? `?${qs}` : "";
  };

  const hasActiveBookingFilters = Boolean(
    recordSearch.trim() ||
    bookingStatusFilter !== "ALL" ||
    bookingTierFilter !== "ALL" ||
    bookingGateFilter !== "ALL" ||
    bookingFoodFilter !== "ALL"
  );

  const downloadReport = async (path: string, filename: string) => {
    if (!token) return;
    setStatusMsg(null);
    try {
      const blob = await apiDownload(path, token);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Report download failed.");
    }
  };

  const normalizedRecordSearch = recordSearch.trim().toLocaleLowerCase();
  const filteredBookings = bookings.filter((booking) =>
    [
      booking.booking_ref,
      booking.buyer_name,
      booking.buyer_email,
      booking.buyer_phone,
      booking.ticket_code,
      booking.status,
      booking.tier_summary,
    ].some((value) => String(value ?? "").toLocaleLowerCase().includes(normalizedRecordSearch))
  );
  const visibleBookings = filteredBookings.filter((booking) => {
    const statusOk = bookingStatusFilter === "ALL" || booking.status === bookingStatusFilter;
    if (!statusOk) return false;
    const gateUsed = Number(booking.admits_used ?? 0);
    if (bookingGateFilter === "VALIDATED" && gateUsed <= 0) return false;
    if (bookingGateFilter === "PENDING" && gateUsed > 0) return false;
    const foodUsed = Number(booking.food_claimed ?? 0);
    if (bookingFoodFilter === "REDEEMED" && foodUsed <= 0) return false;
    if (bookingFoodFilter === "PENDING" && foodUsed > 0) return false;
    if (bookingTierFilter === "ALL") return true;
    if (bookingTierFilter.startsWith("CAT:")) {
      const code = bookingTierFilter.slice(4);
      return (booking.category_codes ?? []).includes(code);
    }
    if (bookingTierFilter.startsWith("TIER:")) {
      const name = bookingTierFilter.slice(5);
      return (booking.tier_names ?? []).includes(name);
    }
    return true;
  });
  const bookingStatuses = [...new Set(bookings.map((booking) => booking.status))].sort();
  const bookingCategories = [...new Set(bookings.flatMap((booking) => booking.category_codes ?? []))].sort();
  const bookingTierNames = [
    ...new Set([
      ...pricing.map((row) => row.tier_name),
      ...bookings.flatMap((booking) => booking.tier_names ?? []),
    ]),
  ];
  const filteredAuditLogs = auditLogs.filter((log) =>
    [
      log.action,
      log.entity_type,
      log.entity_id,
      log.actor_name,
      typeof log.metadata === "string" ? log.metadata : JSON.stringify(log.metadata ?? ""),
    ].some((value) => String(value ?? "").toLocaleLowerCase().includes(normalizedRecordSearch))
  );

  const fieldToolLinks = [
    ...(roles.some((role) => ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER", "GATE_STAFF"].includes(role))
      ? [{
          href: "/scanner/gate",
          label: "Gate Scanner",
          icon: QrCode,
          toneClass: "border-teal-500/40 bg-teal-500/10 text-teal-300 hover:bg-teal-500/20",
        }]
      : []),
    ...(roles.some((role) => ["SUPER_ADMIN", "ADMIN", "OFFLINE_COLLECTOR"].includes(role))
      ? [{
          href: "/offline/sales",
          label: "Offline Sales",
          icon: Wallet,
          toneClass: "border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20",
        }]
      : []),
    ...(roles.some((role) => ["SUPER_ADMIN", "ADMIN", "FOOD_STAFF", "EVENT_MANAGER"].includes(role))
      ? [{
          href: "/scanner/food",
          label: "Food Scanner",
          icon: Utensils,
          toneClass: "border-orange-500/40 bg-orange-500/10 text-orange-300 hover:bg-orange-500/20",
        }]
      : []),
  ];

  const selectSection = (id: PortalSection) => {
    setPortalSection(id);
    setMobileMenuOpen(false);
    if (id === "operations") void loadOperationsReport(operationsReportKind, 0);
  };

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <StaffHeader authenticated={Boolean(token)} roles={roles} />

      <div className="flex flex-1">
        {mobileMenuOpen && (
          <div
            onClick={() => setMobileMenuOpen(false)}
            className="fixed inset-0 z-40 bg-black/40 backdrop-blur-[1px] lg:hidden"
            aria-hidden="true"
          />
        )}

        <aside
          aria-label="Staff dashboard navigation"
          style={{ width: sidebarCollapsed ? 72 : sidebarWidth }}
          className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[#ded7c9] bg-[#fbf9f4] transition-[transform,width] duration-150 lg:sticky lg:top-[83px] lg:z-20 lg:h-[calc(100vh-83px)] lg:shrink-0 lg:translate-x-0 ${
            mobileMenuOpen ? "translate-x-0 shadow-2xl" : "-translate-x-full"
          }`}
        >
          <div className={`flex items-center border-b border-[#ded7c9] px-3 py-3 ${sidebarCollapsed ? "justify-center" : "justify-between"}`}>
            {!sidebarCollapsed && (
              <span className="text-[10px] font-extrabold uppercase tracking-[0.16em] text-slate-500">
                Portal Menu
              </span>
            )}
            <button
              type="button"
              onClick={toggleSidebarCollapsed}
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden h-8 w-8 items-center justify-center rounded-md border border-[#ded7c9] bg-white text-slate-700 transition hover:bg-[#eee9dd] lg:inline-flex"
            >
              {sidebarCollapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            </button>
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              aria-label="Close sidebar menu"
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[#ded7c9] bg-white text-slate-700 lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
            <nav role="tablist" aria-label="Staff portal sections" className="space-y-1">
              {!sidebarCollapsed && (
                <p className="px-2.5 pb-1 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">
                  Sections
                </p>
              )}
              {portalTabs.map(({ id, label, icon: Icon }) => {
                const active = portalSection === id;
                return (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    title={label}
                    onClick={() => selectSection(id)}
                    className={`flex min-h-10 w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left text-xs transition ${
                      sidebarCollapsed ? "justify-center" : ""
                    } ${
                      active
                        ? "bg-amber-500 font-extrabold text-zinc-950 shadow-sm"
                        : "font-semibold text-slate-700 hover:bg-[#eee9dd] hover:text-slate-950"
                    }`}
                  >
                    <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
                    {!sidebarCollapsed && <span className="truncate">{label}</span>}
                  </button>
                );
              })}
            </nav>

            {fieldToolLinks.length > 0 && (
              <div className="border-t border-[#ded7c9] pt-4">
                {!sidebarCollapsed && (
                  <p className="px-2.5 pb-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">
                    Field Tools
                  </p>
                )}
                <div className="space-y-1.5">
                  {fieldToolLinks.map(({ href, label, icon: Icon, toneClass }) => (
                    <Link
                      key={href}
                      href={href}
                      title={label}
                      onClick={() => setMobileMenuOpen(false)}
                      className={`flex min-h-10 w-full items-center gap-3 rounded-lg border px-2.5 py-2 text-xs font-bold transition ${
                        sidebarCollapsed ? "justify-center" : ""
                      } ${toneClass}`}
                    >
                      <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
                      {!sidebarCollapsed && <span className="truncate">{label}</span>}
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="border-t border-[#ded7c9] p-2.5">
            <button
              type="button"
              onClick={handleSignOut}
              title="Sign Out"
              className={`flex min-h-10 w-full items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-2 text-xs font-bold text-zinc-300 transition hover:bg-zinc-800 ${
                sidebarCollapsed ? "justify-center" : ""
              }`}
            >
              <LogOut aria-hidden="true" className="h-4 w-4 shrink-0" />
              {!sidebarCollapsed && <span>Sign Out</span>}
            </button>
          </div>

          {!sidebarCollapsed && (
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize sidebar"
              title="Drag to resize sidebar (double-click to reset)"
              onPointerDown={(event) => {
                event.preventDefault();
                resizingRef.current = true;
                document.body.style.cursor = "col-resize";
                document.body.style.userSelect = "none";
              }}
              onDoubleClick={() => {
                setSidebarWidth(256);
                try {
                  window.localStorage.setItem("ignite_admin_sidebar_width", "256");
                } catch {
                  // ignore storage errors
                }
              }}
              className="absolute right-0 top-0 hidden h-full w-1.5 cursor-col-resize bg-transparent transition hover:bg-amber-500/40 lg:block"
            />
          )}
        </aside>

        <main className="min-w-0 flex-1 px-4 py-8 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-6xl">
            <div className="mb-8 flex flex-wrap items-start justify-between gap-4 border-b border-[#ded7c9] pb-6">
              <div className="flex items-start gap-3">
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(true)}
                  aria-label="Open portal menu"
                  className="mt-1 inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#ded7c9] bg-[#fbf9f4] text-slate-800 hover:bg-[#eee9dd] lg:hidden"
                >
                  <Menu className="h-5 w-5" />
                </button>
                <div>
                  <h1 className="text-2xl font-black text-white sm:text-3xl">{portalTitle}</h1>
                  <p className="text-xs text-zinc-400">
                    Roles: <span className="font-bold text-amber-400">{roles.join(", ") || "Loading..."}</span>
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <label className="flex items-center gap-2 text-xs font-semibold text-zinc-300">
                  Active event
                  <select
                    value={eventId ?? ""}
                    onChange={(event) => void handleSelectEvent(event.target.value)}
                    disabled={loading || events.length === 0}
                    className="min-h-10 max-w-xs rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-white disabled:opacity-50"
                  >
                    {events.map((event) => (
                      <option key={event.id} value={event.id}>
                        {event.title} · {event.status}
                      </option>
                    ))}
                  </select>
                </label>
                {fieldToolLinks.map(({ href, label, icon: Icon, toneClass }) => (
                  <Link
                    key={href}
                    href={href}
                    className={`inline-flex min-h-10 items-center gap-2 rounded-lg border px-3 py-2 text-xs font-bold transition ${toneClass}`}
                  >
                    <Icon aria-hidden="true" className="h-4 w-4" />
                    {label}
                  </Link>
                ))}
                <button
                  type="button"
                  onClick={() => void handleRefresh()}
                  disabled={loading || refreshing || !token}
                  className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs font-bold text-zinc-200 transition hover:bg-zinc-800 disabled:opacity-50"
                >
                  <RefreshCw aria-hidden="true" className={`h-3.5 w-3.5 ${loading || refreshing ? "animate-spin" : ""}`} />
                  {refreshing ? "Refreshing..." : "Refresh"}
                </button>
              </div>
            </div>

            {statusMsg && (
              <div role="status" aria-live="polite" className="mb-6 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs font-medium text-amber-200">
                {statusMsg}
              </div>
            )}

        {portalSection === "event" && isSuperAdmin && (
          <section className={`mb-6 rounded-2xl border p-4 ${eventSetupConfirmed ? "border-emerald-500/30 bg-emerald-500/10" : "border-amber-500/30 bg-amber-500/10"}`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-extrabold text-white">
                  {eventSetupConfirmed ? "Event setup confirmed" : "Event setup needs confirmation"}
                </h2>
                <p className="mt-1 max-w-2xl text-xs text-zinc-300">
                  Sales are blocked until the organizer verifies the seeded schedule, venue, ticket tiers, and prices.
                  Confirm only after the actual event details have been updated.
                </p>
              </div>
              <button
                onClick={handleToggleEventSetup}
                className={`rounded-xl px-4 py-2 text-xs font-extrabold ${eventSetupConfirmed ? "bg-zinc-800 text-zinc-200" : "bg-emerald-500 text-zinc-950"}`}
              >
                {eventSetupConfirmed ? "Pause sales" : "Confirm setup & enable sales"}
              </button>
            </div>
          </section>
        )}

        {portalSection === "event" && isAdmin && eventDraft && (
          <section className="mb-6 rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
            {venueContactDraft && (
              <form onSubmit={handleSaveVenueContact} className="mb-6 rounded-xl border border-amber-500/30 bg-zinc-900/60 p-4">
                <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="flex items-center gap-2 text-sm font-extrabold text-white">
                      <MapPin className="h-4 w-4 text-amber-400" />
                      Venue, Google Maps &amp; Contact Details
                    </h2>
                    <p className="mt-1 text-xs text-zinc-400">
                      Updates the public Venue &amp; Map section, map coordinates, and helpline details immediately without pausing ticket sales.
                    </p>
                  </div>
                  <a
                    href={
                      venueContactDraft.google_maps_url.trim() ||
                      (venueContactDraft.latitude.trim() && venueContactDraft.longitude.trim()
                        ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
                            `${venueContactDraft.latitude.trim()},${venueContactDraft.longitude.trim()}`
                          )}`
                        : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
                            venueContactDraft.map_query.trim() ||
                              [venueContactDraft.venue.trim(), venueContactDraft.venue_address.trim()].filter(Boolean).join(", ") ||
                              "Hyderabad"
                          )}`)
                    }
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs font-bold text-amber-300 hover:bg-zinc-800"
                  >
                    Preview Pin in Google Maps
                  </a>
                </div>

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {([
                    ["venue", "Venue Name *", "Edulakanti Ram Reddy Gardens", true],
                    ["venue_address", "Location / Area", "Near L.B Nagar, Hyderabad, Telangana", false],
                    ["hosted_by", "Powered & Hosted By", "IGNITE.HYD × EESAREKKADA", false],
                    ["contact_phone", "Contact & Helpline Phone", "+91 63052 77053", false],
                    ["contact_email", "Contact Email", "contact@ignitehyd.in", false],
                    ["schedule_label", "Schedule Label (optional)", "Dec 31st, 2026 (Thu) • 6:00 PM Golden Hour", false],
                    ["map_query", "Google Maps Place Query", "Edulakanti Ram Reddy Gardens, LB Nagar", false],
                    ["latitude", "Latitude (optional)", "17.3374", false],
                    ["longitude", "Longitude (optional)", "78.5435", false],
                  ] as const).map(([field, label, placeholder, isRequired]) => (
                    <label key={field} className="text-xs font-semibold text-zinc-300">
                      {label}
                      <input
                        required={isRequired}
                        type={field === "contact_email" ? "email" : "text"}
                        placeholder={placeholder}
                        value={venueContactDraft[field]}
                        onChange={(e) =>
                          setVenueContactDraft((draft) => (draft ? { ...draft, [field]: e.target.value } : draft))
                        }
                        className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                      />
                    </label>
                  ))}
                  <label className="text-xs font-semibold text-zinc-300 sm:col-span-2 lg:col-span-3">
                    Custom Google Maps Directions URL (optional override)
                    <input
                      type="url"
                      placeholder="https://maps.app.goo.gl/... or leave blank to auto-generate from venue/coordinates"
                      value={venueContactDraft.google_maps_url}
                      onChange={(e) =>
                        setVenueContactDraft((draft) =>
                          draft ? { ...draft, google_maps_url: e.target.value } : draft
                        )
                      }
                      className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </label>
                </div>

                <div className="mt-4 flex justify-end">
                  <button
                    type="submit"
                    disabled={venueContactSaving}
                    className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-extrabold text-zinc-950 disabled:opacity-50"
                  >
                    {venueContactSaving ? "Saving..." : "Save Venue & Contact Details"}
                  </button>
                </div>
              </form>
            )}
            <form onSubmit={handleCreateEvent} className="mb-6 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
              <div className="mb-3">
                <h2 className="text-sm font-extrabold text-white">Create another event</h2>
                <p className="mt-1 text-xs text-zinc-400">
                  Starts as a draft and copies the selected event&apos;s ticket categories and pricing for review.
                </p>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {([
                  ["title", "Event title"],
                  ["slug", "Public URL slug"],
                  ["venue", "Venue"],
                  ["start_time", "Event starts"],
                  ["end_time", "Event ends"],
                  ["booking_open_at", "Booking opens"],
                  ["booking_close_at", "Booking closes"],
                  ["total_capacity", "Total capacity"],
                ] as const).map(([field, label]) => (
                  <label key={field} className="text-xs font-semibold text-zinc-300">
                    {label}
                    <input
                      required
                      type={field.endsWith("_time") || field.endsWith("_at") ? "datetime-local" : field === "total_capacity" ? "number" : "text"}
                      min={field === "total_capacity" ? "1" : undefined}
                      value={newEventDraft[field]}
                      onChange={(event) => setNewEventDraft((draft) => ({ ...draft, [field]: event.target.value }))}
                      className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </label>
                ))}
              </div>
              <div className="mt-3 flex justify-end">
                <button
                  type="submit"
                  disabled={staffBusy}
                  className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-extrabold text-zinc-950 disabled:opacity-50"
                >
                  {staffBusy ? "Creating..." : "Create draft event"}
                </button>
              </div>
            </form>
            <div className="mb-4">
              <h2 className="text-sm font-extrabold text-white">Event details &amp; booking controls</h2>
              <p className="mt-1 text-xs text-zinc-400">Saving changes pauses sales until a Super Admin confirms the updated setup.</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {([
                ["title", "Event title"],
                ["subtitle", "Subtitle"],
                ["venue", "Venue"],
                ["venue_address", "Venue address"],
                ["start_time", "Event starts"],
                ["end_time", "Event ends"],
                ["booking_open_at", "Booking opens"],
                ["booking_close_at", "Booking closes"],
                ["total_capacity", "Total capacity"],
              ] as const).map(([field, label]) => (
                <label key={field} className="text-xs font-semibold text-zinc-300">
                  {label}
                  <input
                    type={field.endsWith("_time") || field.endsWith("_at") ? "datetime-local" : field === "total_capacity" ? "number" : "text"}
                    min={field === "total_capacity" ? "1" : undefined}
                    value={eventDraft[field]}
                    onChange={(e) => setEventDraft((draft) => draft ? { ...draft, [field]: e.target.value } : draft)}
                    className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white"
                  />
                </label>
              ))}
                <label className="text-xs font-semibold text-zinc-300">
                  Event status
                  <select
                    value={eventDraft.status}
                    onChange={(e) => setEventDraft((draft) => draft ? { ...draft, status: e.target.value } : draft)}
                    className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white"
                  >
                    {["DRAFT", "PUBLISHED", "REGISTRATION_CLOSED", "LIVE", "COMPLETED", "CANCELLED", "ARCHIVED"].map((status) => (
                      <option key={status} value={status}>{status.replace(/_/g, " ")}</option>
                    ))}
                  </select>
                </label>
              <label className="text-xs font-semibold text-zinc-300 sm:col-span-2">
                Description
                <textarea
                  rows={3}
                  value={eventDraft.description}
                  onChange={(e) => setEventDraft((draft) => draft ? { ...draft, description: e.target.value } : draft)}
                  className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white"
                />
              </label>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-4 text-xs text-zinc-300">
                {(["allow_online", "allow_offline", "gate_validation_enabled", "food_validation_enabled"] as const).map((field) => (
                  <label key={field} className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={eventDraft[field]}
                      onChange={(e) => setEventDraft((draft) => draft ? { ...draft, [field]: e.target.checked } : draft)}
                    />
                    {{
                      allow_online: "Online bookings",
                      allow_offline: "Offline cash sales",
                      gate_validation_enabled: "Gate validation",
                      food_validation_enabled: "Food validation",
                    }[field]}
                  </label>
                ))}
              </div>
              <button onClick={handleSaveEvent} className="rounded-xl bg-zinc-800 px-4 py-2 text-xs font-bold text-white hover:bg-zinc-700">
                Save event settings
              </button>
            </div>
          </section>
        )}

        {portalSection === "team" && isSuperAdmin && eventId && (
          <section className="mb-10 rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
            <div className="mb-5">
              <h2 className="text-sm font-extrabold text-white">Staff accounts &amp; event assignments</h2>
              <p className="mt-1 text-xs text-zinc-400">
                Grant a staff role first, then assign that person to this event. Use a unique temporary password and share it out of band.
              </p>
            </div>
            <div className="grid gap-6 lg:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)]">
              <form onSubmit={handleCreateStaff} className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Create staff account</h3>
                <input
                  required
                  aria-label="Staff full name"
                  value={staffDraft.full_name}
                  onChange={(e) => setStaffDraft((draft) => ({ ...draft, full_name: e.target.value }))}
                  placeholder="Full name"
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                />
                <input
                  required
                  type="email"
                  aria-label="Staff email"
                  value={staffDraft.email}
                  onChange={(e) => setStaffDraft((draft) => ({ ...draft, email: e.target.value }))}
                  placeholder="Email"
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                />
                <input
                  aria-label="Staff phone"
                  value={staffDraft.phone}
                  onChange={(e) => setStaffDraft((draft) => ({ ...draft, phone: e.target.value }))}
                  placeholder="Phone (optional)"
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                />
                <input
                  required
                  minLength={8}
                  type="password"
                  aria-label="Temporary staff password"
                  value={staffDraft.password}
                  onChange={(e) => setStaffDraft((draft) => ({ ...draft, password: e.target.value }))}
                  placeholder="Temporary password (8+ characters)"
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-white"
                />
                <div className="grid grid-cols-2 gap-2">
                  {STAFF_ROLE_OPTIONS.map((role) => (
                    <label key={role} className="flex items-center gap-2 text-[11px] text-zinc-300">
                      <input
                        type="checkbox"
                        checked={staffDraftRoles.includes(role)}
                        onChange={(e) => setStaffDraftRoles((current) =>
                          e.target.checked ? [...current, role] : current.filter((value) => value !== role)
                        )}
                      />
                      {role.replace(/_/g, " ")}
                    </label>
                  ))}
                </div>
                <button
                  type="submit"
                  disabled={staffBusy || staffDraftRoles.length === 0}
                  className="w-full rounded-lg bg-amber-500 px-3 py-2 text-xs font-extrabold text-zinc-950 disabled:opacity-50"
                >
                  {staffBusy ? "Saving..." : "Create account"}
                </button>
              </form>

              <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Assign this event</h3>
                  <button
                    type="button"
                    onClick={handleSaveStaffAssignments}
                    disabled={staffBusy}
                    className="rounded-lg bg-zinc-800 px-3 py-2 text-xs font-bold text-white disabled:opacity-50"
                  >
                    Save assignments
                  </button>
                </div>
                <div className="max-h-96 space-y-3 overflow-y-auto">
                  {staffProfiles.length === 0 && (
                    <p className="py-6 text-center text-xs text-zinc-500">No staff accounts found.</p>
                  )}
                  {staffProfiles.map((profile) => {
                    const assignableRoles = EVENT_ROLE_OPTIONS.filter((role) => profile.roles.includes(role));
                    const selectedRoles = staffRoleDrafts[profile.id] ?? profile.roles;
                    return (
                      <div key={profile.id} className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                        <div className="text-sm font-semibold text-white">{profile.full_name}</div>
                        <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                          <span>{profile.email}</span>
                          <span className={profile.is_active ? "text-emerald-700" : "text-rose-700"}>
                            {profile.is_active ? "Active" : "Disabled"}
                          </span>
                        </div>
                        <div className="mb-3 grid grid-cols-2 gap-2 border-b border-zinc-800 pb-3">
                          {STAFF_ROLE_OPTIONS.map((role) => (
                            <label key={role} className="flex items-center gap-2 text-[10px] text-zinc-300">
                              <input
                                type="checkbox"
                                checked={selectedRoles.includes(role)}
                                onChange={(event) => setStaffRoleDrafts((current) => {
                                  const roles = current[profile.id] ?? profile.roles;
                                  return {
                                    ...current,
                                    [profile.id]: event.target.checked
                                      ? [...roles, role]
                                      : roles.filter((value) => value !== role),
                                  };
                                })}
                              />
                              {role.replace(/_/g, " ")}
                            </label>
                          ))}
                          <button
                            type="button"
                            onClick={() => void handleSaveStaffRoles(profile)}
                            disabled={staffBusy || selectedRoles.length === 0 || profile.id === currentUserId}
                            className="col-span-2 rounded-lg bg-amber-500 px-3 py-2 text-[11px] font-bold text-zinc-950 disabled:opacity-50"
                          >
                            {profile.id === currentUserId ? "Manage your roles from another Super Admin account" : "Save account roles"}
                          </button>
                        </div>
                        {assignableRoles.length === 0 ? (
                          <p className="text-[11px] text-zinc-600">No event-operational role granted.</p>
                        ) : (
                          <div className="flex flex-wrap gap-x-4 gap-y-2">
                            {assignableRoles.map((role) => (
                              <label key={role} className="flex items-center gap-1.5 text-[11px] text-zinc-300">
                                <input
                                  type="checkbox"
                                  checked={staffAssignments.some(
                                    (assignment) => assignment.user_id === profile.id && assignment.role_name === role
                                  )}
                                  onChange={(e) => setStaffAssignments((current) => {
                                    const next = current.filter(
                                      (assignment) => !(assignment.user_id === profile.id && assignment.role_name === role)
                                    );
                                    return e.target.checked ? [...next, { user_id: profile.id, role_name: role }] : next;
                                  })}
                                />
                                {role.replace(/_/g, " ")}
                              </label>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </section>
        )}

        {/* Metrics */}
        {portalSection === "overview" && !loading && metrics && (() => {
          const capacity = Number(eventDraft?.total_capacity || 0);
          const capacityPct = capacity > 0 ? Math.min(100, Math.round((metrics.total_admits_sold / capacity) * 100)) : 0;
          const checkedInPct = metrics.total_admits_sold > 0 ? Math.round((metrics.total_checked_in / metrics.total_admits_sold) * 100) : 0;
          const foodPct = metrics.total_admits_sold > 0 ? Math.round((metrics.total_food_claimed / metrics.total_admits_sold) * 100) : 0;
          const onlineRevenue = Math.max(0, metrics.total_revenue - metrics.offline_revenue);
          return (
            <div className="mb-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <KpiStatCard
                label="Total Revenue"
                value={`₹${metrics.total_revenue.toLocaleString("en-IN")}`}
                subText={`↑ Online ₹${onlineRevenue.toLocaleString("en-IN")}`}
                icon={IndianRupee}
                tone="amber"
              />
              <KpiStatCard
                label="Paid Bookings"
                value={metrics.paid_bookings}
                subText={`↑ ${metrics.total_passes} master passes`}
                icon={Shield}
                tone="emerald"
              />
              <KpiStatCard
                label="Payments Needing Review"
                value={metrics.payment_review_count}
                subText={metrics.payment_review_count > 0 ? "Action required" : "✓ All clear"}
                icon={AlertTriangle}
                tone={metrics.payment_review_count > 0 ? "rose" : "teal"}
              />
              <KpiStatCard
                label="Offline Cash"
                value={`₹${metrics.offline_revenue.toLocaleString("en-IN")}`}
                subText={`↑ ${metrics.offline_bookings} cash sale(s)`}
                icon={Wallet}
                tone="amber"
              />
              <KpiStatCard
                label="Total Admits Sold"
                value={metrics.total_admits_sold}
                subText={capacity > 0 ? `↑ ${capacityPct}% of ${capacity} capacity` : `${metrics.total_passes} passes`}
                icon={Users}
                tone="indigo"
              />
              <KpiStatCard
                label="Checked In at Gate"
                value={metrics.total_checked_in}
                subText={`↑ ${checkedInPct}% arrived`}
                icon={QrCode}
                tone="teal"
              />
              <KpiStatCard
                label="Food Claims"
                value={metrics.total_food_claimed}
                subText={`↑ ${foodPct}% redeemed`}
                icon={Utensils}
                tone="orange"
              />
            </div>
          );
        })()}

        {(portalSection === "bookings" || portalSection === "activity") && (
        <section className="mb-10 rounded-3xl border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-lg font-extrabold text-white">
                {portalSection === "bookings" ? "Bookings & reports" : "Audit activity"}
              </h2>
              <p className="mt-1 text-xs text-zinc-400">
                {portalSection === "bookings"
                  ? "Search ticket holders, review admission status, and export reports."
                  : "Review recent staff actions recorded for this event."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleRefresh()}
              disabled={loading || refreshing || !token}
              className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs font-bold text-zinc-200 transition hover:bg-zinc-800 disabled:opacity-50"
            >
              <RefreshCw aria-hidden="true" className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
              {refreshing ? "Refreshing..." : "Refresh"}
            </button>
          </div>
          {recordsError && (
            <div role="alert" className="mb-4 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              Could not load all records. {recordsError}
            </div>
          )}

          <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
              <label className="sr-only" htmlFor="admin-record-search">Search records</label>
              <input
                id="admin-record-search"
                type="search"
                value={recordSearch}
                onChange={(event) => setRecordSearch(event.target.value)}
                placeholder={portalSection === "bookings" ? "Search name, email, booking or ticket…" : "Search action, actor or details…"}
                className="min-h-10 w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3 text-sm text-white placeholder:text-zinc-500 sm:w-80"
              />
              {portalSection === "bookings" && (
                <>
                  <label className="sr-only" htmlFor="booking-status-filter">Filter by booking status</label>
                  <select
                    id="booking-status-filter"
                    value={bookingStatusFilter}
                    onChange={(event) => setBookingStatusFilter(event.target.value)}
                    className="min-h-10 rounded-xl border border-zinc-800 bg-zinc-900 px-3 text-sm text-white"
                  >
                    <option value="ALL">All booking statuses</option>
                    {bookingStatuses.map((status) => <option key={status} value={status}>{status.replace(/_/g, " ")}</option>)}
                  </select>
                  <label className="sr-only" htmlFor="booking-tier-filter">Filter by pass tier</label>
                  <select
                    id="booking-tier-filter"
                    value={bookingTierFilter}
                    onChange={(event) => setBookingTierFilter(event.target.value)}
                    className="min-h-10 rounded-xl border border-zinc-800 bg-zinc-900 px-3 text-sm text-white"
                  >
                    <option value="ALL">All pass tiers</option>
                    {bookingCategories.map((code) => (
                      <option key={`cat-${code}`} value={`CAT:${code}`}>
                        Category: {code}
                      </option>
                    ))}
                    {bookingTierNames.map((name) => (
                      <option key={`tier-${name}`} value={`TIER:${name}`}>
                        Tier: {name}
                      </option>
                    ))}
                  </select>
                  <label className="sr-only" htmlFor="booking-gate-filter">Filter by gate validation</label>
                  <select
                    id="booking-gate-filter"
                    value={bookingGateFilter}
                    onChange={(event) => setBookingGateFilter(event.target.value as "ALL" | "VALIDATED" | "PENDING")}
                    className="min-h-10 rounded-xl border border-zinc-800 bg-zinc-900 px-3 text-sm text-white"
                  >
                    <option value="ALL">Gate: All</option>
                    <option value="VALIDATED">Gate: Validated</option>
                    <option value="PENDING">Gate: Pending</option>
                  </select>
                  <label className="sr-only" htmlFor="booking-food-filter">Filter by food redemption</label>
                  <select
                    id="booking-food-filter"
                    value={bookingFoodFilter}
                    onChange={(event) => setBookingFoodFilter(event.target.value as "ALL" | "REDEEMED" | "PENDING")}
                    className="min-h-10 rounded-xl border border-zinc-800 bg-zinc-900 px-3 text-sm text-white"
                  >
                    <option value="ALL">Food: All</option>
                    <option value="REDEEMED">Food: Redeemed</option>
                    <option value="PENDING">Food: Pending</option>
                  </select>
                </>
              )}
            </div>
            {portalSection === "bookings" && (
              <p className="shrink-0 text-xs text-zinc-400">
                Showing {visibleBookings.length} of {bookings.length} recent bookings
              </p>
            )}
          </div>

          {portalSection === "bookings" ? (
            <div className="overflow-x-auto rounded-xl border border-zinc-800">
              <table className="w-full min-w-[1220px] text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-400">
                  <tr>
                    <th className="px-3 py-3">Booking</th>
                    <th className="px-3 py-3">Attendee</th>
                    <th className="px-3 py-3">Pass tier</th>
                    <th className="bg-amber-500/10 px-3 py-3 text-center text-amber-300">Ticket code</th>
                    <th className="px-3 py-3 text-center">Gate</th>
                    <th className="px-3 py-3 text-center">Food</th>
                    <th className="px-3 py-3">Admits</th>
                    <th className="px-3 py-3">Amount</th>
                    <th className="px-3 py-3">Payment / status</th>
                    <th className="px-3 py-3">Created</th>
                    <th className="px-3 py-3">Ticket email</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {visibleBookings.map((booking) => {
                    const admitsTotal = Number(booking.admits_total ?? 0);
                    const admitsUsed = Number(booking.admits_used ?? 0);
                    const foodClaimed = Number(booking.food_claimed ?? 0);

                    return (
                    <tr key={booking.id} className="text-zinc-200">
                      <td className="px-3 py-3 font-semibold">{booking.booking_ref}</td>
                      <td className="px-3 py-3">
                        <div className="font-semibold">{booking.buyer_name}</div>
                        <div className="mt-1 text-zinc-400">{booking.buyer_email}</div>
                        <div className="mt-1 text-zinc-500">{booking.buyer_phone}</div>
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1">
                          {(booking.category_codes ?? []).map((code) => (
                            <span
                              key={code}
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                                code === "VIP"
                                  ? "border-amber-500/40 bg-amber-500/15 text-amber-400"
                                  : "border-teal-500/30 bg-teal-500/15 text-teal-300"
                              }`}
                            >
                              {code}
                            </span>
                          ))}
                        </div>
                        <div className="mt-1 font-medium text-white">
                          {booking.tier_summary || "—"}
                        </div>
                      </td>
                      <TicketCodeCell ticketCode={booking.ticket_code} ticketStatus={booking.ticket_status} />
                      <ValidationTickCell
                        used={admitsUsed}
                        total={admitsTotal}
                        validatedLabel="Gate validated"
                        pendingTitle="Not checked in at gate"
                        validatedTitlePrefix="Gate checked in"
                      />
                      <ValidationTickCell
                        used={foodClaimed}
                        total={admitsTotal}
                        validatedLabel="Food redeemed"
                        pendingTitle="Food not redeemed"
                        validatedTitlePrefix="Food redeemed"
                      />
                      <td className="px-3 py-3">
                        {admitsUsed} / {admitsTotal}
                      </td>
                      <td className="px-3 py-3">₹{Number(booking.total_amount).toLocaleString("en-IN")}</td>
                      <td className="px-3 py-3">
                        <div>{booking.payment_method || "—"}</div>
                        <div className="mt-1 text-zinc-400">{booking.status}</div>
                      </td>
                      <td className="px-3 py-3 text-zinc-400">{formatDateTime(booking.created_at)}</td>
                      <td className="px-3 py-3">
                        {["PAID", "OFFLINE_PAID"].includes(booking.status) && (
                          <button
                            type="button"
                            onClick={() => void handleResendTicket(booking)}
                            className="rounded-lg border border-zinc-700 px-2.5 py-1.5 font-bold text-zinc-200 hover:bg-zinc-800"
                          >
                            Resend pass
                          </button>
                        )}
                      </td>
                    </tr>
                    );
                  })}
                  {visibleBookings.length === 0 && (
                    <tr>
                      <td colSpan={11} className="px-3 py-8 text-center text-zinc-500">
                        {bookings.length === 0 ? "No bookings available for this event." : "No bookings match the selected filters."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-zinc-800">
              <table className="w-full min-w-[760px] text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-400">
                  <tr>
                    <th className="px-3 py-3">Action</th>
                    <th className="px-3 py-3">Actor</th>
                    <th className="px-3 py-3">Entity</th>
                    <th className="px-3 py-3">Details</th>
                    <th className="px-3 py-3">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {filteredAuditLogs.map((log) => {
                    const details = typeof log.metadata === "string"
                      ? log.metadata
                      : JSON.stringify(log.metadata ?? {});
                    return (
                      <tr key={log.id} className="text-zinc-200">
                        <td className="px-3 py-3 font-semibold">{log.action}</td>
                        <td className="px-3 py-3">{log.actor_name || "System"}</td>
                        <td className="px-3 py-3">
                          <div>{log.entity_type}</div>
                          <div className="mt-1 text-zinc-500">{log.entity_id}</div>
                        </td>
                        <td className="max-w-sm px-3 py-3 text-zinc-400">
                          <div className="truncate" title={details}>{details}</div>
                        </td>
                        <td className="px-3 py-3 text-zinc-400">{formatDateTime(log.created_at)}</td>
                      </tr>
                    );
                  })}
                  {filteredAuditLogs.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-3 py-8 text-center text-zinc-500">
                        {auditLogs.length === 0 ? "No audit activity available for this event." : "No activity matches this search."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-[11px] text-zinc-500">
            {portalSection === "bookings"
              ? hasActiveBookingFilters
                ? "Showing up to 200 most recent records. Exports include only records matching your active search and filters."
                : "Showing up to 200 most recent records. Use the CSV report for a complete booking export."
              : "Showing up to 200 most recent records."}
          </p>
          {portalSection === "bookings" && (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-zinc-800 pt-4">
              <button
                type="button"
                onClick={() => downloadReport(
                  `/admin/reports/bookings/csv${buildBookingExportQuery()}`,
                  "ignite-hyd-bookings.csv"
                )}
                className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-zinc-800 px-3 py-2 text-xs font-bold text-white hover:bg-zinc-700"
              >
                <Download aria-hidden="true" className="h-4 w-4" /> Export bookings
              </button>
              <button
                type="button"
                onClick={() => downloadReport(
                  `/admin/reports/bookings/csv${buildBookingExportQuery(true)}`,
                  "ignite-hyd-offline-cash.csv"
                )}
                className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-zinc-800 px-3 py-2 text-xs font-bold text-white hover:bg-zinc-700"
              >
                <Download aria-hidden="true" className="h-4 w-4" /> Export cash sales
              </button>
              <button
                type="button"
                onClick={() => downloadReport(
                  `/admin/reports/food-checkins/csv${buildBookingExportQuery()}`,
                  "ignite-hyd-food-checkins.csv"
                )}
                className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-zinc-800 px-3 py-2 text-xs font-bold text-white hover:bg-zinc-700"
              >
                <Download aria-hidden="true" className="h-4 w-4" /> Export food claims
              </button>
            </div>
          )}
        </section>
        )}

        {portalSection === "finance" && (
          <section className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <KpiStatCard
                compact
                label="Paid bookings"
                value={financeReport?.bookings ?? 0}
                subText="Confirmed orders"
                icon={Shield}
                tone="indigo"
              />
              <KpiStatCard
                compact
                label="Total revenue"
                value={`₹${Number(financeReport?.revenue ?? 0).toLocaleString("en-IN")}`}
                subText="Online + Offline"
                icon={IndianRupee}
                tone="amber"
              />
              <KpiStatCard
                compact
                label="Online payments"
                value={`₹${Number(financeReport?.online_revenue ?? 0).toLocaleString("en-IN")}`}
                subText="Razorpay gateway"
                icon={BarChart3}
                tone="emerald"
              />
              <KpiStatCard
                compact
                label="Offline cash"
                value={`₹${Number(financeReport?.offline_revenue ?? 0).toLocaleString("en-IN")}`}
                subText="Box office cash"
                icon={Wallet}
                tone="orange"
              />
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
              <h2 className="mb-1 text-base font-extrabold text-white">Payment reconciliation queue</h2>
              <p className="mb-4 text-xs text-zinc-400">
                Recovery checks query Razorpay directly; staff cannot manually mark a booking as paid.
              </p>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-xs">
                  <thead className="text-zinc-400"><tr>
                    <th className="px-3 py-2">Booking</th><th className="px-3 py-2">Buyer</th>
                    <th className="px-3 py-2">Amount</th><th className="px-3 py-2">Updated</th>
                    <th className="px-3 py-2">Action</th>
                  </tr></thead>
                  <tbody className="divide-y divide-zinc-800">
                    {paymentReviews.map((payment) => (
                      <tr key={payment.payment_id} className="text-zinc-200">
                        <td className="px-3 py-3 font-semibold">{payment.booking_ref}</td>
                        <td className="px-3 py-3">{payment.buyer_name}<div className="text-zinc-500">{payment.buyer_email}</div></td>
                        <td className="px-3 py-3">{payment.currency} {Number(payment.amount).toLocaleString("en-IN")}</td>
                        <td className="px-3 py-3 text-zinc-400">{formatDateTime(payment.updated_at)}</td>
                        <td className="px-3 py-3">
                          {isAdmin ? (
                            <button
                              type="button"
                              onClick={() => void handleReconcilePayment(payment)}
                              className="rounded-lg bg-amber-500 px-3 py-1.5 font-bold text-zinc-950"
                            >
                              Verify with Razorpay
                            </button>
                          ) : <span className="text-amber-300">Needs admin review</span>}
                        </td>
                      </tr>
                    ))}
                    {paymentReviews.length === 0 && <tr><td colSpan={5} className="px-3 py-6 text-center text-zinc-500">No payments need review.</td></tr>}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
                <h2 className="mb-4 text-base font-extrabold text-white">Daily revenue</h2>
                <div className="space-y-2">
                  {(financeReport?.daily ?? []).map((row) => (
                    <div key={`${row.report_date}-${row.payment_method}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-zinc-900 px-3 py-2 text-xs">
                      <span className="text-zinc-300">{row.report_date} · {row.payment_method.replace(/_/g, " ")}</span>
                      <span className="font-bold text-white">{row.booking_count} bookings · ₹{Number(row.revenue).toLocaleString("en-IN")}</span>
                    </div>
                  ))}
                  {!financeReport?.daily.length && <p className="text-xs text-zinc-500">No revenue recorded for this event.</p>}
                </div>
              </div>
              <div className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
                <h2 className="mb-4 text-base font-extrabold text-white">Offline collector totals</h2>
                <div className="space-y-2">
                  {(financeReport?.collectors ?? []).map((collector) => (
                    <div key={collector.staff_id ?? collector.email} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-zinc-900 px-3 py-2 text-xs">
                      <span className="text-zinc-300">{collector.staff_name ?? collector.email}</span>
                      <span className="font-bold text-white">{collector.booking_count} sales · ₹{Number(collector.collected).toLocaleString("en-IN")}</span>
                    </div>
                  ))}
                  {!financeReport?.collectors.length && <p className="text-xs text-zinc-500">No offline collector sales recorded.</p>}
                </div>
              </div>
            </div>

            {isAdmin && (
              <div className="grid gap-6 lg:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)]">
                <form onSubmit={handleCreateSettlement} className="space-y-3 rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
                  <div>
                    <h2 className="text-base font-extrabold text-white">Record a settlement</h2>
                    <p className="mt-1 text-xs text-zinc-400">Store the amount and transfer reference only; do not enter bank account details.</p>
                  </div>
                  <label className="block text-xs font-semibold text-zinc-300">Amount (INR)
                    <input required min="0.01" step="0.01" type="number" value={settlementDraft.amount} onChange={(e) => setSettlementDraft((draft) => ({ ...draft, amount: e.target.value }))} className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
                  </label>
                  <label className="block text-xs font-semibold text-zinc-300">Settlement date
                    <input required type="date" value={settlementDraft.settlement_date} onChange={(e) => setSettlementDraft((draft) => ({ ...draft, settlement_date: e.target.value }))} className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
                  </label>
                  <label className="block text-xs font-semibold text-zinc-300">Unique transfer reference
                    <input required maxLength={120} value={settlementDraft.reference} onChange={(e) => setSettlementDraft((draft) => ({ ...draft, reference: e.target.value }))} className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" />
                  </label>
                  <label className="block text-xs font-semibold text-zinc-300">Notes (optional)
                    <textarea maxLength={2000} value={settlementDraft.notes} onChange={(e) => setSettlementDraft((draft) => ({ ...draft, notes: e.target.value }))} className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white" rows={3} />
                  </label>
                  <button disabled={staffBusy} className="w-full rounded-lg bg-amber-500 px-3 py-2 text-xs font-extrabold text-zinc-950 disabled:opacity-50">
                    {staffBusy ? "Saving..." : "Record settlement"}
                  </button>
                </form>

                <div className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
                  <h2 className="mb-4 text-base font-extrabold text-white">Settlement ledger</h2>
                  <div className="space-y-3">
                    {settlements.map((settlement) => (
                      <div key={settlement.id} className="rounded-xl border border-zinc-800 bg-zinc-900/70 p-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <div className="font-bold text-white">{settlement.reference}</div>
                            <div className="mt-1 text-xs text-zinc-400">{settlement.settlement_date} · {settlement.creator_name ?? "Staff"}</div>
                            <div className="mt-1 text-sm font-bold text-amber-300">{settlement.currency} {Number(settlement.amount).toLocaleString("en-IN")}</div>
                            {settlement.reversed_at && <div className="mt-1 text-xs text-rose-300">Reversed: {settlement.reversal_reason}</div>}
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <button type="button" onClick={() => void downloadSettlementReceipt(settlement)} className="rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-bold text-zinc-200 hover:bg-zinc-800">
                              Receipt
                            </button>
                            {!settlement.reversed_at && (
                              <button type="button" onClick={() => void handleReverseSettlement(settlement)} className="rounded-lg border border-rose-500/40 px-2.5 py-1.5 text-xs font-bold text-rose-300 hover:bg-rose-500/10">
                                Reverse
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                    {settlements.length === 0 && <p className="text-xs text-zinc-500">No settlements recorded for this event.</p>}
                  </div>
                </div>
              </div>
            )}
          </section>
        )}

        {portalSection === "operations" && (
          <section className="rounded-3xl border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 className="text-lg font-extrabold text-white">Attendee, gate &amp; food reports</h2>
                <p className="mt-1 text-xs text-zinc-400">Search and page through event-scoped attendee and validation records.</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <select
                  aria-label="Operational report"
                  value={operationsReportKind}
                  onChange={(e) => {
                    const kind = e.target.value as OperationsReportKind;
                    setOperationsReportKind(kind);
                    void loadOperationsReport(kind, 0);
                  }}
                  className="min-h-10 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-white"
                >
                  <option value="attendees">Attendees</option>
                  <option value="gate-entries">Gate entries</option>
                  <option value="food-claims">Food claims</option>
                </select>
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void loadOperationsReport(operationsReportKind, 0, eventId, recordSearch);
                  }}
                >
                  <input
                    type="search"
                    aria-label="Search operational reports"
                    value={recordSearch}
                    onChange={(e) => setRecordSearch(e.target.value)}
                    placeholder="Name, email or booking ref"
                    className="min-h-10 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-white placeholder:text-zinc-500"
                  />
                  <button type="submit" className="rounded-lg border border-zinc-700 px-3 text-xs font-bold text-zinc-200">Search</button>
                </form>
              </div>
            </div>
            <div className="overflow-x-auto rounded-xl border border-zinc-800">
              <table className="w-full min-w-[760px] text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-400">
                  {operationsReportKind === "attendees" ? (
                    <tr>
                      <th className="px-3 py-3">Booking / attendee</th>
                      <th className="bg-amber-500/10 px-3 py-3 text-center text-amber-300">Ticket code</th>
                      <th className="px-3 py-3 text-center">Gate</th>
                      <th className="px-3 py-3 text-center">Food</th>
                      <th className="px-3 py-3">Status / admits</th>
                      <th className="px-3 py-3">Time</th>
                    </tr>
                  ) : (
                    <tr>
                      <th className="px-3 py-3">Booking / attendee</th>
                      <th className="px-3 py-3">Ticket</th>
                      <th className="px-3 py-3">Status / count</th>
                      <th className="px-3 py-3">Location / staff</th>
                      <th className="px-3 py-3">Time</th>
                    </tr>
                  )}
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {operationsRows.map((row) => {
                    if (operationsReportKind === "attendees") {
                      const admitsTotal = Number(row.admits_total ?? 0);
                      const admitsUsed = Number(row.admits_used ?? 0);
                      const foodClaimed = Number(row.food_claimed ?? 0);
                      return (
                        <tr key={row.id ?? row.booking_id ?? `${row.booking_ref}-${row.ticket_code}`} className="text-zinc-200">
                          <td className="px-3 py-3"><strong>{row.booking_ref}</strong><div>{row.buyer_name}</div><div className="text-zinc-500">{row.buyer_email}</div></td>
                          <TicketCodeCell ticketCode={row.ticket_code} ticketStatus={row.ticket_status} />
                          <ValidationTickCell
                            used={admitsUsed}
                            total={admitsTotal}
                            validatedLabel="Gate validated"
                            pendingTitle="Not checked in at gate"
                            validatedTitlePrefix="Gate checked in"
                          />
                          <ValidationTickCell
                            used={foodClaimed}
                            total={admitsTotal}
                            validatedLabel="Food redeemed"
                            pendingTitle="Food not redeemed"
                            validatedTitlePrefix="Food redeemed"
                          />
                          <td className="px-3 py-3">
                            <div>{row.booking_status ?? "—"}</div>
                            <div className="text-zinc-400">{admitsUsed} / {admitsTotal} admits</div>
                          </td>
                          <td className="px-3 py-3 text-zinc-400">{formatDateTime(row.created_at ?? "")}</td>
                        </tr>
                      );
                    }
                    return (
                      <tr key={row.id ?? row.booking_id ?? `${row.booking_ref}-${row.ticket_code}`} className="text-zinc-200">
                        <td className="px-3 py-3"><strong>{row.booking_ref}</strong><div>{row.buyer_name}</div><div className="text-zinc-500">{row.buyer_email}</div></td>
                        <td className="px-3 py-3">{row.ticket_code ?? "—"}</td>
                        <td className="px-3 py-3">{row.booking_status ?? row.method ?? row.ticket_status ?? "—"}<div className="text-zinc-400">{row.headcount_entered ?? row.quantity ?? ""}</div></td>
                        <td className="px-3 py-3">{row.gate_location ?? row.counter ?? "—"}<div className="text-zinc-500">{row.staff_name ?? ""}</div></td>
                        <td className="px-3 py-3 text-zinc-400">{formatDateTime(row.scanned_at ?? row.claimed_at ?? row.created_at ?? "")}</td>
                      </tr>
                    );
                  })}
                  {!operationsBusy && operationsRows.length === 0 && <tr><td colSpan={operationsReportKind === "attendees" ? 6 : 5} className="px-3 py-8 text-center text-zinc-500">No records match this report.</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs text-zinc-400">{operationsTotal} records · showing {operationsTotal ? operationsOffset + 1 : 0}–{Math.min(operationsOffset + operationsRows.length, operationsTotal)}</span>
              <div className="flex gap-2">
                <button type="button" disabled={operationsBusy || operationsOffset === 0} onClick={() => void loadOperationsReport(operationsReportKind, Math.max(0, operationsOffset - 25))} className="rounded-lg border border-zinc-700 px-3 py-2 text-xs font-bold text-zinc-200 disabled:opacity-40">Previous</button>
                <button type="button" disabled={operationsBusy || operationsOffset + 25 >= operationsTotal} onClick={() => void loadOperationsReport(operationsReportKind, operationsOffset + 25)} className="rounded-lg border border-zinc-700 px-3 py-2 text-xs font-bold text-zinc-200 disabled:opacity-40">Next</button>
              </div>
            </div>
          </section>
        )}

        {/* Super Admin Live Pricing & Early Bird Control */}
        {portalSection === "pricing" && (
        <section className="rounded-3xl border border-zinc-800 bg-zinc-950 p-6">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-extrabold text-white">
                <Tag className="h-5 w-5 text-amber-400" />
                Live Ticket Pricing &amp; Early Bird Access Control
              </h2>
              <p className="text-xs text-zinc-400">
                Super Admin can change prices or toggle Early Bird access at any time.
              </p>
            </div>

            {isSuperAdmin && (
              <button
                onClick={handleToggleGlobalEarlyBird}
                className={`rounded-xl px-4 py-2 text-xs font-extrabold transition ${
                  earlyBirdGlobal
                    ? "bg-emerald-500 text-zinc-950 hover:bg-emerald-400"
                    : "bg-zinc-800 text-zinc-300 hover:bg-zinc-700"
                }`}
              >
                Global Early Bird: {earlyBirdGlobal ? "ON" : "OFF"}
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-zinc-800 text-zinc-400">
                  <th className="py-3 pr-4">Category</th>
                  <th className="py-3 pr-4">Tier</th>
                  <th className="py-3 pr-4">Phase</th>
                  <th className="py-3 pr-4">Sold / Quota</th>
                  <th className="py-3 pr-4">Price (INR)</th>
                  <th className="py-3 pr-4">Status</th>
                  {isSuperAdmin && <th className="py-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-900">
                {pricing.map((row) => (
                  <tr key={row.id} className="text-zinc-200">
                    <td className="py-3 pr-4 font-bold">{row.category_code}</td>
                    <td className="py-3 pr-4">{row.tier_name}</td>
                    <td className="py-3 pr-4">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          row.phase_type === "EARLY_BIRD"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-zinc-800 text-zinc-300"
                        }`}
                      >
                        {row.phase_type}
                      </span>
                    </td>
                    <td className="py-3 pr-4">
                      {row.sold_count} / {row.quota_limit ?? "∞"}
                    </td>
                    <td className="py-3 pr-4">
                      {isSuperAdmin ? (
                        <input
                          type="number"
                          aria-label={`Price for ${row.tier_name} ${row.phase_type}`}
                          value={priceEdits[row.id] ?? row.price}
                          onChange={(e) => setPriceEdits((p) => ({ ...p, [row.id]: e.target.value }))}
                          className="w-28 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs text-white"
                        />
                      ) : (
                        `₹${row.price}`
                      )}
                    </td>
                    <td className="py-3 pr-4">
                      <span className={row.is_enabled ? "text-emerald-400" : "text-zinc-500"}>
                        {row.is_enabled ? "Active" : "Disabled"}
                      </span>
                    </td>
                    {isSuperAdmin && (
                      <td className="py-3 text-right space-x-2">
                        <button
                          onClick={() => handleSavePhase(row)}
                          className="rounded-lg bg-amber-500 px-3 py-1 font-bold text-zinc-950 hover:bg-amber-400"
                        >
                          Save Price
                        </button>
                        <button
                          onClick={() => handleSavePhase(row, !row.is_enabled)}
                          className="rounded-lg border border-zinc-700 px-3 py-1 font-semibold text-zinc-300 hover:bg-zinc-800"
                        >
                          {row.is_enabled ? "Disable" : "Enable"}
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-6 flex flex-wrap justify-end gap-3 border-t border-zinc-900 pt-4">
            <button
              type="button"
              onClick={() => void handleRefresh()}
              disabled={loading || refreshing || !token}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-xs font-bold text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              {refreshing ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </section>
        )}
        {portalSection === "support" && isAdmin && (
          <section className="rounded-2xl border border-zinc-800 bg-zinc-950 p-6">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-extrabold text-white">
                  <LifeBuoy className="h-5 w-5 text-amber-400" />
                  Support Requests &amp; Issue Resolution
                </h2>
                <p className="mt-0.5 text-xs text-zinc-400">
                  Mark requests as Under Process or Resolved and send an automated status email to the attendee.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {(["ALL", "OPEN", "UNDER_PROCESS", "RESOLVED"] as const).map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setSupportFilter(st)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-bold transition ${
                      supportFilter === st
                        ? "border-amber-500/40 bg-amber-500 text-zinc-950"
                        : "border-zinc-800 bg-zinc-900 text-zinc-300 hover:bg-zinc-800"
                    }`}
                  >
                    {st.replace("_", " ")}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => void handleRefresh()}
                  disabled={loading || refreshing || !token}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-bold text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                  {refreshing ? "Refreshing..." : "Refresh"}
                </button>
              </div>
            </div>

            {supportRequests.length === 0 ? (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-8 text-center text-xs text-zinc-400">
                No support requests found for this filter.
              </div>
            ) : (
              <div className="space-y-4">
                {supportRequests.map((req) => (
                  <div key={req.id} className="rounded-2xl border border-zinc-800 bg-zinc-900 p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-extrabold text-amber-400">{req.ticket_number}</span>
                          <span className="rounded-full border border-zinc-800 bg-zinc-950 px-2.5 py-0.5 text-[10px] font-bold text-zinc-300">
                            {req.category}
                          </span>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${
                              req.status === "RESOLVED"
                                ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                                : req.status === "UNDER_PROCESS"
                                  ? "border-amber-500/40 bg-amber-500/15 text-amber-400"
                                  : "border-red-500/30 bg-red-500/10 text-red-400"
                            }`}
                          >
                            {req.status.replace("_", " ")}
                          </span>
                        </div>
                        <h3 className="mt-2 text-sm font-extrabold text-white">{req.subject}</h3>
                        <p className="mt-1 text-xs text-zinc-400">
                          {req.requester_name} ({req.requester_email}
                          {req.requester_phone ? ` • ${req.requester_phone}` : ""})
                          {req.booking_ref ? ` • Ref: ${req.booking_ref}` : ""}
                        </p>
                      </div>
                      <span className="text-[11px] font-medium text-zinc-500">{formatDateTime(req.created_at)}</span>
                    </div>

                    <div className="mt-3 rounded-xl border border-zinc-800 bg-zinc-950 p-3.5 text-xs leading-relaxed text-white">
                      {req.description}
                    </div>

                    <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        value={supportReplyDrafts[req.id] ?? ""}
                        onChange={(e) =>
                          setSupportReplyDrafts((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        placeholder="Add response / resolution note for the user email..."
                        className="flex-1 rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs text-white outline-none focus:border-amber-500"
                      />
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={supportBusyId === req.id}
                          onClick={() => handleUpdateSupport(req.id, "UNDER_PROCESS")}
                          className="rounded-xl border border-amber-500/40 bg-amber-500/15 px-3.5 py-2 text-xs font-bold text-amber-400 hover:bg-amber-500/25 disabled:opacity-40"
                        >
                          Under Process &amp; Email
                        </button>
                        <button
                          type="button"
                          disabled={supportBusyId === req.id}
                          onClick={() => handleUpdateSupport(req.id, "RESOLVED")}
                          className="rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-bold text-zinc-950 disabled:opacity-40"
                        >
                          Resolve &amp; Email
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
          </div>
        </main>
      </div>
    </div>
  );
}
