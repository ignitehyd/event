import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function PrivacyPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc] text-slate-900">
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-12 sm:px-6">
        <article className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
          <div className="border-b border-slate-200 pb-6">
            <p className="text-xs font-bold tracking-widest text-amber-600 uppercase">Legal &amp; Compliance</p>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-slate-900 sm:text-4xl">
              Privacy Policy
            </h1>
            <p className="mt-2 text-xs text-slate-500">
              Effective Date: December 2026 • Applies to <span className="font-semibold">ignitehyd.in</span> &amp;{" "}
              <span className="font-semibold">ignitehyd.com</span>
            </p>
          </div>

          <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-600">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Scope &amp; Regulatory Framework</h2>
              <p className="mt-2">
                This Privacy Policy governs the collection, processing, storage, and protection of personal data by{" "}
                <strong>IGNITE.HYD</strong> (&ldquo;Organizer&rdquo;, &ldquo;we&rdquo;, &ldquo;us&rdquo;) across our
                official ticketing domains <strong>ignitehyd.in</strong> and <strong>ignitehyd.com</strong>. Our
                ticketing, security, and verification infrastructure is engineered and operated by our technology partner,{" "}
                <strong>Rudvay Tech</strong>. We process personal data in accordance with the{" "}
                <em>Digital Personal Data Protection Act, 2023 (DPDP Act)</em> and the{" "}
                <em>Information Technology Act, 2000</em> (and applicable SPDI Rules) of India.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Zero-Account Guest Booking &amp; Data Collected</h2>
              <p className="mt-2">
                Public ticket buyers are <strong>not required</strong> to create user accounts or passwords. We collect
                only the minimum personal data strictly necessary to issue and validate event passes:
              </p>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  <strong>Identity &amp; Contact Details:</strong> Full name, OTP-verified email address, and mobile
                  number provided at guest checkout.
                </li>
                <li>
                  <strong>Transaction &amp; Booking Metadata:</strong> Booking reference, selected pass tiers,
                  Razorpay order/payment identifiers, and convenience fee totals.{" "}
                  <em>We never store credit/debit card numbers, CVV, UPI PINs, or net-banking credentials.</em>
                </li>
                <li>
                  <strong>Gate &amp; Venue Validation Logs:</strong> Cryptographic QR scan timestamps, headcount
                  admitted (for Couple/Group passes), food/hospitality redemption status (if applicable), and gate
                  operator IDs for venue security and anti-fraud enforcement.
                </li>
                <li>
                  <strong>Staff Account Data:</strong> Authorized event staff (Super Admin, Admin, Event Manager,
                  Offline Collector, Gate Staff, Food Staff) authenticate via Supabase Auth using role-scoped
                  credentials and audit-logged sessions.
                </li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. Purpose of Processing</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>Verifying buyer email ownership via 6-digit One-Time Password (OTP) prior to payment.</li>
                <li>Processing ticket payments securely through Razorpay and reconciling payment webhooks.</li>
                <li>Issuing HMAC-SHA256 signed Master QR Passes and 6-digit gate codes via web and email.</li>
                <li>Preventing duplicate ticket usage, unauthorized resale, and gate capacity breaches.</li>
                <li>Complying with statutory tax, accounting, and law-enforcement requirements.</li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">4. Third-Party Processors &amp; Security Controls</h2>
              <p className="mt-2">
                We share data strictly on a need-to-know basis with vetted infrastructure providers:
              </p>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  <strong>Razorpay:</strong> PCI-DSS compliant payment processing and webhook settlement.
                </li>
                <li>
                  <strong>Supabase (PostgreSQL &amp; Auth):</strong> Encrypted database storage with Row-Level Security
                  (RLS) and staff authentication.
                </li>
                <li>
                  <strong>Transactional Email Relay (Brevo / SMTP):</strong> Delivery of OTP verification codes and
                  confirmed QR passes with DKIM/DMARC authentication.
                </li>
              </ul>
              <p className="mt-2">
                Guest pass links are protected by signed capability tokens, and all QR codes carry server-verified
                HMAC-SHA256 signatures.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">5. Data Retention &amp; Your Rights</h2>
              <p className="mt-2">
                Booking, payment, and gate-audit records are retained for up to <strong>3 years</strong> (or longer if
                required under Indian tax or statutory audit laws). Under the DPDP Act, 2023, you have the right to
                request access, correction, or erasure of your personal data (subject to mandatory legal/financial
                recordkeeping), and to nominate a representative.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">6. Grievance Officer &amp; Contact</h2>
              <p className="mt-2">
                For privacy inquiries, data correction requests, or grievance redressal, please write to{" "}
                <a href="mailto:contact@ignitehyd.in" className="font-semibold text-amber-600 hover:underline">
                  contact@ignitehyd.in
                </a>{" "}
                with your Booking Reference. All grievances will be acknowledged within 48 hours and resolved within
                15 business days. Please note that automated notifications are sent from an unmonitored{" "}
                <code>noreply@</code> address—emails sent to any no-reply address are not accepted or reviewed.
              </p>
            </section>
          </div>
        </article>
      </main>
      <SiteFooter />
    </div>
  );
}
