import Link from "next/link";
import type { ReactNode } from "react";

export function PageHeader({
  title,
  back,
  children,
}: {
  title: string;
  back?: { href: string; label: string };
  children?: ReactNode;
}) {
  return (
    <header className="mb-8">
      {back ? (
        <Link
          href={back.href}
          className="mb-3 inline-block text-[15px] text-accent underline-offset-4 hover:underline"
        >
          {back.label}
        </Link>
      ) : null}
      <h1 className="text-[2rem] leading-[1.1] sm:text-[2.5rem] font-semibold tracking-[-0.022em]">
        {title}
      </h1>
      {children ? (
        <div className="mt-3 max-w-[60ch] text-[17px] leading-relaxed text-muted">
          {children}
        </div>
      ) : null}
    </header>
  );
}
