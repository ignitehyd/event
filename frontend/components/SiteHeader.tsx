"use client";

import Image from "next/image";
import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { LifeBuoy, Sparkles, Ticket } from "lucide-react";

export function SiteHeader() {
  const prefersReducedMotion = useReducedMotion();

  return (
    <motion.header
      initial={prefersReducedMotion ? false : { y: -24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: prefersReducedMotion ? 0 : 0.5, ease: "easeOut" }}
      className="site-header no-print"
    >
      <div className="site-header-inner">
        <Link href="/" className="brand-lockup rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500">
          <Image
            src="/images/ignite-hyd-logo.jpg"
            alt=""
            width={40}
            height={40}
            sizes="40px"
            priority
            className="h-10 w-10 rounded-full border border-amber-700 object-cover shadow-sm transition-transform duration-300 group-hover:scale-105"
          />
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 text-sm font-extrabold tracking-[0.14em] text-slate-950">
              IGNITE.HYD <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-amber-700" />
            </div>
            <p className="brand-subtitle text-[10px] font-medium text-slate-500">
              Hyderabad · New Year&apos;s Eve
            </p>
          </div>
        </Link>

        <nav className="site-nav hidden md:flex" aria-label="Main navigation">
          <Link href="/#experience" className="site-nav-link" data-active="false">
            Event
          </Link>
          <Link href="/#tickets" className="site-nav-link" data-active="false">
            Passes
          </Link>
          <Link href="/support" className="site-nav-link" data-active="false">
            Support &amp; FAQs
          </Link>
          <Link href="/auth/login" className="site-nav-link" data-active="false">
            Staff portal
          </Link>
        </nav>

        <div className="flex items-center gap-2">
          <Link
            href="/support"
            aria-label="Support and FAQs"
            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 text-[10px] font-bold text-slate-800 shadow-xs transition hover:border-amber-500 hover:text-amber-700 sm:px-3.5 sm:text-xs"
          >
            <LifeBuoy aria-hidden="true" className="h-3.5 w-3.5 text-amber-600" />
            <span>Support</span>
          </Link>
          <Link
            href="/#tickets"
            aria-label="Choose ticket passes"
            className="button-primary button-accent ignite-header-cta !min-h-10 !px-3 !text-[10px] sm:!px-4 sm:!text-xs"
          >
            <Ticket aria-hidden="true" className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Choose passes</span>
            <span className="sm:hidden">Tickets</span>
          </Link>
        </div>
      </div>
    </motion.header>
  );
}
