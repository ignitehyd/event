"use client";

import { useState } from "react";
import { CheckCircle2, ChevronDown, HelpCircle, LifeBuoy, Mail, Send } from "lucide-react";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { apiFetch } from "@/lib/api";

const FAQS = [
  {
    q: "Do I need to create an account to book tickets?",
    a: "No. IGNITE.HYD uses zero-account guest checkout. Just verify your email with a 6-digit OTP before paying so your Master QR Pass arrives safely.",
  },
  {
    q: "I typed the wrong email during checkout—how do I fix it?",
    a: "Click 'Edit Email' right next to the email field in the Guest Checkout modal. This resets verification so you can enter your corrected email and verify with a fresh OTP before payment.",
  },
  {
    q: "How does 1 Master QR work for Couple, Group of 5, or multiple Single passes?",
    a: "Every confirmed booking issues 1 Master QR Pass and a 6-digit gate code covering your total guest headcount. At the gate, staff select how many guests are entering right now (all at once or staggered arrivals).",
  },
  {
    q: "Money was debited on Razorpay, but I didn't receive my QR pass.",
    a: "Submit a support request below with your Booking Reference (IGN-...) or registered email and select 'Payment Issue'. Failed debits auto-reverse in 5–7 business days, or our team will reconcile and resend your pass.",
  },
  {
    q: "What ID do I need at the venue on Dec 31st?",
    a: "Every attendee must carry an original, valid Government-issued photo ID (Aadhaar, Passport, Driving Licence, or Voter ID) along with the Master QR Pass.",
  },
  {
    q: "Can I reply to noreply@ignitehyd.com for help?",
    a: "No. Outbound notifications come from an unmonitored no-reply address. Use the form below or email contact@ignitehyd.in for all support queries.",
  },
];

export default function SupportPage() {
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  const [requesterName, setRequesterName] = useState("");
  const [requesterEmail, setRequesterEmail] = useState("");
  const [requesterPhone, setRequesterPhone] = useState("");
  const [bookingRef, setBookingRef] = useState("");
  const [category, setCategory] = useState("TICKET_PASS");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submittedTicket, setSubmittedTicket] = useState<{ ticket_number: string; requester_email: string } | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiFetch<{ ticket_number: string; requester_email: string }>("/support", {
        method: "POST",
        body: JSON.stringify({
          requester_name: requesterName.trim(),
          requester_email: requesterEmail.trim(),
          requester_phone: requesterPhone.trim() || null,
          booking_ref: bookingRef.trim() || null,
          category,
          subject: subject.trim(),
          description: description.trim(),
        }),
      });
      setSubmittedTicket(res);
      setSubject("");
      setDescription("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit support request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc] text-slate-900">
      <SiteHeader />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-12 sm:px-6">
        <div className="mb-10 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
            <LifeBuoy className="h-3.5 w-3.5" />
            IGNITE.HYD Help Desk
          </div>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-slate-950 sm:text-4xl">
            Support &amp; Frequently Asked Questions
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Find instant answers below or report an issue directly to our operations team. You can also email{" "}
            <a href="mailto:contact@ignitehyd.in" className="font-semibold text-amber-700 hover:underline">
              contact@ignitehyd.in
            </a>{" "}
            (emails to <code>noreply@</code> addresses are not monitored).
          </p>
        </div>

        <div className="grid gap-8 lg:grid-cols-12">
          {/* FAQs */}
          <section className="space-y-3 lg:col-span-6">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-extrabold text-slate-950">
              <HelpCircle className="h-5 w-5 text-amber-600" />
              Frequently Asked Questions
            </h2>
            {FAQS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={item.q}
                  className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs"
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-bold text-slate-900 hover:bg-slate-50"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${
                        isOpen ? "rotate-180" : ""
                      }`}
                    />
                  </button>
                  {isOpen && (
                    <div className="border-t border-slate-100 px-5 py-4 text-xs leading-relaxed text-slate-600">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </section>

          {/* Report an Issue Form */}
          <section className="lg:col-span-6">
            <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
              <h2 className="flex items-center gap-2 text-lg font-extrabold text-slate-950">
                <Mail className="h-5 w-5 text-amber-600" />
                Report an Issue
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Our Admin team tracks every request and emails you updates when your issue is under process or resolved.
              </p>

              {submittedTicket ? (
                <div className="mt-6 rounded-2xl border border-emerald-200 bg-emerald-50 p-6 text-sm text-emerald-900">
                  <div className="flex items-center gap-2 font-extrabold">
                    <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                    Support Request Submitted!
                  </div>
                  <p className="mt-2 text-xs leading-relaxed">
                    Your ticket number is <strong className="font-mono">{submittedTicket.ticket_number}</strong>. A
                    confirmation has been sent to <strong>{submittedTicket.requester_email}</strong>.
                  </p>
                  <button
                    type="button"
                    onClick={() => setSubmittedTicket(null)}
                    className="mt-4 rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white hover:bg-slate-800"
                  >
                    Submit Another Request
                  </button>
                </div>
              ) : (
                <form onSubmit={handleSubmit} className="mt-6 space-y-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">Full Name *</label>
                      <input
                        type="text"
                        required
                        value={requesterName}
                        onChange={(e) => setRequesterName(e.target.value)}
                        placeholder="Your name"
                        className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">Email Address *</label>
                      <input
                        type="email"
                        required
                        value={requesterEmail}
                        onChange={(e) => setRequesterEmail(e.target.value)}
                        placeholder="you@example.com"
                        className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                      />
                    </div>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">Phone Number</label>
                      <input
                        type="tel"
                        value={requesterPhone}
                        onChange={(e) => setRequesterPhone(e.target.value)}
                        placeholder="10-digit mobile"
                        className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">Booking Ref (Optional)</label>
                      <input
                        type="text"
                        value={bookingRef}
                        onChange={(e) => setBookingRef(e.target.value)}
                        placeholder="e.g. IGN-A1B2C3"
                        className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm uppercase text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">Issue Category *</label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                    >
                      <option value="PAYMENT">Payment / Razorpay Debit Issue</option>
                      <option value="TICKET_PASS">QR Pass / Ticket Delivery</option>
                      <option value="OTP_EMAIL">Email OTP / Typo Issue</option>
                      <option value="GATE_ENTRY">Gate / Group Entry Query</option>
                      <option value="OTHER">Other Inquiry</option>
                    </select>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">Subject *</label>
                    <input
                      type="text"
                      required
                      minLength={3}
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                      placeholder="Brief summary of your issue"
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">Details *</label>
                    <textarea
                      required
                      minLength={10}
                      rows={4}
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="Describe what happened (include Razorpay Payment ID if applicable)..."
                      className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:bg-white"
                    />
                  </div>

                  {error && (
                    <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                      {error}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-amber-500 py-3.5 text-sm font-extrabold text-slate-950 shadow-sm transition hover:bg-amber-400 disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" />
                    {submitting ? "Submitting..." : "Submit Support Request"}
                  </button>
                </form>
              )}
            </div>
          </section>
        </div>
      </main>

      <SiteFooter />
    </div>
  );
}
