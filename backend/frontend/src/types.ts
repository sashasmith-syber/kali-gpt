export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

export interface CommandSuggestion {
  command: string;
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

export type ApiStatus = 'connected' | 'disconnected' | 'checking';

export interface AuthSession {
  username: string;
  accessToken: string;
}
