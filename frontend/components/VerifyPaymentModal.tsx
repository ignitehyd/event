"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Edit3,
  Loader2,
  Lock,
  Mail,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

interface VerifyPaymentModalProps {
  isOpen: boolean;
  onClose: () => void;
}

interface RecoveredTicketItem {
  ticket_id: string;
  ticket_code: string;
  guest_token: string;
  booking_id: string;
  booking_ref: string;
  buyer_name: string;
  event_title: string;
  admits_total: number;
  admits_used: number;
  status: string;
  total_amount: number;
  newly_issued: boolean;
}

interface RecoveryResponse {
  status: "SUCCESS" | "PENDING" | "REVIEW" | "NOT_FOUND";
  email: string;
  message: string;
  tickets: RecoveredTicketItem[];
}

export function VerifyPaymentModal({ isOpen, onClose }: VerifyPaymentModalProps) {
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [verifiedToken, setVerifiedToken] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<"idle" | "sending_otp" | "checking_payment">("idle");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RecoveryResponse | null>(null);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setTimeout(() => setResendCooldown((prev) => prev - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [resendCooldown]);

  if (!isOpen) return null;

  const isLoading = busyAction !== "idle";

  const resetToEmailEntry = () => {
    setOtp("");
    setOtpSent(false);
    setVerifiedToken(null);
    setResult(null);
    setError(null);
  };

  const handleClose = () => {
    if (isLoading) return;
    onClose();
  };

  const handleSendOtp = async (e?: FormEvent) => {
    e?.preventDefault();
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setError("Please enter a valid booking email address.");
      return;
    }

    setBusyAction("sending_otp");
    setError(null);
    setResult(null);
    try {
      await apiFetch("/otp/send", {
        method: "POST",
        body: JSON.stringify({ email: cleanEmail, purpose: "PAYMENT_RECOVERY" }),
      });
      setEmail(cleanEmail);
      setOtpSent(true);
      setVerifiedToken(null);
      setResendCooldown(30);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send verification OTP.");
    } finally {
      setBusyAction("idle");
    }
  };

  const checkPaymentWithToken = async (cleanEmail: string, token: string) => {
    const res = await apiFetch<RecoveryResponse>("/payments/recover-by-email", {
      method: "POST",
      body: JSON.stringify({ email: cleanEmail, email_verification_token: token }),
    });
    setResult(res);
  };

  const handleVerifyOtpAndCheckPayment = async (e: FormEvent) => {
    e.preventDefault();
    const cleanEmail = email.trim().toLowerCase();
    const cleanOtp = otp.trim();
    if (cleanOtp.length !== 6) {
      setError("Please enter the 6-digit OTP sent to your email.");
      return;
    }

    setBusyAction("checking_payment");
    setError(null);
    setResult(null);
    try {
      let token = verifiedToken;
      if (!token) {
        const otpRes = await apiFetch<{ verified: boolean; email_verification_token: string }>("/otp/verify", {
          method: "POST",
          body: JSON.stringify({ email: cleanEmail, otp: cleanOtp, purpose: "PAYMENT_RECOVERY" }),
        });
        token = otpRes.email_verification_token;
        setVerifiedToken(token);
      }
      await checkPaymentWithToken(cleanEmail, token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify payment status. Please try again.");
    } finally {
      setBusyAction("idle");
    }
  };

  const handleRecheckPayment = async () => {
    if (!verifiedToken) return;
    setBusyAction("checking_payment");
    setError(null);
    try {
      await checkPaymentWithToken(email.trim().toLowerCase(), verifiedToken);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not re-check payment status.";
      if (msg.toLowerCase().includes("expired") || msg.toLowerCase().includes("not verified")) {
        setVerifiedToken(null);
        setOtp("");
      }
      setError(msg);
    } finally {
      setBusyAction("idle");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="verify-payment-modal-title"
    >
      <div className="relative my-auto w-full max-w-lg space-y-5 rounded-2xl border border-amber-200/80 bg-white p-6 text-slate-900 shadow-2xl md:p-8">
        {/* Close Button */}
        <button
          type="button"
          onClick={handleClose}
          disabled={isLoading}
          className="absolute right-4 top-4 rounded-full p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
          aria-label="Close"
        >
          <X className="h-5 w-5" />
        </button>

        {/* Modal Header */}
        <div className="space-y-1.5 pr-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
            <ShieldCheck className="h-3.5 w-3.5 text-amber-700" />
            Official Payment Verification
          </div>
          <h2 id="verify-payment-modal-title" className="font-serif text-2xl font-extrabold text-slate-900">
            Verify Payment &amp; Download Ticket
          </h2>
          <p className="text-xs leading-relaxed text-slate-600">
            If your bank or UPI app debited money, our system will verify your email via OTP, check directly with Razorpay, and issue your entry pass.
          </p>
        </div>

        {/* Security Notice Banner */}
        <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3 text-[11px] leading-relaxed text-slate-600">
          <Lock className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
          <span>
            <strong className="text-slate-800">Security Protected:</strong> Your digital ticket and QR entry code are unlocked only after verifying an OTP sent{" "}
            <strong>strictly to your registered booking email</strong>. No one else can view or steal your event pass.
          </span>
        </div>

        {/* Result: SUCCESS */}
        {result?.status === "SUCCESS" && (
          <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-900">
            <div className="flex items-center gap-2 text-sm font-bold text-emerald-800">
              <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
              <span>Payment Verified &amp; Ticket Ready!</span>
            </div>
            <p className="text-xs leading-relaxed text-emerald-800">{result.message}</p>

            <div className="space-y-2.5">
              {result.tickets.map((t) => (
                <div
                  key={t.ticket_id}
                  className="space-y-2.5 rounded-xl border border-emerald-200 bg-white p-3.5 shadow-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-xs font-extrabold text-slate-900">{t.event_title}</div>
                      <div className="text-[11px] text-slate-500">
                        {t.buyer_name} · Ref <span className="font-mono font-semibold text-slate-700">{t.booking_ref}</span>
                      </div>
                    </div>
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                      {t.admits_total} Admit{t.admits_total === 1 ? "" : "s"}
                    </span>
                  </div>

                  <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Gate Code</span>
                    <span className="font-mono text-base font-extrabold tracking-widest text-slate-900">{t.ticket_code}</span>
                  </div>

                  <Link
                    href={`/tickets/${t.ticket_id}?token=${encodeURIComponent(t.guest_token)}`}
                    onClick={onClose}
                    className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#005D42] px-4 py-2.5 text-xs font-bold text-white transition hover:bg-[#004833]"
                  >
                    <Download className="h-4 w-4" />
                    View &amp; Download Ticket Pass
                  </Link>
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-white px-3 py-2 text-[11px] text-emerald-900">
              <span className="flex items-center gap-1.5">
                <Mail className="h-3.5 w-3.5 text-emerald-600" />
                Copy emailed to <strong>{result.email}</strong>
              </span>
              <button
                type="button"
                onClick={resetToEmailEntry}
                className="font-bold text-emerald-700 underline hover:text-emerald-900"
              >
                Check another
              </button>
            </div>
          </div>
        )}

        {/* Result: PENDING / REVIEW / NOT_FOUND */}
        {result && result.status !== "SUCCESS" && (
          <div className="space-y-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900">
            <div className="flex items-center gap-2 text-xs font-bold text-amber-800">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                {result.status === "NOT_FOUND"
                  ? "Booking Not Found"
                  : result.status === "REVIEW"
                    ? "Payment Under Manual Review"
                    : "Awaiting Bank Confirmation"}
              </span>
            </div>
            <p className="text-xs leading-relaxed text-amber-800">{result.message}</p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              {result.status === "PENDING" && verifiedToken && (
                <button
                  type="button"
                  disabled={isLoading}
                  onClick={handleRecheckPayment}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-700 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "checking_payment" ? "animate-spin" : ""}`} />
                  Check Payment Again
                </button>
              )}
              <button
                type="button"
                onClick={resetToEmailEntry}
                className="text-xs font-bold text-amber-900 underline hover:text-amber-950"
              >
                Try another email
              </button>
            </div>
          </div>
        )}

        {/* Error Message */}
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-semibold text-rose-700">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Step 1: Email Entry | Step 2: OTP Entry */}
        {result?.status !== "SUCCESS" && (
          <form onSubmit={otpSent ? handleVerifyOtpAndCheckPayment : handleSendOtp} className="space-y-4">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="recovery-email" className="block text-xs font-bold text-slate-800">
                  Registered Booking Email <span className="text-rose-600">*</span>
                </label>
                {otpSent && (
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={resetToEmailEntry}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-amber-700 hover:underline disabled:opacity-50"
                  >
                    <Edit3 className="h-3 w-3" /> Change email
                  </button>
                )}
              </div>
              <input
                id="recovery-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="e.g. you@example.com"
                disabled={isLoading || otpSent}
                className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-semibold text-slate-900 outline-none transition placeholder:font-normal placeholder:text-slate-400 focus:border-amber-500 disabled:bg-slate-50 disabled:text-slate-600"
                autoComplete="email"
                required
              />
              <p className="text-[11px] text-slate-500">
                Enter the exact email address used when booking your IGNITE.HYD pass.
              </p>
            </div>

            {otpSent && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="recovery-otp" className="block text-xs font-bold text-slate-800">
                    6-Digit Verification OTP <span className="text-rose-600">*</span>
                  </label>
                  <button
                    type="button"
                    disabled={resendCooldown > 0 || isLoading}
                    onClick={() => handleSendOtp()}
                    className="text-xs font-semibold text-amber-700 hover:underline disabled:text-slate-400 disabled:no-underline"
                  >
                    {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend OTP"}
                  </button>
                </div>
                <input
                  id="recovery-otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  autoFocus
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
                  placeholder="Enter 6-digit OTP"
                  disabled={isLoading}
                  className="w-full rounded-xl border border-amber-300 bg-white px-3.5 py-2.5 font-mono text-sm font-bold tracking-[0.25em] text-slate-900 outline-none focus:border-amber-600"
                  required
                />
                <p className="text-[11px] text-slate-500">
                  Check your Inbox or Spam/Promotions folder for the 6-digit code.
                </p>
              </div>
            )}

            <button
              type="submit"
              disabled={
                isLoading ||
                !email.trim() ||
                (otpSent && otp.trim().length !== 6)
              }
              className="flex min-h-[46px] w-full items-center justify-center gap-2 rounded-xl bg-[#D9A72A] px-4 py-3 text-xs font-extrabold text-slate-900 shadow-sm transition hover:bg-[#c8961f] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busyAction === "sending_otp" ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Sending OTP to Email...</span>
                </>
              ) : busyAction === "checking_payment" ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Verifying OTP &amp; Checking Payment Gateway...</span>
                </>
              ) : otpSent ? (
                <>
                  <RefreshCw className="h-4 w-4" />
                  <span>Verify OTP &amp; Download Ticket</span>
                </>
              ) : (
                <>
                  <Mail className="h-4 w-4" />
                  <span>Send Verification OTP</span>
                </>
              )}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
