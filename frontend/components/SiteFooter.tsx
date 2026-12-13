import Link from "next/link";
import Image from "next/image";

export function SiteFooter() {
  return (
    <footer className="site-footer no-print border-t border-slate-200 bg-white text-slate-600">
      <div className="mx-auto max-w-[1240px] px-4 py-12 sm:px-6">
        <div className="grid gap-8 border-b border-slate-200 pb-10 sm:grid-cols-2 lg:grid-cols-3 lg:items-center">
          {/* Brand */}
          <div className="space-y-3">
            <div className="flex items-center gap-3">
              <Image
                src="/images/ignite-hyd-logo.jpg"
                alt="IGNITE.HYD"
                width={48}
                height={48}
                sizes="48px"
                className="h-12 w-12 rounded-xl border border-slate-200 object-cover"
              />
              <div>
                <h3 className="text-base font-extrabold tracking-[0.16em] text-slate-950">IGNITE.HYD</h3>
                <p className="text-[11px] tracking-[0.15em] text-rose-700 uppercase">
                  Enhance The Extraordinary .
                </p>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-slate-500">
              Event information and ticket availability for IGNITE.HYD&apos;s New Year&apos;s Eve celebration in Hyderabad.
            </p>
          </div>

          {/* Legal & Staff Links */}
          <div className="flex flex-wrap gap-x-6 gap-y-2 text-xs md:justify-center">
            <Link href="/support" className="font-semibold text-amber-700 transition hover:text-amber-600">Support &amp; FAQs</Link>
            <Link href="/privacy" className="transition hover:text-indigo-700">Privacy Policy</Link>
            <Link href="/terms" className="transition hover:text-indigo-700">Terms &amp; Conditions</Link>
            <Link href="/refund-policy" className="transition hover:text-indigo-700">Refund Policy</Link>
            <Link href="/cookies" className="transition hover:text-indigo-700">Cookie Policy</Link>
            <Link href="/auth/login" className="transition hover:text-rose-700">Staff Portal</Link>
          </div>

          {/* Tech Partner & Powered by Rudvay Tech */}
          <div className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-4 md:justify-self-end">
            <Image
              src="/images/rudvay-tech-logo.png"
              alt="Rudvay Tech — Powering Intelligent Security"
              width={56}
              height={56}
              sizes="56px"
              className="h-14 w-14 shrink-0 rounded-xl bg-white/95 object-contain p-1"
            />
            <div>
              <p className="text-[10px] font-semibold tracking-widest text-indigo-700 uppercase">
                Tech Partner &amp; Powered by
              </p>
              <p className="text-sm font-bold text-slate-950">Rudvay Tech</p>
              <p className="text-[10px] tracking-wider text-slate-500">
                POWERING INTELLIGENT SECURITY
              </p>
            </div>
          </div>
        </div>

        <div className="mt-10 border-t border-slate-200 pt-6 text-center text-[11px] text-slate-500">
          © {new Date().getFullYear()} IGNITE.HYD. All rights reserved. Ticketing &amp; Security Infrastructure by Rudvay Tech.
        </div>
      </div>
    </footer>
  );
}
