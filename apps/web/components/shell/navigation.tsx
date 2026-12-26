"use client";

import {
  Activity,
  BookOpen,
  Brain,
  Building2,
  ChartNoAxesColumn,
  ClipboardList,
  FileText,
  LayoutDashboard,
  Network,
  Plug,
  ScrollText,
  Shapes,
  ShieldCheck,
  Target,
  Users,
  Wallet,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { PendingBadge } from "@/components/approvals/pending-badge";
import { cn } from "@/lib/utils";

type Item = { href: string; label: string; icon: LucideIcon };

/** Só entram aqui áreas que funcionam. As demais chegam com suas sprints. */
const groups: { label: string; items: Item[] }[] = [
  {
    label: "Visão geral",
    items: [{ href: "/dashboard", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Organização",
    items: [
      { href: "/employees", label: "Funcionários", icon: Users },
      { href: "/departments", label: "Departamentos", icon: Building2 },
      { href: "/organization-chart", label: "Organograma", icon: Network },
    ],
  },
  {
    label: "Operações",
    items: [
      { href: "/missions", label: "Missões", icon: Target },
      { href: "/workflows", label: "Workflows", icon: Workflow },
      { href: "/tasks", label: "Tarefas", icon: ClipboardList },
      { href: "/approvals", label: "Aprovações", icon: ShieldCheck },
      { href: "/reports", label: "Relatórios", icon: FileText },
    ],
  },
  {
    label: "Inteligência",
    items: [
      { href: "/skills", label: "Skills", icon: Shapes },
      { href: "/knowledge", label: "Documentos", icon: BookOpen },
      { href: "/memory", label: "Memória", icon: Brain },
      { href: "/integrations", label: "Integrações", icon: Plug },
    ],
  },
  {
    label: "Desempenho",
    items: [
      { href: "/performance", label: "Indicadores", icon: ChartNoAxesColumn },
      { href: "/ai-costs", label: "Custos de IA", icon: Wallet },
    ],
  },
  {
    label: "Sistema",
    items: [
      { href: "/audit", label: "Auditoria", icon: ScrollText },
      { href: "/system", label: "Estado do sistema", icon: Activity },
    ],
  },
];

export function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const current = useRef<HTMLAnchorElement>(null);
  // Em telas baixas, a área aberta pode estar abaixo do que a barra mostra.
  useEffect(() => {
    current.current?.scrollIntoView?.({ block: "nearest" });
  }, [pathname]);
  return (
    <nav aria-label="Principal" className="grid gap-6">
      {groups.map((group) => (
        <div key={group.label}>
          <h2 className="px-3 text-[13px] font-semibold text-ink/70">
            {group.label}
          </h2>
          <ul className="mt-1.5 grid gap-0.5">
            {group.items.map(({ href, label, icon: Icon }) => {
              const inside =
                pathname === href || pathname.startsWith(`${href}/`);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    ref={inside ? current : undefined}
                    onClick={onNavigate}
                    aria-current={
                      pathname === href ? "page" : inside ? "true" : undefined
                    }
                    className={cn(
                      "flex min-h-9 scroll-my-14 items-center gap-3 rounded-2xl px-3 text-[15px] font-medium transition-colors",
                      inside
                        ? "bg-fill text-ink"
                        : "text-ink/80 hover:bg-fill hover:text-ink",
                    )}
                  >
                    <Icon aria-hidden="true" className="size-4.5 text-accent" />
                    {label}
                    {href === "/approvals" ? <PendingBadge /> : null}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
