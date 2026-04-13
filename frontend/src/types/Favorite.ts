/**
 * Favorite-related type definitions.
 */

export interface Favorite {
  id: number;
  user_id: number;
  meal_id: number;
  created_at?: string;
}

export interface FavoriteCreate {
  meal_id: number;
}

export interface IsFavoritedResponse {
  user_id: number;
  meal_id: number;
  is_favorited: boolean;
}
