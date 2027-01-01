import React, { useState } from 'react';
import { Terminal, Play, Copy, Check, AlertTriangle } from 'lucide-react';
import type { CommandSuggestion, RiskLevel } from '../types';

interface CommandCardProps {
  suggestion: CommandSuggestion;
  loading: boolean;
  onExecute: (command: string) => void;
}

const RISK_STYLES: Record<RiskLevel, string> = {
  low: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-400',
  medium: 'border-amber-500/40 bg-amber-500/15 text-amber-400',
  high: 'border-orange-500/40 bg-orange-500/15 text-orange-400',
  critical: 'border-reaper/50 bg-reaper/15 text-reaper',
};

export const CommandCard: React.FC<CommandCardProps> = ({
  suggestion,
  loading,
  onExecute,
}) => {
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const needsConfirm =
    suggestion.requires_confirmation ||
    suggestion.risk_level === 'high' ||
    suggestion.risk_level === 'critical';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(suggestion.command);
      setCopied(true);
      setCopyFailed(false);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopyFailed(true);
      setTimeout(() => setCopyFailed(false), 1800);
    }
  };

  const handleRunClick = () => {
    if (needsConfirm && !confirming) {
      setConfirming(true);
      return;
    }
    setConfirming(false);
    onExecute(suggestion.command);
  };

  return (
    <div className="mt-3 rounded-xl border border-border bg-background/90 p-4">
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted">
          <Terminal className="h-3.5 w-3.5 text-acid" />
          <span>Suggested Command</span>
          {suggestion.tool && (
            <span className="rounded border border-border bg-card px-1.5 py-0.5 font-mono text-[10px] normal-case tracking-normal text-cyber">
              {suggestion.tool}
            </span>
          )}
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
            RISK_STYLES[suggestion.risk_level] || RISK_STYLES.medium
          }`}
        >
          {suggestion.risk_level} risk
        </span>
      </div>

      <div className="relative group rounded-lg border border-border/80 bg-black/70 p-3 font-mono text-xs text-acid overflow-x-auto">
        <code>{suggestion.command}</code>
        <button
          type="button"
          onClick={handleCopy}
          className="absolute right-2 top-2 rounded-md border border-border bg-card/90 p-1.5 text-muted hover:text-foreground transition-colors"
          title={copyFailed ? 'Copy failed — select the command and copy manually' : 'Copy command'}
        >
          {copied ? (
            <Check className="h-3.5 w-3.5 text-acid" />
          ) : copyFailed ? (
            <AlertTriangle className="h-3.5 w-3.5 text-reaper" />
          ) : (
            <Copy className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {suggestion.description && (
        <p className="mt-2.5 text-xs text-muted leading-relaxed">
          {suggestion.description}
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={loading}
          onClick={handleRunClick}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all disabled:opacity-50 ${
            confirming
              ? 'bg-reaper text-white hover:brightness-110'
              : 'bg-acid text-black hover:brightness-110'
          }`}
        >
          {confirming ? (
            <>
              <AlertTriangle className="h-3.5 w-3.5" />
              Confirm Execution
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              {loading ? 'Executing...' : 'Execute Command'}
            </>
          )}
        </button>

        {confirming && (
          <button
            type="button"
            onClick={() => setConfirming(false)}
            className="rounded-lg border border-border px-3 py-1.5 text-xs text-muted hover:text-foreground transition-colors"
          >
            Cancel
          </button>
        )}
      </div>
    </div>
  );
};
