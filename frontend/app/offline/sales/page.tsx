"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Script from "next/script";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Banknote,
  CheckCircle2,
  CreditCard,
  ExternalLink,
  Mail,
  Minus,
  Phone,
  Plus,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Ticket,
  Trash2,
  User,
  Utensils,
  Wallet,
} from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { apiFetch } from "@/lib/api";
import { loadRazorpayCheckoutScript, type RazorpaySuccessResponse } from "@/lib/razorpay";
import { supabase } from "@/lib/supabase";
import type { EventCatalog, TicketTier } from "@/lib/types";
import { getStaffLandingPath } from "@/lib/staff-navigation";

type Cart = Record<string, number>;
type OfflinePaymentMode = "CASH" | "ONLINE";

interface StaffEventOption {
  id: string;
  title: string;
  slug: string;
  status: string;
  setup_confirmed: boolean;
}

interface PendingOfflineOrder {
  fingerprint: string;
  booking_id: string;
  booking_ref: string;
  guest_token: string;
  razorpay_key_id?: string;
  order_id: string;
  amount: number;
  currency: string;
}

interface IssuedReceipt {
  url: string;
  mode: OfflinePaymentMode;
  bookingRef: string;
  ticketCode?: string;
  buyerName: string;
  buyerEmail: string;
  admitsCount: number;
  amountPaid: number;
}

export default function OfflineSalesPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [event, setEvent] = useState<EventCatalog | null>(null);
  const [availableEvents, setAvailableEvents] = useState<StaffEventOption[]>([]);
  const [activeCategory, setActiveCategory] = useState<"ALL" | "VIP" | "STANDARD">("ALL");
  const [cart, setCart] = useState<Cart>({});
  const [paymentMode, setPaymentMode] = useState<OfflinePaymentMode>("CASH");
  const [buyerName, setBuyerName] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [buyerPhone, setBuyerPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<IssuedReceipt | null>(null);
  const [saving, setSaving] = useState(false);
  const [verifyingOnline, setVerifyingOnline] = useState(false);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [pendingOnlineOrder, setPendingOnlineOrder] = useState<PendingOfflineOrder | null>(null);

  useEffect(() => {
    let active = true;
    const { data: authListener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (active && session?.access_token) {
        setToken(session.access_token);
      }
    });
    const load = async () => {
      const { data } = await supabase.auth.getSession();
      const accessToken = data.session?.access_token;
      if (!accessToken) {
        router.push("/auth/login");
        return;
      }
      try {
        const me = await apiFetch<{ roles: string[] }>("/auth/me", {}, accessToken);
        if (!me.roles.some((role) => ["SUPER_ADMIN", "ADMIN", "OFFLINE_COLLECTOR"].includes(role))) {
          router.replace(getStaffLandingPath(me.roles));
          return;
        }
        const eventResult = await apiFetch<{ events: StaffEventOption[] }>("/auth/events", {}, accessToken);
        const eligibleEvents = eventResult.events.filter((item) =>
          ["PUBLISHED", "LIVE", "REGISTRATION_CLOSED"].includes(item.status)
        );
        if (active) {
          setToken(accessToken);
          setRoles(me.roles);
          setAvailableEvents(eligibleEvents);
        }
        if (eligibleEvents.length === 0) {
          if (active) {
            setError("No published event is assigned to this staff account.");
            setLoadingCatalog(false);
          }
          return;
        }
        const catalog = await apiFetch<EventCatalog>(`/events/${encodeURIComponent(eligibleEvents[0].slug)}`);
        if (active) {
          setEvent(catalog);
          setLoadingCatalog(false);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Could not load assigned events.");
          setLoadingCatalog(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
      authListener.subscription.unsubscribe();
    };
  }, [router]);

  const changeEvent = async (slug: string) => {
    setError(null);
    setCart({});
    setReceipt(null);
    setPendingOnlineOrder(null);
    setLoadingCatalog(true);
    try {
      const catalog = await apiFetch<EventCatalog>(`/events/${encodeURIComponent(slug)}`);
      setEvent(catalog);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this event.");
    } finally {
      setLoadingCatalog(false);
    }
  };

  const categories = useMemo(() => {
    if (!event) return [];
    if (activeCategory === "ALL") return event.categories;
    return event.categories.filter((cat) => cat.code === activeCategory);
  }, [event, activeCategory]);

  const allTiers = useMemo(
    () =>
      event?.categories.flatMap((category) =>
        category.tiers.map((tier) => ({ ...tier, categoryCode: category.code, categoryName: category.name }))
      ) ?? [],
    [event]
  );

  const selectedItems = useMemo(
    () => allTiers.filter((tier) => (cart[tier.id] ?? 0) > 0),
    [cart, allTiers]
  );

  const subtotal = selectedItems.reduce(
    (sum, tier) => sum + (tier.active_phase?.price ?? 0) * (cart[tier.id] ?? 0),
    0
  );
  const totalPasses = selectedItems.reduce((sum, tier) => sum + (cart[tier.id] ?? 0), 0);
  const totalAdmits = selectedItems.reduce((sum, tier) => sum + tier.admits_count * (cart[tier.id] ?? 0), 0);

  const convenienceFee = useMemo(() => {
    if (paymentMode !== "ONLINE" || !event?.convenience_fee?.enabled || subtotal <= 0) return 0;
    const val = Number(event.convenience_fee.value || 0);
    return event.convenience_fee.type === "FLAT"
      ? Math.round(val * 100) / 100
      : Math.round(subtotal * (val / 100) * 100) / 100;
  }, [event, paymentMode, subtotal]);

  const totalPayable = Math.round((subtotal + convenienceFee) * 100) / 100;

  const updateQuantity = (tier: TicketTier, delta: number) => {
    setCart((current) => {
      const quantity = Math.min(tier.max_per_order, Math.max(0, (current[tier.id] ?? 0) + delta));
      const next = { ...current };
      if (quantity === 0) delete next[tier.id];
      else next[tier.id] = quantity;
      return next;
    });
  };

  const resetFormAfterSale = () => {
    setPendingOnlineOrder(null);
    setCart({});
    setBuyerName("");
    setBuyerEmail("");
    setBuyerPhone("");
  };

  const salesReady = Boolean(token && event?.event_setup_confirmed && event?.allow_offline);
  const canSubmit = salesReady && selectedItems.length > 0 && !saving && !verifyingOnline;

  const createSale = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!token || !event || selectedItems.length === 0) return;
    setError(null);
    setReceipt(null);
    setSaving(true);

    const trimmedName = buyerName.trim();
    const trimmedEmail = buyerEmail.trim();
    const trimmedPhone = buyerPhone.trim();
    const snapshotAdmits = totalAdmits;
    const snapshotTotal = totalPayable;

    try {
      if (paymentMode === "CASH") {
        const result = await apiFetch<{
          ticket_id: string;
          ticket_code?: string;
          guest_token: string;
          booking_ref: string;
          total_amount?: number;
          total_admits?: number;
        }>(
          "/offline/registrations",
          {
            method: "POST",
            body: JSON.stringify({
              event_id: event.id,
              buyer_name: trimmedName,
              buyer_email: trimmedEmail,
              buyer_phone: trimmedPhone,
              payment_mode: "CASH",
              items: selectedItems.map((tier) => ({ tier_id: tier.id, quantity: cart[tier.id] })),
            }),
          },
          token
        );
        setReceipt({
          url: `/tickets/${result.ticket_id}?token=${encodeURIComponent(result.guest_token)}`,
          mode: "CASH",
          bookingRef: result.booking_ref,
          ticketCode: result.ticket_code,
          buyerName: trimmedName,
          buyerEmail: trimmedEmail,
          admitsCount: result.total_admits ?? snapshotAdmits,
          amountPaid: result.total_amount ?? snapshotTotal,
        });
        resetFormAfterSale();
        return;
      }

      // ONLINE payment mode from offline desk -> create booking & launch Razorpay payment gateway
      await loadRazorpayCheckoutScript();
      const fingerprint = JSON.stringify({
        eventId: event.id,
        buyerName: trimmedName,
        buyerEmail: trimmedEmail.toLowerCase(),
        buyerPhone: trimmedPhone,
        items: selectedItems.map((tier) => ({ id: tier.id, qty: cart[tier.id] })),
      });

      let bookingId: string;
      let bookingRef: string;
      let guestToken: string;
      let orderId: string;
      let amount: number;
      let currency: string;
      let razorpayKeyId: string | undefined;

      if (pendingOnlineOrder && pendingOnlineOrder.fingerprint === fingerprint) {
        bookingId = pendingOnlineOrder.booking_id;
        bookingRef = pendingOnlineOrder.booking_ref;
        guestToken = pendingOnlineOrder.guest_token;
        orderId = pendingOnlineOrder.order_id;
        amount = pendingOnlineOrder.amount;
        currency = pendingOnlineOrder.currency;
        razorpayKeyId = pendingOnlineOrder.razorpay_key_id;
      } else {
        const booking = await apiFetch<{
          booking_id: string;
          booking_ref: string;
          guest_token: string;
        }>(
          "/offline/registrations",
          {
            method: "POST",
            body: JSON.stringify({
              event_id: event.id,
              buyer_name: trimmedName,
              buyer_email: trimmedEmail,
              buyer_phone: trimmedPhone,
              payment_mode: "ONLINE",
              items: selectedItems.map((tier) => ({ tier_id: tier.id, quantity: cart[tier.id] })),
            }),
          },
          token
        );

        const order = await apiFetch<{
          already_paid: boolean;
          ticket_id?: string;
          razorpay_key_id?: string;
          order_id?: string;
          amount?: number;
          currency?: string;
        }>("/payments/create-order", {
          method: "POST",
          body: JSON.stringify({ booking_id: booking.booking_id, guest_token: booking.guest_token }),
        });

        if (order.already_paid && order.ticket_id) {
          setReceipt({
            url: `/tickets/${order.ticket_id}?token=${encodeURIComponent(booking.guest_token)}`,
            mode: "ONLINE",
            bookingRef: booking.booking_ref,
            buyerName: trimmedName,
            buyerEmail: trimmedEmail,
            admitsCount: snapshotAdmits,
            amountPaid: snapshotTotal,
          });
          resetFormAfterSale();
          setSaving(false);
          return;
        }
        if (!order.order_id || !order.amount) {
          throw new Error("Payment order could not be initialized.");
        }

        bookingId = booking.booking_id;
        bookingRef = booking.booking_ref;
        guestToken = booking.guest_token;
        orderId = order.order_id;
        amount = order.amount;
        currency = order.currency || "INR";
        razorpayKeyId = order.razorpay_key_id;

        setPendingOnlineOrder({
          fingerprint,
          booking_id: bookingId,
          booking_ref: bookingRef,
          guest_token: guestToken,
          razorpay_key_id: razorpayKeyId,
          order_id: orderId,
          amount,
          currency,
        });
      }

      if (!window.Razorpay) {
        throw new Error("Razorpay checkout failed to load. Please refresh and try again.");
      }

      const rzp = new window.Razorpay({
        key: razorpayKeyId || process.env.NEXT_PUBLIC_RAZORPAY_KEY_ID,
        amount,
        currency,
        name: "IGNITE.HYD",
        description: `Offline Desk Online Payment (${bookingRef})`,
        order_id: orderId,
        prefill: {
          name: trimmedName,
          email: trimmedEmail,
          contact: trimmedPhone,
        },
        theme: { color: "#f59e0b" },
        modal: {
          ondismiss: () => setSaving(false),
        },
        handler: async (response: RazorpaySuccessResponse) => {
          setVerifyingOnline(true);
          try {
            const verified = await apiFetch<{
              ticket_id: string;
              ticket_code?: string;
              guest_token: string;
            }>("/payments/verify", {
              method: "POST",
              body: JSON.stringify({
                booking_id: bookingId,
                guest_token: guestToken,
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
              }),
            });
            setReceipt({
              url: `/tickets/${verified.ticket_id}?token=${encodeURIComponent(verified.guest_token)}`,
              mode: "ONLINE",
              bookingRef,
              ticketCode: verified.ticket_code,
              buyerName: trimmedName,
              buyerEmail: trimmedEmail,
              admitsCount: snapshotAdmits,
              amountPaid: Math.round((amount / 100) * 100) / 100,
            });
            resetFormAfterSale();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Payment verification failed.");
          } finally {
            setVerifyingOnline(false);
            setSaving(false);
          }
        },
      });
      rzp.open();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not process offline sale.");
      setSaving(false);
    } finally {
      if (paymentMode === "CASH") {
        setSaving(false);
      }
    }
  };

  const canAccessAdmin = roles.some((r) => ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER"].includes(r));
  const canAccessGate = roles.some((r) => ["SUPER_ADMIN", "ADMIN", "GATE_STAFF"].includes(r));
  const canAccessFood = roles.some((r) => ["SUPER_ADMIN", "ADMIN", "FOOD_STAFF"].includes(r));

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <StaffHeader authenticated={Boolean(token)} roles={roles} />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 lg:py-10">
        {/* Top Bar & Quick Navigation */}
        <div className="mb-6 flex flex-col gap-4 rounded-2xl border border-zinc-800 bg-zinc-950 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-amber-400">
                <Ticket className="h-3 w-3" /> Box-Office Desk
              </span>
              {event && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${
                    salesReady
                      ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                      : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                  }`}
                >
                  {salesReady ? "Counter Live" : "Sales Paused"}
                </span>
              )}
            </div>
            <h1 className="text-2xl font-black tracking-tight text-white sm:text-3xl">
              Offline &amp; Box-Office Sales
            </h1>
            <p className="text-xs text-zinc-400">
              Issue passes instantly for cash in hand or collect UPI/card payments via Razorpay at the counter.
            </p>
          </div>

          <div className="flex flex-col gap-2.5 sm:items-end">
            <label className="flex items-center gap-2 text-xs font-semibold text-zinc-400">
              <span>Active event</span>
              <select
                value={event?.slug ?? ""}
                onChange={(e) => void changeEvent(e.target.value)}
                disabled={availableEvents.length < 2}
                className="min-h-9 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-xs font-bold text-white disabled:opacity-75"
              >
                {availableEvents.map((item) => (
                  <option key={item.id} value={item.slug}>
                    {item.title}
                  </option>
                ))}
              </select>
            </label>

            <div className="flex flex-wrap items-center gap-2">
              {canAccessGate && (
                <Link
                  href="/scanner/gate"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-1.5 text-xs font-bold text-teal-300 transition hover:bg-teal-500/15"
                >
                  <QrCode className="h-3.5 w-3.5" /> Gate Scanner
                </Link>
              )}
              {canAccessFood && (
                <Link
                  href="/scanner/food"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-bold text-amber-300 transition hover:bg-amber-500/15"
                >
                  <Utensils className="h-3.5 w-3.5" /> Food Scanner
                </Link>
              )}
              {canAccessAdmin && (
                <Link
                  href="/admin"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-bold text-zinc-300 transition hover:bg-zinc-800"
                >
                  <ArrowLeft className="h-3.5 w-3.5" /> Dashboard
                </Link>
              )}
            </div>
          </div>
        </div>

        {/* Alerts */}
        {error && (
          <div role="alert" className="mb-5 rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-sm font-semibold text-red-300">
            {error}
          </div>
        )}
        {event && !event.event_setup_confirmed && (
          <div role="status" className="mb-5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs font-semibold text-amber-300">
            Sales are paused until a Super Admin confirms this event&apos;s details and pricing in Event Controls.
          </div>
        )}
        {event && event.event_setup_confirmed && !event.allow_offline && (
          <div role="status" className="mb-5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs font-semibold text-amber-300">
            Offline desk sales are currently disabled for this event. Ask an Admin to enable Offline sales in Event Controls.
          </div>
        )}

        {/* Issued Ticket Confirmation Banner */}
        {receipt && (
          <div className="mb-6 rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-5 shadow-sm">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2 text-sm font-extrabold text-emerald-300">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <span>
                    {receipt.mode === "ONLINE"
                      ? "Online Payment Verified & Ticket Issued"
                      : "Cash Sale Recorded & Ticket Issued"}
                  </span>
                </div>
                <p className="text-xs text-zinc-300">
                  Pass for <strong className="text-white">{receipt.buyerName}</strong> ({receipt.buyerEmail}) ·{" "}
                  <strong className="font-mono">{receipt.bookingRef}</strong> · {receipt.admitsCount} admit
                  {receipt.admitsCount === 1 ? "" : "s"} · Paid ₹{receipt.amountPaid.toLocaleString("en-IN")}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                {receipt.ticketCode && (
                  <div className="rounded-lg border border-emerald-500/30 bg-zinc-900 px-3 py-1.5 text-center">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-zinc-400">Gate Code</div>
                    <div className="font-mono text-sm font-black tracking-widest text-emerald-300">
                      {receipt.ticketCode}
                    </div>
                  </div>
                )}
                <Link
                  href={receipt.url}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2.5 text-xs font-extrabold text-zinc-950 transition"
                >
                  <ExternalLink className="h-3.5 w-3.5" /> Open &amp; Print Pass
                </Link>
              </div>
            </div>
          </div>
        )}

        <form onSubmit={createSale} className="grid gap-6 lg:grid-cols-12 lg:items-start">
          {/* LEFT WORKSPACE: Pass Selection & Buyer Details */}
          <div className="space-y-6 lg:col-span-7">
            {/* Step 1: Pass Catalog */}
            <section className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 pb-3.5">
                <div>
                  <h2 className="text-base font-extrabold text-white">1. Select Passes</h2>
                  <p className="text-xs text-zinc-400">Choose pass tiers and quantities for this attendee group.</p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {(["ALL", "VIP", "STANDARD"] as const).map((cat) => (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setActiveCategory(cat)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-bold transition ${
                        activeCategory === cat
                          ? "border-amber-500/40 bg-amber-500 text-zinc-950"
                          : "border-zinc-800 bg-zinc-900 text-zinc-400 hover:bg-zinc-800 hover:text-white"
                      }`}
                    >
                      {cat === "ALL" ? "All Passes" : cat === "VIP" ? "VIP" : "Standard"}
                    </button>
                  ))}
                  {totalPasses > 0 && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => setCart({})}
                      className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs font-semibold text-zinc-400 hover:text-white disabled:opacity-40"
                    >
                      <Trash2 className="h-3 w-3" /> Clear
                    </button>
                  )}
                </div>
              </div>

              {loadingCatalog ? (
                <div className="space-y-3 py-6">
                  {[1, 2, 3].map((idx) => (
                    <div key={idx} className="h-20 animate-pulse rounded-xl border border-zinc-800 bg-zinc-900/60" />
                  ))}
                </div>
              ) : (
                <div className="space-y-5">
                  {categories.map((category) => (
                    <div key={category.id} className="space-y-2.5">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wider ${
                              category.code === "VIP"
                                ? "border-amber-500/40 bg-amber-500/15 text-amber-400"
                                : "border-teal-500/30 bg-teal-500/15 text-teal-300"
                            }`}
                          >
                            {category.code}
                          </span>
                          <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-400">
                            {category.name}
                          </h3>
                        </div>
                      </div>

                      <div className="space-y-2">
                        {category.tiers.map((tier) => {
                          const qty = cart[tier.id] ?? 0;
                          const unitPrice = tier.active_phase?.price ?? 0;
                          const phaseLabel =
                            tier.active_phase?.phase_type === "EARLY_BIRD" ? "Early Bird" : "Regular";
                          const quotaLeft =
                            tier.active_phase && tier.active_phase.quota_limit !== null
                              ? Math.max(0, tier.active_phase.quota_limit - tier.active_phase.sold_count)
                              : null;

                          return (
                            <div
                              key={tier.id}
                              className={`flex flex-col justify-between gap-3 rounded-xl border p-3.5 transition sm:flex-row sm:items-center ${
                                qty > 0
                                  ? "border-amber-500/40 bg-amber-500/10"
                                  : "border-zinc-800 bg-zinc-900/60"
                              }`}
                            >
                              <div className="min-w-0 flex-1 space-y-1">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="text-sm font-extrabold text-white">{tier.name}</span>
                                  {tier.active_phase && (
                                    <span className="rounded-full border border-zinc-800 bg-zinc-900 px-2 py-0.5 text-[10px] font-bold text-zinc-400">
                                      {phaseLabel}
                                    </span>
                                  )}
                                  {quotaLeft !== null && (
                                    <span className="text-[10px] font-semibold text-amber-400">
                                      {quotaLeft} left
                                    </span>
                                  )}
                                </div>
                                <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
                                  <span>
                                    {tier.admits_count} admit{tier.admits_count === 1 ? "" : "s"}
                                  </span>
                                  <span>•</span>
                                  <span className="font-bold text-white">
                                    {tier.active_phase ? `₹${unitPrice.toLocaleString("en-IN")}` : "Unavailable"}
                                  </span>
                                  {qty > 0 && (
                                    <>
                                      <span>•</span>
                                      <span className="font-bold text-amber-400">
                                        Subtotal ₹{(unitPrice * qty).toLocaleString("en-IN")}
                                      </span>
                                    </>
                                  )}
                                </div>
                              </div>

                              <div className="flex items-center justify-end gap-2">
                                <button
                                  type="button"
                                  onClick={() => updateQuantity(tier, -1)}
                                  disabled={!qty || saving}
                                  aria-label={`Remove one ${tier.name}`}
                                  className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-700 bg-zinc-900 text-white transition hover:bg-zinc-800 disabled:opacity-40"
                                >
                                  <Minus className="h-4 w-4" />
                                </button>
                                <span className="w-7 text-center text-sm font-extrabold tabular-nums text-white">
                                  {qty}
                                </span>
                                <button
                                  type="button"
                                  onClick={() => updateQuantity(tier, 1)}
                                  disabled={!tier.active_phase || qty >= tier.max_per_order || saving}
                                  aria-label={`Add one ${tier.name}`}
                                  className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500 text-zinc-950 transition disabled:opacity-40"
                                >
                                  <Plus className="h-4 w-4" />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Step 2: Attendee / Buyer Information */}
            <section className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
              <div className="mb-4 border-b border-zinc-800 pb-3.5">
                <h2 className="text-base font-extrabold text-white">2. Attendee Details</h2>
                <p className="text-xs text-zinc-400">
                  The Master QR ticket pass and gate code will be dispatched immediately to this email.
                </p>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block space-y-1.5 text-xs font-bold text-zinc-300">
                  <span className="flex items-center gap-1.5">
                    <User className="h-3.5 w-3.5 text-zinc-400" /> Buyer Full Name
                  </span>
                  <input
                    required
                    minLength={2}
                    maxLength={120}
                    disabled={saving}
                    value={buyerName}
                    onChange={(e) => setBuyerName(e.target.value)}
                    placeholder="e.g. Rohan Verma"
                    className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
                  />
                </label>

                <label className="block space-y-1.5 text-xs font-bold text-zinc-300">
                  <span className="flex items-center gap-1.5">
                    <Phone className="h-3.5 w-3.5 text-zinc-400" /> Mobile Number
                  </span>
                  <input
                    required
                    type="tel"
                    minLength={10}
                    maxLength={20}
                    disabled={saving}
                    value={buyerPhone}
                    onChange={(e) => setBuyerPhone(e.target.value)}
                    placeholder="10-digit WhatsApp / Mobile"
                    className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
                  />
                </label>

                <label className="block space-y-1.5 text-xs font-bold text-zinc-300 sm:col-span-2">
                  <span className="flex items-center gap-1.5">
                    <Mail className="h-3.5 w-3.5 text-zinc-400" /> Email for Ticket Delivery
                  </span>
                  <input
                    required
                    type="email"
                    disabled={saving}
                    value={buyerEmail}
                    onChange={(e) => setBuyerEmail(e.target.value)}
                    placeholder="attendee@example.com"
                    className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
                  />
                </label>
              </div>
            </section>
          </div>

          {/* RIGHT WORKSPACE: Payment Mode & Checkout Summary */}
          <aside className="space-y-5 lg:sticky lg:top-20 lg:col-span-5">
            <section className="rounded-2xl border border-zinc-800 bg-zinc-950 p-5">
              <div className="mb-4 border-b border-zinc-800 pb-3.5">
                <h2 className="text-base font-extrabold text-white">3. Payment &amp; Issue Pass</h2>
                <p className="text-xs text-zinc-400">
                  Choose whether the attendee is paying cash or via the Razorpay payment gateway.
                </p>
              </div>

              {/* Payment Mode Toggle Cards */}
              <div className="space-y-2.5">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    setPaymentMode("CASH");
                    setError(null);
                  }}
                  aria-pressed={paymentMode === "CASH"}
                  className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                    paymentMode === "CASH"
                      ? "border-amber-500/40 bg-amber-500/15"
                      : "border-zinc-800 bg-zinc-900/60 hover:bg-zinc-900"
                  }`}
                >
                  <div
                    className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${
                      paymentMode === "CASH"
                        ? "border-amber-500/40 bg-amber-500 text-zinc-950"
                        : "border-zinc-800 bg-zinc-900 text-zinc-400"
                    }`}
                  >
                    <Banknote className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-extrabold text-white">Cash Payment</span>
                      <span className="rounded-full border border-zinc-800 bg-zinc-900 px-2 py-0.5 text-[10px] font-bold text-zinc-400">
                        Direct registration
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      Collect cash at the desk and issue the Master QR ticket immediately.
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    setPaymentMode("ONLINE");
                    setError(null);
                  }}
                  aria-pressed={paymentMode === "ONLINE"}
                  className={`flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                    paymentMode === "ONLINE"
                      ? "border-teal-500/40 bg-teal-500/15"
                      : "border-zinc-800 bg-zinc-900/60 hover:bg-zinc-900"
                  }`}
                >
                  <div
                    className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${
                      paymentMode === "ONLINE"
                        ? "border-teal-500/40 bg-emerald-500 text-zinc-950"
                        : "border-zinc-800 bg-zinc-900 text-zinc-400"
                    }`}
                  >
                    <CreditCard className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-extrabold text-white">Online Payment</span>
                      <span className="rounded-full border border-teal-500/30 bg-teal-500/10 px-2 py-0.5 text-[10px] font-bold text-teal-300">
                        Razorpay Gateway
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      Open Razorpay checkout for UPI, QR scan, debit/credit card, or netbanking.
                    </p>
                  </div>
                </button>
              </div>

              {/* Cart Breakdown */}
              <div className="mt-5 space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
                <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-zinc-400">
                  <span>Order Summary</span>
                  <span>
                    {totalPasses} pass{totalPasses === 1 ? "" : "es"} · {totalAdmits} admit{totalAdmits === 1 ? "" : "s"}
                  </span>
                </div>

                {selectedItems.length === 0 ? (
                  <p className="py-3 text-center text-xs text-zinc-400">
                    Add at least one pass from the left to continue.
                  </p>
                ) : (
                  <div className="space-y-1.5 border-t border-zinc-800 pt-2.5 text-xs">
                    {selectedItems.map((tier) => {
                      const q = cart[tier.id] ?? 0;
                      const line = (tier.active_phase?.price ?? 0) * q;
                      return (
                        <div key={tier.id} className="flex items-center justify-between gap-2 text-zinc-300">
                          <span className="truncate">
                            <strong className="text-white">{q} ×</strong> {tier.name}
                          </span>
                          <span className="shrink-0 font-bold tabular-nums text-white">
                            ₹{line.toLocaleString("en-IN")}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="space-y-1.5 border-t border-zinc-800 pt-2.5 text-xs">
                  <div className="flex justify-between text-zinc-400">
                    <span>Passes Subtotal</span>
                    <span className="font-semibold tabular-nums text-white">₹{subtotal.toLocaleString("en-IN")}</span>
                  </div>
                  <div className="flex justify-between text-zinc-400">
                    <span>Gateway / Convenience Fee</span>
                    <span className="font-semibold tabular-nums text-white">
                      {paymentMode === "CASH" ? "₹0 (Cash)" : `₹${convenienceFee.toLocaleString("en-IN")}`}
                    </span>
                  </div>
                  <div className="flex items-baseline justify-between border-t border-zinc-800 pt-2">
                    <span className="text-sm font-extrabold text-white">Total Payable</span>
                    <span className="text-2xl font-black tabular-nums text-amber-400">
                      ₹{totalPayable.toLocaleString("en-IN")}
                    </span>
                  </div>
                </div>
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={!canSubmit}
                className={`mt-5 flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-extrabold transition disabled:cursor-not-allowed disabled:opacity-45 ${
                  paymentMode === "ONLINE"
                    ? "bg-emerald-500 text-zinc-950"
                    : "bg-amber-500 text-zinc-950"
                }`}
              >
                {verifyingOnline ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" />
                    Verifying Gateway Payment...
                  </>
                ) : paymentMode === "ONLINE" ? (
                  <>
                    <CreditCard className="h-4 w-4" />
                    {saving ? "Opening Razorpay Gateway..." : `Pay ₹${totalPayable.toLocaleString("en-IN")} via Razorpay`}
                  </>
                ) : (
                  <>
                    <Wallet className="h-4 w-4" />
                    {saving ? "Issuing Cash Ticket..." : `Record ₹${totalPayable.toLocaleString("en-IN")} Cash & Issue Pass`}
                  </>
                )}
              </button>

              <p className="mt-3 flex items-center justify-center gap-1.5 text-center text-[11px] text-zinc-400">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                {paymentMode === "ONLINE"
                  ? "Ticket is issued automatically once Razorpay confirms payment."
                  : "Booking is logged under your collector ID and emailed instantly."}
              </p>
            </section>
          </aside>
        </form>
      </main>
    </div>
  );
}
