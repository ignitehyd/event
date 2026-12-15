"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Html5Qrcode } from "html5-qrcode";
import { Camera, CheckCircle2, Hash, Minus, Plus, ShieldCheck, Utensils, RotateCcw, Volume2, VolumeX, Zap, RefreshCw } from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { apiFetch } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import { getStaffLandingPath } from "@/lib/staff-navigation";
import { playFeedbackSound } from "@/lib/sound";
import { useWakeLock } from "@/lib/use-wake-lock";

interface FoodTicket {
  ticket_id: string;
  ticket_code: string;
  admits_total: number;
  buyer_name: string;
  booking_ref: string;
  food_claimed: number;
  food_remaining: number;
}

interface StaffEventOption {
  id: string;
  title: string;
  slug: string;
  status: string;
}

export default function FoodScannerPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [eventId, setEventId] = useState<string | null>(null);
  const [events, setEvents] = useState<StaffEventOption[]>([]);
  const [manualCode, setManualCode] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [ticket, setTicket] = useState<FoodTicket | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [scanMethod, setScanMethod] = useState<"QR" | "MANUAL">("MANUAL");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [counter, setCounter] = useState("Main Counter");
  const [validating, setValidating] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [sessionClaimed, setSessionClaimed] = useState(0);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const scanner = useRef<Html5Qrcode | null>(null);
  useWakeLock(cameraActive);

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
        if (!me.roles.some((role) => ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER", "FOOD_STAFF"].includes(role))) {
          router.replace(getStaffLandingPath(me.roles));
          return;
        }
        const eventResult = await apiFetch<{ events: StaffEventOption[] }>("/auth/events", {}, accessToken);
        if (active) {
          setToken(accessToken);
          setRoles(me.roles);
          setEvents(eventResult.events);
          setEventId(eventResult.events[0]?.id ?? null);
          if (eventResult.events.length === 0) {
            setMessage({ ok: false, text: "No event is assigned to this staff account." });
          }
        }
      } catch {
        router.push("/auth/login");
      }
    };
    void load();
    return () => {
      active = false;
      authListener.subscription.unsubscribe();
      if (scanner.current?.isScanning) void scanner.current.stop();
    };
  }, [router]);

  const lookup = async (payload: { qr_token?: string; ticket_code?: string }, method: "QR" | "MANUAL") => {
    if (!token || !eventId || validating) return;
    setMessage(null);
    setTicket(null);
    setValidating(true);
    const startedAt = performance.now();
    try {
      const result = await apiFetch<FoodTicket>(
        "/validation/food/lookup",
        { method: "POST", body: JSON.stringify({ event_id: eventId, ...payload }) },
        token
      );
      setTicket(result);
      setScanMethod(method);
      setQuantity(Math.min(1, result.food_remaining));
      setManualCode(method === "MANUAL" ? result.ticket_code : "");
      setLastLatencyMs(Math.round(performance.now() - startedAt));
    } catch (err) {
      const text = err instanceof Error ? err.message : "Ticket lookup failed.";
      if (soundEnabled) {
        playFeedbackSound(text.toLowerCase().includes("already") ? "already_used" : "invalid");
      }
      setMessage({ ok: false, text });
    } finally {
      setValidating(false);
    }
  };

  const handleKeypadPress = (digit: string) => {
    if (!validating && manualCode.length < 6) setManualCode((value) => value + digit);
  };

  const clearManualCode = () => {
    setManualCode("");
    setTicket(null);
    setMessage(null);
  };

  const toggleCamera = async () => {
    if (cameraActive && scanner.current) {
      await scanner.current.stop();
      setCameraActive(false);
      return;
    }
    const qr = new Html5Qrcode("food-qr-reader");
    scanner.current = qr;
    try {
      await qr.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 240, height: 240 } },
        (decodedText) => {
          void qr.stop();
          setCameraActive(false);
          void lookup({ qr_token: decodedText }, "QR");
        },
        () => {}
      );
      setCameraActive(true);
    } catch {
      setMessage({ ok: false, text: "Camera unavailable. Enter the six-digit ticket code instead." });
    }
  };

  const validate = async () => {
    if (!token || !eventId || !ticket || validating) return;
    setMessage(null);
    setValidating(true);
    const startedAt = performance.now();
    try {
      const result = await apiFetch<{ quantity_claimed: number; food_remaining: number }>(
        "/validation/food/validate",
        {
          method: "POST",
          body: JSON.stringify({
            event_id: eventId,
            ticket_id: ticket.ticket_id,
            quantity,
            method: scanMethod,
            counter,
          }),
        },
        token
      );
      setLastLatencyMs(Math.round(performance.now() - startedAt));
      setSessionClaimed((count) => count + result.quantity_claimed);
      if (soundEnabled) playFeedbackSound("valid");
      if (typeof navigator.vibrate === "function") navigator.vibrate([70, 40, 70]);
      setMessage({ ok: true, text: `Redeemed ${result.quantity_claimed} meal(s). ${result.food_remaining} remain.` });
      setTicket(null);
      setManualCode("");
    } catch (err) {
      const text = err instanceof Error ? err.message : "Food validation failed.";
      if (soundEnabled) {
        playFeedbackSound(text.toLowerCase().includes("already") || text.toLowerCase().includes("eligible") ? "already_used" : "invalid");
      }
      setMessage({ ok: false, text });
    } finally {
      setValidating(false);
    }
  };

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <StaffHeader authenticated={Boolean(token)} roles={roles} />
      <main className="mx-auto w-full max-w-lg flex-1 px-4 py-10">
        <div className="mb-5 flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-orange-400">Staff operations</p>
            <h1 className="mt-1 text-2xl font-black text-white">Food redemption</h1>
            <label className="mt-3 flex items-center gap-2 text-xs font-semibold text-slate-600">
              Event
              <select
                value={eventId ?? ""}
                onChange={(event) => {
                  setEventId(event.target.value);
                  setTicket(null);
                  setManualCode("");
                  setMessage(null);
                }}
                disabled={events.length < 2}
                className="min-h-10 rounded-xl border border-slate-200 bg-white px-3 text-slate-900 disabled:opacity-70"
              >
                {events.map((event) => <option key={event.id} value={event.id}>{event.title}</option>)}
              </select>
            </label>
          </div>
          <Link href="/admin" className="text-xs font-semibold text-zinc-400 hover:text-white">Dashboard</Link>
        </div>

        <section className="rounded-3xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
            <p className="text-xs text-zinc-400">Scan a Master QR or enter its six-digit code.</p>
            <ShieldCheck className="h-5 w-5 text-orange-400" />
          </div>

          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-orange-50 px-3 py-1 font-semibold text-orange-800">
                <Zap aria-hidden="true" className="h-3 w-3" /> Meals served: {sessionClaimed}
              </span>
              <button type="button" onClick={() => setSessionClaimed(0)} className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900">
                <RotateCcw aria-hidden="true" className="h-3 w-3" /> Reset
              </button>
              {lastLatencyMs !== null && <span>{lastLatencyMs} ms</span>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="text-xs font-semibold text-slate-600">
                Counter
                <select value={counter} onChange={(event) => setCounter(event.target.value)} className="ml-2 min-h-10 rounded-xl border border-slate-200 bg-white px-3 text-slate-900">
                  <option>Main Counter</option>
                  <option>North Counter</option>
                  <option>VIP Counter</option>
                </select>
              </label>
              <button type="button" onClick={() => setSoundEnabled((enabled) => !enabled)} className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-xs font-semibold text-slate-700">
                {soundEnabled ? <Volume2 aria-hidden="true" className="h-4 w-4" /> : <VolumeX aria-hidden="true" className="h-4 w-4" />}
                Sound {soundEnabled ? "on" : "off"}
              </button>
            </div>
          </div>

          <button onClick={toggleCamera} disabled={validating || !eventId} className="mb-3 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-orange-400 py-3 text-sm font-extrabold text-zinc-950 disabled:opacity-50">
            <Camera className="h-4 w-4" /> {cameraActive ? "Stop camera" : "Scan QR"}
          </button>
          <div id="food-qr-reader" className={`mb-3 overflow-hidden rounded-xl ${cameraActive ? "block" : "hidden"}`} />

          <div className="flex gap-2">
            <div className="relative flex-1">
              <Hash className="absolute left-3 top-3 h-4 w-4 text-zinc-500" />
              <input
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                maxLength={6}
                inputMode="numeric"
                placeholder="6-digit ticket code"
                aria-label="Six-digit ticket code"
                className="w-full rounded-xl border border-zinc-800 bg-zinc-900 py-2.5 pl-9 pr-3 text-sm tracking-widest text-white"
              />
            </div>
            <button
              onClick={() => void lookup({ ticket_code: manualCode }, "MANUAL")}
              disabled={manualCode.length !== 6 || validating || !eventId}
              className="rounded-xl bg-zinc-800 px-4 text-xs font-bold text-orange-300 disabled:opacity-40"
            >
              {validating ? <RefreshCw aria-hidden="true" className="h-4 w-4 animate-spin" /> : "Lookup"}
            </button>
          </div>

          <div className="mt-3 grid grid-cols-3 gap-2 sm:max-w-sm">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9", "clear", "0", "backspace"].map((key) => (
              <button
                key={key}
                type="button"
                disabled={validating}
                onClick={() => key === "clear"
                  ? clearManualCode()
                  : key === "backspace"
                    ? setManualCode((value) => value.slice(0, -1))
                    : handleKeypadPress(key)}
                className="min-h-11 rounded-xl border border-slate-200 bg-white text-sm font-bold text-slate-800 transition hover:bg-slate-50 disabled:opacity-50"
              >
                {key === "clear" ? "Clear" : key === "backspace" ? "⌫" : key}
              </button>
            ))}
          </div>

          {message && (
            <div role="status" className={`mt-4 rounded-xl border p-3 text-xs font-semibold ${message.ok ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : "border-red-500/30 bg-red-500/10 text-red-300"}`}>
              {message.text}
            </div>
          )}

          {ticket && (
            <div className="mt-5 space-y-4 rounded-2xl border border-orange-500/30 bg-zinc-900/70 p-4">
              <div>
                <div className="text-sm font-bold text-white">{ticket.buyer_name}</div>
                <div className="text-xs text-zinc-400">{ticket.booking_ref} · Code {ticket.ticket_code}</div>
                <div className="mt-2 text-xs text-orange-200">
                  {ticket.food_claimed} of {ticket.admits_total} meals redeemed
                </div>
              </div>
              {ticket.food_remaining > 0 ? (
                <>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 text-xs font-bold text-zinc-200"><Utensils className="h-4 w-4 text-orange-400" />Meals to redeem</span>
                    <div className="flex items-center gap-3">
                      <button onClick={() => setQuantity((value) => Math.max(1, value - 1))} aria-label="Reduce meal quantity" className="rounded-lg border border-zinc-700 p-2 text-white"><Minus className="h-4 w-4" /></button>
                      <span className="w-5 text-center font-bold text-white">{quantity}</span>
                      <button onClick={() => setQuantity((value) => Math.min(ticket.food_remaining, value + 1))} aria-label="Increase meal quantity" className="rounded-lg bg-orange-400 p-2 text-zinc-950"><Plus className="h-4 w-4" /></button>
                    </div>
                  </div>
                  <button onClick={() => void validate()} disabled={validating} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-3 text-sm font-extrabold text-zinc-950 disabled:opacity-50">
                    {validating ? <RefreshCw className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />} {validating ? "Validating..." : "Confirm redemption"}
                  </button>
                </>
              ) : (
                <p className="rounded-xl bg-red-500/10 p-3 text-center text-xs font-bold text-red-300">All meal entitlements have been redeemed.</p>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
