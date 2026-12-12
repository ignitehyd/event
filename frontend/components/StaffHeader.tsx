"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Menu, X } from "lucide-react";
import { getStaffNavigation } from "@/lib/staff-navigation";

export function StaffHeader({ authenticated = false, roles = [] }: { authenticated?: boolean; roles?: string[] }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const staffLinks = getStaffNavigation(roles);

  useEffect(() => {
    if (!menuOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [menuOpen]);

  return (
    <header className="site-header no-print">
      <div className="site-header-inner">
        <Link href="/" className="brand-lockup rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500">
          <Image
            src="/images/ignite-hyd-logo.jpg"
            alt=""
            width={40}
            height={40}
            sizes="40px"
            priority
            className="h-10 w-10 rounded-full border border-amber-700 object-cover"
          />
          <span>
            <span className="block truncate text-sm font-black tracking-[0.12em] text-slate-950">IGNITE.HYD</span>
            <span className="brand-subtitle block text-[11px] font-medium text-slate-500">Event operations</span>
          </span>
        </Link>

        <nav className="site-nav hidden md:flex" aria-label="Staff portal">
          {authenticated && staffLinks.map(({ href, label }) => (
            <Link key={href} href={href} className="site-nav-link" data-active={false}>
              {label}
            </Link>
          ))}
          <Link
            href="/"
            className="site-nav-link inline-flex items-center gap-1.5"
            data-active={false}
          >
            Public site <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        </nav>

        <button
          ref={menuButtonRef}
          type="button"
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={menuOpen}
          aria-controls="staff-mobile-navigation"
          onClick={() => setMenuOpen((open) => !open)}
          className="inline-flex h-10 w-10 items-center justify-center border border-slate-300 bg-white text-slate-700 transition hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-600 md:hidden"
        >
          {menuOpen ? <X aria-hidden="true" className="h-5 w-5" /> : <Menu aria-hidden="true" className="h-5 w-5" />}
        </button>
      </div>

      {menuOpen && (
        <nav
          id="staff-mobile-navigation"
          aria-label="Staff portal"
          className="border-t border-slate-200 bg-[#fbf9f4] px-4 py-3 md:hidden"
        >
          <div className="mx-auto flex max-w-7xl flex-col gap-1">
            {authenticated && staffLinks.map(({ href, label }) => (
              <Link
                key={href}
                href={href}
                onClick={() => setMenuOpen(false)}
                className="site-nav-link rounded-sm"
              >
                {label}
              </Link>
            ))}
            <Link
              href="/"
              onClick={() => setMenuOpen(false)}
              className="site-nav-link rounded-sm"
            >
              Public event site
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}
