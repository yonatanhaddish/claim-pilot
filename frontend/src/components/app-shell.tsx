"use client";

/** Top navigation for signed-in pages: links, who is logged in, sign out. */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { RequireAuth, useAuth, useMe } from "./auth-provider";

function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const active = href === "/claims" ? pathname === "/claims" : pathname.startsWith(href);
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`rounded-md px-3 py-1.5 text-sm font-medium ${
        active ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
      }`}
    >
      {children}
    </Link>
  );
}

function Header() {
  const me = useMe();
  const { signOut } = useAuth();
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Link href="/claims" className="text-base font-semibold text-slate-900">
          ClaimPilot <span className="text-blue-700">AI</span>
        </Link>
        <nav aria-label="Main" className="flex gap-1">
          <NavLink href="/claims">Claims</NavLink>
          <NavLink href="/claims/new">New claim</NavLink>
          {me.role === "supervisor" && <NavLink href="/metrics">Metrics</NavLink>}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span className="text-slate-600">
            {me.email} <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{me.role}</span>
          </span>
          <button
            type="button"
            onClick={signOut}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
          >
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}

export function AppShell({
  children,
  supervisorOnly = false,
}: {
  children: React.ReactNode;
  supervisorOnly?: boolean;
}) {
  return (
    <RequireAuth>
      <Header />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        {supervisorOnly ? <RequireAuth supervisorOnly>{children}</RequireAuth> : children}
      </main>
      <footer className="mx-auto w-full max-w-7xl px-4 pb-6 text-xs text-slate-500">
        Synthetic demo data only. The AI drafts; a human decides.
      </footer>
    </RequireAuth>
  );
}
