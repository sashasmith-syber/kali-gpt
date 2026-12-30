import React, { useEffect, useRef, useState } from 'react';
import { Lock, X, ShieldCheck, AlertCircle, Cloud } from 'lucide-react';
import { getApiErrorMessage, isSimulationMode, loginUser } from '../lib/api';
import type { AuthSession } from '../types';

interface AuthModalProps {
  onClose: () => void;
  onAuthenticated: (session: AuthSession) => void;
}

const USERNAME_ID = 'auth-username';
const PASSWORD_ID = 'auth-password';
const TITLE_ID = 'auth-modal-title';

export const AuthModal: React.FC<AuthModalProps> = ({
  onClose,
  onAuthenticated,
}) => {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const dialogRef = useRef<HTMLDivElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const sandboxMode = isSimulationMode();

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled])'
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    passwordRef.current?.focus();

    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await loginUser(username.trim(), password);
      onAuthenticated({
        username: username.trim(),
        accessToken: res.access_token,
      });
      onClose();
    } catch (err: unknown) {
      setError(
        getApiErrorMessage(
          err,
          'Authentication failed. Check credentials and backend status.'
        )
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={TITLE_ID}
        className="w-full max-w-md rounded-xl border border-border bg-card p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-acid/15 text-acid border border-acid/30">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h2 id={TITLE_ID} className="text-base font-semibold text-foreground">
                Authenticate Session
              </h2>
              <p className="text-xs text-muted">
                Required for protected command execution
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-muted hover:bg-white/5 hover:text-foreground transition-colors"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {sandboxMode && (
          <div className="mb-4 flex items-start gap-2 rounded-lg border border-cyber/40 bg-cyber/10 p-3 text-xs text-cyber">
            <Cloud className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              Cloud Sandbox preview session — any username and password signs
              you into a local demo session. Nothing is sent to a backend.
            </span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-lg border border-reaper/40 bg-reaper/10 p-3 text-xs text-reaper"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor={USERNAME_ID}
              className="block text-xs font-medium text-muted mb-1.5"
            >
              Username
            </label>
            <input
              id={USERNAME_ID}
              name="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              autoComplete="username"
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground outline-none focus:border-acid transition-colors"
            />
          </div>

          <div>
            <label
              htmlFor={PASSWORD_ID}
              className="block text-xs font-medium text-muted mb-1.5"
            >
              Password
            </label>
            <input
              ref={passwordRef}
              id={PASSWORD_ID}
              name="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              placeholder={
                sandboxMode ? 'Any password (sandbox only)' : 'Enter backend password'
              }
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground outline-none focus:border-acid transition-colors"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-border px-4 py-2 text-xs font-medium text-muted hover:text-foreground hover:bg-white/5 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !username || !password}
              className="inline-flex items-center gap-1.5 rounded-lg bg-acid px-4 py-2 text-xs font-semibold text-black hover:brightness-110 disabled:opacity-50 transition-all"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {submitting ? 'Signing in...' : 'Sign In'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
