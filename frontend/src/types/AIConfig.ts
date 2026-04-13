/**
 * AI Configuration type definitions.
 */

export type AIProvider = 'openai' | 'gemini' | 'openrouter' | 'llamacpp';

export interface AIConfigResponse {
  id: number;
  user_id: number;
  preferred_provider: AIProvider;
  temperature: number;
  max_tokens: number;

  // API keys — always returned as "********" from backend
  openai_api_key: string;
  gemini_api_key: string;
  openrouter_api_key: string;
  llama_cpp_api_key: string;

  // Endpoints / URLs
  llama_cpp_url: string;

  // Model preferences
  openai_model: string;
  gemini_model: string;
  openrouter_model: string;
  llama_cpp_model: string;

  // MCP search setting for LlamaCpp provider
  llama_cpp_use_mcp_search: boolean;

  // Auto-generation settings
  auto_generation_enabled: boolean;
  auto_gen_leftovers_count: number;
  auto_gen_favorites_count: number;
  auto_gen_auto_approve: boolean;
}

export interface AIConfigUpdate {
  preferred_provider?: AIProvider;
  temperature?: number;
  max_tokens?: number;

  // API keys — only sent if the user typed a new value (not "********")
  openai_api_key?: string;
  gemini_api_key?: string;
  openrouter_api_key?: string;
  llama_cpp_api_key?: string;

  llama_cpp_url?: string;

  openai_model?: string;
  gemini_model?: string;
  openrouter_model?: string;
  llama_cpp_model?: string;

  // MCP search setting for LlamaCpp provider
  llama_cpp_use_mcp_search?: boolean;

  // Auto-generation settings
  auto_generation_enabled?: boolean;
  auto_gen_leftovers_count?: number;
  auto_gen_favorites_count?: number;
  auto_gen_auto_approve?: boolean;
}

export interface ProviderHealthResponse {
  healthy: boolean;
  provider?: string;
  model?: string;
  error?: string;
}
