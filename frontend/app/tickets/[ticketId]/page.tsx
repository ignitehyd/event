"use client";

import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { QRCodeCanvas } from "qrcode.react";
import { jsPDF } from "jspdf";
import { CheckCircle2, Download, MapPin, ShieldCheck, Ticket, Users } from "lucide-react";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { apiFetch } from "@/lib/api";
import type { GuestTicket } from "@/lib/types";

export default function TicketPassPage() {
  const params = useParams<{ ticketId: string }>();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";

  const [ticket, setTicket] = useState<GuestTicket | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.ticketId) return;
    apiFetch<GuestTicket>(`/tickets/${params.ticketId}?token=${encodeURIComponent(token)}`)
      .then(setTicket)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load ticket."));
  }, [params?.ticketId, token]);

  const downloadPdf = () => {
    if (!ticket) return;
    const canvas = document.getElementById("master-qr-canvas") as HTMLCanvasElement | null;
    const doc = new jsPDF({ unit: "pt", format: "a5" });
    doc.setFillColor(244, 240, 231);
    doc.rect(0, 0, 420, 595, "F");
    doc.setTextColor(23, 34, 30);
    doc.setFontSize(20);
    doc.text(ticket.event_title, 36, 48);
    doc.setTextColor(93, 102, 122);
    doc.setFontSize(10);
    doc.text("DEC 31ST • NEW YEAR'S EVE • HYDERABAD", 36, 66);

    if (canvas) {
      const imgData = canvas.toDataURL("image/png");
      doc.addImage(imgData, "PNG", 120, 95, 180, 180);
    }

    doc.setTextColor(29, 39, 64);
    doc.setFontSize(22);
    doc.text(`CODE: ${ticket.ticket_code}`, 130, 305);

    doc.setFontSize(11);
    doc.setTextColor(93, 102, 122);
    doc.text(`Guest: ${ticket.buyer_name}`, 36, 345);
    doc.text(`Booking Ref: ${ticket.booking_ref}`, 36, 365);
    doc.text(`Total Admits: ${ticket.admits_total} (Used: ${ticket.admits_used})`, 36, 385);
    doc.text(`Venue: ${ticket.event_venue}`, 36, 405);

    doc.setFontSize(9);
    doc.setTextColor(36, 93, 78);
    doc.text("Tech Partner & Powered by Rudvay Tech", 36, 560);
    doc.save(`IGNITE-HYD-${ticket.ticket_code}.pdf`);
  };

  return (
    <div className="ignite-public flex min-h-screen flex-col bg-[#f8f8fc]">
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-4 py-12">
        {error && (
          <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-6 text-sm text-red-300">
            {error}
          </div>
        )}

        {!ticket && !error && (
          <div className="h-96 animate-pulse rounded-3xl border border-zinc-800 bg-zinc-900/50" />
        )}

        {ticket && (
          <div className="ticket-pass panel overflow-hidden rounded-3xl border border-amber-500/40 bg-zinc-950 shadow-2xl shadow-amber-500/10">
            <div className="ticket-pass-header page-hero surface-grid border-b border-zinc-800 p-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold tracking-wider text-emerald-400 uppercase">
                  <CheckCircle2 className="h-4 w-4" />
                  Confirmed Master QR Pass
                </div>
                <span className="rounded-full border border-zinc-700 bg-zinc-900 px-3 py-1 text-xs font-bold text-zinc-200">
                  {ticket.booking_ref}
                </span>
              </div>
              <h1 className="mt-3 text-2xl font-black text-white">{ticket.event_title}</h1>
              <p className="mt-1 flex items-center gap-1.5 text-xs text-zinc-400">
                <MapPin className="h-3.5 w-3.5 text-amber-400" />
                {ticket.event_venue}
              </p>
            </div>

            <div className="flex flex-col items-center p-8 text-center">
              <div className="rounded-3xl bg-white p-4 shadow-xl">
                <QRCodeCanvas id="master-qr-canvas" value={ticket.qr_token} size={210} level="H" />
              </div>

              <div className="mt-5">
                <div className="text-[11px] font-semibold tracking-widest text-zinc-400 uppercase">
                  6-Digit Gate Code
                </div>
                <div className="mt-1 text-4xl font-black tracking-[0.25em] text-amber-400">
                  {ticket.ticket_code}
                </div>
              </div>

              <div className="mt-6 grid w-full grid-cols-2 gap-3 text-left text-xs">
                <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-3.5">
                  <div className="flex items-center gap-1.5 text-zinc-400">
                    <Users className="h-3.5 w-3.5 text-amber-400" />
                    Admits Remaining
                  </div>
                  <div className="mt-1 text-lg font-extrabold text-white">
                    {ticket.admits_total - ticket.admits_used} / {ticket.admits_total}
                  </div>
                </div>
                <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-3.5">
                  <div className="flex items-center gap-1.5 text-zinc-400">
                    <Ticket className="h-3.5 w-3.5 text-teal-400" />
                    Guest Name
                  </div>
                  <div className="mt-1 truncate text-sm font-bold text-white">{ticket.buyer_name}</div>
                </div>
              </div>

              <div className="mt-4 w-full space-y-2 rounded-2xl border border-zinc-800 bg-zinc-900/40 p-4 text-left text-xs">
                {ticket.items.map((item, idx) => (
                  <div key={idx} className="flex justify-between text-zinc-300">
                    <span>
                      {item.quantity} × {item.tier_name} ({item.phase_type === "EARLY_BIRD" ? "Early Bird" : "Fixed"})
                    </span>
                    <span className="font-semibold">₹{item.line_total.toLocaleString("en-IN")}</span>
                  </div>
                ))}
              </div>

              <button
                onClick={downloadPdf}
                className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-amber-500 py-3.5 text-sm font-extrabold text-zinc-950 transition hover:bg-amber-400"
              >
                <Download className="h-4 w-4" />
                Download PDF Pass
              </button>

              <p className="mt-4 flex items-center gap-1.5 text-[11px] text-zinc-500">
                <ShieldCheck className="h-3.5 w-3.5 text-teal-400" />
                HMAC-SHA256 Protected Pass • Powered by Rudvay Tech
              </p>
            </div>
          </div>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}
