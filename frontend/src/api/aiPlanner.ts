/**
 * AI Planner API service for weekly meal plan generation.
 */

import api from './client';
import {
  WeeklyPlanGenerateRequest,
  WeeklyPlanGenerationResult,
  SingleMealGenerateRequest,
  GeneratedMeal,
  GeneratedMealWithStatus,
  ProviderHealthResponse,
  WeeklyPlanGenerateTitlesOnlyRequest,
  TitlesOnlyWeeklyPlanResponse,
  ApproveMealRequest,
  ApproveMealResponse,
  CommitAndApproveRequest,
  CommitAndApproveResponse,
  DraftMealInfo,
  TaskStatusResponse,
  MasterIngredientsResponse,
  MealSchedule,
  UnapproveMealResponse,
} from '../types/AIPlanner';

/**
 * AI Planner service for generating meal plans using configured AI provider.
 */
export const aiPlannerService = {
  /**
   * Generate a weekly meal plan based on user preferences.
   * @param request - User preferences and generation parameters.
   * @returns Generated weekly meal plan with meals array.
   */
  async generateWeeklyPlan(
    request: WeeklyPlanGenerateRequest
  ): Promise<WeeklyPlanGenerationResult> {
    const response = await api.post<WeeklyPlanGenerationResult>(
      '/ai-meal-planner/plans/generate',
      request
    );
    return response.data;
  },

  /**
   * Generate a single meal (lunch or dinner).
   * @param data - Single meal generation request.
   * @returns Generated meal data.
   */
  async generateSingleMeal(data: SingleMealGenerateRequest): Promise<GeneratedMeal> {
    const response = await api.post<GeneratedMeal>(
      '/ai-meal-planner/meals/generate',
      data
    );
    return response.data;
  },

  /**
   * Check the health of the configured AI provider.
   * @returns Health status response.
   */
  async checkHealth(): Promise<ProviderHealthResponse> {
    const response = await api.get<ProviderHealthResponse>(
      '/ai-meal-planner/health'
    );
    return response.data;
  },

  /**
   * Transform flat meal array into day-based grouped structure for display.
   * @param meals - Flat array of generated meals from backend.
   * @returns Object with days as keys and meal type objects as values.
   */
  transformToDayView(meals: GeneratedMeal[]): Record<string, Record<string, GeneratedMeal>> {
    const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
    
    return days.reduce((acc, day) => {
      acc[day] = meals
        .filter((m) => m.day_of_week === day)
        .reduce((slotAcc, meal) => ({
          ...slotAcc,
          [meal.meal_type]: meal,
        }), {} as Record<string, GeneratedMeal>);
      return acc;
    }, {} as Record<string, Record<string, GeneratedMeal>>);
  },

  // -----------------------------------------------------------------------------
  // Two-Step Workflow Methods
  // -----------------------------------------------------------------------------

  /**
   * Generate weekly plan with meal titles only (Phase 1 - fast).
   * This creates draft meals without ingredients/instructions.
   * Use approveMeal() to fill in recipe details for approved slots.
   * @param request - User preferences and generation parameters.
   * @returns Week plan with draft meal titles only.
   */
  async generateWeeklyPlanTitlesOnly(
    request: WeeklyPlanGenerateTitlesOnlyRequest
  ): Promise<TitlesOnlyWeeklyPlanResponse> {
    const response = await api.post<TitlesOnlyWeeklyPlanResponse>(
      '/ai-meal-planner/plans/generate-titles-only',
      request
    );
    return response.data;
  },

  /**
   * Commit a cached (DB-less) plan to the database and approve the first meal.
   * This is the first-approval action in the commit-and-approve workflow.
   * Throws with status 409 when another device already committed a plan this week.
   */
  async commitAndApprove(request: CommitAndApproveRequest): Promise<CommitAndApproveResponse> {
    const response = await api.post<CommitAndApproveResponse>(
      '/ai-meal-planner/plans/commit-and-approve',
      request,
    );
    return response.data;
  },

   /**
      * Approve a draft meal slot and fill in recipe details (Phase 2).
      * Uses MCP Brave search to find real recipes from the web.
      * @param request - Meal ID to approve and whether to use MCP search.
      * @returns Approved meal with full recipe details.
      */
    async approveMeal(request: ApproveMealRequest): Promise<ApproveMealResponse> {
       // Check if user is logged in before making API call
       const accessToken = localStorage.getItem('access_token');
       if (!accessToken) {
         alert('You need to log in first to approve meals!');
         window.location.href = '/login';
         throw new Error('Not authenticated - redirecting to login');
       }
       
       try {
         const response = await api.post<ApproveMealResponse>(
           `/ai-meal-planner/meals/${request.meal_id}/approve`,
           request
         );
         return response.data;
       } catch (error: any) {
         // If still unauthorized after token refresh attempt, redirect to login
         if (error?.response?.status === 401 || error?.response?.status === 500) {
           console.error('Authentication failed:', error);
           alert('Session expired. Please log in again.');
           localStorage.removeItem('access_token');
           localStorage.removeItem('refresh_token');
           window.location.href = '/login';
         }
         throw error;
       }
     },

/**
      * Get status of a background AI generation task.
      * @param taskId - The task ID returned from the async generation endpoint.
      * @returns Task status and result information.
      */
    async getTaskStatus(taskId: number): Promise<TaskStatusResponse> {
      const response = await api.get(
        `/ai-meal-planner/tasks/${taskId}`
      );
      return response.data;
    },

    /**
      * Poll a task until it completes (or fails).
      * @param taskId - The task ID to poll.
      * @param maxAttempts - Maximum number of polling attempts (default: 60 for 2 min total with 2s interval).
      * @returns Completed task data once status is 'completed'.
      * @throws Error if task fails or times out.
      */
     async pollTaskUntilComplete(
       taskId: number,
       maxAttempts: number = 60
     ): Promise<TaskStatusResponse> {
      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        const taskStatus = await this.getTaskStatus(taskId);
        
        if (taskStatus.status === 'completed') {
          console.log(`[pollTaskUntilComplete] Task ${taskId} completed after ${attempt + 1} attempts`);
          return taskStatus;
        }
        
        if (taskStatus.status === 'failed') {
          throw new Error(
            `Task ${taskId} failed: ${taskStatus.error_message || 'Unknown error'}`
          );
        }
        
        // Still processing - wait 2 seconds before next poll
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
      
      throw new Error(
        `Task ${taskId} polling timeout after ${maxAttempts} attempts (${maxAttempts * 2}s)`
      );
    },

    /**
     * Get week plan with meals by ID.
     * @param weekPlanId - The week plan ID to fetch.
     * @returns Week plan data including all assigned meals.
     */
    async getWeekPlanWithMeals(weekPlanId: number): Promise<any> {
      const response = await api.get(`/meals/week-plan/${weekPlanId}`);
      return response.data;
    },

    /**
     * Get a single meal by ID.
     * @param mealId - The meal ID to fetch.
     * @returns Meal data.
     */
    async getMealById(mealId: number): Promise<GeneratedMealWithStatus> {
      const response = await api.get<GeneratedMealWithStatus>(`/meals/${mealId}`);
      return response.data;
    },

   /**
* Reset a completed/approved meal back to draft status so it can be rerolled.
       * If this was the last saved meal in the plan, cascade deletes the entire plan and returns cached meals.
       */
      async unapproveMeal(mealId: number): Promise<UnapproveMealResponse> {
        const response = await api.post(`/ai-meal-planner/meals/${mealId}/unapprove`);
        return response.data;
      },

    /**
     * List all week plans for the user (newest first).
     * Lightweight: id, name, created_at, week_start only.
     */
    async listWeekPlans(): Promise<{ id: number; name: string; created_at: string; week_start: string }[]> {
      const response = await api.get<{ week_plans: { id: number; name: string; created_at: string; week_start: string }[] }>('/meals/week-plan/list');
      return response.data.week_plans;
    },

    /**
     * Get the current (most recent) week plan for the logged-in user.
     * Returns null if no plan exists.
     */
    async getCurrentWeekPlan(): Promise<{ week_plan: { id: number; name: string; week_start?: string; created_at: string } | null; meals: DraftMealInfo[] }> {
      const response = await api.get('/meals/week-plan/current');
      return response.data;
    },

    /**
     * Move a meal to a different day/slot within a week plan.
     * Swaps if the target slot is occupied.
     *
     * The backend returns meals with a `slot` field (from WeekPlanMeal).
     * We normalise it to `meal_type` so transformDraftMealsToDayView works correctly.
     */
    async moveMeal(weekPlanId: number, mealId: number, targetDay: string, targetSlot: string): Promise<{ meals: DraftMealInfo[] }> {
      const response = await api.post(`/meals/week-plan/${weekPlanId}/move-meal`, {
        meal_id: mealId,
        target_day: targetDay,
        target_slot: targetSlot,
      });
      const data = response.data as { id: number; meals: (DraftMealInfo & { slot?: string })[] };
      const meals: DraftMealInfo[] = (data.meals ?? []).map(m => ({
        ...m,
        // slot comes from WeekPlanMeal; meal_type is what the calendar view keys on
        meal_type: (m.slot ?? m.meal_type) as 'lunch' | 'dinner',
      }));
      return { meals };
    },

    /**
     * Reroll a single meal slot.
     */
    async rerollMealSlot(slotId: number, originalMealId: number, cuisinePreference?: string): Promise<{ success: boolean; new_meal: GeneratedMealWithStatus }> {
      const response = await api.post(`/ai-meal-planner/plans/slots/${slotId}/reroll`, {
        week_plan_slot_id: slotId,
        original_meal_id: originalMealId,
        cuisine_preference: cuisinePreference,
      });
      return response.data;
    },

    // ── Schedule ──────────────────────────────────────────────────────────────

    /** Get the user's auto-generation schedule settings from the AI config. */
    async getSchedule(): Promise<MealSchedule> {
      const response = await api.get<Record<string, unknown>>('/ai-meal-planner/config');
      const c = response.data;
      return {
        id: (c.id as number) ?? 0,
        user_id: (c.user_id as number) ?? 0,
        is_scheduled: (c.auto_generation_enabled as boolean) ?? false,
        schedule_frequency: 'weekly',
        schedule_day: 'Sunday',
        schedule_time: '07:00',
        auto_leftovers: ((c.auto_gen_leftovers_count as number) ?? 0) > 0,
        leftover_frequency_days: null,
        leftovers_count: (c.auto_gen_leftovers_count as number) ?? 0,
        favorites_count: (c.auto_gen_favorites_count as number) ?? 0,
        auto_approve: (c.auto_gen_auto_approve as boolean) ?? true,
        dietary_restrictions: [],
        cuisine_preferences: [],
        modifier_ids: [],
      };
    },

    /** Save auto-generation schedule settings to the AI config. */
    async saveSchedule(schedule: Partial<MealSchedule>): Promise<MealSchedule> {
      const response = await api.post<Record<string, unknown>>('/ai-meal-planner/config', {
        auto_generation_enabled: schedule.is_scheduled,
        auto_gen_leftovers_count: schedule.leftovers_count,
        auto_gen_favorites_count: schedule.favorites_count,
        auto_gen_auto_approve: schedule.auto_approve,
      });
      const c = response.data;
      return {
        id: (c.id as number) ?? 0,
        user_id: (c.user_id as number) ?? 0,
        is_scheduled: (c.auto_generation_enabled as boolean) ?? false,
        schedule_frequency: 'weekly',
        schedule_day: 'Sunday',
        schedule_time: '07:00',
        auto_leftovers: ((c.auto_gen_leftovers_count as number) ?? 0) > 0,
        leftover_frequency_days: null,
        leftovers_count: (c.auto_gen_leftovers_count as number) ?? 0,
        favorites_count: (c.auto_gen_favorites_count as number) ?? 0,
        auto_approve: (c.auto_gen_auto_approve as boolean) ?? true,
        dietary_restrictions: [],
        cuisine_preferences: [],
        modifier_ids: [],
      };
    },

    /**
     * Get the scheduler's current status and last check results.
     */
    async getSchedulerStatus(): Promise<{
      running: boolean;
      jobs_count: number;
      last_check_at: string | null;
      last_check_users: number;
      last_check_tasks_queued: number;
      last_check_error: string | null;
    }> {
      const response = await api.get('/ai-meal-planner/scheduler/status');
      return response.data;
    },

    /**
     * Force the scheduler to fire immediately for all users with scheduling enabled.
     * Bypasses the hourly cron window — useful for testing.
     * @returns Summary of users checked and task IDs queued.
     */
    async triggerScheduler(): Promise<{
      triggered: boolean;
      users_checked: number;
      tasks_queued: number;
      task_ids: number[];
      message: string;
    }> {
      const response = await api.post('/ai-meal-planner/scheduler/trigger');
      return response.data;
    },

    /**
     * Send a trivial hello-world prompt to the configured AI provider.
     * Proves the scheduler → AI path works without a full generation run.
     */
    async testSchedulerAI(): Promise<{
      success: boolean;
      provider: string;
      model: string;
      seed: number;
      response: string;
      error?: string;
    }> {
      const response = await api.post('/ai-meal-planner/scheduler/test-ai');
      return response.data;
    },

    /**
     * Generate a public share token for a week plan.
     * Returns the same token if the plan was already shared.
     * @param weekPlanId - The plan to share.
     * @returns Share token string.
     */
    async sharePlan(weekPlanId: number): Promise<{ share_token: string }> {
      const response = await api.post<{ share_token: string }>(
        `/meals/week-plan/${weekPlanId}/share`
      );
      return response.data;
    },

    /**
     * Get a publicly shared week plan by share token (no auth required).
     * @param token - The share token from the URL.
     * @returns Week plan with meals.
     */
    async getSharedPlan(token: string): Promise<any> {
      const response = await api.get(`/meals/shared/${token}`);
      return response.data;
    },

    /**
     * Get the master ingredients list for completed meals.
     * @param week_plan_ids - Optional array of week plan IDs to filter by,
     *   passed as a comma-separated query parameter.
     * @returns Aggregated ingredients across approved meals, optionally
     *   grouped by selected weeks.
     */
    async getMasterIngredientsList(week_plan_ids?: number[]): Promise<MasterIngredientsResponse> {
      const params: Record<string, string> | undefined = week_plan_ids?.length
        ? { week_plan_ids: week_plan_ids.join(',') }
        : undefined;
      const response = await api.get<MasterIngredientsResponse>('/meals/ingredients/master-list', { params });
      return response.data;
    },

    /**
     * Transform draft meals into day-based grouped structure for display.
    * @param meals - Flat array of draft meals from titles-only generation.
    * @returns Object with days as keys and meal type objects as values.
    */
   transformDraftMealsToDayView(meals: DraftMealInfo[]): Record<string, Record<string, DraftMealInfo>> {
     const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
     
     console.log('Transforming meals:', meals.length, 'meals');
     
     // Initialize all days with empty meal objects
     const result = days.reduce((acc, day) => {
       acc[day] = {};
       return acc;
     }, {} as Record<string, Record<string, DraftMealInfo>>);
     
     // Group meals by day and meal type
     meals.forEach((meal) => {
       if (!meal.day_of_week) {
         console.warn('⚠️ Meal missing day_of_week:', meal.id, meal.title);
         return;
       }
       
       // Normalize day name to Title Case (handles 'MONDAY', 'monday', 'Monday' etc.)
       const normalizedDay = meal.day_of_week.charAt(0).toUpperCase() + 
                            meal.day_of_week.slice(1).toLowerCase();
       
       console.log(`Mapping meal ${meal.id} (${normalizedDay}, ${meal.meal_type}): ${meal.title}`);
       
       if (result[normalizedDay]) {
         result[normalizedDay][meal.meal_type] = meal;
       } else {
         console.warn('Unknown day of week:', normalizedDay);
       }
     });
     
     const daysWithMeals = Object.keys(result).filter(day => Object.keys(result[day]).length > 0);
     console.log('Result: Days with meals:', daysWithMeals);
     
     return result;
   },
};
