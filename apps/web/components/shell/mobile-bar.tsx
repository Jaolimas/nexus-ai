"use client";

import {
  FileText,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  Target,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Dialog } from "radix-ui";
import { useState } from "react";
import { PendingBadge } from "@/components/approvals/pending-badge";
import { Brand } from "@/components/brand";
import { buttonStyles } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { CurrentUser } from "@/services/api";
import { Account } from "./account";
import { Navigation } from "./navigation";

const shortcuts = [
  { href: "/dashboard", label: "Início", icon: LayoutDashboard },
  { href: "/missions", label: "Missões", icon: Target },
  { href: "/approvals", label: "Aprovações", icon: ShieldCheck },
  { href: "/reports", label: "Relatórios", icon: FileText },
];

const item =
  "relative flex min-h-13 w-full flex-col items-center justify-center gap-0.5 rounded-full text-[11px] font-medium transition-colors";

/** No celular, a barra flutua embaixo: quatro áreas do dia a dia e o menu com todas. */
export function MobileBar({ user }: { user: CurrentUser }) {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <nav
        aria-label="Atalhos"
        className="glass fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-30 mx-auto max-w-md rounded-full p-1 lg:hidden"
      >
        <ul className="grid grid-cols-5">
          {shortcuts.map(({ href, label, icon: Icon }) => {
            const inside = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={
                    pathname === href ? "page" : inside ? "true" : undefined
                  }
                  className={cn(item, inside && "bg-fill text-accent")}
                >
                  <Icon aria-hidden="true" className="size-5" />
                  {label}
                  {href === "/approvals" ? (
                    <span className="absolute top-0 left-1/2 ml-1 scale-90">
                      <PendingBadge />
                    </span>
                  ) : null}
                </Link>
              </li>
            );
          })}
          <li>
            <Dialog.Trigger aria-label="Abrir menu" className={item}>
              <Menu aria-hidden="true" className="size-5" />
              Menu
            </Dialog.Trigger>
          </li>
        </ul>
      </nav>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/25" />
        <Dialog.Content
          aria-describedby={undefined}
          className="glass glass-thick fixed inset-y-3 left-3 z-50 w-72 max-w-[85vw] rounded-[1.75rem]"
        >
          <div className="flex h-full flex-col scroll-fade gap-6 rounded-[inherit] px-3 pt-3">
            <div className="flex items-center justify-between pl-3">
              <Dialog.Title>
                <Brand />
              </Dialog.Title>
              <Dialog.Close
                aria-label="Fechar menu"
                className={buttonStyles("ghost", "size-11 px-0")}
              >
                <X aria-hidden="true" className="size-5" />
              </Dialog.Close>
            </div>
            <Navigation onNavigate={() => setOpen(false)} />
            <div className="mt-auto">
              <Account user={user} onNavigate={() => setOpen(false)} />
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
