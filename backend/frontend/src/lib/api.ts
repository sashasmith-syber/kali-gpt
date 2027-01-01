import axios from 'axios';
import type {
  ApiMode,
  ChatResponse,
  CommandSuggestion,
  ExecuteResponse,
  GitHubDevicePollResult,
  GitHubDeviceStart,
  HealthResponse,
  LoginResponse,
  Message,
  RiskLevel,
  SecurityContext,
} from '../types';

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '');

export const API_BASE_URL = configuredBaseUrl || 'http://localhost:8000';

const CLOUD_PREVIEW_HOST_SUFFIXES = [
  '.vercel.run',
  '.vercel.app',
  '.v0.app',
  '.v0.dev',
  '.v0.build',
];

const SIMULATION_DELAY_MIN_MS = 250;
const SIMULATION_DELAY_MAX_MS = 450;
const SANDBOX_SESSION_TOKEN = 'demo-sandbox-token';
const SANDBOX_OWNER_USERNAME = 'sashasmith-syber';
const DEFAULT_SANDBOX_TARGET = '192.168.1.10';
const GITHUB_AUTH_TIMEOUT_MS = 15000;
const SANDBOX_BANNER = '[CLOUD SANDBOX SIMULATION — NO LIVE PACKETS SENT]';

export function isCloudPreviewHost(): boolean {
  if (typeof window === 'undefined') return false;
  const { hostname } = window.location;
  return CLOUD_PREVIEW_HOST_SUFFIXES.some((suffix) => hostname.endsWith(suffix));
}

function resolveDefaultMode(): ApiMode {
  if (import.meta.env.VITE_USE_MOCK_API === 'true') return 'simulation';
  if (configuredBaseUrl) return 'live';
  return isCloudPreviewHost() ? 'simulation' : 'live';
}

let apiMode: ApiMode = resolveDefaultMode();

export function getApiMode(): ApiMode {
  return apiMode;
}

export function setApiMode(mode: ApiMode): void {
  apiMode = mode;
}

export function isSimulationMode(): boolean {
  return apiMode === 'simulation';
}

export function createApiClient(accessToken?: string) {
  return axios.create({
    baseURL: API_BASE_URL,
    timeout: 60000,
    headers: accessToken
      ? { Authorization: `Bearer ${accessToken}` }
      : undefined,
  });
}

function waitForSimulation(): Promise<void> {
  const delay =
    SIMULATION_DELAY_MIN_MS +
    Math.random() * (SIMULATION_DELAY_MAX_MS - SIMULATION_DELAY_MIN_MS);
  return new Promise((resolve) => {
    setTimeout(resolve, Math.round(delay));
  });
}

function normalizeSandboxTarget(rawTarget?: string): string {
  const trimmed = rawTarget?.trim();
  if (!trimmed) return DEFAULT_SANDBOX_TARGET;
  return /^[A-Za-z0-9][A-Za-z0-9._:/@-]*$/.test(trimmed)
    ? trimmed
    : DEFAULT_SANDBOX_TARGET;
}

function targetHost(target: string): string {
  return target.split('/')[0];
}

function targetSlug(target: string): string {
  return target.replace(/[^A-Za-z0-9.-]+/g, '_').replace(/^_+|_+$/g, '') || 'target';
}

interface SandboxScenario {
  match: RegExp;
  title: string;
  tool: string;
  riskLevel: Exclude<RiskLevel, 'critical'>;
  requiresConfirmation: boolean;
  command: (target: string) => string;
  description: string;
  summary: (target: string) => string;
  workflow: string[];
  guardrails: string[];
}

const SANDBOX_SCENARIOS: SandboxScenario[] = [
  {
    match: /\b(sql|sqli|sqlmap|injection|parameteri[sz]ed?|prepared statements?)\b/i,
    title: 'SQL Injection Validation',
    tool: 'sqlmap',
    riskLevel: 'high',
    requiresConfirmation: true,
    command: (target) =>
      `sqlmap -u "http://${targetHost(target)}/search?q=test" --batch --level=2 --risk=2 --dbs`,
    description:
      'Batch-mode sqlmap probe of the suspected injectable parameter to enumerate backend databases.',
    summary: (target) =>
      `Validate the suspected SQL injection on \`${target}\` with a controlled, batch-mode sqlmap pass. Confirm the parameter is dynamic before raising level or risk, and enumerate only what the engagement scope covers.`,
    workflow: [
      'Capture a baseline response for the parameter so boolean and timing differences are measurable.',
      'Run a low-noise enumeration pass against the single suspected parameter.',
      'Confirm any reported injection manually with a paired true/false request pair.',
      'Hand the exact parameter, payload class, and reproduction steps to the developer, then re-test once the parameterized fix ships.',
    ],
    guardrails: [
      'High-risk payloads can alter or lock data — keep `--risk` at 2 or lower unless the client approves more.',
      'Never dump production tables; enumerate schema names only and record the evidence needed for the report.',
    ],
  },
  {
    match: /\b(web|xss|csrf|http|https|owasp|headers?|tls|nginx|apache|vulnerab\w*|assessment)\b/i,
    title: 'Web Application Assessment',
    tool: 'nuclei',
    riskLevel: 'medium',
    requiresConfirmation: false,
    command: (target) =>
      `nuclei -u http://${targetHost(target)} -severity critical,high,medium -o nuclei_${targetSlug(target)}.txt`,
    description:
      'Template-based pass over the target web surface, writing medium-and-above findings to a report file.',
    summary: (target) =>
      `Drive a structured template pass against \`${target}\` and validate only the findings that map to the declared scope. Keep severity at medium and above so the signal stays readable for triage.`,
    workflow: [
      'Fingerprint the HTTP stack first: headers, TLS configuration, and exposed routes.',
      'Run template checks at medium severity and above to keep noise low.',
      'Reproduce each hit by hand and capture the request/response pair as evidence.',
      'Group confirmed findings by OWASP category for the report narrative.',
    ],
    guardrails: [
      'Skip destructive or denial-of-service templates while the target is in production.',
      'Throttle request rate (`-rl`) to stay inside the agreed concurrency budget.',
    ],
  },
  {
    match: /\b(incident|triage|alerts?|telemetry|correlat\w*|pcap|siem|logs?|forensic\w*)\b/i,
    title: 'Incident Triage Correlation',
    tool: 'tshark',
    riskLevel: 'low',
    requiresConfirmation: false,
    command: (target) =>
      `tshark -r incident_capture.pcapng -Y "ip.addr == ${targetHost(target)} && (http.request || dns)" -T fields -e frame.time -e ip.src -e ip.dst -e dns.qry.name | head -n 200`,
    description:
      'Extract HTTP request and DNS query metadata for the suspect host to correlate the alert window with host telemetry.',
    summary: (target) =>
      `Correlate the alert window for \`${target}\` across packet capture and host telemetry. DNS and HTTP request metadata usually identify the initiating process fastest.`,
    workflow: [
      'Pin the alert window and the suspect host from the SIEM alert.',
      'Extract DNS queries and HTTP requests for that host inside the window.',
      'Match destination IPs and domains against host telemetry — process, user, and file hash.',
      'Classify as true positive, benign, or inconclusive, then record the evidence chain.',
    ],
    guardrails: [
      'Work from copies of captures and keep hashes intact for chain of custody.',
      'Do not block an indicator before confirming it is not shared infrastructure.',
    ],
  },
  {
    match: /\b(scan\w*|recon\w*|ports?|network|services?|nmap|hosts?|subnet|discover\w*|enumerat\w*)\b/i,
    title: 'Network Reconnaissance',
    tool: 'nmap',
    riskLevel: 'low',
    requiresConfirmation: false,
    command: (target) =>
      `nmap -sV -sC -p- --min-rate 5000 -oA recon_${targetSlug(target)} ${target}`,
    description:
      'Full TCP port sweep with service/version detection and default safe scripts against the authorized target.',
    summary: (target) =>
      `Map the live attack surface on \`${target}\` before any deeper probing. Start with a full TCP sweep, fingerprint each service, then escalate only the exposed ports that matter.`,
    workflow: [
      'Confirm the target sits inside the written scope and authorization is on record.',
      'Run a full TCP sweep with service and version detection to build a port inventory.',
      'Cross-reference detected versions against advisory feeds for the stack in scope.',
      'Escalate only exposed services into the web and SQL validation workflows.',
    ],
    guardrails: [
      'Tune `--min-rate` to what the client network can tolerate and back off if latency climbs.',
      'Keep scan artifacts in the engagement folder for the report appendix.',
    ],
  },
  {
    match: /.*/,
    title: 'Authorized Security Assessment',
    tool: 'nmap',
    riskLevel: 'low',
    requiresConfirmation: false,
    command: (target) => `nmap -sV -T4 ${target}`,
    description:
      'Baseline service-version scan of the authorized target before selecting deeper test modules.',
    summary: (target) =>
      `Begin with a narrow baseline against \`${target}\`, then pick the follow-up workflow based on which services answer. Slow is smooth, and smooth is auditable.`,
    workflow: [
      'Confirm target, scope, and authorization in the context bar before sending traffic.',
      'Fingerprint the most common ports to learn the host profile.',
      'Select the appropriate deep-dive workflow: web assessment, SQL validation, or incident triage.',
      'Record every command and artifact for the engagement timeline.',
    ],
    guardrails: [
      'Only test assets listed in the signed scope.',
      'Prefer read-only checks first; escalate confidence, not aggressiveness.',
    ],
  },
];

function buildSandboxChatResponse(
  message: string,
  context: SecurityContext,
  historyCount: number
): ChatResponse {
  const target = normalizeSandboxTarget(context.target);
  const scenario =
    SANDBOX_SCENARIOS.find((item) => item.match.test(message)) ??
    SANDBOX_SCENARIOS[SANDBOX_SCENARIOS.length - 1];
  const scope = context.scope?.trim().replace(/[`\r\n]/g, '');
  const authorizationLine = context.authorization
    ? 'Confirmed — commands inside the declared scope may be executed.'
    : '**Not confirmed** — enable "Mark Testing Authorized" before running the suggested command.';

  const commandSuggestion: CommandSuggestion = {
    command: scenario.command(target),
    tool: scenario.tool,
    description: scenario.description,
    risk_level: scenario.riskLevel,
    requires_confirmation: scenario.requiresConfirmation,
  };

  const response = [
    `### ${scenario.title}`,
    '',
    `> **Cloud Sandbox simulation** — generated in-browser; no request reached the FastAPI backend at \`${API_BASE_URL}\`. ${historyCount} prior turn(s) stayed local and no live traffic is generated.`,
    '',
    `**Target:** \`${target}\`  `,
    `**Scope:** ${scope ? `\`${scope}\`` : 'not specified'}  `,
    `**Authorization:** ${authorizationLine}`,
    '',
    scenario.summary(target),
    '',
    '**Recommended workflow**',
    ...scenario.workflow.map((step, index) => `${index + 1}. ${step}`),
    '',
    '**Guardrails**',
    ...scenario.guardrails.map((item) => `- ${item}`),
  ].join('\n');

  return { response, command_suggestion: commandSuggestion };
}

function buildSandboxCommandOutput(command: string, target: string): string {
  const timestamp = new Date().toISOString();
  const displayCommand = command.replace(/\s+/g, ' ');
  const tool =
    command.trim().split(/\s+/)[0]?.split(/[\\/]/).pop()?.toLowerCase() ?? 'shell';
  const host = targetHost(target);

  const toolLines: Record<string, string[]> = {
    nmap: [
      `Starting Nmap 7.95 ( https://nmap.org ) at ${timestamp}`,
      `Nmap scan report for ${host}`,
      'Host is up (0.0041s latency).',
      'Not shown: 994 filtered tcp ports (no-response)',
      'PORT     STATE SERVICE  VERSION',
      '22/tcp   open  ssh      OpenSSH 9.6p1 (simulated)',
      '80/tcp   open  http     nginx 1.27.0 (simulated)',
      '443/tcp  open  ssl/http nginx 1.27.0 (simulated)',
      '8080/tcp open  http-alt Jetty 11.0.24 (simulated)',
      'Service Info: OS: Linux (simulated)',
      'Nmap done: 1 IP address (1 host up) scanned in 42.37 seconds',
    ],
    sqlmap: [
      'sqlmap 1.8.12#stable (simulated)',
      `[INFO] testing connection to the target URL http://${host}/search?q=test`,
      '[INFO] testing if the target URL content is stable',
      "[INFO] GET parameter 'q' appears to be dynamic",
      "[WARN] GET parameter 'q' is vulnerable (simulated boolean-based blind)",
      'available databases [4]:',
      '[*] information_schema',
      '[*] app_production',
      '[*] analytics',
      '[*] staging_snapshot',
      `[INFO] fetched data logged to /tmp/sandbox/sqlmap/output/${host}/`,
    ],
    nuclei: [
      'nuclei v3.3.7 (simulated)',
      '[INF] Templates loaded for current scan: 412',
      `[INF] Target: http://${host}`,
      `[INF] [http-missing-security-headers] [http] [info] http://${host}`,
      `[WRN] [exposed-config-env] [http] [medium] http://${host}/.env (simulated finding)`,
      `[WRN] [outdated-nginx-version] [http] [medium] http://${host} (simulated finding)`,
      `[INF] Scan completed in 18.42s. 2 findings written to nuclei_${targetSlug(target)}.txt`,
    ],
    tshark: [
      'Running as user "sandbox" and group "sandbox" (simulated capture reader)',
      'frame.time                   ip.src          ip.dst          dns.qry.name',
      `2026-12-30 14:41:02 UTC      10.20.4.18      ${host}        updates.internal (simulated)`,
      `2026-12-30 14:41:03 UTC      10.20.4.18      ${host}        cdn.metrics.internal (simulated)`,
      `2026-12-30 14:41:07 UTC      ${host}      10.20.4.18      telemetry.internal (simulated)`,
      '3 packets shown (filter applied, output truncated to 200 rows)',
    ],
  };

  const fallbackLines = [
    `$ ${displayCommand}`,
    `[simulated] ${tool} accepted the command for target ${host}`,
    '[simulated] no process was spawned — the cloud sandbox returns canned output only',
  ];

  const lines = toolLines[tool] ?? fallbackLines;

  return [
    SANDBOX_BANNER,
    `Simulated session · tool ${tool} · target ${host} · ${timestamp}`,
    '',
    `$ ${displayCommand}`,
    '',
    ...lines,
    '',
    SANDBOX_BANNER,
  ].join('\n');
}

export async function fetchHealth(): Promise<HealthResponse> {
  if (isSimulationMode()) {
    await waitForSimulation();
    return { status: 'simulation', mode: 'cloud-sandbox' };
  }
  const client = createApiClient();
  const { data } = await client.get('/health');
  return data as HealthResponse;
}

export async function loginUser(
  username: string,
  password: string
): Promise<LoginResponse> {
  if (isSimulationMode()) {
    await waitForSimulation();
    const trimmedUsername = username.trim();
    if (!trimmedUsername || !password) {
      throw new Error('Username and password are required for a sandbox session.');
    }
    return {
      access_token: SANDBOX_SESSION_TOKEN,
      refresh_token: 'demo-sandbox-refresh-token',
      token_type: 'bearer',
      expires_in: 3600,
      sandbox: true,
      session_label: 'Cloud sandbox preview session — not a live backend credential',
    };
  }
  const client = createApiClient();
  const { data } = await client.post('/api/auth/login', { username, password });
  return data as LoginResponse;
}

export async function startOwnerGitHubAuth(): Promise<GitHubDeviceStart> {
  if (isSimulationMode()) {
    throw new Error(
      'Owner GitHub authorization is verified by the FastAPI backend. Switch to the live backend to use it.'
    );
  }
  const client = createApiClient();
  const { data } = await client.post(
    '/api/auth/github/device',
    undefined,
    { timeout: GITHUB_AUTH_TIMEOUT_MS }
  );
  return data as GitHubDeviceStart;
}

export async function pollOwnerGitHubAuth(
  flowId: string
): Promise<GitHubDevicePollResult> {
  if (isSimulationMode()) {
    throw new Error(
      'Owner GitHub authorization is verified by the FastAPI backend. Switch to the live backend to use it.'
    );
  }
  const client = createApiClient();
  const { data } = await client.post(
    '/api/auth/github/device/poll',
    { flow_id: flowId },
    { timeout: GITHUB_AUTH_TIMEOUT_MS }
  );
  return data as GitHubDevicePollResult;
}

export async function startSandboxOwnerSession(): Promise<LoginResponse> {
  await waitForSimulation();
  return {
    access_token: SANDBOX_SESSION_TOKEN,
    refresh_token: 'demo-sandbox-refresh-token',
    token_type: 'bearer',
    expires_in: 3600,
    username: SANDBOX_OWNER_USERNAME,
    role: 'owner',
    sandbox: true,
    session_label: 'Cloud sandbox demo owner session — not verified by GitHub',
  };
}

export async function sendChatMessage(
  message: string,
  context: SecurityContext,
  history: Message[],
  accessToken?: string
): Promise<ChatResponse> {
  if (isSimulationMode()) {
    await waitForSimulation();
    if (!message.trim()) {
      throw new Error('Message cannot be empty.');
    }
    return buildSandboxChatResponse(message, context, history.length);
  }
  const client = createApiClient(accessToken);
  const { data } = await client.post('/api/chat', {
    message,
    context,
    history: history.slice(-6).map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      timestamp: m.timestamp.toISOString(),
    })),
  });
  return data as ChatResponse;
}

interface ApiErrorBody {
  detail?: unknown;
  error?: unknown;
}

function flattenDetail(detail: unknown): string | undefined {
  if (typeof detail === 'string' && detail.length > 0) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        typeof item === 'string' ? item : (item as { msg?: unknown })?.msg
      )
      .filter((msg): msg is string => typeof msg === 'string' && msg.length > 0);
    return messages.length > 0 ? messages.join('. ') : undefined;
  }
  if (detail && typeof detail === 'object' && 'msg' in detail) {
    const msg = (detail as { msg?: unknown }).msg;
    return typeof msg === 'string' && msg.length > 0 ? msg : undefined;
  }
  return undefined;
}

export function getApiErrorMessage(err: unknown, fallback: string): string {
  const data = (err as { response?: { data?: ApiErrorBody } })?.response?.data;
  return flattenDetail(data?.detail) ?? flattenDetail(data?.error) ?? fallback;
}

export async function executeSecurityCommand(
  command: string,
  context: SecurityContext,
  accessToken?: string
): Promise<ExecuteResponse> {
  if (isSimulationMode()) {
    await waitForSimulation();
    const trimmedCommand = command.trim();
    if (!trimmedCommand) {
      throw new Error('No command was supplied to the cloud sandbox simulator.');
    }
    if (!context.authorization) {
      throw new Error(
        'Execution blocked: testing authorization is not confirmed. Enable "Mark Testing Authorized" in the context bar before running commands.'
      );
    }
    return {
      output: buildSandboxCommandOutput(
        trimmedCommand,
        normalizeSandboxTarget(context.target)
      ),
      exit_code: 0,
      executed_at: new Date().toISOString(),
    };
  }
  const client = createApiClient(accessToken);
  const { data } = await client.post('/api/execute', {
    command,
    context,
  });
  return data as ExecuteResponse;
}
