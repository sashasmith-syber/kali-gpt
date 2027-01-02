import React, { useEffect, useRef, useState } from 'react';
import { Cloud, RefreshCw } from 'lucide-react';
import type { ApiStatus } from '../types';

interface ApiStatusPillProps {
  status: ApiStatus;
  apiBaseUrl: string;
  onRefresh: () => void;
  onSwitchToCloud: () => void;
  onRetryLive: () => void;
}

const DOT_STYLES: Record<ApiStatus, string> = {
  connected: 'bg-acid shadow-[0_0_8px_hsl(100_100%_55%)]',
  simulation: 'bg-cyber shadow-[0_0_8px_hsl(200_100%_55%)]',
  checking: 'bg-amber-400 animate-pulse',
  disconnected: 'bg-reaper shadow-[0_0_8px_hsl(348_100%_55%)]',
};

const PILL_LABELS: Record<ApiStatus, string> = {
  connected: 'API Connected',
  simulation: 'Cloud Sandbox',
  checking: 'Checking...',
  disconnected: 'Disconnected',
};

function pillTitle(status: ApiStatus, apiBaseUrl: string): string {
  switch (status) {
    case 'connected':
      return `Live FastAPI backend healthy at ${apiBaseUrl} (click to refresh)`;
    case 'simulation':
      return 'Cloud Sandbox simulation active (click for details)';
    case 'checking':
      return `Checking API health at ${apiBaseUrl}`;
    default:
      return `Live API at ${apiBaseUrl} is unreachable (click to retry)`;
  }
}

export const ApiStatusPill: React.FC<ApiStatusPillProps> = ({
  status,
  apiBaseUrl,
  onRefresh,
  onSwitchToCloud,
  onRetryLive,
}) => {
  const [popoverOpen, setPopoverOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!popoverOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setPopoverOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setPopoverOpen(false);
    };
    window.addEventListener('pointerdown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('pointerdown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [popoverOpen]);

  const isSimulation = status === 'simulation';

  const handlePillClick = () => {
    if (isSimulation) {
      setPopoverOpen((open) => !open);
      return;
    }
    setPopoverOpen(false);
    onRefresh();
  };

  return (
    <div ref={containerRef} className="relative flex items-center gap-2">
      <button
        type="button"
        onClick={handlePillClick}
        title={pillTitle(status, apiBaseUrl)}
        aria-haspopup={isSimulation ? 'dialog' : undefined}
        aria-expanded={isSimulation ? popoverOpen : undefined}
        className={`inline-flex items-center gap-2 rounded-full border bg-background px-3 py-1.5 text-xs font-medium transition-colors ${
          isSimulation
            ? 'border-cyber/40 text-cyber hover:bg-cyber/10'
            : 'border-border text-muted hover:text-foreground'
        }`}
      >
        <span className={`h-2 w-2 rounded-full ${DOT_STYLES[status]}`} />
        <span>{PILL_LABELS[status]}</span>
        {isSimulation ? (
          <Cloud className="h-3 w-3 opacity-80" />
        ) : (
          <RefreshCw className="h-3 w-3 opacity-70" />
        )}
      </button>

      {status === 'disconnected' && (
        <button
          type="button"
          onClick={onSwitchToCloud}
          className="inline-flex items-center gap-1.5 rounded-full border border-cyber/40 bg-cyber/10 px-3 py-1.5 text-xs font-medium text-cyber hover:bg-cyber/20 transition-colors"
        >
          <Cloud className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Switch to Cloud Preview Mode</span>
          <span className="sm:hidden">Cloud Preview</span>
        </button>
      )}

      {isSimulation && popoverOpen && (
        <div
          role="dialog"
          aria-label="Cloud Sandbox status"
          className="absolute right-0 top-full z-50 mt-2 w-72 rounded-xl border border-cyber/40 bg-card p-4 shadow-2xl"
        >
          <div className="flex items-start gap-2.5">
            <Cloud className="mt-0.5 h-4 w-4 shrink-0 text-cyber" />
            <div>
              <p className="text-xs font-semibold text-foreground">
                Cloud Sandbox simulation active
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                Chat guidance, sign-in, and command output are generated locally
                in this browser tab. No requests reach{' '}
                <span className="font-mono text-foreground/80">
                  {apiBaseUrl}
                </span>{' '}
                and no packets leave the sandbox.
              </p>
            </div>
          </div>
          <div className="mt-3 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => setPopoverOpen(false)}
              className="rounded-lg border border-border px-3 py-1.5 text-[11px] font-medium text-muted hover:text-foreground transition-colors"
            >
              Stay in Sandbox
            </button>
            <button
              type="button"
              onClick={() => {
                setPopoverOpen(false);
                onRetryLive();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-acid/40 bg-acid/10 px-3 py-1.5 text-[11px] font-semibold text-acid hover:bg-acid/20 transition-colors"
            >
              <RefreshCw className="h-3 w-3" />
              Retry Live API
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
