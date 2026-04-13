import { useState } from 'react';
import { X, Clock, Users, ExternalLink, Download, ChefHat, List } from 'lucide-react';
import { GeneratedMealWithStatus } from '../../types/AIPlanner';

interface RecipeDetailModalProps {
  meal: GeneratedMealWithStatus | null;
  mealTitle?: string;
  isOpen: boolean;
  onClose: () => void;
}

export function RecipeDetailModal({ meal, mealTitle, isOpen, onClose }: RecipeDetailModalProps) {
  const [exportFormat, setExportFormat] = useState<'json' | 'text'>('json');

  if (!isOpen) return null;

  const title = meal?.title || mealTitle || 'Recipe';
  const ingredients = (() => {
    if (!meal?.ingredients_json) return [];
    try {
      const parsed = JSON.parse(meal.ingredients_json);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  })();

  const handleExport = () => {
    if (!meal) return;

    let content: string;
    let filename: string;
    let mimeType: string;

    if (exportFormat === 'json') {
      const exportData = {
        title: meal.title,
        description: meal.description,
        cuisine_type: meal.cuisine_type,
        meal_type: meal.meal_type,
        prep_time_minutes: meal.prep_time_minutes,
        servings: meal.servings,
        ingredients: ingredients,
        instructions: meal.instructions,
        source_url: meal.source_url,
      };
      content = JSON.stringify(exportData, null, 2);
      filename = `${meal.title?.replace(/\s+/g, '_') || 'recipe'}.json`;
      mimeType = 'application/json';
    } else {
      const lines = [
        `# ${meal.title}`,
        '',
        meal.description ? `${meal.description}` : '',
        '',
        `Cuisine: ${meal.cuisine_type || 'General'}`,
        `Meal Type: ${meal.meal_type}`,
        meal.prep_time_minutes ? `Prep Time: ${meal.prep_time_minutes} minutes` : '',
        meal.servings ? `Servings: ${meal.servings}` : '',
        '',
        '## Ingredients',
        ...ingredients.map((i: string) => `- ${i}`),
        '',
        '## Instructions',
        meal.instructions || 'See recipe source.',
        '',
        meal.source_url ? `Source: ${meal.source_url}` : '',
      ].filter(l => l !== undefined);
      content = lines.join('\n');
      filename = `${meal.title?.replace(/\s+/g, '_') || 'recipe'}.txt`;
      mimeType = 'text/plain';
    }

    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black bg-opacity-50">
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-2xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-start justify-between p-6 border-b">
          <div className="flex-1 pr-4">
            <div className="flex items-center gap-2 mb-1">
              <ChefHat className="w-5 h-5 text-pink-600" />
              <span className="text-xs font-medium text-pink-600 uppercase tracking-wide">
                {meal?.meal_type || 'Recipe'}
              </span>
              {meal?.cuisine_type && (
                <span className="text-xs text-gray-500">· {meal.cuisine_type}</span>
              )}
            </div>
            <h2 className="text-xl font-bold text-gray-900">{title}</h2>
            {meal?.description && (
              <p className="text-sm text-gray-600 mt-1">{meal.description}</p>
            )}
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg hover:bg-gray-100 transition-colors flex-shrink-0"
          >
            <X className="w-5 h-5 text-gray-500" />
          </button>
        </div>

        {/* Meta info */}
        {meal && (meal.prep_time_minutes || meal.servings) && (
          <div className="flex gap-4 px-6 py-3 bg-gray-50 border-b">
            {meal.prep_time_minutes && (
              <div className="flex items-center gap-1.5 text-sm text-gray-600">
                <Clock className="w-4 h-4 text-pink-500" />
                <span>{meal.prep_time_minutes} min</span>
              </div>
            )}
            {meal.servings && (
              <div className="flex items-center gap-1.5 text-sm text-gray-600">
                <Users className="w-4 h-4 text-pink-500" />
                <span>{meal.servings} servings</span>
              </div>
            )}
            {meal.source_url && (
              <a
                href={meal.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-800 ml-auto"
              >
                <ExternalLink className="w-4 h-4" />
                <span>Source</span>
              </a>
            )}
          </div>
        )}

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Ingredients */}
          {ingredients.length > 0 && (
            <div>
              <h3 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
                <List className="w-4 h-4 text-pink-600" />
                Ingredients
                <span className="text-xs font-normal text-gray-500">({ingredients.length})</span>
              </h3>
              <ul className="space-y-1.5">
                {ingredients.map((ingredient: string, idx: number) => (
                  <li key={idx} className="flex items-start gap-2 text-sm text-gray-700">
                    <span className="w-1.5 h-1.5 rounded-full bg-pink-400 mt-1.5 flex-shrink-0" />
                    {ingredient}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Instructions */}
          {meal?.instructions && (
            <div>
              <h3 className="font-semibold text-gray-900 mb-3">Instructions</h3>
              <div className="text-sm text-gray-700 whitespace-pre-line leading-relaxed">
                {meal.instructions}
              </div>
            </div>
          )}

          {!meal?.instructions && !ingredients.length && (
            <div className="text-center py-8 text-gray-400">
              <ChefHat className="w-12 h-12 mx-auto mb-2 opacity-30" />
              <p>Recipe details not yet available.</p>
              <p className="text-xs mt-1">Approve this meal to generate the full recipe.</p>
            </div>
          )}
        </div>

        {/* Footer - Export */}
        {meal?.instructions && (
          <div className="p-4 border-t bg-gray-50 flex items-center gap-3">
            <span className="text-sm text-gray-600 font-medium">Export:</span>
            <div className="flex gap-2">
              <button
                onClick={() => setExportFormat('json')}
                className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                  exportFormat === 'json'
                    ? 'bg-pink-600 text-white'
                    : 'bg-white border border-gray-300 text-gray-700 hover:bg-gray-50'
                }`}
              >
                JSON
              </button>
              <button
                onClick={() => setExportFormat('text')}
                className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                  exportFormat === 'text'
                    ? 'bg-pink-600 text-white'
                    : 'bg-white border border-gray-300 text-gray-700 hover:bg-gray-50'
                }`}
              >
                Text
              </button>
            </div>
            <button
              onClick={handleExport}
              className="ml-auto flex items-center gap-2 px-4 py-1.5 bg-pink-600 text-white text-sm font-medium rounded-lg hover:bg-pink-700 transition-colors"
            >
              <Download className="w-4 h-4" />
              Download
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default RecipeDetailModal;
