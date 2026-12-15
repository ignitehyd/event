"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { Download, Share2, Smartphone, X } from "lucide-react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

const subscribeNoop = () => () => {};
const getTrue = () => true;
const getFalse = () => false;

function subscribeStandalone(callback: () => void) {
  const mql = window.matchMedia("(display-mode: standalone)");
  mql.addEventListener("change", callback);
  window.addEventListener("appinstalled", callback);
  return () => {
    mql.removeEventListener("change", callback);
    window.removeEventListener("appinstalled", callback);
  };
}

function getStandaloneSnapshot() {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    Boolean((window.navigator as Navigator & { standalone?: boolean }).standalone)
  );
}

function getIosSnapshot() {
  return /iphone|ipad|ipod/i.test(window.navigator.userAgent);
}

export function StaffInstallPrompt({ compact = false }: { compact?: boolean }) {
  const mounted = useSyncExternalStore(subscribeNoop, getTrue, getFalse);
  const isStandalone = useSyncExternalStore(subscribeStandalone, getStandaloneSnapshot, getFalse);
  const isIos = useSyncExternalStore(subscribeNoop, getIosSnapshot, getFalse);

  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [installing, setInstalling] = useState(false);
  const [showInstructions, setShowInstructions] = useState(false);

  useEffect(() => {
    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      setDeferredPrompt(event as BeforeInstallPromptEvent);
    };

    const handleAppInstalled = () => {
      setDeferredPrompt(null);
      setShowInstructions(false);
    };

    window.addEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
    window.addEventListener("appinstalled", handleAppInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", handleBeforeInstallPrompt);
      window.removeEventListener("appinstalled", handleAppInstalled);
    };
  }, []);

  if (!mounted || isStandalone) {
    return null;
  }

  async function handleInstallClick() {
    if (deferredPrompt) {
      setInstalling(true);
      try {
        await deferredPrompt.prompt();
        const choice = await deferredPrompt.userChoice;
        if (choice.outcome === "accepted") {
          setDeferredPrompt(null);
        }
      } finally {
        setInstalling(false);
      }
      return;
    }
    setShowInstructions((open) => !open);
  }

  if (compact) {
    return (
      <div className="relative">
        <button
          type="button"
          onClick={handleInstallClick}
          disabled={installing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 transition hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-600"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          {installing ? "Installing..." : "Install App"}
        </button>

        {showInstructions && (
          <div className="panel absolute right-0 z-50 mt-2 w-72 border border-amber-300 bg-white p-4 text-left shadow-xl">
            <div className="flex items-start justify-between gap-2">
              <p className="text-xs font-bold tracking-wider text-amber-900 uppercase">Install Staff Portal App</p>
              <button
                type="button"
                onClick={() => setShowInstructions(false)}
                aria-label="Close install instructions"
                className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              {isIos
                ? "In Safari, tap the Share icon at the bottom bar, then choose Add to Home Screen."
                : "Open your browser menu (⋮) and select Install app or Add to Home screen. Use localhost or HTTPS for one-tap install."}
            </p>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-amber-300/70 bg-amber-50/70 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-amber-400/50 bg-white text-amber-700">
            <Smartphone className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">Install IGNITE Staff App</p>
            <p className="text-xs leading-relaxed text-slate-600">
              Launch Admin Control Room, Box-Office Sales, and Gate/Food Scanners directly from your home screen.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleInstallClick}
          disabled={installing}
          className="button-secondary shrink-0 !border-amber-500/50 !bg-white !px-3.5 !py-2 !text-xs font-semibold text-amber-900 hover:!bg-amber-100"
        >
          {isIos ? <Share2 className="h-3.5 w-3.5" aria-hidden="true" /> : <Download className="h-3.5 w-3.5" aria-hidden="true" />}
          {installing ? "Installing..." : deferredPrompt ? "Install now" : "How to install"}
        </button>
      </div>

      {showInstructions && (
        <div className="mt-3 border-t border-amber-200 pt-3 text-xs leading-relaxed text-slate-700">
          {isIos ? (
            <p>
              <strong>iPhone / iPad (Safari):</strong> Tap the <strong>Share</strong> icon in Safari, scroll down, and tap{" "}
              <strong>Add to Home Screen</strong>.
            </p>
          ) : (
            <p>
              <strong>Android / Desktop:</strong> Tap your browser menu (<strong>⋮</strong>) and choose{" "}
              <strong>Install app</strong> or <strong>Add to Home screen</strong>. Note: mobile browsers require{" "}
              <strong>HTTPS</strong> (production domain or tunnel) to enable one-tap native install.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
