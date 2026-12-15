"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, KeyRound, LockKeyhole, ShieldCheck } from "lucide-react";
import { StaffHeader } from "@/components/StaffHeader";
import { StaffInstallPrompt } from "@/components/StaffInstallPrompt";
import { supabase } from "@/lib/supabase";
import { apiFetch } from "@/lib/api";
import { getStaffLandingPath } from "@/lib/staff-navigation";

export default function StaffLoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    supabase.auth
      .getSession()
      .then(async ({ data }) => {
        if (!active || !data.session?.access_token) return;
        const me = await apiFetch<{ roles?: string[] }>("/auth/me", {}, data.session.access_token);
        if (!active) return;
        const destination = getStaffLandingPath(me.roles || []);
        if (destination !== "/auth/login") {
          router.replace(destination);
        }
      })
      .catch(() => {
        // Stay on login screen if session expired or network unavailable
      });
    return () => {
      active = false;
    };
  }, [router]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { data, error: authErr } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
      if (authErr || !data.session) {
        throw new Error(authErr?.message || "Invalid staff credentials.");
      }

      const me = await apiFetch<{ roles: string[] }>("/auth/me", {}, data.session.access_token);
      const landingPath = getStaffLandingPath(me.roles);
      if (landingPath === "/auth/login") {
        await supabase.auth.signOut();
        throw new Error("This account does not have an active Ignite Hyd staff role.");
      }
      router.replace(landingPath);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="staff-theme flex min-h-screen flex-col">
      <StaffHeader />
      <main className="site-main flex flex-1 items-center justify-center">
        <div className="grid w-full max-w-4xl overflow-hidden border border-slate-300 bg-[#fbf9f4] shadow-[0_24px_70px_rgba(45,39,25,.11)] md:grid-cols-[.92fr_1.08fr]">
          <aside className="page-hero surface-grid flex min-h-[260px] flex-col justify-between rounded-none p-7 md:min-h-[560px] md:p-9">
            <div className="relative z-10">
              <p className="eyebrow !text-[#e5c86f]">Ignite Hyd · event operations</p>
              <h1 className="editorial-title mt-8 text-4xl md:text-5xl">
                Every great<br />night needs a<br /><span className="italic text-[#e2bd55]">great crew.</span>
              </h1>
              <p className="mt-5 max-w-xs text-xs leading-6 text-white/70">
                Your verified account opens only the tools assigned to your event role.
              </p>
            </div>
            <div className="relative z-10 flex items-center gap-3 border-t border-white/20 pt-5 text-[10px] font-bold uppercase tracking-[.13em] text-white/60">
              <ShieldCheck className="h-4 w-4 text-[#e5c86f]" /> Event operations · Secure access
            </div>
          </aside>

          <section className="p-7 md:p-10">
            <p className="eyebrow">Welcome back</p>
            <h2 className="editorial-title mt-3 text-3xl">Staff sign in</h2>
            <p className="mt-2 text-xs leading-5 text-slate-600">
              Use your assigned IGNITE.HYD staff account to continue.
            </p>

            <form onSubmit={handleLogin} className="mt-8 space-y-5">
              {error && (
                <div role="alert" className="border border-rose-300 bg-rose-50 p-3 text-xs font-semibold text-rose-800">
                  {error}
                </div>
              )}
              <div>
                <label htmlFor="staff-email" className="field-label">Work email</label>
                <input
                  id="staff-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="username"
                  placeholder="name@ignitehyd.in"
                  className="field-control"
                />
              </div>

              <div>
                <label htmlFor="staff-password" className="field-label">Password</label>
                <div className="relative">
                  <KeyRound aria-hidden="true" className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="staff-password"
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    placeholder="Your account password"
                    className="field-control !pl-10"
                  />
                </div>
              </div>

              <button type="submit" disabled={loading} className="button-primary button-accent w-full !min-h-[50px]">
                <LockKeyhole className="h-4 w-4" />
                {loading ? "Verifying your account..." : "Sign in securely"}
                <ArrowRight className="h-4 w-4" />
              </button>
              <p className="text-center text-[10px] leading-5 text-slate-500">
                Role permissions are checked by the event access service after authentication.
              </p>
            </form>

            <div className="mt-6">
              <StaffInstallPrompt />
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
