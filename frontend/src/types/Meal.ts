/**
 * Meal-related type definitions.
 */

export interface MealBase {
  title: string;
  description?: string;
  cuisine_type?: string;
  meal_type: 'lunch' | 'dinner';
}

export interface MealCreate extends Omit<MealBase, 'id'> {}

export interface MealUpdate extends Partial<MealBase> {}

export interface MealResponse extends MealBase {
  id: number;
  user_id: number;
  created_at: string;
  updated_at?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface MealsListParams {
  user_id?: number;
  meal_type?: 'lunch' | 'dinner';
  cuisine_type?: string;
  search?: string;
  page: number;
  page_size: number;
}

export interface SearchMealsResponse {
  meals: MealResponse[];
  total: number;
}

/**
 * Plan Modifier type definitions for AI meal planning.
 */

export interface PlanModifierBase {
  text: string;
  color?: string;
}

export interface PlanModifierCreate extends Omit<PlanModifierBase, 'id' | 'user_id' | 'created_at'> {
  text: string;
}

export interface PlanModifierUpdate extends Partial<PlanModifierBase> {}

export interface PlanModifierResponse extends PlanModifierBase {
  id: number;
  user_id: number;
  created_at?: string;
}
