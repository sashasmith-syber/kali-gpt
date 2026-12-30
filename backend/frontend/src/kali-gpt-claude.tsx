import React, { useState, useEffect, useRef, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Shield,
  Send,
  Trash2,
  LogIn,
  LogOut,
  Bot,
  User,
  TerminalSquare,
  Sparkles,
} from 'lucide-react';
import {
  API_BASE_URL,
  fetchHealth,
  getApiErrorMessage,
  sendChatMessage,
  executeSecurityCommand,
  setApiMode,
} from './lib/api';
import { ApiStatusPill } from './components/ApiStatusPill';
import { AuthModal } from './components/AuthModal';
import { CommandCard } from './components/CommandCard';
import { SecurityContextBar } from './components/SecurityContextBar';
import type { ApiStatus, AuthSession, Message, SecurityContext } from './types';

function statusFromHealth(data: { status?: string }): ApiStatus {
  if (data.status === 'healthy') return 'connected';
  if (data.status === 'simulation') return 'simulation';
  return 'disconnected';
}

const QUICK_PROMPTS = [
  {
    title: 'Network Recon',
    prompt: 'Scan network 192.168.1.0/24 for open ports and service versions',
  },
  {
    title: 'Web Assessment',
    prompt: 'Walk me through a structured web application vulnerability assessment',
  },
  {
    title: 'SQLi Defense',
    prompt: 'Explain SQL injection vectors and how to validate parameterized fixes',
  },
  {
    title: 'Incident Triage',
    prompt: 'How should I correlate network alerts with host telemetry during triage?',
  },
];

const KaliGptClaude: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [securityContext, setSecurityContext] = useState<SecurityContext>({
    target: '',
    scope: '',
    authorization: false,
  });
  const [apiStatus, setApiStatus] = useState<ApiStatus>('checking');
  const [authSession, setAuthSession] = useState<AuthSession | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const closeAuthModal = useCallback(() => setAuthModalOpen(false), []);

  const checkApiConnection = useCallback(async () => {
    setApiStatus('checking');
    try {
      const data = await fetchHealth();
      setApiStatus(statusFromHealth(data));
    } catch {
      setApiStatus('disconnected');
    }
  }, []);

  const switchToCloudPreview = useCallback(() => {
    setApiMode('simulation');
    setAuthSession(null);
    void checkApiConnection();
  }, [checkApiConnection]);

  const retryLiveApi = useCallback(() => {
    setApiMode('live');
    setAuthSession(null);
    void checkApiConnection();
  }, [checkApiConnection]);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) setApiStatus(statusFromHealth(data));
      })
      .catch(() => {
        if (active) setApiStatus('disconnected');
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    // Skip the empty welcome state so short viewports don't load scrolled past the heading.
    if (messages.length === 0 && !loading) return;
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const sendMessage = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || loading) return;

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
      timestamp: new Date(),
    };

    const nextHistory = [...messages, userMessage];
    setMessages(nextHistory);
    if (!overrideText) setInput('');
    setLoading(true);

    try {
      const data = await sendChatMessage(
        text,
        securityContext,
        nextHistory,
        authSession?.accessToken
      );

      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: data.response || 'No response returned by LLM service.',
        timestamp: new Date(),
        commandSuggestion: data.command_suggestion ?? undefined,
      };

      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      const unreachableHint =
        apiStatus === 'disconnected'
          ? `Unable to reach the FastAPI backend at \`${API_BASE_URL}\`. Start it locally, or choose **Switch to Cloud Preview Mode** in the status pill to continue with the sandbox simulator.`
          : `Unable to reach backend at \`${API_BASE_URL}\`. Verify the API server is running.`;
      const errorText =
        status === 401
          ? 'Authentication required. Click **Sign In** in the header to authenticate with the backend.'
          : getApiErrorMessage(err, unreachableHint);

      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'system',
          content: `**Error:** ${errorText}`,
          timestamp: new Date(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleExecuteCommand = async (command: string) => {
    if (!authSession) {
      setAuthModalOpen(true);
      return;
    }

    setLoading(true);
    try {
      const data = await executeSecurityCommand(
        command,
        securityContext,
        authSession.accessToken
      );

      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'system',
          content: `**Command Executed** (exit \`${data.exit_code}\`)\n\n\`\`\`bash\n${command}\n\`\`\`\n\n\`\`\`\n${data.output || '(no output)'}\n\`\`\``,
          timestamp: new Date(),
        },
      ]);
    } catch (err: unknown) {
      const detail = getApiErrorMessage(
        err,
        (err as Error).message || 'Command execution failed.'
      );

      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'system',
          content: `**Execution Blocked / Failed:** ${detail}`,
          timestamp: new Date(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== 'Enter' || e.shiftKey) return;
    // Enter confirms IME composition (CJK input); Safari reports it as keyCode 229.
    if (e.nativeEvent.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    sendMessage();
  };

  return (
    <div className="flex h-screen flex-col bg-background text-foreground">
      {/* Header */}
      <header className="border-b border-border bg-card/85 backdrop-blur-md px-4 sm:px-6 py-3.5">
        <div className="mx-auto max-w-5xl space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-acid/40 bg-acid/10 text-acid shadow-glow-acid">
                <Shield className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight leading-none">
                  <span className="text-acid">Kali</span>
                  <span className="text-foreground">GPT</span>
                  <span className="ml-2 rounded-md border border-border bg-background px-1.5 py-0.5 text-[10px] font-mono font-medium text-muted">
                    v2.0
                  </span>
                </h1>
                <p className="text-xs text-muted mt-0.5">
                  Tokyo Noir Security Operations &amp; Assistant Console
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <ApiStatusPill
                status={apiStatus}
                apiBaseUrl={API_BASE_URL}
                onRefresh={() => {
                  void checkApiConnection();
                }}
                onSwitchToCloud={switchToCloudPreview}
                onRetryLive={retryLiveApi}
              />

              {authSession ? (
                <button
                  type="button"
                  onClick={() => setAuthSession(null)}
                  title="Sign out"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-acid/40 bg-acid/10 px-3 py-1.5 text-xs font-medium text-acid hover:bg-acid/20 transition-colors"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>{authSession.username}</span>
                  {authSession.role === 'owner' && (
                    <span className="rounded border border-acid/40 bg-acid/15 px-1 py-0.5 text-[10px] font-mono font-semibold uppercase leading-none">
                      Owner
                    </span>
                  )}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setAuthModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium text-foreground hover:border-acid/60 transition-colors"
                >
                  <LogIn className="h-3.5 w-3.5 text-acid" />
                  <span>Sign In</span>
                </button>
              )}

              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={() => setMessages([])}
                  className="rounded-lg border border-border bg-background p-1.5 text-muted hover:text-reaper hover:border-reaper/40 transition-colors"
                  title="Clear conversation"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>

          <SecurityContextBar
            context={securityContext}
            onChange={setSecurityContext}
          />
        </div>
      </header>

      {/* Messages Area */}
      <main className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
        <div className="mx-auto max-w-5xl space-y-4">
          {messages.length === 0 && (
            <div className="py-10 text-center space-y-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-acid/30 bg-acid/10 px-3.5 py-1 text-xs font-medium text-acid">
                <Sparkles className="h-3.5 w-3.5" />
                <span>Authorized Penetration Testing &amp; Defense</span>
              </div>
              <div>
                <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
                  Ready for security analysis
                </h2>
                <p className="mt-2 text-sm text-muted max-w-xl mx-auto">
                  Set your target and scope above, confirm authorization, and ask
                  for reconnaissance plans, vulnerability guidance, or incident
                  triage.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-left pt-2">
                {QUICK_PROMPTS.map((item) => (
                  <button
                    key={item.title}
                    type="button"
                    onClick={() => sendMessage(item.prompt)}
                    className="group rounded-xl border border-border bg-card/70 p-4 hover:border-acid/50 hover:bg-card transition-all"
                  >
                    <div className="text-xs font-semibold text-acid mb-1">
                      {item.title}
                    </div>
                    <div className="text-xs text-muted group-hover:text-foreground transition-colors">
                      {item.prompt}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message) => {
            const isUser = message.role === 'user';
            const isSystem = message.role === 'system';

            return (
              <div
                key={message.id}
                className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`w-full max-w-3xl rounded-2xl border p-4 ${
                    isUser
                      ? 'border-cyber/40 bg-cyber/10'
                      : isSystem
                      ? 'border-amber-500/30 bg-amber-500/5'
                      : 'border-border bg-card/90'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-2 text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold">
                      {isUser ? (
                        <>
                          <User className="h-3.5 w-3.5 text-cyber" />
                          <span>Operator</span>
                        </>
                      ) : isSystem ? (
                        <>
                          <TerminalSquare className="h-3.5 w-3.5 text-amber-400" />
                          <span className="text-amber-300">System</span>
                        </>
                      ) : (
                        <>
                          <Bot className="h-3.5 w-3.5 text-acid" />
                          <span className="text-acid">KaliGPT</span>
                        </>
                      )}
                    </span>
                    <span className="font-mono text-[11px] text-muted">
                      {message.timestamp.toLocaleTimeString()}
                    </span>
                  </div>

                  <div className="prose-noir text-sm leading-relaxed">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {message.content}
                    </ReactMarkdown>
                  </div>

                  {message.commandSuggestion && (
                    <CommandCard
                      suggestion={message.commandSuggestion}
                      loading={loading}
                      onExecute={handleExecuteCommand}
                    />
                  )}
                </div>
              </div>
            );
          })}

          {loading && (
            <div className="flex justify-start">
              <div className="inline-flex items-center gap-2 rounded-xl border border-border bg-card px-4 py-3 text-xs text-muted">
                <span className="h-2 w-2 rounded-full bg-acid animate-ping" />
                <span>Processing request...</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </main>

      {/* Composer */}
      <footer className="border-t border-border bg-card/90 backdrop-blur-md px-4 sm:px-6 py-4">
        <div className="mx-auto max-w-5xl">
          <div className="flex items-end gap-3">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about security testing, tools, or incident validation... (Enter to send, Shift+Enter for newline)"
              rows={2}
              disabled={loading}
              className="flex-1 resize-none rounded-xl border border-border bg-background px-4 py-3 text-sm text-foreground placeholder:text-muted/70 outline-none focus:border-acid transition-colors disabled:opacity-60"
            />
            <button
              type="button"
              onClick={() => sendMessage()}
              disabled={loading || !input.trim()}
              className="inline-flex h-[46px] items-center gap-2 rounded-xl bg-acid px-5 text-sm font-semibold text-black hover:brightness-110 disabled:opacity-40 transition-all shadow-glow-acid"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </div>
          <p className="mt-2 text-center text-[11px] text-muted">
            Authorized security testing only. All command executions require
            authentication and explicit confirmation for high-risk actions.
          </p>
        </div>
      </footer>

      {authModalOpen && (
        <AuthModal
          onClose={closeAuthModal}
          onAuthenticated={setAuthSession}
        />
      )}
    </div>
  );
};

export default KaliGptClaude;
