import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function PrivacyPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc]">
      <SiteHeader />
      <main className="mx-auto max-w-3xl flex-1 px-4 py-14 text-sm leading-relaxed text-zinc-300">
        <h1 className="text-3xl font-extrabold text-white">Privacy Policy</h1>
        <p className="mt-4 text-zinc-400">
          IGNITE.HYD collects only the guest name, verified email address, and mobile number required to issue your event QR pass and send entry notifications. No public buyer accounts are created.
        </p>
        <p className="mt-4 text-zinc-400">
          Payments are processed securely by Razorpay. Ticketing security and verification infrastructure is powered by Rudvay Tech.
        </p>
      </main>
      <SiteFooter />
    </div>
  );
}
