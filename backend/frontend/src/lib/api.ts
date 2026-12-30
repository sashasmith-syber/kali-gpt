import axios from 'axios';
import type { Message, SecurityContext } from '../types';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || 'http://localhost:8000';

export function createApiClient(accessToken?: string) {
  return axios.create({
    baseURL: API_BASE_URL,
    timeout: 60000,
    headers: accessToken
      ? { Authorization: `Bearer ${accessToken}` }
      : undefined,
  });
}

export async function fetchHealth() {
  const client = createApiClient();
  const { data } = await client.get('/health');
  return data;
}

export async function loginUser(username: string, password: string) {
  const client = createApiClient();
  const { data } = await client.post('/api/auth/login', { username, password });
  return data as {
    access_token: string;
    refresh_token: string;
    token_type: string;
    expires_in: number;
  };
}

export async function sendChatMessage(
  message: string,
  context: SecurityContext,
  history: Message[],
  accessToken?: string
) {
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
  return data;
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
) {
  const client = createApiClient(accessToken);
  const { data } = await client.post('/api/execute', {
    command,
    context,
  });
  return data as {
    output: string;
    exit_code: number;
    executed_at: string;
  };
}
