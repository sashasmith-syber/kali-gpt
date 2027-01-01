import React from 'react';
import { Crosshair, FolderGit2, ShieldCheck, ShieldAlert } from 'lucide-react';
import type { SecurityContext } from '../types';

interface SecurityContextBarProps {
  context: SecurityContext;
  onChange: (next: SecurityContext) => void;
}

export const SecurityContextBar: React.FC<SecurityContextBarProps> = ({
  context,
  onChange,
}) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 pt-3 border-t border-border/70">
      <div className="md:col-span-4 relative">
        <Crosshair className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
        <input
          type="text"
          aria-label="Target"
          placeholder="Target (e.g., 192.168.1.0/24)"
          value={context.target || ''}
          onChange={(e) => onChange({ ...context, target: e.target.value })}
          className="w-full rounded-lg border border-border bg-background/80 pl-9 pr-3 py-2 text-xs font-mono text-foreground placeholder:text-muted/70 outline-none focus:border-acid transition-colors"
        />
      </div>

      <div className="md:col-span-4 relative">
        <FolderGit2 className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
        <input
          type="text"
          aria-label="Scope"
          placeholder="Scope (e.g., web-app-pentest)"
          value={context.scope || ''}
          onChange={(e) => onChange({ ...context, scope: e.target.value })}
          className="w-full rounded-lg border border-border bg-background/80 pl-9 pr-3 py-2 text-xs font-mono text-foreground placeholder:text-muted/70 outline-none focus:border-acid transition-colors"
        />
      </div>

      <div className="md:col-span-4 flex items-center">
        <button
          type="button"
          onClick={() =>
            onChange({ ...context, authorization: !context.authorization })
          }
          className={`w-full flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-all ${
            context.authorization
              ? 'border-acid/50 bg-acid/10 text-acid shadow-glow-acid'
              : 'border-border bg-background/80 text-muted hover:text-foreground'
          }`}
        >
          {context.authorization ? (
            <ShieldCheck className="h-3.5 w-3.5" />
          ) : (
            <ShieldAlert className="h-3.5 w-3.5" />
          )}
          <span>
            {context.authorization
              ? 'Authorized Testing Confirmed'
              : 'Mark Testing Authorized'}
          </span>
        </button>
      </div>
    </div>
  );
};
