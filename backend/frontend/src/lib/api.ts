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
