import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function TermsPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc]">
      <SiteHeader />
      <main className="mx-auto max-w-3xl flex-1 px-4 py-14 text-sm leading-relaxed text-zinc-300">
        <h1 className="text-3xl font-extrabold text-white">Terms &amp; Conditions</h1>
        <p className="mt-4 text-zinc-400">
          Entry to IGNITE.HYD 2027 (Dec 31st) requires a valid HMAC-signed Master QR Pass or 6-digit gate code. Group passes track total admits and remaining headcount at the gate.
        </p>
      </main>
      <SiteFooter />
    </div>
  );
}
