/** AI Configuration and Generation Types */

/** Schedule frequency options */
export type ScheduleFrequency = 'daily' | 'weekly' | 'biweekly' | 'monthly' | 'on_demand';

/** Full schedule configuration */
export interface MealSchedule {
  id: number;
  user_id: number;
  is_scheduled: boolean;
  schedule_frequency: ScheduleFrequency;
  schedule_day: string | null;
  schedule_time: string;
  auto_leftovers: boolean;
  leftover_frequency_days: number | null;
  leftovers_count: number;
  favorites_count: number;
  auto_approve: boolean;
  dietary_restrictions: string[];
  cuisine_preferences: string[];
  modifier_ids: number[];
}

export interface AIProviderConfig {
  preferred_provider: 'gemini' | 'openai' | 'openrouter' | 'llamacpp';
  temperature: number;
  max_tokens: number;
  openai_api_key?: string;
  gemini_api_key?: string;
  openrouter_api_key?: string;
  llama_cpp_url?: string;
  llama_cpp_model?: string;
  openai_model?: string;
  gemini_model?: string;
  openrouter_model?: string;
}

export interface WeeklyPlanGenerateRequest {
  dietary_restrictions?: string[];
  cuisine_preferences?: string[];
  include_leftovers?: boolean;
  leftovers_frequency_days?: number;
}

export interface GeneratedMeal {
  id: number;
  user_id: number;
  title: string;
  description?: string;
  cuisine_type?: string;
  meal_type: 'lunch' | 'dinner';
  instructions?: string;
  ingredients_json?: string;  // JSON stringified array of ingredients
  prep_time_minutes?: number;
  servings?: number;
  is_ai_generated: boolean;
  week_plan_id?: number;
  source_url?: string;  // For MCP-grounded recipes
  day_of_week?: string;  // Monday, Tuesday, etc.
  created_at: string;
}

export interface WeekPlan {
  id: number;
  user_id: number;
  name: string;
  modifiers_snapshot?: string;  // JSON snapshot of generation settings
  created_at: string;
}

export interface WeeklyPlanGenerationResult {
  week_plan: WeekPlan;
  meals: GeneratedMeal[];
  task_id?: number;
}

export interface ProviderHealthResponse {
  healthy: boolean;
  provider?: string;
  model?: string;
  error?: string;
  details?: Record<string, unknown>;
}

export interface SingleMealGenerateRequest {
  meal_type: 'lunch' | 'dinner';
  dietary_restrictions?: string[];
  cuisine_preference?: string;
  use_leftovers?: boolean;
}

/** Response from MCP search for recipe grounding */
export interface RecipeSearchResult {
  title: string;
  source_url: string;
  description: string;
  ingredients: string[];
  instructions: string;
  prep_time_minutes?: number;
  servings?: number;
}

// -----------------------------------------------------------------------------
// Two-Step Workflow Types
// -----------------------------------------------------------------------------

/** Meal workflow status */
export type MealStatus = 'draft' | 'approved' | 'completed' | 'rejected';

/** Generated meal with status field for two-step workflow */
export interface GeneratedMealWithStatus extends GeneratedMeal {
  status: MealStatus;
  approved_at?: string;
}

/** Request to generate weekly plan titles only */
export interface WeeklyPlanGenerateTitlesOnlyRequest {
  dietary_restrictions?: string[];
  cuisine_preferences?: string[];
  include_leftovers?: boolean;
  leftovers_frequency_days?: number;
  leftovers_count?: number;
  favorites_count?: number;
  modifier_ids?: number[];
}

/** Draft meal info (without full recipe details) */
export interface DraftMealInfo {
  id: number;
  user_id: number;
  title: string;
  description?: string;
  cuisine_type?: string;
  meal_type: 'lunch' | 'dinner';
  status: MealStatus;
  day_of_week?: string;  // Monday, Tuesday, etc.
  is_leftover?: boolean;
  created_at: string;
}

/** Master ingredients list response */
export interface WeekPlanIngredients {
  plan_id: number;
  week_start: string;
  name?: string;
  meals: {
    meal_id: number;
    meal_title: string;
    meal_type: string;
    week_plan_id: number;
    ingredients: string[];
  }[];
}

export interface MasterIngredientsResponse {
  master_list: string[];
  by_meal: {
    meal_id: number;
    meal_title: string;
    meal_type: string;
    week_plan_id?: number;
    ingredients: string[];
  }[];
  by_week?: WeekPlanIngredients[];
  total_count: number;
  meal_count: number;
}

/** Response for titles-only asynchronous weekly plan queue request.
 * Returns immediately with task_id that must be polled to completion.
 */
export interface TitlesOnlyWeeklyPlanResponse {
  success: boolean;
  task_id: number;
  status: string; // "queued", "processing", "completed", or "failed"
  message?: string;
}

/** Completed async task data returned after polling */
export interface TaskStatusResponse {
  id: number;
  user_id: number;
  task_type: string;
  status: string; // "queued", "processing", "completed", or "failed"
  parameters_json: string;
  result_week_plan_id: number;
  result_meal_id: number | null;
  error_message: string | null;
  raw_response: string | null;
  provider_used: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

/** Request to commit cached plan and approve first meal */
export interface CommitAndApproveRequest {
  task_id: number;
  day_of_week: string;
  slot: string;
  use_mcp_search?: boolean;
  week_start?: string;
}

/** Response from commit-and-approve — contains all real meal IDs */
export interface CommitAndApproveResponse {
  success: boolean;
  week_plan_id: number;
  meals: DraftMealInfo[];
  approval_task_id: number;
  target_meal_id: number;
}

/** Request to approve a meal slot and fill recipe details */
export interface ApproveMealRequest {
  meal_id: number;
  use_mcp_search?: boolean;
}

/** Response after approving a meal slot (async - returns task_id for polling) */
export interface ApproveMealResponse {
  success: boolean;
  task_id: number;
  status: string;
  message: string;
  meal?: GeneratedMealWithStatus;  // Only present if synchronous
}

/** Cache entry for a single week's meals (stored in localStorage) */
export interface CachedWeekEntry {
  timestamp: string;           // ISO when this cache was created
  cached_meals: Array<{
    title: string;
    day_of_week: string;
    slot: 'lunch' | 'dinner';
    status: MealStatus;
    cuisine_type?: string;
    is_leftover: boolean;
    created_at: string | null;
  }>;
}

/** Stack of cached week entries (last 3 unapproved meals generations) */
export interface CachedWeeksStack {
  weeks: CachedWeekEntry[];
  max_size?: number;           // Keep last N weeks (default: 3)
}

/** Response when a meal is unapproved */
export interface UnapproveMealResponse {
  success: boolean;
  plan_deleted?: boolean;
  cached_meals?: Array<{
    title: string;
    day_of_week: string;
    slot: 'lunch' | 'dinner';
    status: MealStatus;
    cuisine_type?: string;
    is_leftover: boolean;
    created_at: string | null;
  }>;
  meal?: GeneratedMealWithStatus;
}
