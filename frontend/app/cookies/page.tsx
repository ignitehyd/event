import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function CookiesPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc] text-slate-900">
      <SiteHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-12 sm:px-6">
        <article className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
          <div className="border-b border-slate-200 pb-6">
            <p className="text-xs font-bold tracking-widest text-amber-600 uppercase">Browser Storage &amp; Privacy</p>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-slate-900 sm:text-4xl">
              Cookie Policy
            </h1>
            <p className="mt-2 text-xs text-slate-500">
              Effective Date: December 2026 • Applies to <span className="font-semibold">ignitehyd.in</span> &amp;{" "}
              <span className="font-semibold">ignitehyd.com</span>
            </p>
          </div>

          <div className="mt-8 space-y-6 text-sm leading-relaxed text-slate-600">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Minimal &amp; Strictly Necessary Usage</h2>
              <p className="mt-2">
                <strong>IGNITE.HYD</strong> respects your privacy. We do <strong>not</strong> use third-party
                advertising cookies, behavioral retargeting pixels, or cross-site tracking on our ticket booking portal.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Types of Storage We Use</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5">
                <li>
                  <strong>Payment Security Storage (Razorpay):</strong> During checkout, Razorpay&apos;s official
                  script may set strictly necessary session/fraud-prevention cookies or storage tokens to process your
                  payment securely.
                </li>
                <li>
                  <strong>Staff Authentication Sessions (Supabase Auth):</strong> Authorized staff members accessing{" "}
                  <code>/admin</code>, <code>/scanner/gate</code>, <code>/scanner/food</code>, or{" "}
                  <code>/offline/sales</code> use strictly necessary session tokens to maintain authenticated access.
                </li>
                <li>
                  <strong>Local UI State:</strong> Temporary in-memory state is used during your active browser session
                  to remember selected passes before checkout.
                </li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. Managing Browser Preferences</h2>
              <p className="mt-2">
                You may clear or block cookies through your browser settings at any time. Please note that blocking
                strictly necessary payment cookies may prevent Razorpay Checkout from loading properly.
              </p>
            </section>
          </div>
        </article>
      </main>
      <SiteFooter />
    </div>
  );
}
