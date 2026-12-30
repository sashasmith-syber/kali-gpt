import React, { useEffect, useRef, useState } from 'react';
import {
  Lock,
  X,
  ShieldCheck,
  AlertCircle,
  Cloud,
  KeyRound,
  ExternalLink,
  Copy,
  Check,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react';
import {
  getApiErrorMessage,
  isSimulationMode,
  loginUser,
  pollOwnerGitHubAuth,
  startOwnerGitHubAuth,
  startSandboxOwnerSession,
} from '../lib/api';
import type { AuthSession, GitHubDeviceStart } from '../types';

interface AuthModalProps {
  onClose: () => void;
  onAuthenticated: (session: AuthSession) => void;
}

const USERNAME_ID = 'auth-username';
const PASSWORD_ID = 'auth-password';
const TITLE_ID = 'auth-modal-title';
const OWNER_TITLE_ID = 'auth-owner-title';
const SANDBOX_OWNER_USERNAME = 'sashasmith-syber';

function formatCountdown(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

export const AuthModal: React.FC<AuthModalProps> = ({
  onClose,
  onAuthenticated,
}) => {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [showPasswordForm, setShowPasswordForm] = useState(false);
  const [ownerStarting, setOwnerStarting] = useState(false);
  const [ownerError, setOwnerError] = useState('');
  const [deviceFlow, setDeviceFlow] = useState<GitHubDeviceStart | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [copied, setCopied] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);
  const ownerButtonRef = useRef<HTMLButtonElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const codeRef = useRef<HTMLDivElement>(null);
  const sandboxMode = isSimulationMode();
  const flowId = deviceFlow?.flow_id ?? null;

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), a[href]'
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
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  useEffect(() => {
    if (flowId) {
      codeRef.current?.focus();
    } else if (showPasswordForm) {
      passwordRef.current?.focus();
    } else {
      ownerButtonRef.current?.focus();
    }
  }, [flowId, showPasswordForm]);

  useEffect(() => {
    if (!deviceFlow) return;
    let cancelled = false;
    let timer: number | undefined;
    let delayMs = Math.max(1000, deviceFlow.interval * 1000);

    const poll = async () => {
      try {
        const result = await pollOwnerGitHubAuth(deviceFlow.flow_id);
        if (cancelled) return;
        if (result.status === 'complete') {
          onAuthenticated({
            username: result.username || deviceFlow.owner_username,
            accessToken: result.access_token,
            role: result.role || 'owner',
            method: 'github_app',
          });
          onClose();
          return;
        }
        delayMs = Math.max(1000, (result.interval || deviceFlow.interval) * 1000);
        timer = window.setTimeout(poll, delayMs);
      } catch (err: unknown) {
        if (cancelled) return;
        setDeviceFlow(null);
        setOwnerError(
          getApiErrorMessage(
            err,
            'GitHub authorization could not be completed. Check the backend status and try again.'
          )
        );
      }
    };

    timer = window.setTimeout(poll, delayMs);
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [deviceFlow, onAuthenticated, onClose]);

  useEffect(() => {
    if (!deviceFlow) return;
    const expiresAt = Date.now() + deviceFlow.expires_in * 1000;
    const tick = window.setInterval(() => {
      const remaining = Math.max(0, Math.round((expiresAt - Date.now()) / 1000));
      setSecondsLeft(remaining);
      if (remaining <= 0) {
        window.clearInterval(tick);
        setDeviceFlow(null);
        setOwnerError(
          'The GitHub authorization request expired. Start a new sign-in.'
        );
      }
    }, 1000);
    return () => window.clearInterval(tick);
  }, [deviceFlow]);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 2000);
    return () => window.clearTimeout(timer);
  }, [copied]);

  const handleOwnerStart = async () => {
    setOwnerError('');
    setOwnerStarting(true);
    try {
      if (sandboxMode) {
        const res = await startSandboxOwnerSession();
        onAuthenticated({
          username: res.username ?? SANDBOX_OWNER_USERNAME,
          accessToken: res.access_token,
          role: res.role ?? 'owner',
          method: 'sandbox',
        });
        onClose();
        return;
      }
      const started = await startOwnerGitHubAuth();
      setSecondsLeft(started.expires_in);
      setDeviceFlow(started);
    } catch (err: unknown) {
      setOwnerError(
        getApiErrorMessage(
          err,
          'Could not start GitHub owner authorization. Check that the backend is running and GITHUB_APP_CLIENT_ID is set.'
        )
      );
    } finally {
      setOwnerStarting(false);
    }
  };

  const handleCancelFlow = () => {
    setDeviceFlow(null);
    setOwnerError('');
  };

  const handleCopyCode = async () => {
    if (!deviceFlow) return;
    try {
      await navigator.clipboard.writeText(deviceFlow.user_code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res = await loginUser(username.trim(), password);
      onAuthenticated({
        username: res.username ?? username.trim(),
        accessToken: res.access_token,
        role: res.role,
        method: sandboxMode ? 'sandbox' : 'password',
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
              Cloud Sandbox preview session — signs you into a local demo
              session. Nothing is sent to a backend and GitHub is not contacted.
            </span>
          </div>
        )}

        {ownerError && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-lg border border-reaper/40 bg-reaper/10 p-3 text-xs text-reaper"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{ownerError}</span>
          </div>
        )}

        {!deviceFlow && (
          <section
            aria-labelledby={OWNER_TITLE_ID}
            className="rounded-lg border border-acid/25 bg-acid/[0.04] p-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-acid" />
                <h3
                  id={OWNER_TITLE_ID}
                  className="text-sm font-semibold text-foreground"
                >
                  Owner / Admin access
                </h3>
              </div>
              <span className="rounded-md border border-acid/30 bg-acid/10 px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wide text-acid">
                No password
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-muted">
              Passwordless sign-in backed by GitHub App authorization. An owner
              session is only issued to the configured owner GitHub account that
              has access to the protected repository.
            </p>
            <button
              ref={ownerButtonRef}
              type="button"
              onClick={handleOwnerStart}
              disabled={ownerStarting}
              className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-acid px-4 py-2 text-xs font-semibold text-black hover:brightness-110 disabled:opacity-50 transition-all"
            >
              {ownerStarting ? (
                <LoaderCircle className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <ShieldCheck className="h-3.5 w-3.5" />
              )}
              {ownerStarting
                ? 'Starting GitHub authorization...'
                : sandboxMode
                  ? 'Enter Owner sandbox session'
                  : 'Continue with GitHub'}
            </button>
            <p className="mt-2 text-[11px] text-muted">
              {sandboxMode
                ? 'Cloud sandbox preview — creates a local demo owner session; GitHub is not contacted.'
                : 'You approve a one-time code on GitHub. No password is ever sent.'}
            </p>
          </section>
        )}

        {deviceFlow && (
          <section
            aria-labelledby={OWNER_TITLE_ID}
            className="rounded-lg border border-acid/25 bg-acid/[0.04] p-4 space-y-3"
          >
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-acid" />
              <h3 id={OWNER_TITLE_ID} className="text-sm font-semibold text-foreground">
                Authorize on GitHub
              </h3>
            </div>
            <p className="text-xs leading-relaxed text-muted">
              Open{' '}
              <a
                href={deviceFlow.verification_uri}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-acid underline decoration-acid/40 underline-offset-2 hover:decoration-acid"
              >
                {deviceFlow.verification_uri.replace(/^https:\/\//, '')}
                <ExternalLink className="h-3 w-3" />
              </a>{' '}
              and enter this one-time code as{' '}
              <span className="font-mono text-foreground">
                @{deviceFlow.owner_username}
              </span>
              :
            </p>
            <div
              ref={codeRef}
              tabIndex={-1}
              role="group"
              aria-label={`One-time GitHub device code ${deviceFlow.user_code}`}
              className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2.5 outline-none focus:border-acid"
            >
              <code className="font-mono text-lg font-semibold tracking-[0.2em] text-acid">
                {deviceFlow.user_code}
              </code>
              <button
                type="button"
                onClick={handleCopyCode}
                className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-[11px] font-medium text-muted hover:text-foreground hover:border-acid/50 transition-colors"
                aria-label={copied ? 'Code copied' : 'Copy one-time code'}
              >
                {copied ? (
                  <Check className="h-3 w-3 text-acid" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <div
              role="status"
              aria-live="polite"
              className="flex items-center gap-2 text-xs text-muted"
            >
              <LoaderCircle className="h-3.5 w-3.5 animate-spin text-acid" />
              <span>
                Waiting for GitHub authorization… code expires in{' '}
                <span className="font-mono text-foreground">
                  {formatCountdown(secondsLeft)}
                </span>
              </span>
            </div>
            <p className="text-[11px] leading-relaxed text-muted">
              The backend verifies the approving GitHub account is @
              {deviceFlow.owner_username} and has GitHub App access to{' '}
              <span className="font-mono text-foreground/80">
                {deviceFlow.owner_repo}
              </span>{' '}
              before issuing the owner session.
            </p>
            <button
              type="button"
              onClick={handleCancelFlow}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-foreground transition-colors"
            >
              <RefreshCw className="h-3 w-3" />
              Cancel and start over
            </button>
          </section>
        )}

        {!deviceFlow && (
          <div className="mt-4">
            {!showPasswordForm ? (
              <button
                type="button"
                onClick={() => {
                  setOwnerError('');
                  setShowPasswordForm(true);
                }}
                className="w-full rounded-lg border border-border px-3 py-2 text-xs font-medium text-muted hover:text-foreground hover:bg-white/5 transition-colors"
              >
                Sign in with password for other accounts
              </button>
            ) : (
              <>
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold text-foreground">
                    Password sign-in
                  </h3>
                  <button
                    type="button"
                    onClick={() => {
                      setError('');
                      setShowPasswordForm(false);
                    }}
                    className="text-[11px] font-medium text-acid hover:underline"
                  >
                    Back to owner GitHub sign-in
                  </button>
                </div>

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
                        sandboxMode
                          ? 'Any password (sandbox only)'
                          : 'Enter backend password'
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
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
