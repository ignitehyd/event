"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowUpRight, LayoutDashboard, Menu, QrCode, Utensils, Wallet, WifiOff, X } from "lucide-react";
import { StaffInstallPrompt } from "@/components/StaffInstallPrompt";
import { getStaffLandingPath, getStaffNavigation } from "@/lib/staff-navigation";

function subscribeOnlineStatus(callback: () => void) {
  window.addEventListener("online", callback);
  window.addEventListener("offline", callback);
  return () => {
    window.removeEventListener("online", callback);
    window.removeEventListener("offline", callback);
  };
}

function getOnlineSnapshot() {
  return navigator.onLine;
}

function getOnlineServerSnapshot() {
  return true;
}

const MOBILE_TAB_META: Record<string, { shortLabel: string; icon: typeof LayoutDashboard }> = {
  "/admin": { shortLabel: "Portal", icon: LayoutDashboard },
  "/offline/sales": { shortLabel: "Sales", icon: Wallet },
  "/scanner/gate": { shortLabel: "Gate", icon: QrCode },
  "/scanner/food": { shortLabel: "Food", icon: Utensils },
};

export function StaffHeader({ authenticated = false, roles = [] }: { authenticated?: boolean; roles?: string[] }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const isOnline = useSyncExternalStore(subscribeOnlineStatus, getOnlineSnapshot, getOnlineServerSnapshot);

  const staffLinks = getStaffNavigation(roles);
  const homeHref = authenticated ? getStaffLandingPath(roles) : "/auth/login";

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
    <>
      <header className="site-header no-print">
        <div className="site-header-inner">
          <Link
            href={homeHref}
            className="brand-lockup rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500"
          >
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
              <span className="flex items-center gap-1.5 text-sm font-black tracking-[0.12em] text-slate-950">
                <span className="truncate">IGNITE.HYD</span>
                <span
                  aria-label={isOnline ? "Online" : "Offline"}
                  title={isOnline ? "Connected to live server" : "Offline"}
                  className={`inline-block h-2 w-2 shrink-0 rounded-full ${isOnline ? "bg-emerald-500" : "animate-pulse bg-rose-500"}`}
                />
              </span>
              <span className="brand-subtitle block text-[11px] font-medium text-slate-500">Event operations</span>
            </span>
          </Link>

          <nav className="site-nav hidden md:flex" aria-label="Staff portal">
            {authenticated &&
              staffLinks.map(({ href, label }) => {
                const isActive = pathname === href || pathname.startsWith(`${href}/`);
                return (
                  <Link
                    key={href}
                    href={href}
                    className="site-nav-link"
                    data-active={isActive}
                  >
                    {label}
                  </Link>
                );
              })}
            <Link
              href="/"
              className="site-nav-link inline-flex items-center gap-1.5"
              data-active={false}
            >
              Public site <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
            </Link>
            <StaffInstallPrompt compact />
          </nav>

          <div className="flex items-center gap-2 md:hidden">
            <StaffInstallPrompt compact />
            <button
              ref={menuButtonRef}
              type="button"
              aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={menuOpen}
              aria-controls="staff-mobile-navigation"
              onClick={() => setMenuOpen((open) => !open)}
              className="inline-flex h-10 w-10 items-center justify-center border border-slate-300 bg-white text-slate-700 transition hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-600"
            >
              {menuOpen ? <X aria-hidden="true" className="h-5 w-5" /> : <Menu aria-hidden="true" className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {!isOnline && (
          <div
            role="status"
            className="flex items-center justify-center gap-2 border-t border-rose-200 bg-rose-50 px-4 py-1.5 text-xs font-semibold text-rose-800"
          >
            <WifiOff className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>You are offline — reconnect to verify passes or record live sales.</span>
          </div>
        )}

        {menuOpen && (
          <nav
            id="staff-mobile-navigation"
            aria-label="Staff portal"
            className="border-t border-slate-200 bg-[#fbf9f4] px-4 py-3 md:hidden"
          >
            <div className="mx-auto flex max-w-7xl flex-col gap-1">
              {authenticated &&
                staffLinks.map(({ href, label }) => {
                  const isActive = pathname === href || pathname.startsWith(`${href}/`);
                  return (
                    <Link
                      key={href}
                      href={href}
                      data-active={isActive}
                      onClick={() => setMenuOpen(false)}
                      className="site-nav-link rounded-sm"
                    >
                      {label}
                    </Link>
                  );
                })}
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

      {authenticated && staffLinks.length > 0 && (
        <nav
          aria-label="Staff mobile app navigation"
          className="no-print fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-[#fbf9f4]/95 px-2 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden"
        >
          <div className="mx-auto flex max-w-md items-stretch justify-around gap-1 py-1.5">
            {staffLinks.map(({ href, label }) => {
              const isActive = pathname === href || pathname.startsWith(`${href}/`);
              const meta = MOBILE_TAB_META[href] ?? { shortLabel: label, icon: LayoutDashboard };
              const Icon = meta.icon;
              return (
                <Link
                  key={href}
                  href={href}
                  className={`flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-lg px-2 py-1.5 text-[11px] font-bold transition ${
                    isActive
                      ? "bg-[#17221e] text-[#f4e5b7]"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-950"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{meta.shortLabel}</span>
                </Link>
              );
            })}
          </div>
        </nav>
      )}
    </>
  );
}
