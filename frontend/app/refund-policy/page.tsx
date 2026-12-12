import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";

export default function RefundPolicyPage() {
  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc]">
      <SiteHeader />
      <main className="mx-auto max-w-3xl flex-1 px-4 py-14 text-sm leading-relaxed text-zinc-300">
        <h1 className="text-3xl font-extrabold text-white">Refund &amp; Cancellation Policy</h1>
        <p className="mt-4 text-zinc-400">
          All New Year&apos;s Eve passes booked for IGNITE.HYD are non-refundable unless the event is cancelled or rescheduled by the organizers.
        </p>
      </main>
      <SiteFooter />
    </div>
  );
}
