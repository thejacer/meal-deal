/**
 * User type definitions.
 */

export interface User {
  id: number;
  email: string;
  name?: string;
  is_active: boolean;
  created_at?: string;
}

/**
 * AuthUser extends User with authentication tokens.
 */
export interface AuthUser extends User {
  access_token: string;
  refresh_token: string;
}
