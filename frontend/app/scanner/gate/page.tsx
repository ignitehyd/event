"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Html5Qrcode } from "html5-qrcode";
import { Camera, CheckCircle2, Hash, Minus, Plus, ShieldCheck, Users, RotateCcw, Volume2, VolumeX, Zap, RefreshCw } from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { supabase } from "@/lib/supabase";
import { apiFetch } from "@/lib/api";
import { getStaffLandingPath } from "@/lib/staff-navigation";
import { playFeedbackSound } from "@/lib/sound";
import { useWakeLock } from "@/lib/use-wake-lock";

interface StaffEventOption {
  id: string;
  title: string;
  slug: string;
  status: string;
}

interface LookedUpTicket {
  ticket_id: string;
  ticket_code: string;
  status: string;
  admits_total: number;
  admits_used: number;
  admits_remaining: number;
  buyer_name: string;
  buyer_phone: string;
  booking_ref: string;
  items: { quantity: number; tier_name: string; admits_count: number; category_code: string }[];
}

export default function GateScannerPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [roles, setRoles] = useState<string[]>([]);
  const [events, setEvents] = useState<StaffEventOption[]>([]);
  const [eventId, setEventId] = useState<string | null>(null);
  const [manualCode, setManualCode] = useState("");
  const [cameraActive, setCameraActive] = useState(false);
  const [ticket, setTicket] = useState<LookedUpTicket | null>(null);
  const [headcount, setHeadcount] = useState(1);
  const [scanMethod, setScanMethod] = useState<"QR" | "MANUAL">("MANUAL");
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [gateLocation, setGateLocation] = useState("Main Gate");
  const [validating, setValidating] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [sessionAdmitted, setSessionAdmitted] = useState(0);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const scannerRef = useRef<Html5Qrcode | null>(null);
  useWakeLock(cameraActive);

  useEffect(() => {
    let active = true;
    const { data: authListener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (active && session?.access_token) {
        setToken(session.access_token);
      }
    });
    supabase.auth.getSession().then(async ({ data }) => {
      const accessToken = data.session?.access_token;
      if (!accessToken) {
        router.push("/auth/login");
        return;
      }
      try {
        const me = await apiFetch<{ roles: string[] }>("/auth/me", {}, accessToken);
        if (!me.roles.some((role) => ["SUPER_ADMIN", "ADMIN", "EVENT_MANAGER", "GATE_STAFF"].includes(role))) {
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
            setMessage({ type: "err", text: "No event is assigned to this staff account." });
          }
        }
      } catch {
        router.replace("/auth/login");
      }
    });
    return () => {
      active = false;
      authListener.subscription.unsubscribe();
    };
  }, [router]);

  useEffect(() => () => {
    if (scannerRef.current?.isScanning) {
      scannerRef.current.stop().catch(() => {});
    }
  }, []);

  const lookupTicket = async (payload: { qr_token?: string; ticket_code?: string }, method: "QR" | "MANUAL") => {
    if (!token || !eventId || validating) return;
    setMessage(null);
    setTicket(null);
    setValidating(true);
    const startedAt = performance.now();
    try {
      const res = await apiFetch<LookedUpTicket>(
        "/validation/gate/lookup",
        {
          method: "POST",
          body: JSON.stringify({ event_id: eventId, ...payload }),
        },
        token
      );
      setTicket(res);
      setScanMethod(method);
      setHeadcount(Math.max(1, res.admits_remaining));
      setLastLatencyMs(Math.round(performance.now() - startedAt));
    } catch (err) {
      const text = err instanceof Error ? err.message : "Lookup failed.";
      if (soundEnabled) {
        playFeedbackSound(text.toLowerCase().includes("already") ? "already_used" : "invalid");
      }
      setMessage({ type: "err", text });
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
    if (cameraActive && scannerRef.current) {
      await scannerRef.current.stop().catch(() => {});
      setCameraActive(false);
      return;
    }
    const qr = new Html5Qrcode("gate-qr-reader");
    scannerRef.current = qr;
    try {
      await qr.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 240, height: 240 } },
        (decodedText) => {
          qr.stop().catch(() => {});
          setCameraActive(false);
          lookupTicket({ qr_token: decodedText }, "QR");
        },
        () => {}
      );
      setCameraActive(true);
    } catch {
      setMessage({ type: "err", text: "Camera access denied or unavailable. Use 6-digit manual code below." });
    }
  };

  const handleConfirmEntry = async () => {
    if (!token || !eventId || !ticket || validating) return;
    setMessage(null);
    setValidating(true);
    const startedAt = performance.now();
    try {
      const res = await apiFetch<{
        validated: boolean;
        headcount_entered: number;
        admits_remaining: number;
        status: string;
      }>(
        "/validation/gate/validate",
        {
          method: "POST",
          body: JSON.stringify({
            event_id: eventId,
            ticket_id: ticket.ticket_id,
            headcount_entered: headcount,
            method: scanMethod,
            gate_location: gateLocation,
          }),
        },
        token
      );
      setLastLatencyMs(Math.round(performance.now() - startedAt));
      setSessionAdmitted((count) => count + res.headcount_entered);
      if (soundEnabled) playFeedbackSound("valid");
      if (typeof navigator.vibrate === "function") navigator.vibrate([70, 40, 70]);
      setMessage({
        type: "ok",
        text: `Admitted ${res.headcount_entered} guest(s)! Remaining admits on pass: ${res.admits_remaining}.`,
      });
      setTicket(null);
      setManualCode("");
    } catch (err) {
      const text = err instanceof Error ? err.message : "Validation failed.";
      if (soundEnabled) {
        playFeedbackSound(text.toLowerCase().includes("already") ? "already_used" : "invalid");
      }
      setMessage({ type: "err", text });
    } finally {
      setValidating(false);
    }
  };

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <StaffHeader authenticated={Boolean(token)} roles={roles} />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10">
        <div className="rounded-3xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-xl font-black text-white">Gate Scanner</h1>
              <p className="text-xs text-zinc-400">Scan Master QR or enter 6-digit code</p>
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
              <div className="mt-3 flex items-center gap-3 text-xs text-zinc-300">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-3 py-1 font-semibold text-emerald-700">
                  <Zap aria-hidden="true" className="h-3 w-3" /> Admitted: {sessionAdmitted}
                </span>
                <button type="button" onClick={() => setSessionAdmitted(0)} className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900">
                  <RotateCcw aria-hidden="true" className="h-3 w-3" /> Reset
                </button>
                {lastLatencyMs !== null && <span className="text-slate-500">{lastLatencyMs} ms</span>}
              </div>
            </div>
            <ShieldCheck className="h-6 w-6 text-teal-400" />
          </div>

          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <label className="text-xs font-semibold text-slate-600">
              Gate location
              <select value={gateLocation} onChange={(event) => setGateLocation(event.target.value)} className="ml-2 min-h-10 rounded-xl border border-slate-200 bg-white px-3 text-slate-900">
                <option>Main Gate</option>
                <option>East Gate</option>
                <option>VIP Gate</option>
              </select>
            </label>
            <button type="button" onClick={() => setSoundEnabled((enabled) => !enabled)} className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-xs font-semibold text-slate-700">
              {soundEnabled ? <Volume2 aria-hidden="true" className="h-4 w-4" /> : <VolumeX aria-hidden="true" className="h-4 w-4" />}
              Sound {soundEnabled ? "on" : "off"}
            </button>
          </div>

          <button
            onClick={toggleCamera}
            disabled={validating || !eventId}
            className="mb-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-teal-500 py-3 text-sm font-extrabold text-zinc-950 transition hover:bg-teal-400"
          >
            <Camera className="h-4 w-4" />
            {cameraActive ? "Stop Camera" : "Scan QR with Camera"}
          </button>

          <div id="gate-qr-reader" className={`mb-4 overflow-hidden rounded-2xl ${cameraActive ? "block" : "hidden"}`} />

          {/* Manual 6-digit Code Fallback */}
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Hash className="absolute left-3 top-3 h-4 w-4 text-zinc-500" />
              <input
                type="text"
                maxLength={6}
                inputMode="numeric"
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value.replace(/\D/g, ""))}
                placeholder="6-digit code"
                className="w-full rounded-xl border border-zinc-800 bg-zinc-900 py-2.5 pl-9 pr-3 text-sm tracking-widest text-white outline-none focus:border-amber-500"
              />
            </div>
            <button
              onClick={() => void lookupTicket({ ticket_code: manualCode }, "MANUAL")}
              disabled={manualCode.length !== 6 || validating || !eventId}
              className="rounded-xl bg-zinc-800 px-5 py-2.5 text-xs font-bold text-amber-400 hover:bg-zinc-700 disabled:opacity-40"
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
            <div
              className={`mt-4 rounded-xl border p-3.5 text-xs font-semibold ${
                message.type === "ok"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-red-500/30 bg-red-500/10 text-red-300"
              }`}
            >
              {message.text}
            </div>
          )}

          {/* Group Headcount Selection Card */}
          {ticket && (
            <div className="mt-6 space-y-4 rounded-2xl border border-amber-500/40 bg-zinc-900/70 p-5">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-sm font-extrabold text-white">{ticket.buyer_name}</div>
                  <div className="text-xs text-zinc-400">
                    {ticket.booking_ref} • Code {ticket.ticket_code}
                  </div>
                </div>
                <span className="rounded-full bg-amber-500/15 px-3 py-1 text-xs font-bold text-amber-300">
                  {ticket.admits_remaining} / {ticket.admits_total} Left
                </span>
              </div>

              <div className="space-y-1 text-xs text-zinc-300">
                {ticket.items.map((item, i) => (
                  <div key={i}>
                    {item.quantity} × {item.tier_name} ({item.category_code})
                  </div>
                ))}
              </div>

              {ticket.admits_remaining > 0 ? (
                <div className="border-t border-zinc-800 pt-4">
                  <label className="mb-2 flex items-center gap-1.5 text-xs font-bold text-zinc-200">
                    <Users className="h-4 w-4 text-amber-400" />
                    Select No. of People Entering Now
                  </label>
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-950 p-1.5">
                      <button
                        onClick={() => setHeadcount((h) => Math.max(1, h - 1))}
                        className="flex h-9 w-9 items-center justify-center rounded-lg text-zinc-300 hover:bg-zinc-800"
                      >
                        <Minus className="h-4 w-4" />
                      </button>
                      <span className="w-10 text-center text-lg font-black text-white">{headcount}</span>
                      <button
                        onClick={() => setHeadcount((h) => Math.min(ticket.admits_remaining, h + 1))}
                        className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500 text-zinc-950 hover:bg-amber-400"
                      >
                        <Plus className="h-4 w-4" />
                      </button>
                    </div>

                    <button
                      onClick={() => setHeadcount(ticket.admits_remaining)}
                      className="rounded-xl border border-zinc-700 px-3 py-2 text-xs font-bold text-zinc-300 hover:bg-zinc-800"
                    >
                      Admit All ({ticket.admits_remaining})
                    </button>
                  </div>

                  <button
                    onClick={() => void handleConfirmEntry()}
                    disabled={validating}
                    className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-3.5 text-sm font-extrabold text-zinc-950 transition hover:bg-emerald-400"
                  >
                    {validating ? <RefreshCw className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
                    {validating ? "Validating..." : `Validate Entry (${headcount} Guest${headcount > 1 ? "s" : ""})`}
                  </button>
                </div>
              ) : (
                <div className="rounded-xl bg-red-500/15 p-3 text-center text-xs font-bold text-red-300">
                  All {ticket.admits_total} admits have already entered.
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
