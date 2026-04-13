import { useState, useEffect } from 'react';
import { favoritesService } from '../api/favorites';
import { mealsService } from '../api/meals';
import { Heart, Trash2, Utensils } from 'lucide-react';
import { Favorite } from '../types/Favorite';
import { MealResponse } from '../types/Meal';

interface FavoriteWithMeal extends Favorite {
  meal: MealResponse;
}

export function FavoritesPage() {
  const [favorites, setFavorites] = useState<FavoriteWithMeal[]>([]);
  const [loading, setLoading] = useState(true);

  const loadFavorites = async () => {
    try {
      const favs: Favorite[] = await favoritesService.getMyFavorites();
      
      // Load meal details for each favorite
      const mealsPromises = favs.map(async (fav) => {
        try {
          const meal = await mealsService.getMealById(fav.meal_id);
          return { ...fav, meal };
        } catch {
          return null;
        }
      });

      const results = await Promise.all(mealsPromises);
      setFavorites(results.filter((f): f is FavoriteWithMeal => f !== null && f.meal !== undefined));
    } catch (error) {
      console.error('Failed to load favorites:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFavorites();
  }, []);

  const handleRemoveFavorite = async (favId: number, mealId: number) => {
    try {
      await favoritesService.removeFavorite(mealId);
      setFavorites(prev => prev.filter(f => f.id !== favId));
    } catch (error) {
      console.error('Failed to remove favorite:', error);
      alert('Failed to remove from favorites');
    }
  };

  return (
    <div className="p-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">My Favorites</h1>
        <p className="text-sm text-gray-600 mt-1">Your favorite meals collection</p>
      </div>

      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-pink-500 mx-auto"></div>
        </div>
      ) : favorites.length === 0 ? (
        <div className="text-center py-16 bg-white rounded-lg shadow">
          <Heart className="w-20 h-20 text-gray-300 mx-auto mb-4" />
          <h3 className="text-xl font-semibold text-gray-900 mb-2">No favorites yet</h3>
          <p className="text-gray-600 mb-4">Start adding your favorite meals to see them here</p>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Title</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Type</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Description</th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {favorites.map(fav => (
                <tr key={fav.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="flex items-center gap-3">
                      <Utensils className="w-5 h-5 text-pink-500" />
                      <span className="font-medium text-gray-900">{fav.meal.title}</span>
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <span className={`inline-block px-2 py-1 text-xs font-medium rounded ${
                      fav.meal.meal_type === 'lunch' ? 'bg-blue-100 text-blue-700' : 'bg-purple-100 text-purple-700'
                    }`}>
                      {fav.meal.meal_type}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <p className="text-sm text-gray-600 truncate max-w-xs">{fav.meal.description || 'No description'}</p>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-right">
                    <button
                      onClick={() => handleRemoveFavorite(fav.id, fav.meal_id)}
                      className="inline-flex items-center px-3 py-1.5 text-sm font-medium text-red-700 bg-red-50 rounded-lg hover:bg-red-100"
                    >
                      <Trash2 className="w-4 h-4 mr-1" />
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default FavoritesPage;
