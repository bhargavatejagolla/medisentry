export function EmptyState({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-panel)] p-10 text-center">
      <div className="text-base font-medium text-[var(--color-text)]">{title}</div>
      {hint && (
        <div className="mt-2 text-sm text-[var(--color-muted)]">{hint}</div>
      )}
      {children && <div className="mt-4">{children}</div>}
    </div>
  );
}
