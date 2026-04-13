/**
 * Favorites API service.
 */

import api from './client';
import { Favorite, FavoriteCreate } from '../types/Favorite';

/**
 * Favorites service for managing user meal favorites.
 */
export const favoritesService = {
  /**
   * Get all meals favorited by the currently authenticated user.
   * @returns Array of favorite records.
   */
  async getMyFavorites(): Promise<Favorite[]> {
    const response = await api.get<Favorite[]>('/favorites/');
    return response.data;
  },

  /**
   * Add a meal to the user's favorites.
   * @param data - Request containing the meal ID to favorite.
   * @returns The created favorite record.
   */
  async addFavorite(data: FavoriteCreate): Promise<Favorite> {
    const response = await api.post<Favorite>('/favorites/', data);
    return response.data;
  },

  /**
   * Remove a meal from the user's favorites.
   * @param mealId - The unique identifier of the meal to un favorite.
   */
  async removeFavorite(mealId: number): Promise<void> {
    await api.delete(`/favorites/meals/${mealId}`);
  },

  /**
   * Toggle a meal's favorited status.
   * @param mealId - The unique identifier of the meal.
   * @param currentlyFavorited - Whether the meal is currently favorited.
   * @returns The new favorite record if added, null if removed.
   */
  async toggleFavorite(mealId: number, currentlyFavorited: boolean): Promise<Favorite | null> {
    if (currentlyFavorited) {
      await this.removeFavorite(mealId);
      return null;
    } else {
      return this.addFavorite({ meal_id: mealId });
    }
  },

  /**
   * Add multiple meals to favorites in a batch operation.
   * @param mealIds - Array of meal IDs to favorite.
   * @returns Array of created favorite records.
   */
  async addFavoritesBatch(mealIds: number[]): Promise<Favorite[]> {
    const responses = await Promise.all(
      mealIds.map((id) => api.post<Favorite>('/favorites/', { meal_id: id }))
    );
    return responses.map((r) => r.data);
  },
};
