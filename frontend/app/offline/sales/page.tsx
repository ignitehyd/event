"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CheckCircle2, Minus, Plus, Wallet } from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { apiFetch } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import type { EventCatalog, TicketTier } from "@/lib/types";
import { getStaffLandingPath } from "@/lib/staff-navigation";

type Cart = Record<string, number>;

interface StaffEventOption {
  id: string;
  title: string;
  slug: string;
  status: string;
  setup_confirmed: boolean;
}

export default function OfflineSalesPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [event, setEvent] = useState<EventCatalog | null>(null);
  const [availableEvents, setAvailableEvents] = useState<StaffEventOption[]>([]);
  const [cart, setCart] = useState<Cart>({});
  const [buyerName, setBuyerName] = useState("");
  const [buyerEmail, setBuyerEmail] = useState("");
  const [buyerPhone, setBuyerPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ticketUrl, setTicketUrl] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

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
          if (active) setError("No published event is assigned to this staff account.");
          return;
        }
        const catalog = await apiFetch<EventCatalog>(`/events/${encodeURIComponent(eligibleEvents[0].slug)}`);
        if (active) setEvent(catalog);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not load assigned events.");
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
    setTicketUrl(null);
    setEvent(null);
    try {
      const catalog = await apiFetch<EventCatalog>(`/events/${encodeURIComponent(slug)}`);
      setEvent(catalog);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this event.");
    }
  };

  const tiers = useMemo(
    () => event?.categories.flatMap((category) => category.tiers) ?? [],
    [event]
  );
  const selectedItems = useMemo(
    () => tiers.filter((tier) => (cart[tier.id] ?? 0) > 0),
    [cart, tiers]
  );
  const total = selectedItems.reduce(
    (sum, tier) => sum + (tier.active_phase?.price ?? 0) * (cart[tier.id] ?? 0),
    0
  );

  const updateQuantity = (tier: TicketTier, delta: number) => {
    setCart((current) => {
      const quantity = Math.min(tier.max_per_order, Math.max(0, (current[tier.id] ?? 0) + delta));
      const next = { ...current };
      if (quantity === 0) delete next[tier.id];
      else next[tier.id] = quantity;
      return next;
    });
  };

  const createSale = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!token || !event || selectedItems.length === 0) return;
    setError(null);
    setTicketUrl(null);
    setSaving(true);
    try {
      const result = await apiFetch<{ ticket_id: string; guest_token: string }>(
        "/offline/registrations",
        {
          method: "POST",
          body: JSON.stringify({
            event_id: event.id,
            buyer_name: buyerName.trim(),
            buyer_email: buyerEmail.trim(),
            buyer_phone: buyerPhone.trim(),
            items: selectedItems.map((tier) => ({ tier_id: tier.id, quantity: cart[tier.id] })),
          }),
        },
        token
      );
      setTicketUrl(`/tickets/${result.ticket_id}?token=${encodeURIComponent(result.guest_token)}`);
      setCart({});
      setBuyerName("");
      setBuyerEmail("");
      setBuyerPhone("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record cash sale.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <StaffHeader authenticated={Boolean(token)} roles={roles} />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 sm:px-6">
        <div className="mb-6 flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-400">Staff operations</p>
            <h1 className="mt-1 text-2xl font-black text-white sm:text-3xl">Offline cash sale</h1>
            <label className="mt-3 flex items-center gap-2 text-xs font-semibold text-zinc-300">
              Event
              <select
                value={event?.slug ?? ""}
                onChange={(e) => void changeEvent(e.target.value)}
                disabled={availableEvents.length < 2}
                className="min-h-10 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-white disabled:opacity-70"
              >
                {availableEvents.map((item) => <option key={item.id} value={item.slug}>{item.title}</option>)}
              </select>
            </label>
          </div>
          <Link href="/admin" className="text-xs font-semibold text-zinc-400 hover:text-white">Admin dashboard</Link>
        </div>

        <form onSubmit={createSale} className="space-y-6 rounded-3xl border border-zinc-800 bg-zinc-950 p-6">
          {error && <p role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</p>}
          {event && !event.event_setup_confirmed && (
            <p role="status" className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              Sales are paused until a Super Admin confirms this event&apos;s details and pricing.
            </p>
          )}
          <section>
            <h2 className="mb-3 text-sm font-bold text-white">Select passes</h2>
            <div className="space-y-2">
              {tiers.map((tier) => (
                <div key={tier.id} className="flex items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900/60 p-3">
                  <div>
                    <div className="text-sm font-bold text-white">{tier.name}</div>
                    <div className="text-xs text-zinc-400">
                      {tier.admits_count} admit{tier.admits_count === 1 ? "" : "s"} ·{" "}
                      {tier.active_phase ? `₹${tier.active_phase.price.toLocaleString("en-IN")}` : "Unavailable"}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => updateQuantity(tier, -1)}
                      disabled={!cart[tier.id]}
                      aria-label={`Remove one ${tier.name}`}
                      className="rounded-lg border border-zinc-700 p-2 text-zinc-200 disabled:opacity-40"
                    >
                      <Minus className="h-4 w-4" />
                    </button>
                    <span className="w-5 text-center text-sm font-bold text-white">{cart[tier.id] ?? 0}</span>
                    <button
                      type="button"
                      onClick={() => updateQuantity(tier, 1)}
                      disabled={!tier.active_phase || (cart[tier.id] ?? 0) >= tier.max_per_order}
                      aria-label={`Add one ${tier.name}`}
                      className="rounded-lg bg-amber-500 p-2 text-zinc-950 disabled:opacity-40"
                    >
                      <Plus className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="grid gap-4 sm:grid-cols-2">
            <label className="text-xs font-semibold text-zinc-300">
              Buyer name
              <input required minLength={2} maxLength={120} value={buyerName} onChange={(e) => setBuyerName(e.target.value)} className="mt-1 w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2.5 text-sm text-white" />
            </label>
            <label className="text-xs font-semibold text-zinc-300">
              Email for ticket delivery
              <input required type="email" value={buyerEmail} onChange={(e) => setBuyerEmail(e.target.value)} className="mt-1 w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2.5 text-sm text-white" />
            </label>
            <label className="text-xs font-semibold text-zinc-300 sm:col-span-2">
              Mobile number
              <input required type="tel" minLength={10} maxLength={20} value={buyerPhone} onChange={(e) => setBuyerPhone(e.target.value)} className="mt-1 w-full rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2.5 text-sm text-white" />
            </label>
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-800 pt-4">
            <div>
              <div className="text-xs text-zinc-400">Cash total · {selectedItems.reduce((sum, tier) => sum + cart[tier.id], 0)} pass(es)</div>
              <div className="text-xl font-black text-amber-400">₹{total.toLocaleString("en-IN")}</div>
            </div>
            <button type="submit" disabled={saving || !token || !event?.event_setup_confirmed || selectedItems.length === 0} className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-5 py-3 text-sm font-extrabold text-zinc-950 disabled:opacity-50">
              <Wallet className="h-4 w-4" /> {saving ? "Recording..." : "Record cash & issue ticket"}
            </button>
          </div>

          {ticketUrl && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
              <p className="flex items-center gap-2 font-bold"><CheckCircle2 className="h-4 w-4" /> Cash sale recorded and ticket issued.</p>
              <Link href={ticketUrl} className="mt-2 inline-block font-semibold underline">Open the guest ticket pass</Link>
            </div>
          )}
        </form>
      </main>
    </div>
  );
}
