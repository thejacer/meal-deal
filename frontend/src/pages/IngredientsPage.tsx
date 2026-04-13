import { useState, useEffect } from 'react';
import { ShoppingCart, RefreshCw, Download, ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { aiPlannerService } from '../api/aiPlanner';
import { MasterIngredientsResponse } from '../types/AIPlanner';

export function IngredientsPage() {
  const [data, setData] = useState<MasterIngredientsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedMeals, setExpandedMeals] = useState<Set<number>>(new Set());
  const [checkedIngredients, setCheckedIngredients] = useState<Set<string>>(new Set());
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    loadIngredients();
  }, []);

  const loadIngredients = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const result = await aiPlannerService.getMasterIngredientsList();
      setData(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load ingredients');
    } finally {
      setIsLoading(false);
    }
  };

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

  const handleExportJSON = () => {
    if (!data) return;
    const exportData = {
      master_list: data.master_list,
      by_meal: data.by_meal,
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
      '## Master Ingredients List',
      ...data.master_list.map(i => `[ ] ${i}`),
      '',
      '## By Meal',
      ...data.by_meal.flatMap(meal => [
        `### ${meal.meal_title} (${meal.meal_type})`,
        ...meal.ingredients.map(i => `- ${i}`),
        '',
      ]),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'shopping_list.txt';
    a.click();
    URL.revokeObjectURL(url);
  };

  const filteredIngredients = data?.master_list.filter(i =>
    i.toLowerCase().includes(searchQuery.toLowerCase())
  ) ?? [];

  const uncheckedCount = filteredIngredients.filter(i => !checkedIngredients.has(i)).length;

  return (
    <div className="p-6 max-w-4xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <ShoppingCart className="w-8 h-8 text-pink-600" />
          Master Ingredients List
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          Aggregated shopping list from all your approved meal recipes
        </p>
      </div>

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
          {/* Master List */}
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
              <ul className="divide-y divide-gray-50 max-h-[500px] overflow-y-auto">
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

          {/* By Meal breakdown */}
          <div className="bg-white rounded-lg border">
            <div className="p-4 border-b">
              <h2 className="font-semibold text-gray-900">By Meal</h2>
              <p className="text-xs text-gray-500 mt-0.5">Ingredients grouped by recipe</p>
            </div>
            {data.by_meal.length === 0 ? (
              <div className="p-8 text-center text-gray-400">
                <p className="text-sm">No meals with ingredients yet.</p>
              </div>
            ) : (
              <ul className="divide-y divide-gray-100 max-h-[500px] overflow-y-auto">
                {data.by_meal.map((mealGroup) => {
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
                })}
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
