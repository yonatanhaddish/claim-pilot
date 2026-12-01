"use client";

/**
 * The frame around every signed-in page.
 *   desktop  sticky top bar: logo, navigation, "New claim", who's signed in
 *   phone    slim top bar + a bottom tab bar (like a native app)
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { RequireAuth, useAuth, useMe } from "./auth-provider";
import { ChartIcon, InboxIcon, LogoutIcon, PlusIcon } from "./icons";
import { Logo, LogoMark } from "./logo";

type NavItem = { href: string; label: string; icon: typeof InboxIcon };

function useNav(): NavItem[] {
  const me = useMe();
  const items: NavItem[] = [
    { href: "/claims", label: "Claims", icon: InboxIcon },
    { href: "/claims/new", label: "New claim", icon: PlusIcon },
  ];
  if (me.role === "supervisor") items.push({ href: "/metrics", label: "Metrics", icon: ChartIcon });
  return items;
}

function useIsActive() {
  const pathname = usePathname();
  return (href: string) =>
    href === "/claims"
      ? pathname === "/claims" || (pathname.startsWith("/claims/") && pathname !== "/claims/new")
      : pathname.startsWith(href);
}

function TopBar() {
  const me = useMe();
  const { signOut } = useAuth();
  const nav = useNav();
  const isActive = useIsActive();
  const email = me.email ?? "";
  const initial = (email.charAt(0) || "?").toUpperCase();

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 sm:h-16 sm:px-6">
        <Link href="/claims" aria-label="ClaimPilot AI, claim queue" className="shrink-0">
          <Logo className="hidden sm:inline-flex" />
          <LogoMark className="h-8 w-8 sm:hidden" />
        </Link>

        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {nav
            .filter((item) => item.href !== "/claims/new")
            .map((item) => {
              const active = isActive(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-brand-50 text-brand-800"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
        </nav>

        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <Link href="/claims/new" className="btn-primary hidden md:inline-flex">
            <PlusIcon className="h-4 w-4" />
            New claim
          </Link>
          <div className="flex items-center gap-2.5 rounded-xl py-1 pr-1 pl-1 sm:border sm:border-slate-200 sm:pr-3">
            <span
              aria-hidden="true"
              className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-semibold text-white"
            >
              {initial}
            </span>
            <span className="hidden min-w-0 flex-col leading-tight sm:flex">
              <span className="max-w-44 truncate text-sm font-medium text-slate-900">
                {email || "Signed in"}
              </span>
              <span className="text-xs text-slate-500 capitalize">{me.role}</span>
            </span>
          </div>
          <button
            type="button"
            onClick={signOut}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900"
            title="Sign out"
          >
            <LogoutIcon className="h-5 w-5" />
            <span className="sr-only">Sign out</span>
          </button>
        </div>
      </div>
    </header>
  );
}

function BottomTabs() {
  const nav = useNav();
  const isActive = useIsActive();
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      <ul className="mx-auto flex max-w-md">
        {nav.map((item) => {
          const active = isActive(item.href);
          return (
            <li key={item.href} className="flex-1">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium ${
                  active ? "text-brand-700" : "text-slate-500"
                }`}
              >
                <item.icon className="h-6 w-6" />
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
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
      <div className="flex min-h-full flex-1 flex-col bg-slate-50">
        <TopBar />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-5 pb-28 sm:px-6 sm:pt-8 md:pb-10">
          {supervisorOnly ? <RequireAuth supervisorOnly>{children}</RequireAuth> : children}
        </main>
        <footer className="mx-auto hidden w-full max-w-7xl px-6 pb-6 text-xs text-slate-500 md:block">
          Synthetic demo data only. The AI drafts; a human decides.
        </footer>
        <BottomTabs />
      </div>
    </RequireAuth>
  );
}
