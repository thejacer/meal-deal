import { useState, useEffect } from 'react';
import { sharingService } from '../api/sharing';
import { ShareMealModal } from '../components/sharing/ShareMealModal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { Share2, Trash2 } from 'lucide-react';
import type { SharedMeal, PermissionLevel } from '../types/Share';

export function SharedMealsPage() {
  const [sharedMeals, setSharedMeals] = useState<SharedMeal[]>([]);
  const [loading, setLoading] = useState(true);
  const [mealToShare, setMealToShare] = useState<{ id: number; title: string } | null>(null);
  const [sharingSuccess, setSharingSuccess] = useState(false);
  const [shareToDelete, setShareToDelete] = useState<number | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    loadSharedMeals();
  }, []);

  const loadSharedMeals = async () => {
    try {
      const meals = await sharingService.getMySharedMeals();
      setSharedMeals(meals);
    } catch (error) {
      console.error('Failed to load shared meals:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleShareComplete = () => {
    setMealToShare(null);
    setSharingSuccess(true);
    setTimeout(() => {
      loadSharedMeals();
      setSharingSuccess(false);
    }, 1500);
  };

  const handleDeleteClick = (shareId: number) => {
    setShareToDelete(shareId);
  };

  const confirmDelete = async () => {
    if (shareToDelete === null) return;
    
    setDeleting(true);
    try {
      await sharingService.unshareMeal(shareToDelete);
      loadSharedMeals();
      setShareToDelete(null);
    } catch (error) {
      console.error('Failed to unshare meal:', error);
      alert('Failed to remove share');
    } finally {
      setDeleting(false);
    }
  };

  const handleUpdatePermission = async (shareId: number, permissionLevel: PermissionLevel) => {
    try {
      await sharingService.updatePermission(shareId, permissionLevel);
    } catch (error) {
      console.error('Failed to update permission:', error);
      alert('Failed to update permission');
    }
  };

  return (
    <div className="p-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Shared Meals</h1>
          <p className="text-sm text-gray-600 mt-1">Manage your meal sharing with others</p>
        </div>
        {sharingSuccess && (
          <div className="bg-green-50 border-l-4 border-green-500 p-3 rounded">
            <p className="text-sm text-green-700">✓ Meal shared successfully!</p>
          </div>
        )}
      </div>

      {loading ? (
        <div className="text-center py-12">
          <div className="animate-spin rounded-full h-16 w-16 border-t-4 border-b-4 border-pink-500 mx-auto"></div>
        </div>
      ) : sharedMeals.length === 0 ? (
        <div className="text-center py-16 bg-white rounded-lg shadow">
          <Share2 className="w-20 h-20 text-gray-300 mx-auto mb-4" />
          <h3 className="text-xl font-semibold text-gray-900 mb-2">No shared meals</h3>
          <p className="text-gray-600">Share your meals with others to see them here</p>
        </div>
      ) : (
        <div className="space-y-4">
          {sharedMeals.map((item: SharedMeal) => (
            <div key={item.share?.id || item.meal.id} className="bg-white rounded-lg shadow p-6">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <h3 className="font-semibold text-gray-900">{item.meal.title}</h3>
                  {item.recipient_email && (
                    <p className="text-sm text-gray-600 mt-1">Shared with: {item.recipient_email}</p>
                  )}
                  {!item.share && (
                    <p className="text-sm text-amber-600 mt-1">Pending share...</p>
                  )}
                </div>
                
                <div className="flex items-center gap-3">
                  {!item.share ? null : item.share.id == null ? (
                    <span className="text-sm text-gray-500">Shared (id pending)</span>
                  ) : (
                    <>
                      <SelectPermission 
                        permission={item.share.permission_level} 
                        onChange={(perm) => handleUpdatePermission(item.share!.id, perm)}
                      />
                      <button
                        onClick={() => handleDeleteClick(item.share!.id)}
                        className="inline-flex items-center px-3 py-2 text-sm font-medium text-red-700 bg-red-50 rounded-lg hover:bg-red-100"
                      >
                        <Trash2 className="w-4 h-4 mr-1" />
                        Unshare
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Note: To add sharing from MealsPage, use ShareMealModal with meal details passed */}

      {mealToShare && (
        <ShareMealModal
          mealId={mealToShare.id}
          onClose={() => setMealToShare(null)}
          onShared={handleShareComplete}
        />
      )}

      {shareToDelete !== null && (
        <ConfirmDialog
          title="Unshare Meal"
          message="Are you sure you want to remove this share? The recipient will no longer have access to this meal."
          confirmText="Unshare"
          cancelText="Cancel"
          onConfirm={confirmDelete}
          onCancel={() => setShareToDelete(null)}
          confirmButtonVariant="danger"
          isLoading={deleting}
        />
      )}
    </div>
  );
}

function SelectPermission({ 
  permission, 
  onChange 
}: { 
  permission?: PermissionLevel; 
  onChange?: (permission: PermissionLevel) => void;
}) {
  const [selected, setSelected] = useState(permission || 'view');

  const handleChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const newPermission = e.target.value as PermissionLevel;
    setSelected(newPermission);
    if (onChange) {
      onChange(newPermission);
    }
  };

  const permissionLabels: Record<PermissionLevel, string> = {
    view: 'Can View',
    edit: 'Can Edit',
    administer: 'Can Administer',
  };

  return (
    <select
      value={selected}
      onChange={handleChange}
      className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white"
    >
      {Object.entries(permissionLabels).map(([value, label]) => (
        <option key={value} value={value}>{label}</option>
      ))}
    </select>
  );
}

export default SharedMealsPage;
