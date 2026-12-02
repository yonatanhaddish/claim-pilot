"use client";

/**
 * Who's signed in, and the way out.
 *   AccountCard  bottom of the desktop sidebar: avatar, name, email, role, "Sign out"
 *   AccountMenu  phones/tablets: the avatar in the top bar opens a small panel
 *                with the same details (closes on outside click or Escape)
 */
import { useEffect, useId, useRef, useState } from "react";

import { useAuth, useMe } from "./auth-provider";
import { displayName } from "@/lib/format";

import { ChevronDownIcon, LogoutIcon } from "./icons";

function Avatar({ name, size = "h-10 w-10" }: { name: string; size?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center bg-brand-700 text-sm font-semibold text-white ${size}`}
    >
      {name.charAt(0).toUpperCase() || "?"}
    </span>
  );
}

function RoleBadge({ role }: { role: string }) {
  return (
    <span className="inline-flex border border-brand-200 bg-brand-50 px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-brand-800 uppercase">
      {role}
    </span>
  );
}

/** Avatar, name, role and full email (wraps instead of being cut off). */
function Identity() {
  const me = useMe();
  const name = displayName(me.email);
  return (
    <div className="flex items-start gap-3">
      <Avatar name={name} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-sm font-semibold text-slate-900">{name}</span>
          {/* demo logins are named after their role: don't say "Supervisor" twice */}
          {name.toLowerCase() !== me.role && <RoleBadge role={me.role} />}
        </div>
        {me.email && (
          <p className="mt-0.5 text-xs break-all text-slate-500" title={me.email}>
            {me.email}
          </p>
        )}
      </div>
    </div>
  );
}

function SignOutButton() {
  const { signOut } = useAuth();
  return (
    <button type="button" onClick={signOut} className="btn-secondary w-full">
      <LogoutIcon className="h-4 w-4" />
      Sign out
    </button>
  );
}

export function AccountCard() {
  return (
    <section aria-label="Your account" className="space-y-3">
      <Identity />
      <SignOutButton />
    </section>
  );
}

export function AccountMenu() {
  const me = useMe();
  const name = displayName(me.email);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={panelId}
        className={`flex items-center gap-2 border py-1 pr-2 pl-1 transition-colors ${
          open ? "border-black/15 bg-slate-50" : "border-transparent hover:bg-slate-50"
        }`}
      >
        <Avatar name={name} size="h-8 w-8" />
        <span className="hidden text-sm font-medium text-slate-900 sm:inline">{name}</span>
        <ChevronDownIcon
          className={`h-4 w-4 text-slate-500 transition-transform ${open ? "rotate-180" : ""}`}
        />
        <span className="sr-only">Account</span>
      </button>
      {open && (
        <div
          id={panelId}
          className="absolute top-full right-0 z-40 mt-2 w-72 max-w-[calc(100vw-2rem)] border border-black/10 bg-white p-4 shadow-lg shadow-black/10"
        >
          <AccountCard />
        </div>
      )}
    </div>
  );
}
