"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Script from "next/script";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Crown,
  Edit3,
  Flame,
  Lock,
  Mail,
  MapPin,
  Minus,
  Music,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Ticket,
  Users,
  X,
  Zap,
} from "lucide-react";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { VerifyPaymentModal } from "@/components/VerifyPaymentModal";
import { apiFetch } from "@/lib/api";
import type { EventCatalog, TicketTier } from "@/lib/types";

declare global {
  interface Window {
    Razorpay: new (options: Record<string, unknown>) => { open: () => void };
  }
}

interface PendingCheckoutOrder {
  fingerprint: string;
  booking_id: string;
  booking_ref: string;
  guest_token: string;
  razorpay_key_id?: string;
  order_id: string;
  amount: number;
  currency: string;
}

function loadRazorpayCheckoutScript(): Promise<void> {
  if (typeof window === "undefined") return Promise.reject(new Error("Browser required."));
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>('script[src="https://checkout.razorpay.com/v1/checkout.js"]');
    if (existing) {
      existing.addEventListener("load", () => (window.Razorpay ? resolve() : reject(new Error("Razorpay checkout failed to initialize."))), { once: true });
      existing.addEventListener("error", () => reject(new Error("Could not load Razorpay checkout.js. Check network or ad-blocker.")), { once: true });
      window.setTimeout(() => {
        if (window.Razorpay) resolve();
      }, 300);
      return;
    }
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => (window.Razorpay ? resolve() : reject(new Error("Razorpay checkout failed to initialize.")));
    script.onerror = () => reject(new Error("Could not load Razorpay checkout.js. Check network or ad-blocker."));
    document.body.appendChild(script);
  });
}

function CountdownTimer({ targetIso }: { targetIso: string }) {
  const [diff, setDiff] = useState({ days: 0, hours: 0, minutes: 0, seconds: 0 });

  useEffect(() => {
    const tick = () => {
      const ms = Math.max(0, new Date(targetIso).getTime() - Date.now());
      setDiff({
        days: Math.floor(ms / (1000 * 60 * 60 * 24)),
        hours: Math.floor((ms / (1000 * 60 * 60)) % 24),
        minutes: Math.floor((ms / (1000 * 60)) % 60),
        seconds: Math.floor((ms / 1000) % 60),
      });
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [targetIso]);

  return (
    <div className="grid grid-cols-4 gap-2 sm:gap-3">
      {[
        { label: "Days", val: diff.days },
        { label: "Hours", val: diff.hours },
        { label: "Mins", val: diff.minutes },
        { label: "Secs", val: diff.seconds },
      ].map((item) => (
        <div
          key={item.label}
          className="rounded-2xl border border-zinc-800/90 bg-zinc-900/80 px-3 py-2.5 text-center backdrop-blur-md"
        >
          <div className="text-xl font-black tabular-nums text-amber-400 sm:text-2xl">
            {String(item.val).padStart(2, "0")}
          </div>
          <div className="text-[10px] font-semibold tracking-widest text-zinc-400 uppercase">
            {item.label}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function HomePage() {
  const router = useRouter();
  const [eventData, setEventData] = useState<EventCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState<"VIP" | "STANDARD">("VIP");
  const [cart, setCart] = useState<Record<string, number>>({});
  const [accessCode, setAccessCode] = useState("");

  // Checkout Modal & Email OTP State
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [buyerName, setBuyerName] = useState("");
  const [buyerPhone, setBuyerPhone] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [resendCooldown, setResendCooldown] = useState(0);
  const [emailVerifiedToken, setEmailVerifiedToken] = useState<string | null>(null);
  const [otpLoading, setOtpLoading] = useState(false);
  const [payLoading, setPayLoading] = useState(false);
  const [verifyingPayment, setVerifyingPayment] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [pendingCheckout, setPendingCheckout] = useState<PendingCheckoutOrder | null>(null);
  const [verifyModalOpen, setVerifyModalOpen] = useState(false);

  const loadCatalog = async (code?: string) => {
    try {
      const q = code ? `?access_code=${encodeURIComponent(code)}` : "";
      const data = await apiFetch<EventCatalog>(`/events/ignite-hyd-nye${q}`);
      setEventData(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load event.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    apiFetch<EventCatalog>("/events/ignite-hyd-nye")
      .then((data) => {
        if (!active) return;
        setEventData(data);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load event.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const t = setTimeout(() => setResendCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [resendCooldown]);

  const allTiers = useMemo(() => {
    if (!eventData) return [];
    return eventData.categories.flatMap((c) =>
      c.tiers.map((t) => ({ ...t, categoryCode: c.code, categoryName: c.name }))
    );
  }, [eventData]);

  const categoryCounts = useMemo(() => {
    const counts = { VIP: 0, STANDARD: 0 };
    for (const tier of allTiers) {
      const q = cart[tier.id] || 0;
      if (tier.categoryCode === "VIP") counts.VIP += q;
      if (tier.categoryCode === "STANDARD") counts.STANDARD += q;
    }
    return counts;
  }, [allTiers, cart]);

  const cartSummary = useMemo(() => {
    let subtotal = 0;
    let totalPasses = 0;
    let totalAdmits = 0;
    const items: { tier: TicketTier & { categoryCode: string }; qty: number; unitPrice: number }[] = [];

    for (const tier of allTiers) {
      const qty = cart[tier.id] || 0;
      if (qty > 0 && tier.active_phase) {
        const unitPrice = tier.active_phase.price;
        subtotal += unitPrice * qty;
        totalPasses += qty;
        totalAdmits += tier.admits_count * qty;
        items.push({ tier, qty, unitPrice });
      }
    }

    let fee = 0;
    if (eventData?.convenience_fee?.enabled && subtotal > 0) {
      fee =
        eventData.convenience_fee.type === "FLAT"
          ? eventData.convenience_fee.value
          : Number(((subtotal * eventData.convenience_fee.value) / 100).toFixed(2));
    }
    return {
      items,
      subtotal: Number(subtotal.toFixed(2)),
      fee,
      total: Number((subtotal + fee).toFixed(2)),
      totalPasses,
      totalAdmits,
    };
  }, [allTiers, cart, eventData]);

  const updateQty = (tier: TicketTier, delta: number) => {
    setCart((prev) => {
      const current = prev[tier.id] || 0;
      const next = Math.max(0, Math.min(tier.max_per_order, current + delta));
      const updated = { ...prev };
      if (next === 0) delete updated[tier.id];
      else updated[tier.id] = next;
      return updated;
    });
  };

  const handleSendOtp = async () => {
    setCheckoutError(null);
    if (!buyerEmail.trim() || !buyerEmail.includes("@")) {
      setCheckoutError("Please enter a valid email address.");
      return;
    }
    setOtpLoading(true);
    try {
      await apiFetch("/otp/send", {
        method: "POST",
        body: JSON.stringify({ email: buyerEmail.trim() }),
      });
      setOtpSent(true);
      setResendCooldown(30);
      setEmailVerifiedToken(null);
    } catch (err) {
      setCheckoutError(err instanceof Error ? err.message : "Failed to send OTP.");
    } finally {
      setOtpLoading(false);
    }
  };

  const handleVerifyOtp = async () => {
    setCheckoutError(null);
    if (otpCode.trim().length !== 6) {
      setCheckoutError("Enter the 6-digit OTP sent to your email.");
      return;
    }
    setOtpLoading(true);
    try {
      const res = await apiFetch<{ verified: boolean; email_verification_token: string }>("/otp/verify", {
        method: "POST",
        body: JSON.stringify({ email: buyerEmail.trim(), otp: otpCode.trim() }),
      });
      setEmailVerifiedToken(res.email_verification_token);
    } catch (err) {
      setCheckoutError(err instanceof Error ? err.message : "Invalid OTP.");
    } finally {
      setOtpLoading(false);
    }
  };

  const handleEditEmail = () => {
    setEmailVerifiedToken(null);
    setOtpSent(false);
    setOtpCode("");
    setResendCooldown(0);
    setCheckoutError(null);
    setPendingCheckout(null);
  };

  const handleProceedToPay = async () => {
    setCheckoutError(null);
    if (!buyerName.trim() || buyerPhone.replace(/\D/g, "").length < 10) {
      setCheckoutError("Please enter your full name and valid 10-digit mobile number.");
      return;
    }
    if (!emailVerifiedToken) {
      setCheckoutError("Please verify your email via OTP before making payment.");
      return;
    }
    if (!eventData) return;

    setPayLoading(true);
    try {
      await loadRazorpayCheckoutScript();
      const fingerprint = JSON.stringify({
        event_id: eventData.id,
        buyer_name: buyerName.trim(),
        buyer_email: buyerEmail.trim().toLowerCase(),
        buyer_phone: buyerPhone.trim(),
        access_code: accessCode.trim(),
        items: cartSummary.items.map((i) => ({ tier_id: i.tier.id, quantity: i.qty })),
      });

      let bookingId: string;
      let bookingRef: string;
      let guestToken: string;
      let orderId: string;
      let amount: number;
      let currency: string;
      let razorpayKeyId: string | undefined;

      if (pendingCheckout && pendingCheckout.fingerprint === fingerprint) {
        bookingId = pendingCheckout.booking_id;
        bookingRef = pendingCheckout.booking_ref;
        guestToken = pendingCheckout.guest_token;
        orderId = pendingCheckout.order_id;
        amount = pendingCheckout.amount;
        currency = pendingCheckout.currency;
        razorpayKeyId = pendingCheckout.razorpay_key_id;
      } else {
        const booking = await apiFetch<{
          booking_id: string;
          booking_ref: string;
          guest_token: string;
          total_amount: number;
        }>("/bookings", {
          method: "POST",
          body: JSON.stringify({
            event_id: eventData.id,
            buyer_name: buyerName.trim(),
            buyer_email: buyerEmail.trim(),
            buyer_phone: buyerPhone.trim(),
            email_verification_token: emailVerifiedToken,
            early_bird_access_code: accessCode.trim() || null,
            items: cartSummary.items.map((i) => ({ tier_id: i.tier.id, quantity: i.qty })),
          }),
        });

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
          router.push(`/tickets/${order.ticket_id}?token=${encodeURIComponent(booking.guest_token)}`);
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

        setPendingCheckout({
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
        description: `New Year's Eve Passes (${bookingRef})`,
        order_id: orderId,
        prefill: {
          name: buyerName.trim(),
          email: buyerEmail.trim(),
          contact: buyerPhone.trim(),
        },
        theme: { color: "#f59e0b" },
        modal: {
          ondismiss: () => setPayLoading(false),
        },
        handler: async (response: {
          razorpay_order_id: string;
          razorpay_payment_id: string;
          razorpay_signature: string;
        }) => {
          setVerifyingPayment(true);
          try {
            const verified = await apiFetch<{ ticket_id: string; guest_token: string }>("/payments/verify", {
              method: "POST",
              body: JSON.stringify({
                booking_id: bookingId,
                guest_token: guestToken,
                razorpay_order_id: response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature: response.razorpay_signature,
              }),
            });
            setPendingCheckout(null);
            router.push(`/tickets/${verified.ticket_id}?token=${encodeURIComponent(verified.guest_token)}`);
          } catch (err) {
            setVerifyingPayment(false);
            setPayLoading(false);
            setCheckoutError(err instanceof Error ? err.message : "Payment verification failed.");
          }
        },
      });
      rzp.open();
    } catch (err) {
      setCheckoutError(err instanceof Error ? err.message : "Checkout failed.");
      setPayLoading(false);
    }
  };

  const currentCategory = eventData?.categories.find((c) => c.code === activeCategory);
  const requiresAccessCode =
    Boolean(eventData?.early_bird_global?.require_access_code) ||
    Boolean(eventData?.categories.some((c) => c.tiers.some((t) => t.phases.some((p) => p.requires_access_code))));
  const onlineBookingOpen = Boolean(eventData?.event_setup_confirmed && eventData?.allow_online);

  return (
    <div className="flex min-h-screen flex-col bg-[#050507]">
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="afterInteractive" />
      <SiteHeader />

      {/* HERO SECTION */}
      <section className="relative overflow-hidden border-b border-zinc-900">
        <div className="pointer-events-none absolute inset-0">
          <motion.div
            animate={{ scale: [1, 1.15, 1], opacity: [0.22, 0.35, 0.22] }}
            transition={{ duration: 8, repeat: Infinity, ease: "easeInOut" }}
            className="absolute -top-40 left-1/2 h-[480px] w-[480px] -translate-x-1/2 rounded-full bg-amber-500/20 blur-[120px]"
          />
          <motion.div
            animate={{ scale: [1.1, 0.95, 1.1], opacity: [0.15, 0.28, 0.15] }}
            transition={{ duration: 10, repeat: Infinity, ease: "easeInOut" }}
            className="absolute bottom-0 right-0 h-[360px] w-[360px] rounded-full bg-teal-500/15 blur-[110px]"
          />
        </div>

        <div className="relative mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:items-center lg:py-20">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6 }}
            className="space-y-6 lg:col-span-7"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3.5 py-1.5 text-xs font-bold tracking-wider text-amber-300 uppercase">
              <Zap className="h-3.5 w-3.5" />
              Dec 31st • Hyderabad&apos;s Flagship NYE
            </div>

            <h1 className="text-4xl font-black tracking-tight text-white sm:text-6xl">
              IGNITE.HYD{" "}
              <span className="bg-gradient-to-r from-amber-400 via-orange-400 to-amber-200 bg-clip-text text-transparent">
                2027
              </span>
            </h1>

            <p className="max-w-xl text-base leading-relaxed text-zinc-300 sm:text-lg">
              {eventData?.description ||
                "Ring in the New Year with electrifying live DJ sets, immersive stage production, curated VIP lounges, and midnight pyrotechnics."}
            </p>

            <div className="flex flex-wrap gap-3 text-xs text-zinc-300 sm:text-sm">
              <div className="flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/70 px-3.5 py-2">
                <Calendar className="h-4 w-4 text-amber-400" />
                31 Dec • 7:00 PM Onwards
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/70 px-3.5 py-2">
                <MapPin className="h-4 w-4 text-teal-400" />
                {eventData?.venue || "Hyderabad Grand Arena, HITEC City"}
              </div>
              <div className="flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/70 px-3.5 py-2">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                Instant 1-QR Pass • No Signup
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <a
                href="#tickets"
                className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-amber-500 to-orange-500 px-7 py-3.5 text-sm font-extrabold text-zinc-950 shadow-xl shadow-amber-500/25 transition hover:brightness-110 active:scale-95"
              >
                Book Passes Now
                <ArrowRight className="h-4 w-4" />
              </a>
              <button
                type="button"
                suppressHydrationWarning
                onClick={() => setVerifyModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-2xl border border-amber-500/40 bg-zinc-900/90 px-5 py-3.5 text-sm font-bold text-amber-300 shadow-lg transition hover:border-amber-400 hover:bg-zinc-800 active:scale-95"
              >
                <ShieldCheck className="h-4 w-4 text-amber-400" />
                Verify Payment &amp; Download Ticket
              </button>
              <span className="text-xs font-medium text-zinc-400">
                Early Bird pricing live • Limited quota
              </span>
            </div>

            <div className="max-w-md pt-2">
              <CountdownTimer targetIso={eventData?.start_time || "2026-12-31T19:00:00+05:30"} />
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.92 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.7, delay: 0.1 }}
            className="lg:col-span-5"
          >
            <div className="relative overflow-hidden rounded-3xl border border-amber-500/25 bg-black p-6 shadow-2xl shadow-amber-500/10">
              <img
                src="/images/ignite-hyd-logo.jpg"
                alt="IGNITE.HYD — Enhance The Extraordinary"
                className="mx-auto aspect-square w-full max-w-[320px] rounded-2xl object-contain"
              />
              <div className="mt-4 flex items-center justify-between border-t border-zinc-900 pt-4 text-xs">
                <span className="font-semibold text-zinc-400">Doors Open 7:00 PM</span>
                <span className="font-bold text-amber-400">Dec 31st • HITEC City</span>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* EVENT HIGHLIGHTS */}
      <section id="experience" className="border-b border-zinc-900 bg-zinc-950/60">
        <div className="mx-auto grid max-w-6xl gap-4 px-4 py-8 sm:grid-cols-3 sm:px-6">
          {[
            {
              icon: Music,
              title: "Headliner DJs & Live Visuals",
              desc: "Concert-grade sound, LED stage production, and non-stop New Year beats.",
            },
            {
              icon: Crown,
              title: "VIP & Main Arena Zones",
              desc: "Elevated VIP hospitality lounges or high-energy main festival floor.",
            },
            {
              icon: Flame,
              title: "Midnight Countdown Show",
              desc: "Pyrotechnics, confetti drop, and 1-Master-QR express gate entry.",
            },
          ].map((item, i) => (
            <motion.div
              key={item.title}
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.4, delay: i * 0.08 }}
              className="flex items-start gap-3.5 rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-4"
            >
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-500/10 text-amber-400">
                <item.icon className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">{item.title}</h3>
                <p className="mt-0.5 text-xs leading-relaxed text-zinc-400">{item.desc}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* TICKET BOOKING SECTION (BOOKMYSHOW STYLE) */}
      <main
        id="tickets"
        className={`mx-auto w-full max-w-6xl flex-1 px-4 py-12 sm:px-6 ${
          cartSummary.totalPasses > 0 ? "pb-28" : ""
        }`}
      >
        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-2xl font-extrabold text-white sm:text-3xl">Select Your Passes</h2>
            <p className="mt-1 text-sm text-zinc-400">
              Use <span className="font-semibold text-amber-400">+ / -</span> to add Single, Couple, or Group of 5 passes. One Master QR covers your entire booking.
            </p>
          </div>

          {/* VIP / STANDARD TOGGLE WITH LIVE CART BADGES */}
          <div className="inline-flex rounded-2xl border border-zinc-800 bg-zinc-900/80 p-1">
            {(["VIP", "STANDARD"] as const).map((cat) => (
              <button
                key={cat}
                suppressHydrationWarning
                onClick={() => setActiveCategory(cat)}
                className={`relative flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-bold transition ${
                  activeCategory === cat ? "text-zinc-950" : "text-zinc-400 hover:text-white"
                }`}
              >
                {activeCategory === cat && (
                  <motion.span
                    layoutId="activeCategoryPill"
                    className="absolute inset-0 rounded-xl bg-gradient-to-r from-amber-400 to-orange-500"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }}
                  />
                )}
                <span className="relative z-10 flex items-center gap-1.5">
                  {cat === "VIP" ? <Crown className="h-4 w-4" /> : <Users className="h-4 w-4" />}
                  {cat === "VIP" ? "VIP Experience" : "Standard Arena"}
                  {categoryCounts[cat] > 0 && (
                    <span
                      className={`ml-1 rounded-full px-1.5 py-0.5 text-[10px] font-black ${
                        activeCategory === cat ? "bg-zinc-950 text-amber-400" : "bg-amber-500 text-zinc-950"
                      }`}
                    >
                      {categoryCounts[cat]}
                    </span>
                  )}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Optional Early Bird Access Code */}
        {requiresAccessCode && (
          <div className="mb-6 flex flex-wrap items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/5 p-4">
            <Lock className="h-4 w-4 text-amber-400" />
            <span className="text-xs font-medium text-amber-200">Have an Early Bird Access Code?</span>
            <input
              type="text"
              value={accessCode}
              onChange={(e) => setAccessCode(e.target.value)}
              placeholder="Enter code"
              className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs text-white outline-none focus:border-amber-400"
            />
            <button
              onClick={() => loadCatalog(accessCode)}
              className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-bold text-zinc-950 hover:bg-amber-400"
            >
              Apply
            </button>
          </div>
        )}

        {loading && (
          <div className="grid gap-6 md:grid-cols-3">
            {[1, 2, 3].map((n) => (
              <div key={n} className="h-64 animate-pulse rounded-3xl border border-zinc-800 bg-zinc-900/50" />
            ))}
          </div>
        )}

        {error && (
          <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-6 text-sm text-red-300">
            {error}
          </div>
        )}

        {!loading && eventData && !onlineBookingOpen && (
          <div className="mb-6 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
            {!eventData.event_setup_confirmed
              ? "Ticket sales are currently paused pending organizer confirmation."
              : "Online ticket sales are currently disabled for this event."}
          </div>
        )}

        {!loading && currentCategory && (
          <div className="space-y-6">
            {/* Category Perks */}
            <div className="flex flex-wrap gap-2">
              {currentCategory.perks.map((perk) => (
                <span
                  key={perk}
                  className="inline-flex items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900/70 px-3 py-1 text-xs text-zinc-300"
                >
                  <Sparkles className="h-3 w-3 text-amber-400" />
                  {perk}
                </span>
              ))}
            </div>

            {/* Tier Cards */}
            <div className="grid gap-6 md:grid-cols-3">
              {currentCategory.tiers.map((tier, idx) => {
                const qty = cart[tier.id] || 0;
                const phase = tier.active_phase;
                const isEarlyBird = phase?.phase_type === "EARLY_BIRD";

                return (
                  <motion.div
                    key={tier.id}
                    initial={{ opacity: 0, y: 18 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.35, delay: idx * 0.06 }}
                    className={`relative flex flex-col justify-between rounded-3xl border p-6 transition ${
                      qty > 0
                        ? "border-amber-500/70 bg-zinc-900/90 shadow-xl shadow-amber-500/10"
                        : "border-zinc-800 bg-zinc-900/50 hover:border-zinc-700"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded-full bg-zinc-800 px-2.5 py-1 text-[11px] font-bold text-zinc-300">
                          Admits {tier.admits_count} {tier.admits_count === 1 ? "Guest" : "Guests"}
                        </span>
                        {phase && (
                          <span
                            className={`rounded-full px-2.5 py-1 text-[10px] font-extrabold tracking-wider uppercase ${
                              isEarlyBird
                                ? "border border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                                : "bg-zinc-800 text-zinc-300"
                            }`}
                          >
                            {isEarlyBird ? "Early Bird" : "Fixed Price"}
                          </span>
                        )}
                      </div>

                      <h3 className="mt-4 text-xl font-extrabold text-white">{tier.name}</h3>
                      <p className="mt-1 text-xs text-zinc-400">{tier.description}</p>
                    </div>

                    <div className="mt-6 flex items-end justify-between border-t border-zinc-800/80 pt-5">
                      <div>
                        <div className="text-2xl font-black text-white">
                          {phase ? `₹${phase.price.toLocaleString("en-IN")}` : "Unavailable"}
                        </div>
                        {phase?.quota_limit && (
                          <div className="text-[11px] text-amber-400">
                            {Math.max(0, phase.quota_limit - phase.sold_count)} left in phase
                          </div>
                        )}
                      </div>

                      {/* + / - Stepper */}
                      {phase && (
                        <div className="flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-950 p-1">
                          <button
                            onClick={() => updateQty(tier, -1)}
                            disabled={qty === 0}
                            aria-label={`Decrease ${tier.name}`}
                            className="flex h-8 w-8 items-center justify-center rounded-lg text-zinc-300 transition hover:bg-zinc-800 disabled:opacity-30"
                          >
                            <Minus className="h-4 w-4" />
                          </button>
                          <span className="w-6 text-center text-sm font-bold tabular-nums text-white">
                            {qty}
                          </span>
                          <button
                            onClick={() => updateQty(tier, 1)}
                            disabled={qty >= tier.max_per_order}
                            aria-label={`Increase ${tier.name}`}
                            className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-500 text-zinc-950 transition hover:bg-amber-400 disabled:opacity-30"
                          >
                            <Plus className="h-4 w-4" />
                          </button>
                        </div>
                      )}
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </div>
        )}
      </main>

      {/* STICKY BOOKMYSHOW-STYLE BOTTOM CART BAR */}
      <AnimatePresence>
        {cartSummary.totalPasses > 0 && onlineBookingOpen && (
          <motion.div
            initial={{ y: 100, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 100, opacity: 0 }}
            className="fixed bottom-4 left-1/2 z-30 w-[94%] max-w-4xl -translate-x-1/2 rounded-2xl border border-amber-500/40 bg-zinc-900/95 p-4 shadow-2xl shadow-black/90 backdrop-blur-xl"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2 text-sm font-bold text-white">
                  <Ticket className="h-4 w-4 text-amber-400" />
                  {cartSummary.totalPasses} Pass(es) • {cartSummary.totalAdmits} Total Admits (1 Master QR)
                </div>
                <div className="text-xs text-zinc-400">
                  Subtotal ₹{cartSummary.subtotal.toLocaleString("en-IN")} + Fee ₹{cartSummary.fee.toLocaleString("en-IN")} ={" "}
                  <span className="font-bold text-amber-400">₹{cartSummary.total.toLocaleString("en-IN")}</span>
                </div>
              </div>

              <button
                onClick={() => setCheckoutOpen(true)}
                className="rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 px-6 py-3 text-sm font-extrabold text-zinc-950 shadow-lg shadow-amber-500/20 transition hover:brightness-110 active:scale-95"
              >
                Proceed to Verify &amp; Pay →
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* GUEST CHECKOUT MODAL WITH PRE-PAYMENT EMAIL OTP & EDIT EMAIL */}
      <AnimatePresence>
        {checkoutOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/80 p-4 backdrop-blur-sm"
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              initial={{ scale: 0.94, y: 20 }}
              animate={{ scale: 1, y: 0 }}
              exit={{ scale: 0.94, y: 20 }}
              className="relative my-auto w-full max-w-lg rounded-3xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl"
            >
              <button
                onClick={() => !verifyingPayment && setCheckoutOpen(false)}
                className="absolute right-4 top-4 rounded-full p-2 text-zinc-400 hover:bg-zinc-900 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>

              <h3 className="text-xl font-extrabold text-white">Guest Checkout</h3>
              <p className="mt-1 text-xs text-zinc-400">
                No account needed. Verify your email via OTP so your Master QR Pass arrives without typos.
              </p>

              {verifyingPayment ? (
                <div className="py-12 text-center">
                  <RefreshCw className="mx-auto h-10 w-10 animate-spin text-amber-400" />
                  <p className="mt-4 text-sm font-bold text-white">Verifying Payment &amp; Issuing Master QR...</p>
                  <p className="mt-1 text-xs text-zinc-400">Please do not close this window.</p>
                </div>
              ) : (
                <div className="mt-5 space-y-4">
                  {/* Itemized Cart Preview */}
                  <div className="rounded-2xl border border-zinc-800/80 bg-zinc-900/40 p-3.5 text-xs">
                    <div className="mb-1.5 text-[10px] font-bold tracking-wider text-zinc-400 uppercase">
                      Selected Passes
                    </div>
                    <div className="space-y-1">
                      {cartSummary.items.map((item) => (
                        <div key={item.tier.id} className="flex justify-between text-zinc-200">
                          <span>
                            {item.qty} × {item.tier.name}
                          </span>
                          <span className="font-semibold">
                            ₹{(item.unitPrice * item.qty).toLocaleString("en-IN")}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-zinc-300">Full Name</label>
                    <input
                      type="text"
                      value={buyerName}
                      onChange={(e) => setBuyerName(e.target.value)}
                      placeholder="Enter your full name"
                      className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white outline-none focus:border-amber-500"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-zinc-300">Mobile Number</label>
                    <input
                      type="tel"
                      value={buyerPhone}
                      onChange={(e) => setBuyerPhone(e.target.value)}
                      placeholder="10-digit WhatsApp / Mobile number"
                      className="w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white outline-none focus:border-amber-500"
                    />
                  </div>

                  {/* Email + OTP + Edit Email */}
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-semibold text-zinc-300">Email Address (for QR Ticket)</label>
                      {(otpSent || emailVerifiedToken) && (
                        <button
                          type="button"
                          onClick={handleEditEmail}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-amber-400 hover:underline"
                        >
                          <Edit3 className="h-3 w-3" /> Edit Email
                        </button>
                      )}
                    </div>

                    <div className="flex gap-2">
                      <input
                        type="email"
                        value={buyerEmail}
                        disabled={otpSent || Boolean(emailVerifiedToken)}
                        onChange={(e) => setBuyerEmail(e.target.value)}
                        placeholder="you@example.com"
                        className="flex-1 rounded-xl border border-zinc-800 bg-zinc-900 px-3.5 py-2.5 text-sm text-white outline-none focus:border-amber-500 disabled:opacity-60"
                      />
                      {!emailVerifiedToken && !otpSent && (
                        <button
                          type="button"
                          onClick={handleSendOtp}
                          disabled={otpLoading}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-800 px-4 py-2.5 text-xs font-bold text-amber-400 hover:bg-zinc-700 disabled:opacity-50"
                        >
                          <Mail className="h-3.5 w-3.5" />
                          {otpLoading ? "Sending..." : "Send OTP"}
                        </button>
                      )}
                    </div>

                    {otpSent && !emailVerifiedToken && (
                      <div className="mt-3 space-y-2">
                        <div className="flex gap-2">
                          <input
                            type="text"
                            autoFocus
                            maxLength={6}
                            value={otpCode}
                            onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                            onKeyDown={(e) => e.key === "Enter" && handleVerifyOtp()}
                            placeholder="Enter 6-digit OTP"
                            className="flex-1 rounded-xl border border-amber-500/40 bg-zinc-900 px-3.5 py-2.5 text-sm tracking-widest text-white outline-none focus:border-amber-400"
                          />
                          <button
                            type="button"
                            onClick={handleVerifyOtp}
                            disabled={otpLoading}
                            className="rounded-xl bg-amber-500 px-4 py-2.5 text-xs font-bold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
                          >
                            {otpLoading ? "Verifying..." : "Verify OTP"}
                          </button>
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-zinc-400">
                          <span>Check Inbox or Spam for your 6-digit code.</span>
                          <button
                            type="button"
                            disabled={resendCooldown > 0 || otpLoading}
                            onClick={handleSendOtp}
                            className="font-semibold text-amber-400 hover:underline disabled:text-zinc-600 disabled:no-underline"
                          >
                            {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend OTP"}
                          </button>
                        </div>
                      </div>
                    )}

                    {emailVerifiedToken && (
                      <div className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-400">
                        <CheckCircle2 className="h-4 w-4" />
                        Email verified! Ready for payment.
                      </div>
                    )}
                  </div>

                  {checkoutError && (
                    <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
                      {checkoutError}
                    </div>
                  )}

                  <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-4 text-xs">
                    <div className="flex justify-between text-zinc-400">
                      <span>Passes ({cartSummary.totalAdmits} Admits)</span>
                      <span>₹{cartSummary.subtotal.toLocaleString("en-IN")}</span>
                    </div>
                    <div className="mt-1 flex justify-between text-zinc-400">
                      <span>Convenience Fee</span>
                      <span>₹{cartSummary.fee.toLocaleString("en-IN")}</span>
                    </div>
                    <div className="mt-2 flex justify-between border-t border-zinc-800 pt-2 text-sm font-extrabold text-white">
                      <span>Total Payable</span>
                      <span className="text-amber-400">₹{cartSummary.total.toLocaleString("en-IN")}</span>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={handleProceedToPay}
                    disabled={!emailVerifiedToken || payLoading}
                    className="w-full rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 py-3.5 text-sm font-extrabold text-zinc-950 shadow-lg shadow-amber-500/20 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {payLoading ? "Opening Razorpay..." : `Pay ₹${cartSummary.total.toLocaleString("en-IN")} via Razorpay`}
                  </button>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <VerifyPaymentModal isOpen={verifyModalOpen} onClose={() => setVerifyModalOpen(false)} />

      <SiteFooter />
    </div>
  );
}
