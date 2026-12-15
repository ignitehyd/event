"use client";

import { Fragment } from "react";

interface MarqueeItem {
  text: string;
  href?: string;
  highlight?: boolean;
  tone?: "gold" | "orange";
}

const MARQUEE_ITEMS: MarqueeItem[] = [
  { text: "BOOK YOUR PASSES NOW", href: "#tickets", highlight: true },
  { text: "WELCOME 2027 IN STYLE", tone: "gold" },
  { text: "ONE NIGHT. ENDLESS MEMORIES.", tone: "orange" },
  { text: "LIMITED PASSES AVAILABLE", tone: "gold" },
];

function MarqueeSequence({ duplicate = false }: { duplicate?: boolean }) {
  return (
    <div className="flex shrink-0 items-center" aria-hidden={duplicate || undefined}>
      {[0, 1].map((loopIdx) => (
        <div key={loopIdx} className="flex shrink-0 items-center gap-4 px-2 sm:gap-6 sm:px-3">
          {MARQUEE_ITEMS.map((item) => (
            <Fragment key={`${loopIdx}-${item.text}`}>
              <span
                aria-hidden="true"
                className="promo-marquee-star text-[10px] text-[#FFB830] sm:text-xs"
              >
                ✦
              </span>
              {item.href ? (
                <a
                  href={item.href}
                  tabIndex={duplicate || loopIdx > 0 ? -1 : undefined}
                  className="promo-marquee-cta inline-flex items-center rounded-full border border-[#FFB830]/45 bg-[#1F170B]/90 px-3 py-0.5 text-[11px] font-extrabold tracking-[0.16em] text-[#FFB830] uppercase transition hover:border-[#FFB830] hover:text-[#FFF3D1] sm:text-xs"
                >
                  {item.text}
                </a>
              ) : (
                <span
                  className={`text-[11px] font-bold tracking-[0.16em] uppercase sm:text-xs ${
                    item.tone === "orange"
                      ? "promo-marquee-text-orange text-[#FF9A3C]"
                      : "promo-marquee-text-gold text-[#E5B84B]"
                  }`}
                >
                  {item.text}
                </span>
              )}
            </Fragment>
          ))}
        </div>
      ))}
    </div>
  );
}

export function PromoMarquee() {
  return (
    <div
      role="region"
      aria-label="IGNITE.HYD 2027 promotional announcements"
      className="promo-marquee-shell relative z-20 w-full overflow-hidden border-y border-[#4D3915]/85 bg-[#050507] py-2 select-none"
    >
      <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-8 bg-gradient-to-r from-[#050507] to-transparent sm:w-14" />
      <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-8 bg-gradient-to-l from-[#050507] to-transparent sm:w-14" />

      <div className="promo-marquee-track flex w-max items-center whitespace-nowrap">
        <MarqueeSequence />
        <MarqueeSequence duplicate />
      </div>
    </div>
  );
}
