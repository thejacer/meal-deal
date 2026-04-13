import { useState, useEffect } from 'react';
import { mealsService } from '../api/meals';
import { favoritesService } from '../api/favorites';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { Plus, Edit, Trash2, Heart, Search, Utensils, CheckSquare, Square, X } from 'lucide-react';
import {
  MealResponse,
  PaginatedResponse,
  MealsListParams
} from '../types/Meal';
import { Favorite } from '../types/Favorite';
import { MealCreateModal, EditMealModal } from '../components/meals/CreateEditModal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';

type ViewMode = 'all' | 'favorites';

export function MealsPage() {
  const [meals, setMeals] = useState<MealResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [mealTypeFilter, setMealTypeFilter] = useState<'lunch' | 'dinner' | ''>('');

  // View mode
  const [viewMode, setViewMode] = useState<ViewMode>('all');

  // Favorites state
  const [favoritesMap, setFavoritesMap] = useState<Set<number>>(new Set());

  // Selection state
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [showBulkDeleteDialog, setShowBulkDeleteDialog] = useState(false);

  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingMeal, setEditingMeal] = useState<MealResponse | null>(null);
  const [deletingMeal, setDeletingMeal] = useState<MealResponse | null>(null);

  const loadFavorites = async () => {
    try {
      const favs: Favorite[] = await favoritesService.getMyFavorites();
      setFavoritesMap(new Set(favs.map((f) => f.meal_id)));
    } catch (error) {
      console.error('Failed to load favorites:', error);
    }
  };

  const loadMeals = async (pageNum: number, _isResettingPage = false) => {
    setLoading(true);
    try {
      let response: PaginatedResponse<MealResponse>;

      if (viewMode === 'all') {
        const params: Partial<MealsListParams> = {
          page: pageNum,
          page_size: 10,
          meal_type: mealTypeFilter || undefined,
          search: searchQuery || undefined,
        };
        response = await mealsService.getMyMeals(params);
      } else {
        const allMealsResponse = await mealsService.getMyMeals({ page: 1, page_size: 100 });
        const favoriteMealIds = favoritesMap;

        response = {
          ...allMealsResponse,
          items: allMealsResponse.items.filter((m) => favoriteMealIds.has(m.id)),
          total: allMealsResponse.items.filter((m) => favoriteMealIds.has(m.id)).length,
          total_pages: Math.ceil(
            allMealsResponse.items.filter((m) => favoriteMealIds.has(m.id)).length / 10
          ),
          has_next: pageNum < Math.ceil(
            allMealsResponse.items.filter((m) => favoriteMealIds.has(m.id)).length / 10
          ),
          has_prev: pageNum > 1,
        };
      }

      setMeals(response.items ?? []);
      setTotalPages(response.total_pages ?? 1);
      // Clear selection when meals reload
      setSelectedIds(new Set());
    } catch (error) {
      console.error('Failed to load meals:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFavorites();
  }, []);

  useEffect(() => {
    loadMeals(page, true);
  }, [viewMode, mealTypeFilter]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setPage(1);
      loadMeals(1, true);
    }, 500);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    if (!loading && viewMode === 'all') {
      loadMeals(page, false);
    }
  }, [page]);

  // Selection helpers
  const allSelected = meals.length > 0 && meals.every((m) => selectedIds.has(m.id));
  const someSelected = selectedIds.size > 0;

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(meals.map((m) => m.id)));
    }
  };

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const handleToggleFavorite = async (meal: MealResponse) => {
    const isFavorited = favoritesMap.has(meal.id);

    try {
      if (isFavorited) {
        await favoritesService.removeFavorite(meal.id);
      } else {
        await favoritesService.addFavorite({ meal_id: meal.id });
      }

      setFavoritesMap((prev) => {
        const next = new Set(prev);
        if (isFavorited) {
          next.delete(meal.id);
        } else {
          next.add(meal.id);
        }
        return next;
      });
    } catch (error) {
      console.error('Failed to toggle favorite:', error);
      alert('Failed to update favorites. Please try again.');
    }
  };

  const handleEdit = (meal: MealResponse) => {
    setEditingMeal(meal);
  };

  const handleDelete = async () => {
    if (!deletingMeal) return;

    try {
      await mealsService.deleteMeal(deletingMeal.id);

      if (page > 1 && meals.length === 1) {
        setPage((prev) => prev - 1);
      } else {
        await loadMeals(page, false);
      }

      setDeletingMeal(null);
    } catch (error) {
      console.error('Failed to delete meal:', error);
      alert('Failed to delete meal. Please try again.');
    }
  };

  const handleBulkDelete = async () => {
    const ids = Array.from(selectedIds);
    try {
      await Promise.all(ids.map((id) => mealsService.deleteMeal(id)));
      setShowBulkDeleteDialog(false);
      await loadMeals(page, false);
    } catch (error) {
      console.error('Failed to bulk delete meals:', error);
      alert('Some meals could not be deleted. Please try again.');
      setShowBulkDeleteDialog(false);
      await loadMeals(page, false);
    }
  };

  const handleCreateSuccess = () => {
    setShowCreateModal(false);
    loadMeals(page, false);
  };

  const handleEditSuccess = () => {
    setEditingMeal(null);
    loadMeals(page, false);
  };

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            {viewMode === 'all' ? 'My Meals' : 'Favorite Meals'}
          </h1>
          <p className="text-sm text-gray-600 mt-1">
            View and manage your meal collection
          </p>
        </div>

        <Button onClick={() => setShowCreateModal(true)} leftIcon={<Plus className="w-5 h-5" />}>
          Add New Meal
        </Button>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-lg shadow p-4 mb-6">
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="flex-1 relative">
            <Input
              placeholder="Search meals..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
            />
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400 pointer-events-none" />
          </div>

          <div className="flex gap-2">
            <Button variant={viewMode === 'all' ? 'primary' : 'outline'} onClick={() => setViewMode('all')}>
              All Meals
            </Button>
            <Button variant={viewMode === 'favorites' ? 'primary' : 'outline'} onClick={() => setViewMode('favorites')}>
              Favorites ({favoritesMap.size})
            </Button>
          </div>

          <select
            value={mealTypeFilter}
            onChange={(e) => {
              setMealTypeFilter(e.target.value as 'lunch' | 'dinner' | '');
              setPage(1);
            }}
            className="px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-500 focus:border-pink-500"
          >
            <option value="">All Types</option>
            <option value="lunch">Lunch</option>
            <option value="dinner">Dinner</option>
          </select>
        </div>
      </div>

      {/* Selection toolbar */}
      {someSelected && (
        <div className="flex items-center justify-between bg-pink-50 border border-pink-200 rounded-lg px-4 py-2 mb-4">
          <div className="flex items-center gap-3">
            <button onClick={() => setSelectedIds(new Set())} className="text-gray-500 hover:text-gray-700">
              <X className="w-4 h-4" />
            </button>
            <span className="text-sm font-medium text-gray-700">
              {selectedIds.size} selected
            </span>
          </div>
          <Button
            variant="danger"
            size="sm"
            leftIcon={<Trash2 className="w-4 h-4" />}
            onClick={() => setShowBulkDeleteDialog(true)}
          >
            Delete Selected
          </Button>
        </div>
      )}

      {/* Meals grid */}
      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-pink-500 mx-auto"></div>
          <p className="mt-4 text-gray-600">Loading your meals...</p>
        </div>
      ) : meals.length === 0 ? (
        <div className="text-center py-16 bg-white rounded-lg shadow">
          <Utensils className="w-20 h-20 text-gray-300 mx-auto mb-4" />
          <h3 className="text-xl font-semibold text-gray-900 mb-2">No meals found</h3>
          <p className="text-gray-600 mb-4">
            {viewMode === 'all'
              ? "You haven't created any meals yet. Start by adding your first meal!"
              : "Add meals to your favorites to see them here."}
          </p>
          {viewMode === 'all' && (
            <Button onClick={() => setShowCreateModal(true)} leftIcon={<Plus className="w-5 h-5" />}>
              Create Your First Meal
            </Button>
          )}
        </div>
      ) : (
        <>
          {/* Select-all row */}
          <div className="flex items-center gap-2 mb-3 px-1">
            <button
              onClick={toggleSelectAll}
              className="flex items-center gap-2 text-sm text-gray-500 hover:text-gray-700"
            >
              {allSelected
                ? <CheckSquare className="w-4 h-4 text-pink-500" />
                : <Square className="w-4 h-4" />}
              {allSelected ? 'Deselect all' : 'Select all'}
            </button>
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {meals.map((meal) => (
              <MealCard
                key={meal.id}
                meal={meal}
                isFavorite={favoritesMap.has(meal.id)}
                isSelected={selectedIds.has(meal.id)}
                onToggleSelect={() => toggleSelect(meal.id)}
                onToggleFavorite={() => handleToggleFavorite(meal)}
                onEdit={() => handleEdit(meal)}
                onDelete={() => setDeletingMeal(meal)}
              />
            ))}
          </div>

          {totalPages > 1 && (
            <div className="mt-6 flex justify-center gap-2">
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((pageNum) => (
                <button
                  key={pageNum}
                  onClick={() => setPage(pageNum)}
                  className={`px-4 py-2 rounded-lg ${
                    pageNum === page
                      ? 'bg-pink-600 text-white'
                      : 'bg-white text-gray-700 hover:bg-gray-50'
                  }`}
                >
                  {pageNum}
                </button>
              ))}
            </div>
          )}
        </>
      )}

      {/* Modals */}
      {showCreateModal && (
        <MealCreateModal onClose={() => setShowCreateModal(false)} onSuccess={handleCreateSuccess} />
      )}

      {editingMeal && (
        <EditMealModal
          meal={editingMeal}
          onClose={() => setEditingMeal(null)}
          onSuccess={handleEditSuccess}
        />
      )}

      {deletingMeal && (
        <ConfirmDialog
          title="Delete Meal"
          message={`Are you sure you want to delete "${deletingMeal.title}"? This action cannot be undone.`}
          confirmText="Delete"
          cancelText="Cancel"
          onCancel={() => setDeletingMeal(null)}
          onConfirm={handleDelete}
        />
      )}

      {showBulkDeleteDialog && (
        <ConfirmDialog
          title="Delete Selected Meals"
          message={`Are you sure you want to delete ${selectedIds.size} meal${selectedIds.size === 1 ? '' : 's'}? This action cannot be undone.`}
          confirmText="Delete All"
          cancelText="Cancel"
          onCancel={() => setShowBulkDeleteDialog(false)}
          onConfirm={handleBulkDelete}
        />
      )}
    </div>
  );
}

function MealCard({
  meal,
  isFavorite,
  isSelected,
  onToggleSelect,
  onToggleFavorite,
  onEdit,
  onDelete,
}: {
  meal: MealResponse;
  isFavorite: boolean;
  isSelected: boolean;
  onToggleSelect: () => void;
  onToggleFavorite: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      className={`bg-white rounded-lg shadow hover:shadow-md transition-shadow overflow-hidden ${
        isSelected ? 'ring-2 ring-pink-500' : ''
      }`}
    >
      <div className="p-5">
        {/* Header */}
        <div className="flex items-start justify-between mb-3">
          <div className="flex items-start gap-2 flex-1 min-w-0">
            <button
              onClick={onToggleSelect}
              className="mt-0.5 shrink-0 text-gray-400 hover:text-pink-500"
              aria-label={isSelected ? 'Deselect' : 'Select'}
            >
              {isSelected
                ? <CheckSquare className="w-5 h-5 text-pink-500" />
                : <Square className="w-5 h-5" />}
            </button>
            <div className="min-w-0">
              <h3 className="font-semibold text-gray-900">{meal.title}</h3>
              <span
                className={`inline-block mt-2 px-2 py-1 text-xs font-medium rounded ${
                  meal.meal_type === 'lunch' ? 'bg-blue-100 text-blue-700' : 'bg-purple-100 text-purple-700'
                }`}
              >
                {meal.meal_type}
              </span>
            </div>
          </div>

          <button
            onClick={onToggleFavorite}
            className="p-1 rounded-full hover:bg-gray-100 ml-2 shrink-0"
          >
            <Heart
              className={`w-6 h-6 ${
                isFavorite ? 'fill-pink-500 text-pink-500' : 'text-gray-400'
              }`}
            />
          </button>
        </div>

        {meal.description && (
          <p className="text-sm text-gray-600 mb-3 line-clamp-2">{meal.description}</p>
        )}

        {meal.cuisine_type && meal.cuisine_type !== 'none' && (
          <span className="text-xs text-gray-500 capitalize">
            {meal.cuisine_type.replace('-', ' ')} cuisine
          </span>
        )}

        {/* Actions */}
        <div className="flex gap-2 mt-4 pt-4 border-t border-gray-100">
          <Button size="sm" variant="outline" onClick={onEdit} leftIcon={<Edit className="w-4 h-4" />}>
            Edit
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={onDelete}
            leftIcon={<Trash2 className="w-4 h-4" />}
          >
            Delete
          </Button>
        </div>
      </div>
    </div>
  );
}

export default MealsPage;
