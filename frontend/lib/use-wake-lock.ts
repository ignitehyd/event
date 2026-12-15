"use client";

import { useEffect } from "react";

interface WakeLockSentinelLike {
  released: boolean;
  release: () => Promise<void>;
}

interface NavigatorWithWakeLock {
  wakeLock?: {
    request: (type: "screen") => Promise<WakeLockSentinelLike>;
  };
}

/** Keep mobile screen awake while active QR camera scanner or counter session runs. */
export function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active || typeof navigator === "undefined") return;
    const wakeLockApi = (navigator as NavigatorWithWakeLock).wakeLock;
    if (!wakeLockApi) return;

    let sentinel: WakeLockSentinelLike | null = null;
    let disposed = false;

    const acquire = () => {
      if (disposed || document.visibilityState !== "visible") return;
      wakeLockApi
        .request("screen")
        .then((next) => {
          if (disposed) {
            next.release().catch(() => {});
            return;
          }
          sentinel = next;
        })
        .catch(() => {});
    };

    acquire();
    const handleVisibility = () => {
      if (document.visibilityState === "visible") acquire();
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      disposed = true;
      document.removeEventListener("visibilitychange", handleVisibility);
      if (sentinel && !sentinel.released) {
        sentinel.release().catch(() => {});
      }
    };
  }, [active]);
}
