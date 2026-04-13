/**
 * Meals API service.
 */

import api from './client';
import {
  MealCreate,
  MealUpdate,
  MealResponse,
  PaginatedResponse,
  MealsListParams,
} from '../types/Meal';

/**
 * Meals service for CRUD operations on meal resources.
 */
export const mealsService = {
  /**
   * Get the currently authenticated user's meals with pagination and filtering.
   * @param params - Optional query parameters for filtering and pagination.
   * @returns Paginated response containing the user's meals.
   */
  async getMyMeals(params?: Partial<MealsListParams>): Promise<PaginatedResponse<MealResponse>> {
    const queryParams = new URLSearchParams({
      page: (params?.page ?? 1).toString(),
      page_size: (params?.page_size ?? 10).toString(),
    });

    if (params?.meal_type) queryParams.append('meal_type', params.meal_type);
    if (params?.cuisine_type) queryParams.append('cuisine_type', params.cuisine_type);
    if (params?.search) queryParams.append('search', params.search);

    // /meals returns { data: [...], total, page, page_size, total_pages, has_next, has_prev }
    const response = await api.get<{ data: MealResponse[]; total: number; page: number; page_size: number; total_pages: number; has_next: boolean; has_prev: boolean }>(`/meals?${queryParams}`);
    const raw = response.data;
    return {
      items: raw.data ?? [],
      total: raw.total,
      page: raw.page,
      page_size: raw.page_size,
      total_pages: raw.total_pages,
      has_next: raw.has_next,
      has_prev: raw.has_prev,
    };
  },

  /**
   * Get all meals with pagination and filtering (public endpoint).
   * @param params - Optional query parameters for filtering and pagination.
   * @returns Paginated response containing meals.
   */
  async getMeals(params?: Partial<MealsListParams>): Promise<PaginatedResponse<MealResponse>> {
    const queryParams = new URLSearchParams({
      page: (params?.page ?? 1).toString(),
      page_size: (params?.page_size ?? 10).toString(),
    });
    
    if (params?.meal_type) queryParams.append('meal_type', params.meal_type);
    if (params?.cuisine_type) queryParams.append('cuisine_type', params.cuisine_type);
    if (params?.search) queryParams.append('search', params.search);

    const response = await api.get<PaginatedResponse<MealResponse>>(`/meals?${queryParams}`);
    return response.data;
  },

  /**
   * Get a specific meal by its ID.
   * @param mealId - The unique identifier of the meal.
   * @returns The meal response data.
   */
  async getMealById(mealId: number): Promise<MealResponse> {
    const response = await api.get<MealResponse>(`/meals/${mealId}`);
    return response.data;
  },

  /**
   * Create a new meal.
   * @param data - Meal creation data.
   * @returns The created meal response.
   */
  async createMeal(data: MealCreate): Promise<MealResponse> {
    const response = await api.post<MealResponse>('/meals', data);
    return response.data;
  },

  /**
   * Update an existing meal.
   * @param mealId - The unique identifier of the meal to update.
   * @param data - Partial meal update data.
   * @returns The updated meal response.
   */
  async updateMeal(mealId: number, data: MealUpdate): Promise<MealResponse> {
    const response = await api.put<MealResponse>(`/meals/${mealId}`, data);
    return response.data;
  },

  /**
   * Delete a meal by its ID.
   * @param mealId - The unique identifier of the meal to delete.
   */
  async deleteMeal(mealId: number): Promise<void> {
    await api.delete(`/meals/${mealId}`);
  },

  /**
   * Search for meals by query string.
   * @param query - The search query string.
   * @param page - Page number for pagination (default: 1).
   * @param page_size - Number of results per page (default: 10).
   * @returns Paginated response containing search results.
   */
  async searchMeals(query: string, page = 1, page_size = 10): Promise<PaginatedResponse<MealResponse>> {
    const response = await api.get<PaginatedResponse<MealResponse>>(
      `/meals/search?q=${encodeURIComponent(query)}&page=${page}&page_size=${page_size}`
    );
    return response.data;
  },
};
