import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Calendar, Loader2, Eye, ExternalLink } from 'lucide-react';
import { RecipeDetailModal } from '../components/meals/RecipeDetailModal';
import { aiPlannerService } from '../api/aiPlanner';
import api from '../api/client';
import { GeneratedMealWithStatus } from '../types/AIPlanner';

// ── Types ─────────────────────────────────────────────────────────────────────

interface MealSummary {
  id: number;
  title: string;
  status: string;
  cuisine_type?: string;
  is_leftover?: boolean;
  day_of_week: string;
  slot: string;
  meal_type: string;
}

interface WeekPlanSummary {
  id: number;
  name: string;
  created_at: string;
  week_start: string; // ISO date of Monday
  meals: MealSummary[];
}

// ── Helpers ───────────────────────────────────────────────────────────────────

const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const MONTH_NAMES = [
  'January','February','March','April','May','June',
  'July','August','September','October','November','December',
];

function addDays(d: Date, n: number): Date {
  const r = new Date(d);
  r.setDate(r.getDate() + n);
  return r;
}

/** Return the Monday of the ISO week containing `d`. */
function weekMonday(d: Date): Date {
  const day = d.getDay(); // 0=Sun
  const diff = day === 0 ? -6 : 1 - day;
  return addDays(d, diff);
}

/** Format as YYYY-MM-DD (local, not UTC — avoids off-by-one in UTC+ timezones). */
function isoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

/** Build the calendar grid rows for a month.
 *  Returns an array of weeks; each week is an array of 7 Date objects (Mon–Sun). */
function buildMonthGrid(year: number, month: number): Date[][] {
  const firstDay = new Date(year, month - 1, 1);
  const lastDay  = new Date(year, month,     0);
  const start = weekMonday(firstDay);
  const rows: Date[][] = [];
  let cursor = new Date(start);
  while (cursor <= lastDay || rows.length === 0) {
    const week: Date[] = [];
    for (let i = 0; i < 7; i++) {
      week.push(new Date(cursor));
      cursor = addDays(cursor, 1);
    }
    rows.push(week);
    if (cursor > lastDay && rows.length >= 4) break;
  }
  return rows;
}

/** Status → colour for the mini dot. */
function statusColour(status: string): string {
  switch (status) {
    case 'completed': return 'bg-green-400';
    case 'approved':  return 'bg-blue-400';
    case 'processing':return 'bg-yellow-400';
    default:          return 'bg-gray-300';
  }
}

// ── Sub-components ────────────────────────────────────────────────────────────

interface DayCellProps {
  date: Date;
  isCurrentMonth: boolean;
  isToday: boolean;
  plan?: WeekPlanSummary;
  isWeekClickable?: boolean;
  onMealClick: (mealId: number, title: string) => void;
}

function DayCell({ date, isCurrentMonth, isToday, plan, isWeekClickable, onMealClick }: DayCellProps) {
  const dayName = DAY_NAMES[date.getDay() === 0 ? 6 : date.getDay() - 1]; // Mon=0 … Sun=6
  const lunch  = plan?.meals.find(m => m.day_of_week === dayName && m.slot === 'lunch');
  const dinner = plan?.meals.find(m => m.day_of_week === dayName && m.slot === 'dinner');
  const hasMeals = !!(lunch || dinner);

  return (
    <div className={`min-h-[90px] p-1.5 border-b border-r border-gray-100 flex flex-col gap-0.5
      ${isCurrentMonth ? 'bg-white' : 'bg-gray-50'}
      ${isToday ? 'ring-2 ring-inset ring-pink-400' : ''}
    `}>
      <span className={`text-xs font-semibold self-end leading-none mb-0.5
        ${isToday ? 'text-pink-600' : isCurrentMonth ? 'text-gray-700' : 'text-gray-300'}
      `}>
        {date.getDate()}
      </span>

      {hasMeals ? (
        <div className="flex flex-col gap-0.5 flex-1">
          {[lunch, dinner].map((meal, i) =>
            meal ? (
              <button
                key={i}
                onClick={(e) => { if (isWeekClickable) e.stopPropagation(); onMealClick(meal.id, meal.title); }}
                title={`${meal.slot}: ${meal.title}${meal.cuisine_type ? ` (${meal.cuisine_type})` : ''}`}
                className={`w-full text-left flex items-center gap-1 px-1 py-0.5 rounded text-xs leading-tight
                  hover:opacity-80 transition-opacity group
                  ${meal.slot === 'lunch'
                    ? 'bg-blue-50 text-blue-800 hover:bg-blue-100'
                    : 'bg-purple-50 text-purple-800 hover:bg-purple-100'}
                `}
              >
                <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${statusColour(meal.status)}`} />
                <span className="truncate flex-1 font-medium">{meal.title}</span>
                {meal.status === 'completed' && (
                  <Eye className="w-2.5 h-2.5 flex-shrink-0 opacity-0 group-hover:opacity-60" />
                )}
              </button>
            ) : (
              <div key={i} className={`h-5 rounded border border-dashed
                ${i === 0 ? 'border-blue-100' : 'border-purple-100'}
              `} />
            )
          )}
        </div>
      ) : (
        isCurrentMonth && (
          <div className="flex-1 flex items-center justify-center">
            <span className="text-[10px] text-gray-200">—</span>
          </div>
        )
      )}
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export function MonthCalendarPage() {
  const today = new Date();
  const navigate = useNavigate();
  const [year, setYear]   = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1); // 1-based
  const [weekPlans, setWeekPlans] = useState<WeekPlanSummary[]>([]);
  const [loading, setLoading] = useState(false);

  const [recipeModal, setRecipeModal] = useState<{
    isOpen: boolean; meal: GeneratedMealWithStatus | null; title: string;
  }>({ isOpen: false, meal: null, title: '' });

  const fetchPlans = useCallback(async (y: number, m: number) => {
    setLoading(true);
    try {
      const res = await api.get<{ week_plans: WeekPlanSummary[] }>(
        `/meals/week-plans?year=${y}&month=${m}`
      );
      setWeekPlans(res.data.week_plans);
    } catch {
      setWeekPlans([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchPlans(year, month); }, [fetchPlans, year, month]);

  const prevMonth = () => {
    if (month === 1) { setYear(y => y - 1); setMonth(12); }
    else setMonth(m => m - 1);
  };
  const nextMonth = () => {
    if (month === 12) { setYear(y => y + 1); setMonth(1); }
    else setMonth(m => m + 1);
  };
  const goToday = () => { setYear(today.getFullYear()); setMonth(today.getMonth() + 1); };

  // Map week_start ISO date → WeekPlanSummary for fast lookup
  const planByWeekStart = new Map<string, WeekPlanSummary>();
  for (const wp of weekPlans) {
    planByWeekStart.set(wp.week_start, wp);
  }

  const grid = buildMonthGrid(year, month);
  const todayIso = isoDate(today);

  const handleMealClick = async (mealId: number, title: string) => {
    try {
      const meal = await aiPlannerService.getMealById(mealId);
      setRecipeModal({ isOpen: true, meal, title });
    } catch {
      // meal might be draft-only; show nothing
    }
  };

  // Stats for the displayed month
  const monthMeals = weekPlans.flatMap(wp => {
    const ws = new Date(wp.week_start + 'T00:00:00');
    return wp.meals.filter(m => {
      const dayIdx = DAY_NAMES.indexOf(m.day_of_week);
      if (dayIdx === -1) return false;
      const mealDate = addDays(ws, dayIdx);
      return mealDate.getMonth() + 1 === month && mealDate.getFullYear() === year;
    });
  });
  const completedCount = monthMeals.filter(m => m.status === 'completed').length;

  return (
    <>
      <div className="p-4 md:p-6">
        {/* Header */}
        <div className="mb-4 flex items-center justify-between">
          <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
            <Calendar className="w-7 h-7 text-pink-600" />
            Monthly Calendar
          </h1>
          {monthMeals.length > 0 && (
            <span className="text-sm text-gray-500">
              <span className="font-semibold text-green-600">{completedCount}</span>
              {' / '}{monthMeals.length} meals approved
            </span>
          )}
        </div>

        {/* Month navigation */}
        <div className="bg-white rounded-xl shadow overflow-hidden">
          <div className="flex items-center justify-between px-4 py-3 border-b">
            <button
              onClick={prevMonth}
              className="p-1.5 rounded-lg hover:bg-gray-100 transition-colors"
              aria-label="Previous month"
            >
              <ChevronLeft className="w-5 h-5 text-gray-600" />
            </button>

            <div className="flex items-center gap-3">
              <h2 className="text-lg font-semibold text-gray-900">
                {MONTH_NAMES[month - 1]} {year}
              </h2>
              {(year !== today.getFullYear() || month !== today.getMonth() + 1) && (
                <button
                  onClick={goToday}
                  className="text-xs px-2 py-1 rounded-md bg-pink-50 text-pink-700 hover:bg-pink-100 font-medium"
                >
                  Today
                </button>
              )}
              {loading && <Loader2 className="w-4 h-4 animate-spin text-gray-400" />}
            </div>

            <button
              onClick={nextMonth}
              className="p-1.5 rounded-lg hover:bg-gray-100 transition-colors"
              aria-label="Next month"
            >
              <ChevronRight className="w-5 h-5 text-gray-600" />
            </button>
          </div>

          {/* Day-of-week header */}
          <div className="grid grid-cols-7 border-b">
            {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d => (
              <div key={d} className="py-2 text-center text-xs font-semibold text-gray-500 uppercase tracking-wide">
                {d}
              </div>
            ))}
          </div>

          {/* Calendar grid */}
          <div>
            {grid.map((week, wi) => {
              const mondayIso = isoDate(week[0]);
              const plan = planByWeekStart.get(mondayIso);
              const navState = plan
                ? { weekPlanId: plan.id }
                : { weekStart: mondayIso };
              return (
                <div
                  key={wi}
                  onClick={() => navigate('/dashboard/ai-planner', { state: navState })}
                  className="cursor-pointer group/week"
                  title={plan ? `Open "${plan.name}" in AI Planner` : `View week of ${mondayIso} in AI Planner`}
                >
                  <div className="grid grid-cols-7 group-hover/week:brightness-95 transition-[filter]">
                    {week.map((day, di) => (
                      <DayCell
                        key={di}
                        date={day}
                        isCurrentMonth={day.getMonth() + 1 === month && day.getFullYear() === year}
                        isToday={isoDate(day) === todayIso}
                        plan={plan}
                        isWeekClickable
                        onMealClick={handleMealClick}
                      />
                    ))}
                  </div>
                  <div className={`flex items-center justify-end px-2 py-0.5 border-b transition-colors ${
                    plan
                      ? 'bg-pink-50 group-hover/week:bg-pink-100 border-pink-100'
                      : 'bg-gray-50 group-hover/week:bg-gray-100 border-gray-100'
                  }`}>
                    <span className={`flex items-center gap-1 text-xs font-medium ${plan ? 'text-pink-600' : 'text-gray-400'}`}>
                      <ExternalLink className="w-3 h-3" />
                      {plan ? (plan.name || 'Open week plan') : 'No plan — click to open planner'}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Legend */}
          <div className="px-4 py-2.5 border-t bg-gray-50 flex flex-wrap items-center gap-4 text-xs text-gray-500">
            <span className="font-medium">Legend:</span>
            {[
              { label: 'Approved', colour: 'bg-green-400' },
              { label: 'Draft', colour: 'bg-gray-300' },
              { label: 'Lunch slot', colour: 'bg-blue-50 border border-blue-200' },
              { label: 'Dinner slot', colour: 'bg-purple-50 border border-purple-200' },
            ].map(({ label, colour }) => (
              <span key={label} className="flex items-center gap-1">
                <span className={`inline-block w-3 h-3 rounded-sm ${colour}`} />
                {label}
              </span>
            ))}
          </div>
        </div>

        {/* Empty state */}
        {!loading && weekPlans.length === 0 && (
          <div className="mt-8 text-center text-gray-400">
            <Calendar className="w-12 h-12 mx-auto mb-2 opacity-20" />
            <p className="font-medium">No meal plans for {MONTH_NAMES[month - 1]} {year}</p>
            <p className="text-sm mt-1">Generate a weekly plan in the AI Planner to see it here.</p>
          </div>
        )}
      </div>

      <RecipeDetailModal
        isOpen={recipeModal.isOpen}
        meal={recipeModal.meal}
        mealTitle={recipeModal.title}
        onClose={() => setRecipeModal({ isOpen: false, meal: null, title: '' })}
      />
    </>
  );
}

export default MonthCalendarPage;
