import { useState, useEffect, useRef, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { ModifierManagementModal } from '../components/modifiers/ModifierManagementModal';
import { WeekCalendarView } from '../components/meals/WeekCalendarView';
import { RecipeDetailModal } from '../components/meals/RecipeDetailModal';
import {
  Brain, ChefHat, Save, RefreshCw, Tag, CheckCircle,
  Loader2, Leaf, Star, Calendar, X, ChevronLeft, ChevronRight, Share2,
} from 'lucide-react';
import { PlanModifierResponse } from '../types/Meal';
import { aiPlannerService } from '../api/aiPlanner';
import {
  DraftMealInfo, GeneratedMealWithStatus, MealStatus, TaskStatusResponse,
  CachedWeekEntry, CachedWeeksStack,
} from '../types/AIPlanner';

// ─── localStorage keys ────────────────────────────────────────────────────────
const LS_PLAN        = 'meal_planner_plan';
const LS_COMPLETED   = 'meal_planner_completed';
const LS_TASK_ID     = 'pending_gen_task_id';
const LS_PREFERENCES = 'meal_planner_prefs';
const LS_MODIFIERS   = 'meal_planner_modifiers';
const LS_CACHED_WEEKS = 'meal_planner_cached_weeks';

// ─── cached weeks stack helpers (last 3 unapproved week plans) ────────────────
function getCachedWeeks(): CachedWeeksStack {
  try {
    const raw = localStorage.getItem(LS_CACHED_WEEKS);
    if (!raw) return { weeks: [] };
    return JSON.parse(raw) as CachedWeeksStack;
  } catch {
    return { weeks: [] };
  }
}

function addToCachedWeeks(cachedMeals: CachedWeekEntry['cached_meals']): void {
  const stack = getCachedWeeks();
  const newEntry: CachedWeekEntry = {
    timestamp: new Date().toISOString(),
    cached_meals: cachedMeals,
  };
  // Add to beginning, keep only last 3 weeks
  const MAX_CACHED_WEEKS = 3;
  stack.weeks.unshift(newEntry);
  if (stack.weeks.length > MAX_CACHED_WEEKS) {
    stack.weeks = stack.weeks.slice(0, MAX_CACHED_WEEKS);
  }
  try {
    localStorage.setItem(LS_CACHED_WEEKS, JSON.stringify(stack));
  } catch {
    /* ignore storage quota errors */
  }
}

function getLatestCachedWeeks(): CachedWeekEntry['cached_meals'] | null {
  const stack = getCachedWeeks();
  return stack.weeks.length > 0 ? stack.weeks[0].cached_meals : null;
}

function clearCachedWeeks(): void {
  localStorage.removeItem(LS_CACHED_WEEKS);
}

// ─── helpers ──────────────────────────────────────────────────────────────────
function readLS<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}
function writeLS(key: string, value: unknown) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* quota */ }
}

// ─── Controlled number input that allows the field to be fully cleared ────────
interface NumInputProps {
  label: React.ReactNode;
  value: number;
  min?: number;
  max?: number;
  hint?: string;
  onChange: (n: number) => void;
}
function NumInput({ label, value, min = 0, max = 999, hint, onChange }: NumInputProps) {
  // Keep a local string so the user can backspace to empty without snapping
  const [raw, setRaw] = useState(String(value));

  // Sync if parent value changes from outside (e.g. reset)
  useEffect(() => { setRaw(String(value)); }, [value]);

  const commit = (str: string) => {
    const n = parseInt(str, 10);
    if (!isNaN(n)) {
      const clamped = Math.max(min, Math.min(max, n));
      onChange(clamped);
      setRaw(String(clamped));
    } else {
      // Empty / invalid → revert to current value
      setRaw(String(value));
    }
  };

  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
      <input
        type="number"
        inputMode="numeric"
        min={min}
        max={max}
        value={raw}
        onChange={(e) => setRaw(e.target.value)}
        onBlur={(e) => commit(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && commit((e.target as HTMLInputElement).value)}
        className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-pink-500"
      />
      {hint && <p className="text-xs text-gray-400 mt-0.5">{hint}</p>}
    </div>
  );
}

// ─── Badge helper ─────────────────────────────────────────────────────────────
function modifierTextColor(hex: string): string {
  const rgb = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || '#ec4899');
  if (!rgb) return '#ffffff';
  const lum = (0.299 * parseInt(rgb[1], 16) + 0.587 * parseInt(rgb[2], 16) + 0.114 * parseInt(rgb[3], 16)) / 255;
  return lum < 0.5 ? '#ffffff' : '#000000';
}

// ─── Component ────────────────────────────────────────────────────────────────
export function AIMealPlannerPage() {
  const location = useLocation();
  const locationState = location.state as { weekPlanId?: number; weekStart?: string } | null;
  const incomingWeekPlanId = locationState?.weekPlanId ?? null;
  const incomingWeekStart  = locationState?.weekStart  ?? null;

  // ── Week-start helpers ────────────────────────────────────────────────────
  function weekMonday(d: Date): Date {
    const day = d.getDay(); // 0=Sun
    const diff = day === 0 ? -6 : 1 - day;
    const r = new Date(d);
    r.setDate(r.getDate() + diff);
    r.setHours(0, 0, 0, 0);
    return r;
  }
  function isoDate(d: Date): string {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  // Preferences — stored in localStorage so they survive page reloads
  const [preferences, setPreferences] = useState(() => readLS<{
    meal_types: ('lunch' | 'dinner')[];
    cuisine_preferences: string[];
    dietary_restrictions: string;
    include_leftovers: boolean;
    leftovers_count: number;
    favorites_count: number;
  }>(LS_PREFERENCES) ?? {
    meal_types: ['lunch', 'dinner'] as ('lunch' | 'dinner')[],
    cuisine_preferences: [] as string[],
    dietary_restrictions: '',
    include_leftovers: false,
    leftovers_count: 0,
    favorites_count: 0,
  });

  // Generated plan — NOT restored from localStorage; only loaded from backend on mount
  // (plans without ≥1 completed meal don't show on refresh)
  const [generatedPlan, setGeneratedPlan] = useState<Record<string, Record<string, DraftMealInfo>> | null>(null);
  const [completedMeals, setCompletedMeals] = useState<Record<number, GeneratedMealWithStatus>>({});
  const [approvingMeals, setApprovingMeals] = useState<Record<number, boolean>>({});
  const [isGenerating, setIsGenerating] = useState(false);
  const [showSuccess, setShowSuccess] = useState(false);
  const [weekPlanId, setWeekPlanId] = useState<number | null>(null);
  // When non-null, the plan is cached in task.raw_response but not yet in the DB.
  // The first meal approval will commit the plan via commit-and-approve.
  const [pendingTaskId, setPendingTaskId] = useState<number | null>(null);

  // The Monday of the week currently shown in the calendar (independent of whether a plan exists)
  const [displayedWeekStart, setDisplayedWeekStart] = useState<Date>(() => {
    if (incomingWeekStart) return new Date(incomingWeekStart + 'T00:00:00');
    return weekMonday(new Date());
  });

  // Recipe detail modal
  const [recipeModal, setRecipeModal] = useState<{
    isOpen: boolean;
    meal: GeneratedMealWithStatus | null;
    title: string;
  }>({ isOpen: false, meal: null, title: '' });

  // Modifier state — persisted so badges survive reload
  const [showModifierModal, setShowModifierModal] = useState(false);
  const [selectedModifiers, setSelectedModifiers] = useState<PlanModifierResponse[]>(
    () => readLS(LS_MODIFIERS) ?? []
  );

  // Sharing state
  const [isSharing, setIsSharing] = useState(false);
  const [shareLink, setShareLink] = useState<string | null>(null);

  // Generation error (e.g. background task failed on return)
  const [generationError, setGenerationError] = useState<string | null>(null);

  // First-visit AI welcome — shown once per new account
  const [showFirstLoginWelcome, setShowFirstLoginWelcome] = useState(() => {
    try { return localStorage.getItem('mealdeal_first_login') === null; } catch { return false; }
  });

  // Polling abort ref — lets us cancel if the user navigates away
  const abortRef = useRef(false);

  // ── Persist preferences and modifiers to localStorage (survives reload) ────
  useEffect(() => { writeLS(LS_PREFERENCES, preferences); }, [preferences]);
  useEffect(() => { writeLS(LS_MODIFIERS, selectedModifiers); }, [selectedModifiers]);

  // First-login welcome: dismiss automatically after 12s and mark localStorage so it never shows again
  useEffect(() => {
    if (!showFirstLoginWelcome) return;
    const timer = setTimeout(() => setShowFirstLoginWelcome(false), 12000);
    return () => clearTimeout(timer);
  }, [showFirstLoginWelcome]);

  // ── On mount: load week plan (specific from calendar nav, or current) ──────
  useEffect(() => {
    if (incomingWeekPlanId) {
      // User navigated from calendar — load that specific plan, replacing state
      aiPlannerService.getWeekPlanWithMeals(incomingWeekPlanId).then(data => {
        if (data.meals?.length > 0) {
          setWeekPlanId(data.id);
          const dayView = aiPlannerService.transformDraftMealsToDayView(data.meals);
          setGeneratedPlan(dayView);
          // Restore completedMeals from the plan's meal statuses
          const completed: Record<number, GeneratedMealWithStatus> = {};
          (data.meals as GeneratedMealWithStatus[]).forEach(m => {
            if (m.status === 'completed') completed[m.id] = m;
          });
          setCompletedMeals(completed);
          // Sync the displayed week to this plan's Monday
          if (data.week_start) setDisplayedWeekStart(new Date(data.week_start + 'T00:00:00'));
        } else if (incomingWeekStart) {
          // No meals but we know the target week — show empty state for that week
          setGeneratedPlan(null);
          setWeekPlanId(null);
        }
      }).catch(() => { /* plan may be empty */ });
    } else if (incomingWeekStart) {
      // Navigated from month calendar to a week with no plan
      aiPlannerService.listWeekPlans().then(plans => {
        const match = plans.find(p => p.week_start === incomingWeekStart);
        if (match) {
          aiPlannerService.getWeekPlanWithMeals(match.id).then(data => {
            if (data.meals?.length > 0) {
              setWeekPlanId(data.id);
              const dayView = aiPlannerService.transformDraftMealsToDayView(data.meals);
              setGeneratedPlan(dayView);
              const completed: Record<number, GeneratedMealWithStatus> = {};
              (data.meals as GeneratedMealWithStatus[]).forEach((m: GeneratedMealWithStatus) => {
                if (m.status === 'completed') completed[m.id] = m;
              });
              setCompletedMeals(completed);
            }
          }).catch(() => {});
        } else {
          // No plan for this week — clear view, show the week's empty state
          setGeneratedPlan(null);
          setWeekPlanId(null);
          setCompletedMeals({});
        }
      }).catch(() => {});
} else {
      aiPlannerService.getCurrentWeekPlan().then(result => {
        let hasDbPlan = false;
        // Backend only returns a plan if ≥1 meal is completed — safe to display directly
        if (result.week_plan && result.meals.length > 0) {
          setWeekPlanId(result.week_plan.id);
          const dayView = aiPlannerService.transformDraftMealsToDayView(result.meals);
          setGeneratedPlan(dayView);
          const completed: Record<number, GeneratedMealWithStatus> = {};
          (result.meals as GeneratedMealWithStatus[]).forEach(m => {
            if (m.status === 'completed') completed[m.id] = m;
          });
          setCompletedMeals(completed);
          hasDbPlan = true;
        }
        
        // If no DB plan, fallback to localStorage cache stack
        if (!hasDbPlan) {
          const cachedMeals = getLatestCachedWeeks();
          if (cachedMeals) {
            const syntheticMeals: DraftMealInfo[] = cachedMeals.map((m, idx) => ({
              id: -(idx + 1),  // negative IDs for uncommitted state
              user_id: 0,
              title: m.title,
              meal_type: m.slot as 'lunch' | 'dinner',
              status: m.status as MealStatus,
              day_of_week: m.day_of_week,
              cuisine_type: m.cuisine_type,
              is_leftover: m.is_leftover,
              created_at: new Date().toISOString(),
            }));
            const dayView = aiPlannerService.transformDraftMealsToDayView(syntheticMeals);
            setGeneratedPlan(dayView);
          }
        }
      }).catch(() => {
        // API error — still try cache as fallback
        const cachedMeals = getLatestCachedWeeks();
        if (cachedMeals) {
          const syntheticMeals: DraftMealInfo[] = cachedMeals.map((m, idx) => ({
            id: -(idx + 1),
            user_id: 0,
            title: m.title,
            meal_type: m.slot as 'lunch' | 'dinner',
            status: m.status as MealStatus,
            day_of_week: m.day_of_week,
            cuisine_type: m.cuisine_type,
            is_leftover: m.is_leftover,
            created_at: new Date().toISOString(),
          }));
          const dayView = aiPlannerService.transformDraftMealsToDayView(syntheticMeals);
          setGeneratedPlan(dayView);
        } else {
          setGeneratedPlan(null);
          setWeekPlanId(null);
          setCompletedMeals({});
        }
      });
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incomingWeekPlanId]);

  // ── Parse cached titles (raw_response) into a synthetic day-view plan ───────
  // Meals get temporary negative IDs so the calendar can render them without
  // DB records.  The real IDs are assigned on first approval (commit-and-approve).
  const parseTitlesIntoDayView = (rawResponse: string, taskId: number) => {
    try {
      // Clear old cache when a fresh generation completes
      clearCachedWeeks();
      
      const data = JSON.parse(rawResponse) as {
        slots: Array<{
          day: string; slot: string; title: string;
          description?: string; cuisine_type?: string;
          is_leftover?: boolean; is_favorite?: boolean; favorite_meal_id?: number;
        }>;
      };
      if (!data.slots?.length) return;

      const now = new Date().toISOString();
      const syntheticMeals: DraftMealInfo[] = data.slots.map((s, idx) => ({
        id: -(idx + 1),          // synthetic: negative so we know it's uncommitted
        user_id: 0,
        title: s.title,
        description: s.description,
        cuisine_type: s.cuisine_type,
        meal_type: s.slot as 'lunch' | 'dinner',
        status: 'draft' as const,
        day_of_week: s.day,
        is_leftover: s.is_leftover ?? false,
        created_at: now,
      }));

      const dayView = aiPlannerService.transformDraftMealsToDayView(syntheticMeals);
      setGeneratedPlan(dayView);
      setWeekPlanId(null);
      setPendingTaskId(taskId);
      setShowSuccess(true);
    } catch (err) {
      console.error('Failed to parse cached titles:', err);
    }
  };

  // ── On mount: check if a background generation finished while away ──────────
  const checkForPendingGeneration = useCallback(async () => {
    const taskId = localStorage.getItem(LS_TASK_ID);
    if (!taskId) return;

    try {
      const taskStatus: TaskStatusResponse = await aiPlannerService.getTaskStatus(parseInt(taskId, 10));

      if (taskStatus.status === 'completed' && taskStatus.raw_response && !taskStatus.result_week_plan_id) {
        // Commit-and-approve path: titles cached, plan not yet in DB
        parseTitlesIntoDayView(taskStatus.raw_response, taskStatus.id);
        localStorage.removeItem(LS_TASK_ID);
      } else if (taskStatus.status === 'completed' && taskStatus.result_week_plan_id) {
        // Auto-approve path: plan already in DB (scheduler-generated)
        setIsGenerating(true);
        try {
          const weekPlanData = await aiPlannerService.getWeekPlanWithMeals(taskStatus.result_week_plan_id);
          if (weekPlanData.meals?.length) {
            const dayView = aiPlannerService.transformDraftMealsToDayView(weekPlanData.meals);
            setGeneratedPlan(dayView);
            setWeekPlanId(weekPlanData.id);
            setShowSuccess(true);
            localStorage.removeItem(LS_TASK_ID);
          }
        } finally {
          setIsGenerating(false);
        }
      } else if (taskStatus.status === 'failed') {
        localStorage.removeItem(LS_TASK_ID);
        setGenerationError(
          taskStatus.error_message
            ? `Generation failed: ${taskStatus.error_message}`
            : 'Generation failed — the AI did not respond in time. Please try again.'
        );
      }
      // If still pending/processing, leave the task ID so the next check can try again
    } catch {
      // Network error — leave task ID, try again next time
    }
  }, []);

  useEffect(() => {
    checkForPendingGeneration();
  }, [checkForPendingGeneration]);

  // ── Re-check when user returns to the tab (phone unlock / tab switch) ───────
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        checkForPendingGeneration();
      }
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [checkForPendingGeneration]);

  // ── Week plans list (for week-picker) ────────────────────────────────────────
  const [weekPlansList, setWeekPlansList] = useState<
    { id: number; name: string; created_at: string; week_start: string }[]
  >([]);
  const [isSwitchingWeek, setIsSwitchingWeek] = useState(false);

  const refreshWeekPlansList = useCallback(async () => {
    try {
      const plans = await aiPlannerService.listWeekPlans();
      setWeekPlansList(plans);
    } catch { /* not critical */ }
  }, []);

  useEffect(() => { refreshWeekPlansList(); }, [refreshWeekPlansList]);

  // ── Re-resolve current-week plan after key state transitions.
  // When pendingTaskId goes null, the MCP approval chain finished and a meal may now be "completed".
  // The mount effect (Path C) calls getCurrentWeekPlan() once — if it ran before that transition
  // completed, we might still show the empty state. This effect re-reads from DB on transitions.
  const lastLoadedPlanIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (pendingTaskId !== null) return;

    const displayWeekStartIso = isoDate(displayedWeekStart);

    // If a week plan for this exact week was just added to the list, load it immediately
    const newlyAvailable = weekPlansList.find(p => p.week_start === displayWeekStartIso);
    if (newlyAvailable && newlyAvailable.id.toString() !== lastLoadedPlanIdRef.current) {
      lastLoadedPlanIdRef.current = newlyAvailable.id.toString();

      aiPlannerService.getWeekPlanWithMeals(newlyAvailable.id).then(data => {
        if (data.meals?.length > 0) {
          setWeekPlanId(data.id);
          const dayView = aiPlannerService.transformDraftMealsToDayView(data.meals);
          setGeneratedPlan(dayView);
          // Restore completedMeals from the plan's meal statuses
          const completed: Record<number, GeneratedMealWithStatus> = {};
          (data.meals as GeneratedMealWithStatus[]).forEach(m => {
            if (m.status === 'completed') completed[m.id] = m;
          });
          setCompletedMeals(completed);
        } else {
          setGeneratedPlan(null);
          lastLoadedPlanIdRef.current = null;
        }
      }).catch(() => {
        lastLoadedPlanIdRef.current = null;
      });

      return;
    }

    // If the plan we loaded at mount is no longer in the list (or was never loaded),
    // check if a new current-week plan exists on the server.
    const ourWeekIsInList = weekPlansList.some(p => {
      if (!(p.id === weekPlanId)) return false;
      return p.week_start === displayWeekStartIso || p.id.toString() === lastLoadedPlanIdRef.current;
    });

    if (!ourWeekIsInList) {
      const loadedPlanStr = lastLoadedPlanIdRef.current ?? '__none__';
      aiPlannerService.getCurrentWeekPlan().then(result => {
        let newPlanStr: string;
        if (result.week_plan && result.meals.length > 0) {
          // Only load if it's actually for the currently displayed week
          if (result.week_plan.week_start === displayWeekStartIso) {
            newPlanStr = String(result.week_plan.id);
            if (newPlanStr !== loadedPlanStr) {
              setWeekPlanId(result.week_plan.id);
              const dayView = aiPlannerService.transformDraftMealsToDayView(result.meals);
              setGeneratedPlan(dayView);
              const completed: Record<number, GeneratedMealWithStatus> = {};
              (result.meals as GeneratedMealWithStatus[]).forEach(m => {
                if (m.status === 'completed') completed[m.id] = m;
              });
              setCompletedMeals(completed);
            }
            lastLoadedPlanIdRef.current = newPlanStr;
          } else {
            // Plan exists but for a different week — clear state
            setGeneratedPlan(null);
            setWeekPlanId(null);
            setCompletedMeals({});
            lastLoadedPlanIdRef.current = '__none__';
          }
        } else {
          lastLoadedPlanIdRef.current = '__none__';
        }
      }).catch(() => {
        lastLoadedPlanIdRef.current = '__none__';
      });
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingTaskId, weekPlansList, displayedWeekStart]);

  const handleSwitchWeekPlan = async (planId: number) => {
    if (planId === weekPlanId) return;
    setIsSwitchingWeek(true);
    try {
      const data = await aiPlannerService.getWeekPlanWithMeals(planId);
      if (data.meals?.length > 0) {
        setWeekPlanId(data.id);
        const dayView = aiPlannerService.transformDraftMealsToDayView(data.meals);
        setGeneratedPlan(dayView);
        const completed: Record<number, GeneratedMealWithStatus> = {};
        (data.meals as GeneratedMealWithStatus[]).forEach(m => {
          if (m.status === 'completed') completed[m.id] = m;
        });
        setCompletedMeals(completed);
        setShowSuccess(false);
        if (data.week_start) setDisplayedWeekStart(new Date(data.week_start + 'T00:00:00'));
      }
    } catch { /* ignore */ } finally {
      setIsSwitchingWeek(false);
    }
  };

  // Step to any week — loads plan if one exists, otherwise shows empty state for that week
  const handleWeekChange = useCallback(async (newMonday: Date) => {
    setDisplayedWeekStart(newMonday);
    const iso = isoDate(newMonday);
    const matchingPlan = weekPlansList.find(p => p.week_start === iso);
    if (matchingPlan) {
      await handleSwitchWeekPlan(matchingPlan.id);
    } else {
      // No plan for this week — show empty state
      setGeneratedPlan(null);
      setWeekPlanId(null);
      setCompletedMeals({});
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weekPlansList, weekPlanId]);

  // ── Helpers ──────────────────────────────────────────────────────────────────
  const handleToggleMealType = (type: 'lunch' | 'dinner') => {
    setPreferences(prev => ({
      ...prev,
      meal_types: prev.meal_types.includes(type)
        ? prev.meal_types.filter(t => t !== type)
        : [...prev.meal_types, type],
    }));
  };

  const removeModifier = (id: number) => {
    setSelectedModifiers(prev => prev.filter(m => m.id !== id));
  };

  // ── Generate plan ─────────────────────────────────────────────────────────
  const handleGeneratePlan = async () => {
    if (preferences.meal_types.length === 0) {
      alert('Please select at least one meal type');
      return;
    }

    abortRef.current = false;
    setIsGenerating(true);
    setShowSuccess(false);
    setCompletedMeals({});
    setApprovingMeals({});
    setShareLink(null);
    setGenerationError(null);
    setGeneratedPlan(null);
    setPendingTaskId(null);

    try {
      const requestBody = {
        dietary_restrictions: preferences.dietary_restrictions
          .split(',').map(s => s.trim()).filter(Boolean),
        include_leftovers: preferences.leftovers_count > 0,
        leftovers_frequency_days: 2,
        leftovers_count: preferences.leftovers_count,
        favorites_count: preferences.favorites_count,
        modifier_ids: selectedModifiers.map(m => m.id),
      };

      const response = await aiPlannerService.generateWeeklyPlanTitlesOnly(requestBody);

      if (!response.task_id) throw new Error('No task_id received');

      // Persist the task ID immediately — survives phone sleep
      localStorage.setItem(LS_TASK_ID, String(response.task_id));

      // Poll until done (2 min window). If the phone sleeps mid-poll,
      // visibilitychange will re-trigger checkForPendingGeneration on wake.
      try {
        const taskStatus: TaskStatusResponse = await aiPlannerService.pollTaskUntilComplete(
          response.task_id, 60
        );

        if (abortRef.current) return;

        if (taskStatus.raw_response && !taskStatus.result_week_plan_id) {
          // Commit-and-approve path: titles ready, plan not yet in DB
          parseTitlesIntoDayView(taskStatus.raw_response, taskStatus.id);
          localStorage.removeItem(LS_TASK_ID);
        } else if (taskStatus.result_week_plan_id) {
          // Auto-approve path: plan already in DB (should not happen for interactive flow)
          const weekPlanData = await aiPlannerService.getWeekPlanWithMeals(taskStatus.result_week_plan_id);
          if (!weekPlanData.meals?.length) throw new Error('No meals in generated plan');
          const dayView = aiPlannerService.transformDraftMealsToDayView(weekPlanData.meals);
          setGeneratedPlan(dayView);
          setWeekPlanId(weekPlanData.id);
          setShowSuccess(true);
          localStorage.removeItem(LS_TASK_ID);
          refreshWeekPlansList();
        } else {
          throw new Error('Generation completed but no plan data available');
        }
      } catch (pollError) {
        const msg = pollError instanceof Error ? pollError.message : String(pollError);
        if (msg.includes('failed:') || msg.includes('failed ')) {
          localStorage.removeItem(LS_TASK_ID);
        } else {
          alert(
            'Generation is running in the background (takes 2–3 min).\n\n' +
            'When you come back, the plan will appear automatically.'
          );
        }
      }
    } catch (error) {
      const msg = error instanceof Error ? error.message : 'Unknown error';
      alert(`Failed to start generation: ${msg}`);
    } finally {
      if (!abortRef.current) setIsGenerating(false);
    }
  };

  // ── Poll an approval task and update completedMeals when done ────────────
  const pollApprovalAndUpdate = async (approvalTaskId: number, mealId: number) => {
    try {
      const taskStatus = await aiPlannerService.pollTaskUntilComplete(approvalTaskId, 30);
      const completedMealId = taskStatus.result_meal_id ?? mealId;
      const completedMeal = await aiPlannerService.getMealById(completedMealId);
      setCompletedMeals(prev => ({ ...prev, [mealId]: completedMeal }));
    } catch {
      // Fallback: fetch directly — it may already be complete
      try {
        const completedMeal = await aiPlannerService.getMealById(mealId);
        if (completedMeal.status === 'completed')
          setCompletedMeals(prev => ({ ...prev, [mealId]: completedMeal }));
      } catch { /* ignore */ }
    }
  };

  // ── Approve meal ──────────────────────────────────────────────────────────
  const handleApproveMeal = async (mealId: number) => {
    // ── First-approval path: plan is still uncommitted (synthetic negative IDs) ──
    if (mealId < 0 && pendingTaskId !== null) {
      // Find the day/slot for this synthetic meal
      let targetDay = '';
      let targetSlot = '';
      if (generatedPlan) {
        for (const [day, slots] of Object.entries(generatedPlan)) {
          for (const [slot, meal] of Object.entries(slots)) {
            if (meal.id === mealId) { targetDay = day; targetSlot = slot; break; }
          }
          if (targetDay) break;
        }
      }
      if (!targetDay) {
        alert('Could not find the selected meal in the plan.');
        return;
      }

      setApprovingMeals(prev => ({ ...prev, [mealId]: true }));
      try {
         const result = await aiPlannerService.commitAndApprove({
           task_id: pendingTaskId,
           day_of_week: targetDay,
           slot: targetSlot,
           use_mcp_search: true,
           week_start: isoDate(displayedWeekStart),
         });

        // Replace synthetic plan with real DB-backed plan
        const realMeals: DraftMealInfo[] = result.meals.map((m: DraftMealInfo) => ({
          ...m,
          meal_type: m.meal_type as 'lunch' | 'dinner',
          status: m.status ?? 'draft',
          created_at: m.created_at ?? new Date().toISOString(),
        }));
        const dayView = aiPlannerService.transformDraftMealsToDayView(realMeals);
        setGeneratedPlan(dayView);
        setWeekPlanId(result.week_plan_id);
        setPendingTaskId(null);
        refreshWeekPlansList();

        // Mark the target meal as approving then poll
        const realMealId = result.target_meal_id;
        setApprovingMeals(prev => {
          const next = { ...prev };
          delete next[mealId];
          return { ...next, [realMealId]: true };
        });
        setGeneratedPlan(prev => {
          if (!prev) return prev;
          const next = { ...prev };
          Object.keys(next).forEach(day =>
            Object.keys(next[day]).forEach(slot => {
              if (next[day][slot].id === realMealId)
                next[day][slot] = { ...next[day][slot], status: 'approved' };
            })
          );
          return next;
        });

        await pollApprovalAndUpdate(result.approval_task_id, realMealId);

        setGeneratedPlan(prev => {
          if (!prev) return prev;
          const next = { ...prev };
          Object.keys(next).forEach(day =>
            Object.keys(next[day]).forEach(slot => {
              if (next[day][slot].id === realMealId)
                next[day][slot] = { ...next[day][slot], status: 'completed' };
            })
          );
          return next;
        });
      } catch (error: unknown) {
        const httpError = error as { response?: { status?: number; data?: { detail?: string } } };
        if (httpError?.response?.status === 409) {
          setPendingTaskId(null);
          alert(
            'Another device has already saved a plan for this week.\n\n' +
            'Reload the page to see the saved plan.'
          );
        } else {
          const msg = error instanceof Error ? error.message : 'Unknown error';
          alert(`Failed to commit plan: ${msg}`);
        }
      } finally {
        setApprovingMeals(prev => {
          const next = { ...prev };
          delete next[mealId];
          return next;
        });
      }
      return;
    }

    // ── Normal path: plan already committed, meal has a real DB ID ────────────
    setApprovingMeals(prev => ({ ...prev, [mealId]: true }));

    const updateStatus = (s: MealStatus) =>
      setGeneratedPlan(prev => {
        if (!prev) return prev;
        const next = { ...prev };
        Object.keys(next).forEach(day =>
          Object.keys(next[day]).forEach(slot => {
            if (next[day][slot].id === mealId)
              next[day][slot] = { ...next[day][slot], status: s };
          })
        );
        return next;
      });

    updateStatus('approved');

    try {
      const result = await aiPlannerService.approveMeal({ meal_id: mealId, use_mcp_search: true });

      if (result.task_id) {
        await pollApprovalAndUpdate(result.task_id, mealId);
      } else if (result.meal) {
        setCompletedMeals(prev => ({ ...prev, [mealId]: result.meal as GeneratedMealWithStatus }));
      }

      updateStatus('completed');
    } catch (error) {
      const axiosErr = error as { response?: { status?: number; data?: { detail?: string } } };
      // A parallel batch approval may have already handled this meal.
      if (axiosErr?.response?.status === 400 && axiosErr.response.data?.detail) {
        const detail = axiosErr.response.data.detail as string;
        if (detail.includes('Cannot queue approval') || detail.includes('already being') || detail.includes('idempotent')) {
          // Another parallel call already handled this meal — refetch and update UI.
          updateStatus('completed');
        } else {
          alert(`Failed to approve meal: ${detail}`);
          updateStatus('draft');
        }
      } else {
        const msg = error instanceof Error ? error.message : 'Unknown error';
        alert(`Failed to approve meal: ${msg}`);
        updateStatus('draft');
      }
    } finally {
      setApprovingMeals(prev => ({ ...prev, [mealId]: false }));
    }
  };

  const handleViewRecipe = (meal: GeneratedMealWithStatus, title: string) =>
    setRecipeModal({ isOpen: true, meal, title });

  const handlePlanUpdated = (meals: DraftMealInfo[]) => {
    console.log('[PlanUpdated] received', meals.length, 'meals');
    console.log('[PlanUpdated] sample:', meals.slice(0, 2).map(m => ({ id: m.id, day: m.day_of_week, type: m.meal_type, title: m.title })));
    const dayView = aiPlannerService.transformDraftMealsToDayView(meals);
    console.log('[PlanUpdated] dayView keys:', Object.entries(dayView).map(([day, slots]) => `${day}: ${Object.keys(slots).join(',')}`));
    setGeneratedPlan(dayView);
  };

  const handleUnapproveMeal = async (mealId: number) => {
    const result = await aiPlannerService.unapproveMeal(mealId);
    
    setCompletedMeals(prev => {
      const next = { ...prev };
      delete next[mealId];
      return next;
    });
    
    if (result.plan_deleted && result.cached_meals) {
      // Store in localStorage stack for persistence across reloads
      addToCachedWeeks(result.cached_meals);
      
      // Clear the planned week state
      setWeekPlanId(null);
      setGeneratedPlan(null);
      setCompletedMeals({});
    } else if (result.meal) {
      // Normal unapprove - update just this meal
      setGeneratedPlan(prev => {
        if (!prev) return prev;
        const next = { ...prev };
        Object.keys(next).forEach(day =>
          Object.keys(next[day]).forEach(slot => {
            if (next[day][slot].id === mealId)
              next[day][slot] = { ...next[day][slot], status: 'draft' };
          })
        );
        return next;
      });
    }
  };

  const handleShare = async () => {
    if (!weekPlanId) return;
    setIsSharing(true);
    try {
      const result = await aiPlannerService.sharePlan(weekPlanId);
      const link = `${window.location.origin}/shared/${result.share_token}`;
      setShareLink(link);
      await navigator.clipboard.writeText(link).catch(() => {});
    } catch {
      alert('Could not generate share link. Please try again.');
    } finally {
      setIsSharing(false);
    }
  };

  const handleApproveAll = async () => {
    if (!generatedPlan) return;

    if (pendingTaskId !== null) {
      // Plan is uncommitted — commit via the first non-favorite draft meal, then
      // approve the remaining meals using their real IDs.
      let firstDay = '';
      let firstSlot = '';
      for (const [day, slots] of Object.entries(generatedPlan)) {
        for (const [slot, meal] of Object.entries(slots)) {
          if (meal.id < 0 && meal.status !== 'completed') {
            firstDay = day; firstSlot = slot; break;
          }
        }
        if (firstDay) break;
      }
      if (!firstDay) return; // nothing to commit

      // Use handleApproveMeal which handles the commit-and-approve flow.
      // After it resolves, pendingTaskId is null and generatedPlan has real IDs,
      // so a second pass can approve the remaining meals.
      await handleApproveMeal(
        generatedPlan[firstDay][firstSlot].id
      );

      // After commit, approve all remaining draft meals (now with real IDs).
      // Re-read the current plan from state via a functional update trick — use
      // a timeout to let React flush the state update first.
      await new Promise<void>(resolve => {
        setTimeout(async () => {
          setGeneratedPlan(current => {
            if (!current) { resolve(); return current; }
            const remaining: number[] = [];
            Object.values(current).forEach(day =>
              Object.values(day).forEach(meal => {
                if (meal.id > 0 && meal.status !== 'completed' && !completedMeals[meal.id] && !approvingMeals[meal.id])
                  remaining.push(meal.id);
              })
            );
            // Dedupe and kick off approvals — unique IDs prevent duplicate queue requests
            const uniqueRemaining = [...new Set(remaining)];
            Promise.all(uniqueRemaining.map(id => handleApproveMeal(id))).then(() => resolve());
            return current;
          });
        }, 100);
      });
      
      // Refetch the plan from DB so statuses reflect actual state (not stale "approved" snapshots)
      if (weekPlanId) {
        try {
          const freshData = await aiPlannerService.getWeekPlanWithMeals(weekPlanId);
          setGeneratedPlan(aiPlannerService.transformDraftMealsToDayView(freshData.meals));
          const completed: Record<number, GeneratedMealWithStatus> = {};
          (freshData.meals as GeneratedMealWithStatus[]).forEach(m => {
            if (m.status === 'completed') completed[m.id] = m;
          });
          setCompletedMeals(completed);
        } catch { /* not critical — UI will self-correct on next load */ }
      }
      return;
    }

    // Normal path: plan already committed, all meals have real IDs
    const draftIds: number[] = [];
    Object.values(generatedPlan).forEach(day =>
      Object.values(day).forEach(meal => {
        if (meal.status !== 'completed' && !completedMeals[meal.id] && !approvingMeals[meal.id])
          draftIds.push(meal.id);
      })
    );
    const uniqueDrafts = [...new Set(draftIds)];
    await Promise.all(uniqueDrafts.map(id => handleApproveMeal(id)));

    // Refetch the plan from DB so statuses reflect actual state (not stale "approved" snapshots)
    if (weekPlanId) {
      try {
        const freshData = await aiPlannerService.getWeekPlanWithMeals(weekPlanId);
        setGeneratedPlan(aiPlannerService.transformDraftMealsToDayView(freshData.meals));
        const completed: Record<number, GeneratedMealWithStatus> = {};
        (freshData.meals as GeneratedMealWithStatus[]).forEach(m => {
          if (m.status === 'completed') completed[m.id] = m;
        });
        setCompletedMeals(completed);
      } catch { /* not critical — UI will self-correct on next load */ }
    }
  };

  const totalMeals = generatedPlan
    ? Object.values(generatedPlan).reduce((acc, day) => acc + Object.keys(day).length, 0)
    : 0;
  const approvedCount = Object.keys(completedMeals).length;
  const hasAnyApproved = approvedCount > 0;
  const hasPendingTask = !!localStorage.getItem(LS_TASK_ID);

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <>
      <div className="p-6">
        <div className="mb-6">
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <Brain className="w-8 h-8 text-pink-600" />
            AI Meal Planner
          </h1>
          <p className="text-sm text-gray-600 mt-1">
             AI plans your week — approve meals to get full recipes &amp; shopping list
           </p>
         </div>

         {/* First-login welcome */}
         {showFirstLoginWelcome && (
           <div onClick={() => setShowFirstLoginWelcome(false)} className="mb-6 p-4 bg-gradient-to-r from-green-50 to-emerald-50 rounded-xl border border-green-200 flex items-start justify-between gap-4 cursor-pointer">
             <div className="flex items-start gap-3 min-w-0">
               <CheckCircle className="w-5 h-5 text-green-600 shrink-0 mt-0.5" />
               <div>
                 <p className="text-sm font-semibold text-green-800">Welcome to Meal Deal!</p>
                 <p className="text-xs text-green-700 mt-1">
                   Your AI is pre-configured by default: <strong>Llama.cpp</strong> at{' '}
                   <code className="bg-white/80 px-1.5 py-0.5 rounded font-mono text-[11px]">
                     192.168.1.198:8085
                   </code>{' '}
                   with <strong>MCP Brave search</strong> enabled for real recipe grounding.
                 </p>
                 <p className="text-xs text-green-600 mt-1">
                   Visit <strong>AI Settings</strong> anytime to customize your provider, model, or connection URL.
                 </p>
               </div>
             </div>
           </div>
         )}

         <div className="grid lg:grid-cols-3 gap-6">
          {/* ── Preferences panel ── */}
          <div className="bg-white rounded-lg shadow p-6 lg:col-span-1">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <ChefHat className="w-5 h-5 text-pink-600" />
              Preferences
            </h2>

            <div className="space-y-4">
              {/* Meal Types */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">Meal Types</label>
                <div className="flex gap-3">
                  {(['lunch', 'dinner'] as const).map(type => (
                    <button
                      key={type}
                      type="button"
                      onClick={() => handleToggleMealType(type)}
                      className={`px-4 py-2 rounded-lg font-medium transition-colors capitalize ${
                        preferences.meal_types.includes(type)
                          ? 'bg-pink-600 text-white'
                          : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>
              </div>

              {/* Leftovers & Favorites */}
              <div className="grid grid-cols-2 gap-3">
                <NumInput
                  label={<span className="flex items-center gap-1"><Leaf className="w-4 h-4 text-green-500" /> Leftover Meals</span>}
                  value={preferences.leftovers_count}
                  min={0} max={7}
                  hint="meals reused per week"
                  onChange={n => setPreferences(p => ({ ...p, leftovers_count: n, include_leftovers: n > 0 }))}
                />
                <NumInput
                  label={<span className="flex items-center gap-1"><Star className="w-4 h-4 text-yellow-500" /> Favourite Meals</span>}
                  value={preferences.favorites_count}
                  min={0} max={7}
                  hint="crowd-pleasers per week"
                  onChange={n => setPreferences(p => ({ ...p, favorites_count: n }))}
                />
              </div>

              {/* Dietary Restrictions */}
              <Input
                label="Dietary Restrictions"
                placeholder="e.g., vegetarian, gluten-free…"
                value={preferences.dietary_restrictions}
                onChange={e => setPreferences(p => ({ ...p, dietary_restrictions: e.target.value }))}
              />

              {/* Plan Modifiers */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-sm font-medium text-gray-700">Plan Modifiers</label>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setShowModifierModal(true)}
                    leftIcon={<Tag className="w-4 h-4" />}
                  >
                    Manage
                  </Button>
                </div>

                {selectedModifiers.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {selectedModifiers.map(m => (
                      <span
                        key={m.id}
                        className="inline-flex items-center gap-1 pl-2.5 pr-1 py-1 rounded-full text-xs font-medium"
                        style={{ backgroundColor: m.color || '#ec4899', color: modifierTextColor(m.color || '#ec4899') }}
                      >
                        <Tag className="w-3 h-3" />
                        {m.text}
                        <button
                          onClick={() => removeModifier(m.id)}
                          className="ml-0.5 rounded-full hover:opacity-70 transition-opacity p-0.5"
                          aria-label={`Remove ${m.text}`}
                        >
                          <X className="w-3 h-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-gray-400 italic">
                    No modifiers active — click Manage to add constraints like "no meat on Fridays"
                  </p>
                )}
              </div>

              <Button
                type="button"
                onClick={handleGeneratePlan}
                isLoading={isGenerating}
                className="w-full"
                size="lg"
                disabled={preferences.meal_types.length === 0 || isGenerating || hasAnyApproved}
                title={hasAnyApproved ? 'Unapprove all meals before generating a new plan' : undefined}
                leftIcon={isGenerating
                  ? <Loader2 className="w-5 h-5 animate-spin" />
                  : <Brain className="w-5 h-5" />}
              >
                {isGenerating ? 'Generating…' : 'Generate Weekly Menu'}
              </Button>
              {hasAnyApproved && (
                <p className="text-xs text-amber-600 text-center mt-1">
                  Unapprove all meals to generate a new plan
                </p>
              )}
            </div>
          </div>

         {/* ── Calendar panel ── */}
           <div className="bg-white rounded-lg shadow p-6 lg:col-span-2 min-h-[400px] flex flex-col">
         <div className="flex items-center justify-between gap-3 mb-4">
              <h2 className="text-lg font-semibold flex items-center gap-2 min-w-0 max-w-[50%]">
                <Calendar className="w-5 h-5 text-pink-600 shrink-0" />
                Your Weekly Plan
                {isSwitchingWeek && <Loader2 className="w-4 h-4 animate-spin text-gray-400 shrink-0" />}
              </h2>
              {generatedPlan && (
                 <div className="ml-auto flex justify-end gap-2 flex-wrap">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      if (window.confirm('Reroll the entire week and replace the current plan?')) {
                        setGeneratedPlan(null);
                        setCompletedMeals({});
                        localStorage.removeItem(LS_PLAN);
                        localStorage.removeItem(LS_COMPLETED);
                        handleGeneratePlan();
                      }
                    }}
                    disabled={isGenerating || hasAnyApproved}
                    title={hasAnyApproved ? 'Unapprove all meals before rerolling the week' : undefined}
                    leftIcon={<RefreshCw className="w-4 h-4" />}
                  >
                    Reroll Week
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    leftIcon={<Save className="w-4 h-4" />}
                    onClick={() => alert('Your plan is saved automatically. Approve meals to generate full recipes!')}
                  >
                    Saved ✓
                  </Button>
                  {hasAnyApproved && (
                    <Button
                      variant="outline"
                      size="sm"
                      isLoading={isSharing}
                      leftIcon={<Share2 className="w-4 h-4" />}
                      onClick={handleShare}
                      title="Share this plan — anyone with the link can view it"
                    >
                      Share
                    </Button>
                  )}
                </div>
              )}
            </div>

            {generationError && (
               <div className="mb-4 bg-red-50 border-l-4 border-red-500 p-3 rounded flex items-start gap-2">
                 <X className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                 <p className="text-sm text-red-700 flex-1">{generationError}</p>
                 <button onClick={() => setGenerationError(null)} className="flex-shrink-0 text-red-400 hover:text-red-600">
                   <X className="w-4 h-4" />
                 </button>
               </div>
             )}

            {/* Scrollable content */}
            <div className="flex-1 overflow-y-auto -mx-6 px-6 min-h-0">
              {generatedPlan ? (
                <>

                {showSuccess && (
                  <div className="mb-4 bg-green-50 border-l-4 border-green-500 p-3 rounded flex items-center gap-2">
                    <CheckCircle className="w-4 h-4 text-green-600 flex-shrink-0" />
                    <p className="text-sm text-green-700">
                      Plan ready — {totalMeals} meals across 7 days.
                      {approvedCount > 0 && ` ${approvedCount} approved with full recipes.`}
                    </p>
                  </div>
                )}
                {shareLink && (
                  <div className="mb-4 bg-blue-50 border-l-4 border-blue-400 p-3 rounded flex items-start gap-2">
                    <Share2 className="w-4 h-4 text-blue-600 flex-shrink-0 mt-0.5" />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-blue-800 mb-0.5">Share link copied to clipboard</p>
                      <p className="text-xs text-blue-700 break-all">{shareLink}</p>
                    </div>
                    <button onClick={() => setShareLink(null)} className="flex-shrink-0 text-blue-500 hover:text-blue-700">
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                )}
                <WeekCalendarView
                  generatedPlan={generatedPlan}
                  completedMeals={completedMeals}
                  approvingMeals={approvingMeals}
                  weekPlanId={weekPlanId ?? undefined}
                  weekStart={displayedWeekStart}
                  onWeekChange={handleWeekChange}
                  onApproveMeal={handleApproveMeal}
                  onUnapproveMeal={handleUnapproveMeal}
                  onApproveAll={handleApproveAll}
                  onViewRecipe={handleViewRecipe}
                  onPlanUpdated={handlePlanUpdated}
                />
              </>
            ) : (
              <div className="text-center py-12">
                {/* Week navigator shown even in empty state so users can browse weeks */}
                <div className="flex items-center justify-center gap-2 mb-6 py-1.5 px-3 bg-gray-50 rounded-lg border border-gray-200 max-w-xs mx-auto">
                  <button
                    onClick={() => handleWeekChange(new Date(displayedWeekStart.getTime() - 7 * 86400000))}
                    className="p-1 rounded hover:bg-gray-200 text-gray-600 transition-colors"
                    aria-label="Previous week"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <span className="text-sm font-medium text-gray-700 min-w-[200px] text-center">
                    {displayedWeekStart.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}
                    {' – '}
                    {new Date(displayedWeekStart.getTime() + 6 * 86400000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}
                  </span>
                  <button
                    onClick={() => handleWeekChange(new Date(displayedWeekStart.getTime() + 7 * 86400000))}
                    className="p-1 rounded hover:bg-gray-200 text-gray-600 transition-colors"
                    aria-label="Next week"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
                <Brain className="w-16 h-16 mx-auto mb-3 opacity-20 text-pink-600" />
                <p className="mb-2 text-gray-500 font-medium">No plan for this week</p>
                <p className="text-sm text-gray-400 mb-4">
                  Set your preferences and tap "Generate Weekly Menu"
                </p>
                {hasPendingTask && !isGenerating && (
                  <Button
                    variant="primary"
                    onClick={checkForPendingGeneration}
                    leftIcon={<RefreshCw className="w-5 h-5" />}
                  >
                    Check for Completed Generation
                  </Button>
                )}
            </div>
            )}
            </div>
           </div>
         </div>

        {/* Tips */}
        <div className="mt-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
          <h3 className="font-semibold text-blue-900 mb-2">💡 How It Works</h3>
          <ul className="text-sm text-blue-800 space-y-1 list-disc list-inside">
            <li><strong>Generate:</strong> AI creates meal titles + descriptions for the whole week in the background</li>
            <li><strong>Leftover meals:</strong> AI picks which days get leftovers — fewer unique meals are generated</li>
            <li><strong>Favourite meals:</strong> AI includes crowd-pleasing classics in the plan</li>
            <li><strong>Modifiers:</strong> Add tags like "no meat on Fridays" — they are sent directly to the AI</li>
            <li><strong>Approve:</strong> Tap any meal to get the full recipe with ingredients &amp; instructions</li>
            <li><strong>Phone sleep:</strong> Generation keeps going — the plan appears when you return</li>
            <li><strong>Shopping list:</strong> Visit the Ingredients page for your master list</li>
          </ul>
        </div>
      </div>

      {/* ── Modals ── */}
      <ModifierManagementModal
        isOpen={showModifierModal}
        onClose={() => setShowModifierModal(false)}
        selectedModifierIds={selectedModifiers.map(m => m.id)}
        onToggleModifier={(modifier, selected) => {
          setSelectedModifiers(prev =>
            selected
              ? [...prev.filter(m => m.id !== modifier.id), modifier]
              : prev.filter(m => m.id !== modifier.id)
          );
        }}
      />

      <RecipeDetailModal
        isOpen={recipeModal.isOpen}
        meal={recipeModal.meal}
        mealTitle={recipeModal.title}
        onClose={() => setRecipeModal({ isOpen: false, meal: null, title: '' })}
      />
    </>
  );
}

export default AIMealPlannerPage;
