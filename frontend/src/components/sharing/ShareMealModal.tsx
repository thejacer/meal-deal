import React, { useState } from 'react';
import Button from '../ui/Button';
import Input from '../ui/Input';
import { X, Share2, Globe, User } from 'lucide-react';

interface ShareMealModalProps {
  mealId: number;
  onClose: () => void;
  onShared: () => void;
}

export function ShareMealModal({ mealId: _mealId, onClose, onShared }: ShareMealModalProps) {
  const [isPublic, setIsPublic] = useState(false);
  const [recipientEmail, setRecipientEmail] = useState('');
  const [permission, setPermission] = useState<'view' | 'edit' | 'administer'>('view');
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    
    try {
      // Call share API - implement when backend has full implementation
      // await sharingService.shareMeal({ meal_id: mealId, ... })
      
      onShared();
    } catch (error) {
      console.error('Failed to share:', error);
      alert('Failed to share meal');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full mx-4 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-xl font-bold text-gray-900">Share Meal</h2>
          <button onClick={onClose} className="p-1 rounded hover:bg-gray-100">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Share type: Public vs Private */}
          <div className="flex gap-3 p-1 bg-gray-100 rounded-lg">
            <button
              type="button"
              onClick={() => setIsPublic(false)}
              className={`flex-1 flex items-center justify-center gap-2 py-2 text-sm font-medium rounded ${
                !isPublic ? 'bg-white shadow' : ''
              }`}
            >
              <User className="w-4 h-4" />
              Private
            </button>
            <button
              type="button"
              onClick={() => setIsPublic(true)}
              className={`flex-1 flex items-center justify-center gap-2 py-2 text-sm font-medium rounded ${
                isPublic ? 'bg-white shadow' : ''
              }`}
            >
              <Globe className="w-4 h-4" />
              Public
            </button>
          </div>

          {!isPublic && (
            <Input
              type="email"
              label="Recipient Email"
              placeholder="friend@example.com"
              value={recipientEmail}
              onChange={(e) => setRecipientEmail(e.target.value)}
              required={!isPublic}
            />
          )}

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">Permission Level</label>
            <select
              value={permission}
              onChange={(e) => setPermission(e.target.value as 'view' | 'edit' | 'administer')}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg"
            >
              <option value="view">Can View</option>
              <option value="edit">Can Edit</option>
              <option value="administer">Can Administer</option>
            </select>
          </div>

          <div className="flex gap-3 mt-6">
            <Button type="button" variant="outline" onClick={onClose} className="flex-1">
              Cancel
            </Button>
            <Button 
              type="submit" 
              isLoading={isLoading}
              leftIcon={<Share2 className="w-4 h-4" />}
              disabled={!isPublic && !recipientEmail}
              className="flex-1"
            >
              Share Now
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default ShareMealModal;
