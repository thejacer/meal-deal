/**
 * Modifier Management Modal
 * Lists saved modifiers, lets the user toggle them on/off for the current plan,
 * and supports creating / editing / deleting modifiers.
 */

import React, { useState, useEffect, useCallback } from 'react';
import { modifiersService } from '../../api/modifiers';
import Button from '../ui/Button';
import Input from '../ui/Input';
import { ConfirmDialog } from '../ui/ConfirmDialog';
import { PlanModifierResponse, PlanModifierCreate, PlanModifierUpdate } from '../../types/Meal';
import { X, Plus, Edit2, Trash2, Tag, Check } from 'lucide-react';

const DEFAULT_COLOR = '#ec4899';

const COLOR_OPTIONS = [
  '#ec4899', // pink
  '#ef4444', // red
  '#f97316', // orange
  '#eab308', // yellow
  '#22c55e', // green
  '#14b8a6', // teal
  '#3b82f6', // blue
  '#8b5cf6', // violet
];

function textColor(hex: string): string {
  const rgb = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || DEFAULT_COLOR);
  if (!rgb) return '#ffffff';
  const lum = (0.299 * parseInt(rgb[1], 16) + 0.587 * parseInt(rgb[2], 16) + 0.114 * parseInt(rgb[3], 16)) / 255;
  return lum < 0.5 ? '#ffffff' : '#000000';
}

function Badge({ text, color }: { text: string; color?: string }) {
  const bg = color || DEFAULT_COLOR;
  return (
    <span
      className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium"
      style={{ backgroundColor: bg, color: textColor(bg) }}
    >
      <Tag className="w-3 h-3 mr-1" />
      {text}
    </span>
  );
}

interface ModifierManagementModalProps {
  isOpen: boolean;
  onClose: () => void;
  /** IDs of currently-selected modifiers so we can show ticks */
  selectedModifierIds?: number[];
  /** Called when the user toggles a modifier on or off */
  onToggleModifier?: (modifier: PlanModifierResponse, selected: boolean) => void;
  /** Legacy: called only when a new modifier is created (kept for back-compat) */
  onModifierAdded?: (modifier: PlanModifierResponse) => void;
}

export function ModifierManagementModal({
  isOpen,
  onClose,
  selectedModifierIds = [],
  onToggleModifier,
  onModifierAdded,
}: ModifierManagementModalProps) {
  const [modifiers, setModifiers] = useState<PlanModifierResponse[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  // Create modal
  const [showCreate, setShowCreate] = useState(false);
  const [newForm, setNewForm] = useState<PlanModifierCreate>({ text: '', color: DEFAULT_COLOR });
  const [createErrors, setCreateErrors] = useState<Partial<Record<keyof PlanModifierCreate, string>>>({});
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Edit modal
  const [showEdit, setShowEdit] = useState(false);
  const [editTarget, setEditTarget] = useState<PlanModifierResponse | null>(null);
  const [editForm, setEditForm] = useState<PlanModifierUpdate>({});
  const [editErrors, setEditErrors] = useState<Record<string, string>>({});
  const [isUpdating, setIsUpdating] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  // Delete
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteId, setDeleteId] = useState<number | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadModifiers = useCallback(async () => {
    if (!isOpen) return;
    setIsLoading(true);
    try {
      const data = await modifiersService.getMyModifiers();
      setModifiers(data.sort((a, b) =>
        new Date(b.created_at || '').getTime() - new Date(a.created_at || '').getTime()
      ));
    } catch { /* ignore */ } finally {
      setIsLoading(false);
    }
  }, [isOpen]);

  useEffect(() => { if (isOpen) loadModifiers(); }, [isOpen, loadModifiers]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (showCreate) { setShowCreate(false); setCreateError(null); }
      else if (showEdit) { setShowEdit(false); setEditError(null); }
      else onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [showCreate, showEdit, onClose]);

  // ── Create ────────────────────────────────────────────────────────────────
  const validateCreate = () => {
    const errs: Partial<Record<keyof PlanModifierCreate, string>> = {};
    if (!newForm.text?.trim()) errs.text = 'Text is required';
    else if (newForm.text.length < 3) errs.text = 'At least 3 characters';
    else if (newForm.text.length > 255) errs.text = 'Max 255 characters';
    setCreateErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateCreate()) return;
    setIsCreating(true);
    setCreateError(null);
    try {
      const created = await modifiersService.createModifier(newForm);
      setModifiers(prev => [created, ...prev]);
      setNewForm({ text: '', color: DEFAULT_COLOR });
      setCreateErrors({});
      setShowCreate(false);
      // Auto-select newly created modifier
      onToggleModifier?.(created, true);
      onModifierAdded?.(created);
    } catch (err: any) {
      setCreateError(err?.response?.data?.detail || 'Failed to create modifier');
    } finally {
      setIsCreating(false);
    }
  };

  // ── Edit ──────────────────────────────────────────────────────────────────
  const validateEdit = () => {
    const errs: Record<string, string> = {};
    if (editForm.text !== undefined && editForm.text !== null && !editForm.text.trim())
      errs.text = 'Text cannot be empty';
    else if (editForm.text && editForm.text.length > 255)
      errs.text = 'Max 255 characters';
    setEditErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget || !validateEdit()) return;
    setIsUpdating(true);
    setEditError(null);
    try {
      const updated = await modifiersService.updateModifier(editTarget.id, editForm);
      setModifiers(prev => prev.map(m => m.id === editTarget.id ? updated : m));
      // Update the parent's selected list if this modifier was selected
      if (selectedModifierIds.includes(editTarget.id)) {
        onToggleModifier?.(updated, true);
      }
      setShowEdit(false);
      setEditTarget(null);
    } catch (err: any) {
      setEditError(err?.response?.data?.detail || 'Failed to save changes');
    } finally {
      setIsUpdating(false);
    }
  };

  // ── Delete ────────────────────────────────────────────────────────────────
  const handleDelete = async () => {
    if (deleteId === null) return;
    setIsDeleting(true);
    try {
      await modifiersService.deleteModifier(deleteId);
      const deleted = modifiers.find(m => m.id === deleteId);
      setModifiers(prev => prev.filter(m => m.id !== deleteId));
      if (deleted && selectedModifierIds.includes(deleteId))
        onToggleModifier?.(deleted, false);
      setDeleteOpen(false);
      setDeleteId(null);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to delete modifier');
    } finally {
      setIsDeleting(false);
    }
  };

  if (!isOpen) return null;

  return (
    <>
      <div
        className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4"
        onClick={e => e.target === e.currentTarget && onClose()}
      >
        <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full max-h-[90vh] overflow-hidden flex flex-col">
          {/* Header */}
          <div className="flex items-center justify-between p-6 border-b shrink-0">
            <div>
              <h3 className="text-lg font-semibold text-gray-900">Plan Modifiers</h3>
              <p className="text-xs text-gray-500 mt-0.5">
                Tap a modifier to toggle it on/off for the current plan
              </p>
            </div>
            <button onClick={onClose} className="p-1 rounded-md hover:bg-gray-100">
              <X className="w-5 h-5 text-gray-500" />
            </button>
          </div>

          {/* Body */}
          <div className="flex-1 overflow-auto p-6">
            {isLoading ? (
              <div className="flex items-center justify-center py-12">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-pink-600" />
              </div>
            ) : modifiers.length === 0 ? (
              <div className="text-center py-8">
                <Tag className="w-12 h-12 text-gray-300 mx-auto mb-4" />
                <h4 className="text-lg font-medium text-gray-900 mb-2">No modifiers yet</h4>
                <p className="text-gray-500 mb-6">
                  Create modifier badges to add constraints to your AI meal plans
                </p>
                <Button onClick={() => setShowCreate(true)}>
                  <Plus className="w-4 h-4 mr-2" /> Create First Modifier
                </Button>
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between mb-4">
                  <p className="text-sm text-gray-600">
                    {selectedModifierIds.length} of {modifiers.length} active
                  </p>
                  <Button size="sm" onClick={() => setShowCreate(true)}>
                    <Plus className="w-4 h-4 mr-2" /> Add Modifier
                  </Button>
                </div>

                <div className="grid gap-2">
                  {modifiers.map(modifier => {
                    const active = selectedModifierIds.includes(modifier.id);
                    return (
                      <div
                        key={modifier.id}
                        className={`flex items-center justify-between p-3 rounded-lg border transition-all cursor-pointer ${
                          active
                            ? 'border-pink-400 bg-pink-50 shadow-sm'
                            : 'border-gray-200 bg-gray-50 hover:border-pink-300'
                        }`}
                        onClick={() => onToggleModifier?.(modifier, !active)}
                      >
                        {/* Tick + badge */}
                        <div className="flex items-center gap-3 min-w-0">
                          <div className={`w-5 h-5 rounded-full border-2 flex items-center justify-center flex-shrink-0 transition-colors ${
                            active ? 'bg-pink-600 border-pink-600' : 'border-gray-300'
                          }`}>
                            {active && <Check className="w-3 h-3 text-white" />}
                          </div>
                          <Badge text={modifier.text} color={modifier.color} />
                        </div>

                        {/* Edit / Delete — stop propagation so click doesn't toggle */}
                        <div
                          className="flex items-center gap-1 ml-3 shrink-0"
                          onClick={e => e.stopPropagation()}
                        >
                          <button
                            className="p-1.5 rounded hover:bg-gray-200 transition-colors"
                            onClick={() => { setEditTarget(modifier); setEditForm({ text: modifier.text, color: modifier.color || DEFAULT_COLOR }); setShowEdit(true); }}
                            title="Edit"
                          >
                            <Edit2 className="w-4 h-4 text-gray-500" />
                          </button>
                          <button
                            className="p-1.5 rounded hover:bg-red-100 transition-colors"
                            onClick={() => { setDeleteId(modifier.id); setDeleteOpen(true); }}
                            title="Delete"
                          >
                            <Trash2 className="w-4 h-4 text-red-500" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>

          {/* Footer */}
          <div className="flex justify-between items-center px-6 py-4 border-t bg-gray-50 shrink-0">
            <p className="text-xs text-gray-500">
              Active modifiers are sent as instructions to the AI when generating
            </p>
            <Button variant="ghost" onClick={onClose}>Done</Button>
          </div>
        </div>
      </div>

      {/* ── Create modal ── */}
      {showCreate && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[60] p-4"
          onClick={e => e.target === e.currentTarget && setShowCreate(false)}
        >
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full">
            <div className="flex items-center justify-between p-6 border-b">
              <h3 className="text-lg font-semibold">Create Modifier</h3>
              <button onClick={() => setShowCreate(false)} disabled={isCreating} className="p-1 rounded hover:bg-gray-100">
                <X className="w-5 h-5 text-gray-500" />
              </button>
            </div>
            <form onSubmit={handleCreate}>
              <div className="p-6 space-y-4">
                <Input
                  label="Modifier Text"
                  value={newForm.text}
                  onChange={e => { setNewForm({ ...newForm, text: e.target.value }); setCreateErrors({}); }}
                  error={createErrors.text}
                  placeholder='e.g. "no meat on Fridays"'
                />
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Badge Colour</label>
                  <div className="flex gap-2 flex-wrap">
                    {COLOR_OPTIONS.map(c => (
                      <button key={c} type="button" onClick={() => setNewForm({ ...newForm, color: c })}
                        className={`w-9 h-9 rounded-full shadow transition-transform ${newForm.color === c ? 'ring-2 ring-offset-2 ring-pink-500 scale-110' : 'hover:scale-105'}`}
                        style={{ backgroundColor: c }} />
                    ))}
                  </div>
                </div>
                {newForm.text && (
                  <div className="p-3 bg-gray-50 rounded-lg">
                    <p className="text-xs text-gray-500 mb-1.5">Preview:</p>
                    <Badge text={newForm.text} color={newForm.color} />
                  </div>
                )}
              </div>
              {createError && (
                <p className="px-6 pb-2 text-sm text-red-600">{createError}</p>
              )}
              <div className="flex justify-end gap-3 px-6 py-4 border-t bg-gray-50 rounded-b-lg">
                <Button variant="ghost" type="button" onClick={() => setShowCreate(false)}>Cancel</Button>
                <Button type="submit" isLoading={isCreating}>Create &amp; Apply</Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Edit modal ── */}
      {showEdit && editTarget && (
        <div
          className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[60] p-4"
          onClick={e => e.target === e.currentTarget && setShowEdit(false)}
        >
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full">
            <div className="flex items-center justify-between p-6 border-b">
              <h3 className="text-lg font-semibold">Edit Modifier</h3>
              <button onClick={() => setShowEdit(false)} disabled={isUpdating} className="p-1 rounded hover:bg-gray-100">
                <X className="w-5 h-5 text-gray-500" />
              </button>
            </div>
            <form onSubmit={handleEdit}>
              <div className="p-6 space-y-4">
                <Input
                  label="Modifier Text"
                  value={editForm.text || ''}
                  onChange={e => { setEditForm({ ...editForm, text: e.target.value }); setEditErrors({}); }}
                  error={editErrors.text}
                />
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">Badge Colour</label>
                  <div className="flex gap-2 flex-wrap">
                    {COLOR_OPTIONS.map(c => (
                      <button key={c} type="button" onClick={() => setEditForm({ ...editForm, color: c })}
                        className={`w-9 h-9 rounded-full shadow transition-transform ${(editForm.color || DEFAULT_COLOR) === c ? 'ring-2 ring-offset-2 ring-pink-500 scale-110' : 'hover:scale-105'}`}
                        style={{ backgroundColor: c }} />
                    ))}
                  </div>
                </div>
                {editForm.text && (
                  <div className="p-3 bg-gray-50 rounded-lg">
                    <p className="text-xs text-gray-500 mb-1.5">Preview:</p>
                    <Badge text={editForm.text} color={editForm.color || DEFAULT_COLOR} />
                  </div>
                )}
              </div>
              {editError && (
                <p className="px-6 pb-2 text-sm text-red-600">{editError}</p>
              )}
              <div className="flex justify-end gap-3 px-6 py-4 border-t bg-gray-50 rounded-b-lg">
                <Button variant="ghost" type="button" onClick={() => setShowEdit(false)}>Cancel</Button>
                <Button type="submit" isLoading={isUpdating}>Save Changes</Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── Delete confirm ── */}
      {deleteOpen && deleteId !== null && (
        <ConfirmDialog
          title="Delete Modifier"
          message="Delete this modifier? It will also be removed from any active plan."
          confirmText="Delete"
          cancelText="Cancel"
          onCancel={() => setDeleteOpen(false)}
          onConfirm={handleDelete}
          isLoading={isDeleting}
        />
      )}
    </>
  );
}

export default ModifierManagementModal;
