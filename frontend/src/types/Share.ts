/**
 * Share-related type definitions.
 */

export type PermissionLevel = 'view' | 'edit' | 'administer';

export interface ShareBase {
  meal_id: number;
  shared_by_user_id: number;
  recipient_user_id: number | null;
  permission_level: PermissionLevel;
}

export interface ShareCreate extends Omit<ShareBase, 'id'> {}

export interface ShareResponse extends ShareBase {
  id: number;
  created_at: string;
}

export interface ShareUpdate {
  permission_level?: PermissionLevel;
}

export interface SharedMeal {
  meal: MealResponse;
  share: ShareResponse | null;
  recipient_email?: string;
  can_modify_permissions: boolean;
}

// Import MealResponse reference from Meal types
import type { MealResponse } from './Meal';
