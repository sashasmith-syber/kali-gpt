export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

export interface CommandSuggestion {
  command: string;
  tool?: string;
  description: string;
  risk_level: RiskLevel;
  requires_confirmation: boolean;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: Date;
  commandSuggestion?: CommandSuggestion;
}

export interface SecurityContext {
  target?: string;
  scope?: string;
  authorization: boolean;
}

export type ApiStatus = 'connected' | 'simulation' | 'disconnected' | 'checking';

export type ApiMode = 'live' | 'simulation';

export interface AuthSession {
  username: string;
  accessToken: string;
  role?: string;
  method?: 'password' | 'github_app' | 'sandbox';
}

export interface HealthResponse {
  status: string;
  mode?: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  username?: string;
  role?: string;
  sandbox?: boolean;
  session_label?: string;
}

export interface GitHubDeviceStart {
  flow_id: string;
  user_code: string;
  verification_uri: string;
  expires_in: number;
  interval: number;
  owner_username: string;
  owner_repo: string;
}

export type GitHubDevicePollResult =
  | { status: 'pending'; interval: number; detail?: string }
  | ({ status: 'complete' } & LoginResponse);

export interface ChatResponse {
  response: string;
  command_suggestion?: CommandSuggestion | null;
}

export interface ExecuteResponse {
  output: string;
  exit_code: number;
  executed_at: string;
}

export interface HealthResponse {
  status: string;
  mode?: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  sandbox?: boolean;
  session_label?: string;
}

export interface ChatResponse {
  response: string;
  command_suggestion?: CommandSuggestion | null;
}

export interface ExecuteResponse {
  output: string;
  exit_code: number;
  executed_at: string;
}
