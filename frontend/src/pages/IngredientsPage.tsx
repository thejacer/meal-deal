import { useState, useEffect, useMemo, useCallback } from 'react';
import {
  ShoppingCart, RefreshCw, Download, ChevronDown, ChevronRight, Loader2,
  Calendar as CalendarIcon,
} from 'lucide-react';
import { aiPlannerService } from '../api/aiPlanner';
import { MasterIngredientsResponse } from '../types/AIPlanner';

function formatWeekRange(weekStart: string): string {
  const start = new Date(weekStart + 'T00:00:00');
  const end = new Date(start.getTime() + 6 * 86400000);
  return [
    start.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }),
    end.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }),
  ].join(' - ');
}

// ─── Week Picker Component ──────────────────────────────────────────────────

interface WeekPickerProps {
  weekPlans: { id: number; name: string; week_start: string }[];
  selectedIds: Set<string>;
  currentWeekId?: string;
  onChange: (selected: Set<string>) => void;
}

function WeekPicker({ weekPlans, selectedIds, currentWeekId, onChange }: WeekPickerProps) {
  const [open, setOpen] = useState(false);

  const toggleAll = () => {
    if (selectedIds.size === weekPlans.length) {
      onChange(new Set());
    } else {
      onChange(new Set(weekPlans.map(p => String(p.id))));
    }
  };

  const toggleOne = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) {
      next.delete(id);
    } else {
      next.add(id);
    }
    onChange(next);
  };

  const setToCurrentWeek = () => {
    if (currentWeekId && selectedIds.has(currentWeekId)) {
      onChange(new Set());
    } else if (currentWeekId) {
      onChange(new Set([currentWeekId]));
    }
  };

  if (weekPlans.length === 0) return null;

  const checkbox = (isSelected: boolean) => (
    <span className={`inline-block w-3.5 h-3.5 rounded border ${
      isSelected ? 'bg-pink-600 border-pink-600' : 'border-gray-300 bg-white'
    }`} />
  );

  return (
    <div className="relative">
      {/* Trigger button */}
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        className="flex items-center gap-2 px-3 py-1.5 text-sm border border-gray-300 rounded-lg bg-white hover:bg-gray-50 transition-colors"
      >
        <CalendarIcon className="w-4 h-4 text-pink-600" />
        {selectedIds.size === 0
          ? 'Select weeks'
          : `${selectedIds.size} week${selectedIds.size > 1 ? 's' : ''} selected`
        }
        <ChevronDown className={`w-3 h-3 text-gray-400 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {/* Dropdown panel */}
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="hidden sm:block absolute top-full right-0 mt-1 z-20 w-[340px] bg-white border rounded-lg shadow-lg overflow-hidden">
            {/* Actions row: select all + current week */}
            <div className="flex items-center justify-between px-3 py-2 border-b bg-gray-50 text-xs">
              <button onClick={toggleAll} className="text-pink-600 hover:text-pink-700 font-medium">
                {selectedIds.size === weekPlans.length ? 'Deselect all' : 'Select all'}
              </button>
              <button
                onClick={setToCurrentWeek}
                className={`font-medium ${currentWeekId && selectedIds.has(currentWeekId) ? 'text-pink-700' : 'text-gray-600 hover:text-pink-600'}`}
              >
                Current week
              </button>
            </div>

            {/* Week checkboxes */}
            <div className="max-h-60 overflow-y-auto py-1">
              {weekPlans.map(plan => (
                <label
                  key={plan.id}
                  className={`flex items-center gap-2 px-3 py-1.5 cursor-pointer hover:bg-gray-50 ${
                    String(plan.id) === currentWeekId ? 'text-blue-700' : ''
                  }`}
                >
                  <span onClick={() => toggleOne(String(plan.id))}>
                    {checkbox(selectedIds.has(String(plan.id)))}
                  </span>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm truncate">{formatWeekRange(plan.week_start)}</div>
                    {String(plan.id) === currentWeekId && (
                      <span className="text-xs opacity-70">(current week)</span>
                    )}
                  </div>
                </label>
              ))}
            </div>

            {/* Footer: show active filter summary */}
            {selectedIds.size > 0 && (
              <div className="px-3 py-1.5 bg-gray-50 border-t text-xs text-gray-500">
                {weekPlans.filter(p => selectedIds.has(String(p.id))).map(p => formatWeekRange(p.week_start)).join(' + ')}
              </div>
            )}
          </div>

          {/* Mobile full-screen overlay dropdown */}
          <div className="sm:hidden fixed inset-0 z-20 bg-white overflow-y-auto" data-testid="mobile-week-picker">
            <div className="p-4 pb-24">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-gray-900">Select weeks</h3>
                <button onClick={() => setOpen(false)} className="text-gray-500 text-sm">Close</button>
              </div>

              {/* Mobile actions */}
              <div className="flex items-center justify-between mb-4 px-2">
                <button onClick={toggleAll} className="text-pink-600 font-medium text-sm">
                  {selectedIds.size === weekPlans.length ? 'Deselect all' : 'Select all'}
                </button>
                <button
                  onClick={() => { setToCurrentWeek(); setOpen(false); }}
                  className={`font-medium text-sm ${currentWeekId && selectedIds.has(currentWeekId) ? 'text-pink-700' : 'text-gray-600'}`}
                >
                  Current week
                </button>
              </div>

              {/* Mobile checkboxes */}
              <div className="space-y-1">
                {weekPlans.map(plan => (
                  <label
                    key={plan.id}
                    className={`flex items-center gap-3 px-3 py-2.5 rounded-lg cursor-pointer active:bg-pink-50 ${
                      String(plan.id) === currentWeekId ? 'border border-blue-200 bg-blue-50' : 'border border-gray-100'
                    }`}
                  >
                    <span onClick={() => toggleOne(String(plan.id))}>
                      {checkbox(selectedIds.has(String(plan.id)))}
                    </span>
                    <div className="flex-1 min-w-0">
                      <div className="text-sm font-medium text-gray-900 truncate">{formatWeekRange(plan.week_start)}</div>
                      {String(plan.id) === currentWeekId && (
                        <span className="text-xs text-blue-600">(current week)</span>
                      )}
                    </div>
                  </label>
                ))}
              </div>

              {/* Mobile filter summary */}
              {selectedIds.size > 0 && (
                <div className="mt-4 p-3 bg-gray-50 rounded-lg border">
                  <p className="text-xs font-medium text-gray-500 mb-1">Filtering</p>
                  {weekPlans.filter(p => selectedIds.has(String(p.id))).map(p => (
                    <p key={p.id} className="text-xs text-gray-700">{formatWeekRange(p.week_start)}</p>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// ─── Main Page Component ────────────────────────────────────────────────────

export function IngredientsPage() {
  const [data, setData] = useState<MasterIngredientsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedMeals, setExpandedMeals] = useState<Set<number>>(new Set());
  const [checkedIngredients, setCheckedIngredients] = useState<Set<string>>(new Set());
  const [searchQuery, setSearchQuery] = useState('');

  // Week picker state
  const [weekPlans, setWeekPlans] = useState<{ id: number; name: string; week_start: string }[]>([]);
  const [selectedWeekIds, setSelectedWeekIds] = useState<Set<string>>(new Set());
  const [currentWeekId, setCurrentWeekId] = useState<string | undefined>(undefined);

  // Load available weeks on mount
  useEffect(() => {
    aiPlannerService.listWeekPlans().then(plans => {
      setWeekPlans(plans);
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      const currentPlan = plans.find(p => {
        const ws = new Date(p.week_start + 'T00:00:00');
        const we = new Date(ws.getTime() + 6 * 86400000);
        return today >= ws && today <= we;
      });
      if (currentPlan) {
        setCurrentWeekId(String(currentPlan.id));
        setSelectedWeekIds(new Set([String(currentPlan.id)]));
      }
    }).catch(() => {});
  }, []);

  const loadIngredients = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const ids = selectedWeekIds.size > 0
        ? Array.from(selectedWeekIds).map(Number)
        : undefined;
      const result = await aiPlannerService.getMasterIngredientsList(ids);
      setData(result);
      // Reset checked items when data changes
      setCheckedIngredients(new Set());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load ingredients');
    } finally {
      setIsLoading(false);
    }
  }, [selectedWeekIds]);

  useEffect(() => {
    if (weekPlans.length > 0) {
      loadIngredients();
    }
  }, [loadIngredients, weekPlans]);

  const toggleMealExpanded = (mealId: number) => {
    setExpandedMeals(prev => {
      const next = new Set(prev);
      if (next.has(mealId)) {
        next.delete(mealId);
      } else {
        next.add(mealId);
      }
      return next;
    });
  };

  const toggleIngredient = (ingredient: string) => {
    setCheckedIngredients(prev => {
      const next = new Set(prev);
      if (next.has(ingredient)) {
        next.delete(ingredient);
      } else {
        next.add(ingredient);
      }
      return next;
    });
  };

  // Filtered data for selected weeks
  const filteredIngredients = useMemo(() => {
    if (!data) return [];
    return data.master_list.filter(i =>
      i.toLowerCase().includes(searchQuery.toLowerCase())
    );
  }, [data, searchQuery]);

  const uncheckedCount = filteredIngredients.filter(i => !checkedIngredients.has(i)).length;

  // Export uses the filtered master list from selected weeks
  const handleExportJSON = () => {
    if (!data) return;
    const exportData = {
      master_list: data.master_list,
      by_meal: data.by_meal,
      by_week: data.by_week,
      total_ingredients: data.total_count,
      meals_included: data.meal_count,
      exported_at: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'shopping_list.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportText = () => {
    if (!data) return;
    const lines = [
      '# Shopping List',
      `Generated: ${new Date().toLocaleDateString()}`,
      `Total ingredients: ${data.total_count}`,
      '',
    ];

    if (data.by_week && data.by_week.length > 0) {
      for (const week of data.by_week) {
        lines.push(`## Week: ${formatWeekRange(week.week_start)}`);
        for (const meal of week.meals) {
          lines.push(`### ${meal.meal_title} (${meal.meal_type})`);
          lines.push(...meal.ingredients.map(i => `- ${i}`));
          lines.push('');
        }
      }
    } else {
      lines.push('## Master Ingredients List', ...data.master_list.map(i => `[ ] ${i}`), '');
      lines.push('## By Meal', ...data.by_meal.flatMap(meal => [
        `### ${meal.meal_title} (${meal.meal_type})`,
        ...meal.ingredients.map(i => `- ${i}`), '',
      ]));
    }

    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'shopping_list.txt';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="p-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <ShoppingCart className="w-8 h-8 text-pink-600" />
          Master Ingredients List
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          Aggregated shopping list from your approved meal recipes, organized by week plan
        </p>
      </div>

      {/* Week picker + stats */}
      {weekPlans.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 mb-6">
          <WeekPicker
            weekPlans={weekPlans}
            selectedIds={selectedWeekIds}
            currentWeekId={currentWeekId}
            onChange={setSelectedWeekIds}
          />
        </div>
      )}

      {/* Stats bar */}
      {data && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="bg-white rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-pink-600">{data.total_count}</div>
            <div className="text-xs text-gray-500 mt-1">Total Ingredients</div>
          </div>
          <div className="bg-white rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-green-600">{data.meal_count}</div>
            <div className="text-xs text-gray-500 mt-1">Approved Meals</div>
          </div>
          <div className="bg-white rounded-lg border p-4 text-center">
            <div className="text-2xl font-bold text-blue-600">{uncheckedCount}</div>
            <div className="text-xs text-gray-500 mt-1">Still Needed</div>
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex flex-wrap gap-2 mb-4">
        <button
          onClick={loadIngredients}
          disabled={isLoading}
          className="flex items-center gap-2 px-4 py-2 text-sm font-medium bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors disabled:opacity-50"
        >
          {isLoading ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <RefreshCw className="w-4 h-4" />
          )}
          Refresh
        </button>
        {data && data.total_count > 0 && (
          <>
            <button
              onClick={handleExportJSON}
              className="flex items-center gap-2 px-4 py-2 text-sm font-medium bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
            >
              <Download className="w-4 h-4" />
              Export JSON
            </button>
            <button
              onClick={handleExportText}
              className="flex items-center gap-2 px-4 py-2 text-sm font-medium bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
            >
              <Download className="w-4 h-4" />
              Export Text
            </button>
            {checkedIngredients.size > 0 && (
              <button
                onClick={() => setCheckedIngredients(new Set())}
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-red-600 bg-red-50 border border-red-200 rounded-lg hover:bg-red-100 transition-colors"
              >
                Clear Checked ({checkedIngredients.size})
              </button>
            )}
          </>
        )}
      </div>

      {/* Loading / Error states */}
      {isLoading && (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="w-8 h-8 animate-spin text-pink-600" />
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {!isLoading && !error && data && (
        <div className="grid lg:grid-cols-2 gap-6">
          {/* ── Master Shopping List ── */}
          <div className="bg-white rounded-lg border">
            <div className="p-4 border-b">
              <h2 className="font-semibold text-gray-900">Shopping List</h2>
              <p className="text-xs text-gray-500 mt-0.5">Check off items as you shop</p>
              <input
                type="text"
                placeholder="Search ingredients..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                className="mt-2 w-full px-3 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-pink-500"
              />
            </div>
            {filteredIngredients.length === 0 ? (
              <div className="p-8 text-center text-gray-400">
                <ShoppingCart className="w-10 h-10 mx-auto mb-2 opacity-30" />
                <p className="text-sm">
                  {data.total_count === 0
                    ? 'No ingredients yet. Approve some meals to build your shopping list!'
                    : 'No ingredients match your search.'}
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-gray-50 max-h-[600px] overflow-y-auto">
                {filteredIngredients.map((ingredient, idx) => {
                  const isChecked = checkedIngredients.has(ingredient);
                  return (
                    <li key={idx}>
                      <label className="flex items-center gap-3 px-4 py-2.5 hover:bg-gray-50 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleIngredient(ingredient)}
                          className="w-4 h-4 rounded border-gray-300 text-pink-600 focus:ring-pink-500"
                        />
                        <span className={`text-sm ${isChecked ? 'line-through text-gray-400' : 'text-gray-700'}`}>
                          {ingredient}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* ── By Week / By Meal breakdown ── */}
          <div className="bg-white rounded-lg border">
            <div className="p-4 border-b">
              <h2 className="font-semibold text-gray-900">By Week</h2>
              <p className="text-xs text-gray-500 mt-0.5">Ingredients grouped by week plan</p>
            </div>
            {data.by_week && data.by_week.length > 0 ? (
              // Grouped by week sections — show when we have week structure
              <>
                <ul className="divide-y divide-gray-100 max-h-[600px] overflow-y-auto">
                  {data.by_week.map(week => (
                    <li key={week.plan_id}>
                      {/* Week heading */}
                      <div
                        className="flex items-center justify-between px-4 py-2.5 bg-gray-50 font-medium text-sm cursor-pointer"
                        role="button"
                      >
                        <span className="text-pink-600">
                          {formatWeekRange(week.week_start)}
                        </span>
                        <ChevronDown className="w-4 h-4 text-gray-400" />
                      </div>
                      {/* Meals in this week */}
                      <ul className="divide-y divide-gray-50">
                        {week.meals.map(meal => {
                          const isExpanded = expandedMeals.has(meal.meal_id);
                          return (
                            <li key={meal.meal_id}>
                              <button
                                onClick={() => toggleMealExpanded(meal.meal_id)}
                                className="w-full flex items-center justify-between px-6 py-2 hover:bg-gray-50 transition-colors text-left"
                              >
                                <div>
                                  <p className="text-sm text-gray-700">{meal.meal_title}</p>
                                  <p className="text-xs text-gray-400 capitalize">
                                    {meal.meal_type} · {meal.ingredients.length} ingredients
                                  </p>
                                </div>
                                {isExpanded ? (
                                  <ChevronDown className="w-3 h-3 text-gray-400" />
                                ) : (
                                  <ChevronRight className="w-3 h-3 text-gray-400" />
                                )}
                              </button>
                              {isExpanded && (
                                <ul className="px-6 pb-2 space-y-1">
                                  {meal.ingredients.map((ingredient, idx) => (
                                    <li key={idx} className="flex items-start gap-2 text-xs text-gray-600">
                                      <span className="w-1 h-1 rounded-full bg-pink-400 mt-1.5 flex-shrink-0" />
                                      {ingredient}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              // Fallback to flat meal list — no week structure available yet
              <ul className="divide-y divide-gray-100 max-h-[600px] overflow-y-auto">
                {data.by_meal.length === 0 ? (
                  <div className="p-8 text-center text-gray-400">
                    <p className="text-sm">No meals with ingredients yet.</p>
                  </div>
                ) : (
                  data.by_meal.map((mealGroup) => {
                    const isExpanded = expandedMeals.has(mealGroup.meal_id);
                    return (
                      <li key={mealGroup.meal_id}>
                        <button
                          onClick={() => toggleMealExpanded(mealGroup.meal_id)}
                          className="w-full flex items-center justify-between px-4 py-3 hover:bg-gray-50 transition-colors text-left"
                        >
                          <div>
                            <p className="text-sm font-medium text-gray-900">{mealGroup.meal_title}</p>
                            <p className="text-xs text-gray-400 capitalize">
                              {mealGroup.meal_type} · {mealGroup.ingredients.length} ingredients
                            </p>
                          </div>
                          {isExpanded ? (
                            <ChevronDown className="w-4 h-4 text-gray-400" />
                          ) : (
                            <ChevronRight className="w-4 h-4 text-gray-400" />
                          )}
                        </button>
                        {isExpanded && (
                          <ul className="px-4 pb-3 space-y-1">
                            {mealGroup.ingredients.map((ingredient, idx) => (
                              <li key={idx} className="flex items-start gap-2 text-xs text-gray-600">
                                <span className="w-1 h-1 rounded-full bg-pink-400 mt-1.5 flex-shrink-0" />
                                {ingredient}
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    );
                  })
                )}
              </ul>
            )}
          </div>
        </div>
      )}

      {!isLoading && !error && !data && (
        <div className="text-center py-16 text-gray-400">
          <ShoppingCart className="w-12 h-12 mx-auto mb-3 opacity-30" />
          <p>No ingredients data available.</p>
        </div>
      )}
    </div>
  );
}

export default IngredientsPage;
