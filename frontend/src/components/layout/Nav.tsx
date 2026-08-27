"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/lib/auth";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/conjunctions", label: "Conjunctions" },
  { href: "/analyze", label: "Analyze" },
  { href: "/reports", label: "Reports" },
  { href: "/model", label: "Model" },
];

export function Nav() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);

  const links = user?.is_admin ? [...LINKS, { href: "/admin", label: "Admin" }] : LINKS;

  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  return (
    <header className="sticky top-0 z-40 border-b border-hull bg-void/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <Link href="/dashboard" className="flex shrink-0 items-center gap-2.5">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden>
            <circle cx="12" cy="12" r="4.5" fill="#38bdf8" fillOpacity="0.9" />
            <ellipse
              cx="12"
              cy="12"
              rx="10.5"
              ry="4.5"
              stroke="#8494b0"
              strokeWidth="1.2"
              transform="rotate(-28 12 12)"
            />
            <circle cx="20.2" cy="7.6" r="1.6" fill="#fb923c" />
          </svg>
          <span className="hidden text-sm font-semibold tracking-tight sm:block">
            On-Orbit Collision Predictor
          </span>
          <span className="text-sm font-semibold tracking-tight sm:hidden">OOCP</span>
        </Link>

        <nav className="ml-2 hidden items-center gap-1 md:flex">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={`rounded-lg px-3 py-1.5 text-sm transition-colors ${
                isActive(link.href)
                  ? "bg-hull/70 text-ink"
                  : "text-muted hover:bg-hull/40 hover:text-ink"
              }`}
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          {user && (
            <span className="hidden rounded-full border border-hull px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-muted lg:block">
              {user.role}
            </span>
          )}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-muted hover:bg-hull/40 hover:text-ink"
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent/20 text-xs font-semibold text-accent">
                {(user?.email ?? "?").charAt(0).toUpperCase()}
              </span>
              <span className="hidden max-w-[160px] truncate sm:block">{user?.email}</span>
            </button>

            {menuOpen && (
              <>
                {/* Click-away layer, so the menu closes on any outside click
                    without a document-level listener. */}
                <button
                  type="button"
                  className="fixed inset-0 z-10 cursor-default"
                  aria-hidden
                  tabIndex={-1}
                  onClick={() => setMenuOpen(false)}
                />
                <div
                  role="menu"
                  className="absolute right-0 z-20 mt-2 w-52 overflow-hidden rounded-xl border border-hull bg-panel shadow-xl"
                >
                  <div className="border-b border-hull px-4 py-3">
                    <p className="truncate text-sm text-ink">{user?.email}</p>
                    <p className="text-xs text-muted">{user?.organization || "No organization"}</p>
                  </div>
                  <Link
                    href="/profile"
                    onClick={() => setMenuOpen(false)}
                    className="block px-4 py-2.5 text-sm text-muted hover:bg-hull/50 hover:text-ink"
                    role="menuitem"
                  >
                    Profile & settings
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      void logout();
                    }}
                    className="block w-full px-4 py-2.5 text-left text-sm text-muted hover:bg-hull/50 hover:text-ink"
                    role="menuitem"
                  >
                    Sign out
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Mobile navigation: the primary links move below the bar. */}
      <nav className="flex gap-1 overflow-x-auto border-t border-hull px-4 py-2 md:hidden">
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-sm ${
              isActive(link.href) ? "bg-hull/70 text-ink" : "text-muted"
            }`}
          >
            {link.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

export default Nav;
