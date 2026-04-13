/**
 * Plan Modifiers API service.
 */

import api from './client';
import { PlanModifierCreate, PlanModifierUpdate, PlanModifierResponse } from '../types/Meal';

/**
 * Modifiers service for CRUD operations on plan modifier resources.
 * Modifiers are user-created badges that can be applied to meal plan generations.
 */
export const modifiersService = {
  /**
   * Get all modifiers for the current authenticated user.
   * @returns Array of modifier response objects.
   */
  async getMyModifiers(): Promise<PlanModifierResponse[]> {
    const response = await api.get<PlanModifierResponse[]>(`/modifiers`);
    return response.data;
  },

  /**
   * Get a specific modifier by its ID.
   * @param modifierId - The unique identifier of the modifier.
   * @returns The modifier response data.
   */
  async getModifierById(modifierId: number): Promise<PlanModifierResponse> {
    const response = await api.get<PlanModifierResponse>(`/modifiers/${modifierId}`);
    return response.data;
  },

  /**
   * Create a new plan modifier.
   * @param data - Modifier creation data (text and optional color).
   * @returns The created modifier response.
   */
  async createModifier(data: PlanModifierCreate): Promise<PlanModifierResponse> {
    const response = await api.post<PlanModifierResponse>('/modifiers', data);
    return response.data;
  },

  /**
   * Update an existing plan modifier.
   * @param modifierId - The unique identifier of the modifier to update.
   * @param data - Partial modifier update data (text and/or color).
   * @returns The updated modifier response.
   */
  async updateModifier(modifierId: number, data: PlanModifierUpdate): Promise<PlanModifierResponse> {
    const response = await api.put<PlanModifierResponse>(`/modifiers/${modifierId}`, data);
    return response.data;
  },

  /**
   * Delete a plan modifier by its ID.
   * @param modifierId - The unique identifier of the modifier to delete.
   */
  async deleteModifier(modifierId: number): Promise<void> {
    await api.delete(`/modifiers/${modifierId}`);
  },
};
