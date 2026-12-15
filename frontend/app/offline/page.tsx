"use client";

import Image from "next/image";
import Link from "next/link";
import { RefreshCw, WifiOff } from "lucide-react";

export default function OfflinePage() {
  return (
    <div className="staff-theme flex min-h-screen items-center justify-center px-4 py-12">
      <div className="panel w-full max-w-md space-y-6 p-7 text-center">
        <div className="mx-auto flex w-fit items-center gap-3">
          <Image
            src="/images/ignite-hyd-logo.jpg"
            alt="IGNITE.HYD"
            width={40}
            height={40}
            className="h-10 w-10 rounded-xl border border-amber-500/30 object-cover"
          />
          <div className="text-left">
            <p className="text-sm font-bold tracking-[0.14em] text-slate-900 uppercase">IGNITE.HYD</p>
            <p className="text-xs text-slate-500">Staff Operations App</p>
          </div>
        </div>

        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl border border-amber-300 bg-amber-50 text-amber-700">
          <WifiOff className="h-6 w-6" aria-hidden="true" />
        </div>

        <div className="space-y-2">
          <h1 className="text-xl font-bold text-slate-950">You are currently offline</h1>
          <p className="text-sm leading-relaxed text-slate-600">
            Live pass verification, gate check-ins, and box-office sales require an active network connection to sync with the event server.
          </p>
        </div>

        <div className="flex flex-col gap-2.5 sm:flex-row">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="button-primary button-accent flex-1 justify-center"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Retry connection
          </button>
          <Link href="/auth/login" className="button-secondary flex-1 justify-center">
            Staff Login
          </Link>
        </div>
      </div>
    </div>
  );
}
