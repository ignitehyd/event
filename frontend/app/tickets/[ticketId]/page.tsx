"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { QRCodeCanvas } from "qrcode.react";
import { jsPDF } from "jspdf";
import {
  ArrowLeft,
  BadgeCheck,
  Download,
  ExternalLink,
  MapPin,
  Phone,
  QrCode,
  AlertCircle,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { buildVenueDirectionsUrl, buildVenueMapEmbedUrl } from "@/lib/maps";
import type { GuestTicket } from "@/lib/types";

function formatEventDate(value: string) {
  const dt = new Date(value);
  if (Number.isNaN(dt.getTime())) return "Dec 31st • 7:00 PM IST";
  return dt.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function TicketPassPage() {
  const router = useRouter();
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

    // Light mint surface
    doc.setFillColor(247, 250, 249);
    doc.rect(0, 0, 420, 595, "F");

    // Card shell
    doc.setFillColor(255, 255, 255);
    doc.setDrawColor(189, 201, 193);
    doc.roundedRect(24, 24, 372, 515, 14, 14, "FD");

    // Top emerald accent border (clean strip, without admit/used text)
    doc.setFillColor(0, 93, 66);
    doc.roundedRect(24, 24, 372, 28, 14, 14, "F");
    doc.setFillColor(255, 255, 255);
    doc.rect(24.5, 38, 371, 20, "F");
    doc.setDrawColor(189, 201, 193);
    doc.roundedRect(24, 24, 372, 515, 14, 14, "D");

    // Event Header
    doc.setTextColor(155, 69, 0);
    doc.setFontSize(8.5);
    doc.text("DEC 31ST • NEW YEAR'S EVE • HYDERABAD", 38, 72);
    doc.setTextColor(24, 28, 28);
    doc.setFontSize(20);
    doc.text(ticket.event_title, 38, 98);

    // Dashed divider
    doc.setDrawColor(189, 201, 193);
    doc.line(38, 124, 382, 124);

    // QR Code
    if (canvas) {
      const imgData = canvas.toDataURL("image/png");
      doc.setDrawColor(189, 201, 193);
      doc.roundedRect(132, 138, 156, 156, 10, 10, "D");
      doc.addImage(imgData, "PNG", 142, 148, 136, 136);
    }

    doc.setTextColor(62, 73, 67);
    doc.setFontSize(9);
    doc.text("ENTRY CODE", 136, 314);
    doc.setTextColor(24, 28, 28);
    doc.setFontSize(18);
    doc.text(ticket.ticket_code, 206, 315);

    // Guest & Booking Details Table
    doc.setFillColor(241, 244, 243);
    doc.rect(25, 334, 370, 118, "F");

    doc.setFontSize(8);
    doc.setTextColor(62, 73, 67);
    doc.text("GUEST", 40, 356);
    doc.text("BOOKING REF", 220, 356);
    doc.setFontSize(12);
    doc.setTextColor(24, 28, 28);
    doc.text(ticket.buyer_name, 40, 374);
    doc.text(ticket.booking_ref, 220, 374);

    doc.setFontSize(8);
    doc.setTextColor(62, 73, 67);
    doc.text("TOTAL ADMITS", 40, 404);
    doc.text("GATE ZONE", 220, 404);
    doc.setFontSize(12);
    doc.setTextColor(24, 28, 28);
    doc.text(`${ticket.admits_total} (Used: ${ticket.admits_used})`, 40, 422);
    const hasVip = ticket.items.some((i) => i.category_code === "VIP");
    doc.text(hasVip ? "VIP Express Gate" : "Main Arena Gate", 220, 422);

    // Venue & Footer
    doc.setFontSize(9.5);
    doc.setTextColor(24, 28, 28);
    doc.text(ticket.event_venue, 38, 476);
    doc.setFontSize(8.5);
    doc.setTextColor(62, 73, 67);
    doc.text(`Starts: ${formatEventDate(ticket.event_start_time)}`, 38, 492);
    doc.text("The ticket will be scanned at the entry point", 38, 518);

    doc.setFontSize(8.5);
    doc.setTextColor(0, 93, 66);
    doc.text("Tech Partner & Powered by Rudvay Tech", 125, 566);

    doc.save(`IGNITE-HYD-${ticket.ticket_code}.pdf`);
  };

  const admitsRemaining = ticket ? Math.max(0, ticket.admits_total - ticket.admits_used) : 0;
  const hasVip = ticket?.items.some((item) => item.category_code === "VIP") ?? false;

  const statusMeta = !ticket
    ? { label: "Loading", bg: "#EBEEED", text: "#3E4943" }
    : ticket.status === "CANCELLED"
      ? { label: "Cancelled", bg: "#FFDAD6", text: "#93000A" }
      : admitsRemaining === 0
        ? { label: "Fully Used", bg: "#EBEEED", text: "#3E4943" }
        : ticket.status === "PARTIALLY_USED"
          ? { label: "Partially Used", bg: "#FFE4E0", text: "#863933" }
          : { label: "Valid Pass", bg: "#D9E5DD", text: "#005D42" };

  return (
    <div className="min-h-screen bg-[#F7FAF9] text-[#181C1C] antialiased">
      <div className="mx-auto flex min-h-screen w-full max-w-md flex-col gap-4 px-4 py-4">
        {/* Top Contextual App Bar */}
        <header className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Go back"
              onClick={() => router.push("/")}
              className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-[#BDC9C1] bg-white text-[#181C1C] transition-colors hover:bg-[#F1F4F3] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#005D42]"
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
            </button>
            <div className="flex flex-col">
              <span className="text-base font-semibold leading-tight text-[#181C1C]">Gate Pass</span>
              <span className="text-xs text-[#3E4943]">New Year&apos;s Eve 2027</span>
            </div>
          </div>

          <span
            role="status"
            className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-[11px] font-semibold uppercase tracking-wide"
            style={{ backgroundColor: statusMeta.bg, color: statusMeta.text }}
          >
            {ticket?.status === "CANCELLED" ? (
              <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <BadgeCheck className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            {statusMeta.label}
          </span>
        </header>

        <main className="flex flex-1 flex-col gap-4">
          {error && (
            <div role="alert" className="rounded-2xl border border-[#BA1A1A]/30 bg-[#FFDAD6] p-4 text-sm font-medium text-[#93000A]">
              {error}
            </div>
          )}

          {!ticket && !error && (
            <div className="h-[520px] w-full animate-pulse rounded-3xl border border-[#BDC9C1] bg-white" />
          )}

          {ticket && (
            <>
              {/* Primary Wallet Pass Card */}
              <article className="w-full overflow-hidden rounded-3xl border border-[#BDC9C1] bg-white text-[#181C1C] shadow-[0_12px_32px_-8px_rgba(0,33,21,0.10)]">
                {/* Clean Top Status Border */}
                <div
                  className="h-3 w-full"
                  aria-hidden="true"
                  style={{
                    backgroundColor:
                      ticket.status === "CANCELLED"
                        ? "#BA1A1A"
                        : admitsRemaining === 0
                          ? "#3E4943"
                          : "#005D42",
                  }}
                />

                {/* Event Header */}
                <div className="flex flex-col gap-1 border-b border-dashed border-[#BDC9C1] px-5 py-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-[#9B4500]">
                    Dec 31st • New Year&apos;s Eve • Hyderabad
                  </p>
                  <h1 className="text-[30px] font-bold leading-[34px] tracking-tight text-[#181C1C]">
                    {ticket.event_title}
                  </h1>
                </div>

                {/* QR Code Centerpiece */}
                <div className="flex flex-col items-center gap-2.5 border-b border-dashed border-[#BDC9C1] px-5 py-4">
                  <div className="flex items-center justify-center rounded-2xl border border-[#BDC9C1] bg-white p-2.5">
                    <QRCodeCanvas id="master-qr-canvas" value={ticket.qr_token} size={148} level="H" />
                  </div>

                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3E4943]">
                      Entry Code
                    </span>
                    <span className="font-mono text-xl font-bold tracking-wider tabular-nums text-[#181C1C]">
                      {ticket.ticket_code}
                    </span>
                  </div>
                </div>

                {/* Guest & Booking Details Table */}
                <div className="grid grid-cols-2 gap-3 bg-[#F1F4F3] px-5 py-3.5">
                  <div className="flex flex-col gap-0.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3E4943]">
                      Guest
                    </span>
                    <span className="truncate text-base font-semibold text-[#181C1C]">
                      {ticket.buyer_name}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3E4943]">
                      Booking Ref
                    </span>
                    <span className="font-mono text-xs font-medium tabular-nums text-[#181C1C]">
                      {ticket.booking_ref}
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3E4943]">
                      Total Admits
                    </span>
                    <span className="text-base font-semibold tabular-nums text-[#181C1C]">
                      {ticket.admits_total} (Used: {ticket.admits_used})
                    </span>
                  </div>
                  <div className="flex flex-col gap-0.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3E4943]">
                      Gate Zone
                    </span>
                    <span className="truncate text-base font-semibold text-[#181C1C]">
                      {hasVip ? "VIP Express Gate" : "Gate 2 • Main"}
                    </span>
                  </div>
                </div>

                {/* Pass Breakdown */}
                {ticket.items.length > 0 && (
                  <div className="border-t border-[#BDC9C1] bg-[#F7FAF9] px-5 py-2.5 text-xs text-[#3E4943]">
                    {ticket.items.map((item, idx) => (
                      <div key={idx} className="flex items-center justify-between py-0.5">
                        <span>
                          {item.quantity} × {item.tier_name} ({item.phase_type === "EARLY_BIRD" ? "Early Bird" : "Fixed"})
                        </span>
                        <span className="font-mono font-semibold text-[#181C1C]">
                          ₹{item.line_total.toLocaleString("en-IN")}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {/* Entry Scan Note */}
                <div className="flex items-center gap-2 border-t border-[#BDC9C1] bg-white px-5 py-2.5">
                  <QrCode className="h-4 w-4 shrink-0 text-[#005D42]" aria-hidden="true" />
                  <p className="text-xs text-[#3E4943]">
                    The ticket will be scanned at the entry point
                  </p>
                </div>
              </article>

              {/* Venue & Embedded Map Card */}
              <article className="flex w-full flex-col gap-3 rounded-2xl border border-[#BDC9C1] bg-white p-4 text-[#181C1C]">
                <header className="flex items-start gap-3">
                  <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-[#005D42]" aria-hidden="true" />
                  <div className="min-w-0 flex-1 flex-col gap-0.5">
                    <h2 className="text-base font-semibold text-[#181C1C]">{ticket.event_venue}</h2>
                    {ticket.event_venue_address && (
                      <p className="text-xs text-[#3E4943]">{ticket.event_venue_address}</p>
                    )}
                    <p className="mt-0.5 text-xs text-[#3E4943]">
                      {ticket.venue_contact?.schedule_label?.trim() ||
                        `${formatEventDate(ticket.event_start_time)} • Gates open 7:00 PM IST`}
                    </p>
                  </div>
                </header>

                <div className="no-print overflow-hidden rounded-xl border border-[#BDC9C1] bg-[#F1F4F3]">
                  <iframe
                    title={`Map for ${ticket.event_venue}`}
                    src={buildVenueMapEmbedUrl({
                      venue: ticket.event_venue,
                      venueAddress: ticket.event_venue_address,
                      mapQuery: ticket.venue_contact?.map_query,
                      latitude: ticket.venue_contact?.latitude,
                      longitude: ticket.venue_contact?.longitude,
                    })}
                    loading="lazy"
                    referrerPolicy="no-referrer-when-downgrade"
                    className="h-52 w-full border-0"
                  />
                </div>

                <div className="no-print flex flex-wrap gap-2">
                  <a
                    href={buildVenueDirectionsUrl({
                      venue: ticket.event_venue,
                      venueAddress: ticket.event_venue_address,
                      mapQuery: ticket.venue_contact?.map_query,
                      latitude: ticket.venue_contact?.latitude,
                      longitude: ticket.venue_contact?.longitude,
                      googleMapsUrl: ticket.venue_contact?.google_maps_url,
                    })}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#005D42] bg-[#F7FAF9] px-3 py-2.5 text-xs font-semibold text-[#005D42] transition-colors hover:bg-[#D9E5DD]"
                  >
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    Open Directions in Google Maps
                  </a>
                  {ticket.venue_contact?.contact_phone && (
                    <a
                      href={`tel:${ticket.venue_contact.contact_phone.replace(/[^\d+]/g, "")}`}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#BDC9C1] bg-white px-3 py-2.5 text-xs font-semibold text-[#181C1C] transition-colors hover:bg-[#F1F4F3]"
                    >
                      <Phone className="h-3.5 w-3.5 shrink-0 text-[#005D42]" aria-hidden="true" />
                      {ticket.venue_contact.contact_phone}
                    </a>
                  )}
                </div>
              </article>

              {/* Download PDF Pass Action */}
              <button
                type="button"
                onClick={downloadPdf}
                className="no-print inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-[#005D42] py-3.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[#047857]"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                Download PDF Pass
              </button>
            </>
          )}
        </main>

        {/* Footer Tech Attribution & Pass ID */}
        <footer className="flex flex-col items-center gap-1 pb-4 pt-2 text-center">
          <p className="text-xs text-[#3E4943]">Tech Partner &amp; Powered by Rudvay Tech</p>
          {ticket && (
            <p className="font-mono text-[11px] tabular-nums text-[#3E4943]">
              Pass ID: {ticket.id}
            </p>
          )}
        </footer>
      </div>
    </div>
  );
}
