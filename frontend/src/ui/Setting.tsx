/** The building blocks of settings and admin pages: a group is a card with a heading, its rows are divided by a fine line. */
import { useId, type ReactNode } from "react";

interface SettingGroupProps {
  title?: string;
  hint?: ReactNode;
  /** Button that belongs to the whole group, next to its heading. */
  action?: ReactNode;
  /** A child for each row. */
  children: ReactNode;
}

export function SettingGroup({ title, hint, action, children }: SettingGroupProps) {
  return (
    <section className="space-y-3">
      {title !== undefined && <GroupHead title={title} hint={hint} action={action} />}
      <div className="card rows">{children}</div>
    </section>
  );
}

/** Heading of a group whose content is more than rows. */
export function GroupHead({ title, hint, action }: Pick<SettingGroupProps, "hint" | "action"> & { title: string }) {
  return (
    <div className="space-y-1">
      <div className="flex min-h-9 flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2>{title}</h2>
        {action}
      </div>
      {hint !== undefined && <p className="text-sm text-text-muted">{hint}</p>}
    </div>
  );
}

interface SettingRowProps {
  title: ReactNode;
  hint?: ReactNode;
  /** What is set or done, at the right edge. */
  children?: ReactNode;
  /** What needs the whole width, like a slider. */
  below?: ReactNode;
  error?: string | null;
}

export function SettingRow({ title, hint, children, below, error }: SettingRowProps) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="font-semibold">{title}</p>
          {hint !== undefined && <p className="mt-0.5 text-sm text-text-muted wrap-anywhere">{hint}</p>}
        </div>
        {children}
      </div>
      {below}
      <RowError error={error} />
    </div>
  );
}

interface SwitchRowProps {
  title: string;
  hint?: ReactNode;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
  below?: ReactNode;
  error?: string | null;
}

export function SwitchRow({ title, hint, checked, disabled, onChange, below, error }: SwitchRowProps) {
  const id = useId();
  return (
    <div className="space-y-3">
      <label className="flex items-center justify-between gap-6">
        <span>
          <span className="block font-semibold">{title}</span>
          {hint !== undefined && (
            <span id={id} className="mt-0.5 block text-sm text-text-muted">
              {hint}
            </span>
          )}
        </span>
        <input
          type="checkbox"
          className="switch"
          aria-label={title}
          aria-describedby={hint === undefined ? undefined : id}
          checked={checked}
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
        />
      </label>
      {below}
      <RowError error={error} />
    </div>
  );
}

function RowError({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return (
    <p className="text-sm text-danger" role="alert">
      {error}
    </p>
  );
}

/** Names and values, like the version and the last check. */
export function Facts({ rows }: { rows: ReadonlyArray<[string, ReactNode]> }) {
  return (
    <dl className="space-y-2 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4">
          <dt className="min-w-0 text-text-muted">{label}</dt>
          <dd className="max-w-2/3 shrink-0 truncate text-right font-medium tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
