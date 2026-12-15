export interface RazorpaySuccessResponse {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

declare global {
  interface Window {
    Razorpay: new (options: Record<string, unknown>) => { open: () => void };
  }
}

export function loadRazorpayCheckoutScript(): Promise<void> {
  if (typeof window === "undefined") return Promise.reject(new Error("Browser required."));
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(
      'script[src="https://checkout.razorpay.com/v1/checkout.js"]'
    );
    if (existing) {
      existing.addEventListener(
        "load",
        () => (window.Razorpay ? resolve() : reject(new Error("Razorpay checkout failed to initialize."))),
        { once: true }
      );
      existing.addEventListener(
        "error",
        () => reject(new Error("Could not load Razorpay checkout.js. Check network or ad-blocker.")),
        { once: true }
      );
      window.setTimeout(() => {
        if (window.Razorpay) resolve();
      }, 300);
      return;
    }
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () =>
      window.Razorpay ? resolve() : reject(new Error("Razorpay checkout failed to initialize."));
    script.onerror = () => reject(new Error("Could not load Razorpay checkout.js. Check network or ad-blocker."));
    document.body.appendChild(script);
  });
}
