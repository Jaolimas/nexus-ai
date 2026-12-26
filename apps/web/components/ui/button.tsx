import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const variants = {
  primary:
    "bg-accent font-semibold text-white hover:bg-accent-strong dark:text-black",
  secondary: "bg-fill font-medium text-ink hover:bg-control/30",
  ghost: "font-medium text-muted hover:bg-fill hover:text-ink",
};

type ButtonProps = ComponentProps<"button"> & {
  variant?: keyof typeof variants;
};

export function buttonStyles(
  variant: keyof typeof variants = "secondary",
  className?: string,
) {
  return cn(
    "inline-flex min-h-10 items-center justify-center gap-2 rounded-full px-5 text-[15px] transition motion-safe:active:scale-[0.97] aria-disabled:opacity-60",
    variants[variant],
    className,
  );
}

export function Button({
  variant,
  className,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={buttonStyles(variant, className)}
      {...props}
    />
  );
}
