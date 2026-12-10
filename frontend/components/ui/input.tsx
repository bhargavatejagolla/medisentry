import * as React from "react";
import { cn } from "@/lib/utils";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type = "text", ...props }, ref) => {
    return (
      <input
        type={type}
        ref={ref}
        className={cn(
          "flex h-9 w-full rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-sunken)] px-3 py-1.5 text-sm text-[var(--foreground)] placeholder:text-[var(--foreground-subtle)] transition-colors duration-[var(--duration-fast)] hover:border-[var(--border-strong)] disabled:cursor-not-allowed disabled:opacity-50 read-only:bg-[var(--surface)] read-only:text-[var(--foreground-muted)]",
          className
        )}
        {...props}
      />
    );
  }
);
Input.displayName = "Input";
