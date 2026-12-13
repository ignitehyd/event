import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function RefundPolicyPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc] text-slate-900">
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-12 sm:px-6">
        <article className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
          <div className="border-b border-slate-200 pb-6">
            <p className="text-xs font-bold tracking-widest text-amber-600 uppercase">Payment &amp; Cancellation Terms</p>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-slate-900 sm:text-4xl">
              Refund &amp; Cancellation Policy
            </h1>
            <p className="mt-2 text-xs text-slate-500">
              Effective Date: December 2026 • Applies to <span className="font-semibold">ignitehyd.in</span> &amp;{" "}
              <span className="font-semibold">ignitehyd.com</span>
            </p>
          </div>

          <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-600">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Standard No-Refund &amp; No-Cancellation Policy</h2>
              <p className="mt-2">
                All passes purchased for <strong>IGNITE.HYD</strong> (including VIP, Standard, Early Bird, Fixed,
                Couple, and Group of 5 passes, as well as offline box-office passes) are{" "}
                <strong>final, non-refundable, non-cancellable, and non-exchangeable</strong> once payment is
                confirmed. No refunds will be issued for non-attendance, late arrival, partial group attendance, or
                denial of entry due to invalid ID or breach of venue rules.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Event Cancellation or Postponement</h2>
              <p className="mt-2">
                In the event that <strong>IGNITE.HYD</strong> is cancelled in its entirety by the Organizer (and not
                rescheduled), eligible buyers will receive a refund of the ticket face value to their original payment
                method via Razorpay within <strong>7 to 14 business days</strong>. Convenience fees and payment gateway
                charges are non-refundable unless mandated by applicable law. If the event is postponed or rescheduled,
                existing passes will remain valid for the new date unless otherwise announced.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. Failed Transactions &amp; Duplicate Debits</h2>
              <p className="mt-2">
                If your bank account or UPI is debited during a failed or timed-out Razorpay checkout and no Master QR
                Pass is issued:
              </p>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  Our automated payment reconciliation system checks pending Razorpay webhooks and verifies order
                  status.
                </li>
                <li>
                  Uncaptured or failed debits are automatically reversed by Razorpay and your issuing bank within{" "}
                  <strong>5 to 7 business days</strong>.
                </li>
                <li>
                  For duplicate successful payments on the same booking, contact our support desk with your{" "}
                  <strong>Booking Reference</strong> and <strong>Razorpay Payment ID</strong> for verification and
                  reversal of the duplicate charge.
                </li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">4. Chargebacks &amp; Unauthorized Disputes</h2>
              <p className="mt-2">
                Raising an unjustified chargeback after a Master QR Pass has been issued or scanned at the gate will
                result in immediate cancellation of the associated pass(es) and submission of OTP-verified booking logs
                and gate check-in records to the payment processor.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">5. Support Contact</h2>
              <p className="mt-2">
                For payment reconciliation or refund queries, email{" "}
                <a href="mailto:contact@ignitehyd.in" className="font-semibold text-amber-600 hover:underline">
                  contact@ignitehyd.in
                </a>{" "}
                with your Booking Reference, registered email, and Razorpay Payment ID. Please note that{" "}
                <code>noreply@</code> addresses are strictly outbound-only; messages sent to any no-reply address will
                not be accepted or considered.
              </p>
            </section>
          </div>
        </article>
      </main>
      <SiteFooter />
    </div>
  );
}
