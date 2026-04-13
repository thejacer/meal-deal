/**
 * Sharing API service.
 */

import api from './client';
import { ShareCreate, ShareResponse, SharedMeal, PermissionLevel } from '../types/Share';

/**
 * Sharing service for managing meal sharing permissions.
 */
export const sharingService = {
  /**
   * Get all meals shared by the currently authenticated user.
   * @returns Array of shared meal records with share details.
   */
  async getMySharedMeals(): Promise<SharedMeal[]> {
    const response = await api.get<SharedMeal[]>('/sharing');
    return response.data;
  },

  /**
   * Share a meal with another user or email address.
   * @param data - Share creation request with meal ID, recipient, and permission level.
   * @returns The created share record.
   */
  async shareMeal(data: ShareCreate): Promise<ShareResponse> {
    const response = await api.post<ShareResponse>('/sharing/share', data);
    return response.data;
  },

  /**
   * Unshare a meal by removing the share record.
   * @param shareId - The unique identifier of the share to remove.
   */
  async unshareMeal(shareId: number): Promise<void> {
    await api.delete(`/sharing/unshare/${shareId}`);
  },

  /**
   * Get all shares for a specific meal.
   * @param mealId - The unique identifier of the meal.
   * @returns Array of share records for the meal.
   */
  async getMealShares(mealId: number): Promise<ShareResponse[]> {
    const response = await api.get<ShareResponse[]>(`/sharing/meal/${mealId}`);
    return response.data;
  },

  /**
   * Update permission level for an existing share.
   * @param shareId - The unique identifier of the share to update.
   * @param permissionLevel - The new permission level (view, edit, or administer).
   * @returns The updated share record.
   */
  async updatePermission(shareId: number, permissionLevel: PermissionLevel): Promise<ShareResponse> {
    const response = await api.put<ShareResponse>(`/sharing/${shareId}/permission`, {
      permission_level: permissionLevel,
    });
    return response.data;
  },
};
