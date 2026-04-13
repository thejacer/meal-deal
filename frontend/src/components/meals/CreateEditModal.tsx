import React, { useState, useEffect } from 'react';
import { mealsService } from '../../api/meals';
import Button from '../ui/Button';
import Input from '../ui/Input';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { MealResponse, MealCreate, MealUpdate } from '../../types/Meal';
import { X } from 'lucide-react';

const CUISINE_TYPES = [
  'none',
  'american',
  'asian',
  'chinese',
  'italian',
  'mexican',
  'mediterranean',
  'indian',
  'french',
  'thai',
  'japanese',
  'korean',
  'greek',
  'middle-eastern',
  'caribbean',
  'german',
  'spanish',
  'vietnamese',
  'british',
];

interface MealCreateModalProps {
  onClose: () => void;
  onSuccess: (meal: MealResponse) => void;
}

interface EditMealModalProps {
  meal: MealResponse;
  onClose: () => void;
  onSuccess: (updated: MealResponse) => void;
}

export function MealCreateModal({ onClose, onSuccess }: MealCreateModalProps) {
  const [formData, setFormData] = useState<MealCreate>({
    title: '',
    description: '',
    cuisine_type: 'none',
    meal_type: 'lunch',
  });
  const [errors, setErrors] = useState<Partial<Record<keyof MealCreate, string>>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [onClose]);

  const validateForm = (): boolean => {
    const newErrors: Partial<Record<keyof MealCreate, string>> = {};

    if (!formData.title.trim()) {
      newErrors.title = 'Title is required';
    } else if (formData.title.length < 3) {
      newErrors.title = 'Title must be at least 3 characters';
    } else if (formData.title.length > 100) {
      newErrors.title = 'Title must be less than 100 characters';
    }

    if (formData.description && formData.description.length > 1000) {
      newErrors.description = 'Description must be less than 1000 characters';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!validateForm()) return;

    setIsSubmitting(true);
    try {
      const meal = await mealsService.createMeal(formData);
      onSuccess(meal);
    } catch (error) {
      console.error('Failed to create meal:', error);
      alert('Failed to create meal. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) {
      onClose();
    }
  };

  return (
    <div 
      className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      onClick={handleBackdropClick}
    >
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full max-h-[90vh] overflow-auto">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b">
          <h3 className="text-lg font-semibold text-gray-900">Create New Meal</h3>
          <button
            onClick={onClose}
            disabled={isSubmitting}
            className="p-1 rounded-md hover:bg-gray-100 transition-colors"
          >
            <X className="w-5 h-5 text-gray-500" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit}>
          <div className="p-6 space-y-4">
            {/* Title */}
            <Input
              label="Meal Title"
              name="title"
              value={formData.title}
              onChange={(e) => {
                setFormData({ ...formData, title: e.target.value });
                if (errors.title) setErrors({ ...errors, title: undefined });
              }}
              error={errors.title}
              placeholder="Enter meal title"
              autoComplete="off"
            />

            {/* Description */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Description (optional)
              </label>
              <textarea
                name="description"
                value={formData.description || ''}
                onChange={(e) => {
                  setFormData({ ...formData, description: e.target.value });
                  if (errors.description) setErrors({ ...errors, description: undefined });
                }}
                placeholder="Enter a brief description of this meal"
                className={`
                  w-full px-3 py-2 border rounded-lg shadow-sm 
                  focus:outline-none focus:ring-2 focus:ring-pink-500 focus:border-pink-500
                  ${errors.description ? 'border-red-500' : 'border-gray-300'}
                `}
                rows={4}
              />
              {(formData.description && !errors.description) && (
                <p className="mt-1 text-sm text-gray-500">
                  {formData.description.length}/1000 characters
                </p>
              )}
              {errors.description && (
                <p className="mt-1 text-sm text-red-600">{errors.description}</p>
              )}
            </div>

            {/* Meal Type */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Meal Type
              </label>
              <div className="flex gap-4">
                {(['lunch', 'dinner'] as const).map((type) => (
                  <label key={type} className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="radio"
                      name="meal_type"
                      value={type}
                      checked={formData.meal_type === type}
                      onChange={(e) => setFormData({ ...formData, meal_type: e.target.value as 'lunch' | 'dinner' })}
                      className="w-4 h-4 text-pink-600 focus:ring-pink-500 border-gray-300"
                    />
                    <span className="text-sm text-gray-700 capitalize">{type}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* Cuisine Type */}
            <div>
              <label htmlFor="cuisine_type" className="block text-sm font-medium text-gray-700 mb-1">
                Cuisine Type (optional)
              </label>
              <select
                id="cuisine_type"
                name="cuisine_type"
                value={formData.cuisine_type}
                onChange={(e) => setFormData({ ...formData, cuisine_type: e.target.value })}
                className={`
                  w-full px-3 py-2 border rounded-lg shadow-sm 
                  focus:outline-none focus:ring-2 focus:ring-pink-500 focus:border-pink-500
                  ${errors.cuisine_type ? 'border-red-500' : 'border-gray-300'}
                `}
              >
                {CUISINE_TYPES.map((cuisine) => (
                  <option key={cuisine} value={cuisine}>
                    {cuisine === 'none' ? 'Select a cuisine type' : cuisine.charAt(0).toUpperCase() + cuisine.slice(1)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Footer */}
          <div className="flex justify-end gap-3 px-6 py-4 border-t bg-gray-50 rounded-b-lg">
            <Button variant="ghost" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button 
              type="submit" 
              isLoading={isSubmitting}
            >
              Create Meal
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function EditMealModal({ meal, onClose, onSuccess }: EditMealModalProps) {
  const [formData, setFormData] = useState<MealUpdate>({
    title: meal.title,
    description: meal.description || '',
    cuisine_type: meal.cuisine_type === 'none' ? undefined : meal.cuisine_type,
    meal_type: meal.meal_type,
  });
  const [errors, setErrors] = useState<Partial<Record<keyof MealUpdate, string>>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);

  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [onClose]);

  const validateForm = (): boolean => {
    const newErrors: Partial<Record<keyof MealUpdate, string>> = {};

    if (!formData.title?.trim()) {
      newErrors.title = 'Title is required';
    } else if (formData.title.length < 3) {
      newErrors.title = 'Title must be at least 3 characters';
    } else if (formData.title.length > 100) {
      newErrors.title = 'Title must be less than 100 characters';
    }

    if (formData.description && formData.description.length > 1000) {
      newErrors.description = 'Description must be less than 1000 characters';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!validateForm()) return;

    setIsSubmitting(true);
    try {
      const updatedMeal = await mealsService.updateMeal(meal.id, formData);
      onSuccess(updatedMeal);
    } catch (error) {
      console.error('Failed to update meal:', error);
      alert('Failed to update meal. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    try {
      await mealsService.deleteMeal(meal.id);
      onSuccess(meal);
    } catch (error) {
      console.error('Failed to delete meal:', error);
      alert('Failed to delete meal. Please try again.');
    }
  };

  const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === e.currentTarget) {
      onClose();
    }
  };

  return (
    <div 
      className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
      onClick={handleBackdropClick}
    >
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full max-h-[90vh] overflow-auto">
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b">
          <h3 className="text-lg font-semibold text-gray-900">Edit Meal</h3>
          <button
            onClick={onClose}
            disabled={isSubmitting || showDeleteDialog}
            className="p-1 rounded-md hover:bg-gray-100 transition-colors"
          >
            <X className="w-5 h-5 text-gray-500" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit}>
          <div className="p-6 space-y-4">
            {/* Title */}
            <Input
              label="Meal Title"
              name="title"
              value={formData.title || ''}
              onChange={(e) => {
                setFormData({ ...formData, title: e.target.value });
                if (errors.title) setErrors({ ...errors, title: undefined });
              }}
              error={errors.title}
            />

            {/* Description */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Description (optional)
              </label>
              <textarea
                name="description"
                value={formData.description || ''}
                onChange={(e) => {
                  setFormData({ ...formData, description: e.target.value });
                  if (errors.description) setErrors({ ...errors, description: undefined });
                }}
                placeholder="Enter a brief description of this meal"
                className={`
                  w-full px-3 py-2 border rounded-lg shadow-sm 
                  focus:outline-none focus:ring-2 focus:ring-pink-500 focus:border-pink-500
                  ${errors.description ? 'border-red-500' : 'border-gray-300'}
                `}
                rows={4}
              />
              {(formData.description && !errors.description) && (
                <p className="mt-1 text-sm text-gray-500">
                  {formData.description.length}/1000 characters
                </p>
              )}
              {errors.description && (
                <p className="mt-1 text-sm text-red-600">{errors.description}</p>
              )}
            </div>

            {/* Meal Type */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Meal Type
              </label>
              <div className="flex gap-4">
                {(['lunch', 'dinner'] as const).map((type) => (
                  <label key={type} className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="radio"
                      name="meal_type"
                      value={type}
                      checked={formData.meal_type === type}
                      onChange={(e) => setFormData({ ...formData, meal_type: e.target.value as 'lunch' | 'dinner' })}
                      className="w-4 h-4 text-pink-600 focus:ring-pink-500 border-gray-300"
                    />
                    <span className="text-sm text-gray-700 capitalize">{type}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* Cuisine Type */}
            <div>
              <label htmlFor="edit_cuisine_type" className="block text-sm font-medium text-gray-700 mb-1">
                Cuisine Type (optional)
              </label>
              <select
                id="edit_cuisine_type"
                name="cuisine_type"
                value={formData.cuisine_type || 'none'}
                onChange={(e) => setFormData({ ...formData, cuisine_type: e.target.value === 'none' ? undefined : e.target.value })}
                className={`
                  w-full px-3 py-2 border rounded-lg shadow-sm 
                  focus:outline-none focus:ring-2 focus:ring-pink-500 focus:border-pink-500
                  ${errors.cuisine_type ? 'border-red-500' : 'border-gray-300'}
                `}
              >
                {CUISINE_TYPES.map((cuisine) => (
                  <option key={cuisine} value={cuisine}>
                    {cuisine === 'none' ? 'Select a cuisine type' : cuisine.charAt(0).toUpperCase() + cuisine.slice(1)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Footer */}
          <div className="flex justify-between gap-3 px-6 py-4 border-t bg-gray-50 rounded-b-lg">
            <Button 
              variant="danger" 
              onClick={() => setShowDeleteDialog(true)}
              disabled={isSubmitting}
            >
              Delete
            </Button>
            <div className="flex gap-3">
              <Button variant="ghost" onClick={onClose} disabled={isSubmitting}>
                Cancel
              </Button>
              <Button 
                type="submit" 
                isLoading={isSubmitting}
              >
                Save Changes
              </Button>
            </div>
          </div>
        </form>

        {/* Delete Confirmation Dialog */}
        {showDeleteDialog && (
          <ConfirmDialog
            title="Delete Meal"
            message={`Are you sure you want to delete "${meal.title}"? This action cannot be undone.`}
            confirmText="Delete"
            cancelText="Cancel"
            onCancel={() => setShowDeleteDialog(false)}
            onConfirm={handleDelete}
          />
        )}
      </div>
    </div>
  );
}

export default MealCreateModal;
