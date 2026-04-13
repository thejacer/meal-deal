/**
 * AI Configuration API service.
 */

import api from './client';
import { AIConfigResponse, AIConfigUpdate, ProviderHealthResponse } from '../types/AIConfig';

export const aiConfigService = {
  /**
   * Get the current user's AI provider configuration.
   */
  async getConfig(): Promise<AIConfigResponse> {
    const response = await api.get<AIConfigResponse>('/ai-meal-planner/config');
    return response.data;
  },

  /**
   * Create or update the user's AI provider configuration.
   */
  async saveConfig(data: AIConfigUpdate): Promise<AIConfigResponse> {
    const response = await api.post<AIConfigResponse>('/ai-meal-planner/config', data);
    return response.data;
  },

  /**
   * Test the currently configured AI provider's health.
   */
  async testProvider(): Promise<ProviderHealthResponse> {
    const response = await api.get<ProviderHealthResponse>('/ai-meal-planner/config/health');
    return response.data;
  },
};
