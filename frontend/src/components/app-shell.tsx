"use client";

/**
 * The frame around every signed-in page.
 *   large screens (≥1024 px)  fixed left sidebar: logo, "New claim", navigation,
 *                             and who's signed in with "Sign out" at the bottom
 *   phones and tablets        slim top bar + a bottom tab bar (like a native app)
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { RequireAuth, useAuth, useMe } from "./auth-provider";
import { ChartIcon, InboxIcon, LogoutIcon, PlusIcon } from "./icons";
import { Logo } from "./logo";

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

/** The signed-in user's initial in a square, e.g. "A" for adjuster@... */
function Avatar({ email }: { email: string }) {
  return (
    <span
      aria-hidden="true"
      className="flex h-9 w-9 shrink-0 items-center justify-center bg-brand-700 text-sm font-semibold text-white"
    >
      {(email.charAt(0) || "?").toUpperCase()}
    </span>
  );
}

function SignOutButton() {
  const { signOut } = useAuth();
  return (
    <button
      type="button"
      onClick={signOut}
      className="inline-flex h-9 w-9 shrink-0 items-center justify-center text-slate-500 hover:bg-slate-100 hover:text-slate-900"
      title="Sign out"
    >
      <LogoutIcon className="h-5 w-5" />
      <span className="sr-only">Sign out</span>
    </button>
  );
}

function Sidebar() {
  const me = useMe();
  const nav = useNav();
  const isActive = useIsActive();
  const email = me.email ?? "";

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-black/10 bg-white lg:flex">
      <div className="flex h-16 items-center border-b border-black/10 px-6">
        <Link href="/claims" aria-label="ClaimPilot AI, claim queue">
          <Logo />
        </Link>
      </div>

      <div className="px-4 pt-5">
        <Link href="/claims/new" className="btn-primary w-full">
          <PlusIcon className="h-4 w-4" />
          New claim
        </Link>
      </div>

      <nav aria-label="Main" className="mt-6 flex-1 px-4">
        <p className="px-3 text-xs font-semibold tracking-wide text-slate-400 uppercase">Menu</p>
        <ul className="mt-2 space-y-1">
          {nav
            .filter((item) => item.href !== "/claims/new")
            .map((item) => {
              const active = isActive(item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={`flex items-center gap-3 border-l-2 px-3 py-2.5 text-sm font-medium transition-colors ${
                      active
                        ? "border-brand-700 bg-brand-50 text-brand-800"
                        : "border-transparent text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                    }`}
                  >
                    <item.icon className="h-5 w-5" />
                    {item.label}
                  </Link>
                </li>
              );
            })}
        </ul>
      </nav>

      <div className="border-t border-black/10 p-4">
        <div className="flex items-center gap-3">
          <Avatar email={email} />
          <span className="flex min-w-0 flex-1 flex-col leading-tight">
            <span className="truncate text-sm font-medium text-slate-900">
              {email || "Signed in"}
            </span>
            <span className="text-xs text-slate-500 capitalize">{me.role}</span>
          </span>
          <SignOutButton />
        </div>
        <p className="mt-4 text-xs leading-5 text-slate-400">
          Synthetic demo data only. The AI drafts; a human decides.
        </p>
      </div>
    </aside>
  );
}

function TopBar() {
  const me = useMe();
  return (
    <header className="sticky top-0 z-30 border-b border-black/10 bg-white lg:hidden">
      <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
        <Link href="/claims" aria-label="ClaimPilot AI, claim queue" className="mr-auto">
          <Logo />
        </Link>
        <span className="hidden text-right leading-tight sm:flex sm:flex-col">
          <span className="max-w-56 truncate text-sm font-medium text-slate-900">{me.email}</span>
          <span className="text-xs text-slate-500 capitalize">{me.role}</span>
        </span>
        <Avatar email={me.email ?? ""} />
        <SignOutButton />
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
      className="fixed inset-x-0 bottom-0 z-30 border-t border-black/10 bg-white pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <ul className="mx-auto flex max-w-lg">
        {nav.map((item) => {
          const active = isActive(item.href);
          return (
            <li key={item.href} className="flex-1">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex flex-col items-center gap-1 border-t-2 pt-2 pb-2.5 text-[11px] font-medium ${
                  active ? "border-brand-700 text-brand-800" : "border-transparent text-slate-500"
                }`}
              >
                <item.icon className="h-5 w-5" />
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
      <div className="flex min-h-dvh flex-1 flex-col lg:pl-64">
        <Sidebar />
        <TopBar />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 pt-5 pb-28 sm:px-6 sm:pt-8 lg:px-10 lg:pt-10 lg:pb-12">
          {supervisorOnly ? <RequireAuth supervisorOnly>{children}</RequireAuth> : children}
        </main>
        <BottomTabs />
      </div>
    </RequireAuth>
  );
}
