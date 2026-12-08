import React from 'react';
import {
  createContext,
  type FormEvent,
  type PropsWithChildren,
  type ReactNode,
  useCallback,
  useContext,
  useState,
} from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

type ConfirmOptions = {
  title: string;
  message: ReactNode;
  ok?: string;
  cancel?: string;
  danger?: boolean;
};

type Toast = { id: number; message: string; kind: 'positive' | 'negative' | 'warning' };
type UiContextValue = {
  notify: (message: string, kind?: Toast['kind']) => void;
  confirm: (options: ConfirmOptions) => Promise<boolean>;
};

const UiContext = createContext<UiContextValue | null>(null);

export function UiProvider({ children }: PropsWithChildren) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [confirmation, setConfirmation] = useState<
    (ConfirmOptions & { resolve: (value: boolean) => void }) | null
  >(null);

  const notify = useCallback((message: string, kind: Toast['kind'] = 'positive') => {
    const id = Date.now() + Math.random();
    setToasts((items) => [...items, { id, message, kind }]);
    window.setTimeout(
      () => setToasts((items) => items.filter((item) => item.id !== id)),
      6000,
    );
  }, []);

  const confirm = useCallback(
    (options: ConfirmOptions) =>
      new Promise<boolean>((resolve) => setConfirmation({ ...options, resolve })),
    [],
  );

  const finishConfirm = (value: boolean) => {
    confirmation?.resolve(value);
    setConfirmation(null);
  };

  return (
    <UiContext.Provider value={{ notify, confirm }}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {toasts.map((toast) => (
          <div className={`toast toast-${toast.kind}`} key={toast.id}>
            {toast.kind === 'positive' ? <CheckCircle2 /> : <AlertCircle />}
            <span>{toast.message}</span>
            <button
              aria-label="Dismiss"
              className="icon-button"
              onClick={() =>
                setToasts((items) => items.filter((item) => item.id !== toast.id))
              }
            >
              <X />
            </button>
          </div>
        ))}
      </div>
      {confirmation && (
        <Modal onClose={() => finishConfirm(false)} size="small">
          <div className="dialog-title">{confirmation.title}</div>
          <div className="dialog-message">{confirmation.message}</div>
          <div className="dialog-actions">
            <button className="button ghost" onClick={() => finishConfirm(false)}>
              {confirmation.cancel ?? 'Cancel'}
            </button>
            <button
              className={`button ${confirmation.danger ? 'danger' : 'primary'}`}
              onClick={() => finishConfirm(true)}
            >
              {confirmation.ok ?? 'Continue'}
            </button>
          </div>
        </Modal>
      )}
    </UiContext.Provider>
  );
}

export function useUi() {
  const context = useContext(UiContext);
  if (!context) throw new Error('useUi must be used inside UiProvider.');
  return context;
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function Card({
  children,
  className = '',
}: PropsWithChildren<{ className?: string }>) {
  return <section className={`card ${className}`}>{children}</section>;
}

export function CardHeader({
  title,
  subtitle,
  icon,
  tone = 'primary',
  actions,
}: {
  title: string;
  subtitle?: string;
  icon?: ReactNode;
  tone?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="card-header">
      <div className="card-heading">
        {icon && <span className={`icon-tile tone-${tone}`}>{icon}</span>}
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="card-actions">{actions}</div>}
    </div>
  );
}

export function Pill({
  children,
  tone = 'slate',
  icon,
}: PropsWithChildren<{ tone?: string; icon?: ReactNode }>) {
  return (
    <span className={`pill ${icon ? 'no-dot' : ''} tone-${tone}`}>
      {icon}
      {children}
    </span>
  );
}

export function Callout({
  title,
  kind = 'info',
  children,
}: PropsWithChildren<{ title?: string; kind?: 'info' | 'warning' | 'danger' }>) {
  return (
    <div className={`callout callout-${kind}`}>
      {kind === 'info' ? <Info /> : <AlertCircle />}
      <div>
        {title && <strong>{title}</strong>}
        <div className="callout-content">{children}</div>
      </div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  hint,
  action,
}: {
  icon: ReactNode;
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <Card className="empty-state">
      <span className="icon-tile tone-primary large">{icon}</span>
      <h2>{title}</h2>
      {hint && <p>{hint}</p>}
      {action}
    </Card>
  );
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="loading-state">
      <span className="spinner" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : 'Something went wrong.';
  return (
    <Callout kind="danger" title="Something went wrong">
      {message}
    </Callout>
  );
}

export function Field({
  label,
  children,
  className = '',
  hint,
}: PropsWithChildren<{ label: string; className?: string; hint?: string }>) {
  return (
    <label className={`field ${className}`}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Modal({
  children,
  onClose,
  size = 'medium',
}: PropsWithChildren<{ onClose: () => void; size?: 'small' | 'medium' | 'large' }>) {
  const onSubmit = (event: FormEvent) => event.preventDefault();
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div
        aria-modal="true"
        className={`modal modal-${size}`}
        onMouseDown={(event) => event.stopPropagation()}
        role="dialog"
      >
        <form onSubmit={onSubmit}>{children}</form>
      </div>
    </div>
  );
}

export function statusTone(status: string) {
  if (status === 'Applied') return 'sky';
  if (status === 'Interview') return 'violet';
  if (status === 'Closed - Hired') return 'mint';
  if (status === 'Closed - Rejected') return 'rose';
  return 'slate';
}
