import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function TermsPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc] text-slate-900">
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-12 sm:px-6">
        <article className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
          <div className="border-b border-slate-200 pb-6">
            <p className="text-xs font-bold tracking-widest text-amber-600 uppercase">Event &amp; Ticketing Agreement</p>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-slate-900 sm:text-4xl">
              Terms &amp; Conditions
            </h1>
            <p className="mt-2 text-xs text-slate-500">
              Effective Date: December 2026 • Applies to <span className="font-semibold">ignitehyd.in</span> &amp;{" "}
              <span className="font-semibold">ignitehyd.com</span>
            </p>
          </div>

          <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-600">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Acceptance of Terms</h2>
              <p className="mt-2">
                By accessing <strong>ignitehyd.in</strong> or <strong>ignitehyd.com</strong>, verifying your email, or
                purchasing an event pass for <strong>IGNITE.HYD</strong> (New Year&apos;s Eve, December 31st), you agree
                to be bound by these Terms &amp; Conditions. Ticketing and gate security services are powered by{" "}
                <strong>Rudvay Tech</strong> on behalf of the Event Organizer.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Pass Issuance, Pricing &amp; Early Bird Controls</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  <strong>Dynamic &amp; Tiered Pricing:</strong> Passes are offered across <strong>VIP</strong> and{" "}
                  <strong>Standard</strong> categories (Single, Couple, and Group of 5) in{" "}
                  <strong>Early Bird</strong> and <strong>Fixed</strong> pricing phases. The Organizer reserves the
                  right to modify ticket prices, toggle Early Bird availability, or close phase quotas at any time
                  prior to checkout completion.
                </li>
                <li>
                  <strong>Email OTP Requirement:</strong> Buyers must verify their email via 6-digit OTP prior to
                  payment. The Organizer is not liable for undelivered passes caused by incorrect contact details
                  entered after verification.
                </li>
                <li>
                  <strong>Master QR License:</strong> Each paid booking issues one (1) cryptographically signed{" "}
                  <strong>Master QR Pass</strong> and 6-digit gate code representing a revocable license to enter the
                  venue for the specified total headcount (<em>admits</em>).
                </li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. Venue Admission, Group Entry &amp; Re-Entry</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  <strong>Group &amp; Couple Passes:</strong> For multi-admit bookings (e.g., Couple = 2, Group of 5 =
                  5, or multiple Single passes on one Master QR), Gate Staff will validate the exact number of guests
                  entering at the time of scan until the total admits are exhausted.
                </li>
                <li>
                  <strong>Valid Government ID:</strong> Every attendee must carry an original, valid Government-issued
                  photo ID (Aadhaar, Passport, Driving Licence, or Voter ID) matching age and legal entry requirements
                  in Telangana.
                </li>
                <li>
                  <strong>No Unauthorized Re-Entry:</strong> Once an admit is scanned and checked in, re-entry is
                  subject to venue security discretion and wristband/stamp policies.
                </li>
                <li>
                  <strong>Right of Admission Reserved:</strong> The Organizer and venue security reserve the right to
                  refuse entry or escort out any person found intoxicated, disorderly, carrying prohibited items, or
                  attempting to use a tampered/duplicated QR code, without refund.
                </li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">4. Prohibited Items &amp; Conduct</h2>
              <p className="mt-2">
                Weapons, sharp objects, illegal narcotics, outside food or beverages, fireworks/flares, professional
                recording equipment (without media accreditation), and laser pointers are strictly prohibited inside the
                venue. Mandatory security frisking and bag checks apply at all gates.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">5. Artist Lineup, Schedule &amp; Force Majeure</h2>
              <p className="mt-2">
                Event schedules, stage timings, and supporting artist lineups are subject to change due to operational
                or weather conditions. The Organizer shall not be liable for delays, interruptions, or cancellations
                caused by events beyond reasonable control (<em>Force Majeure</em>), including severe weather,
                government orders, public health directives, or power/network failures.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">6. Limitation of Liability &amp; Governing Law</h2>
              <p className="mt-2">
                To the maximum extent permitted by Indian law, the aggregate liability of the Organizer and Rudvay Tech
                for any claim arising out of a ticket purchase shall not exceed the face value of the ticket paid by
                you. Attendees are responsible for their personal belongings. These Terms are governed by the laws of
                India, and all disputes shall be subject to the exclusive jurisdiction of the competent courts in{" "}
                <strong>Hyderabad, Telangana</strong>.
              </p>
            </section>
          </div>
        </article>
      </main>
      <SiteFooter />
    </div>
  );
}
