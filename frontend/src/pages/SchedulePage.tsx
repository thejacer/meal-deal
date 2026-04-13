/**
 * Schedule Page — configure automatic weekly meal plan generation.
 *
 * Generation is fixed to every Sunday at 07:00 UTC (2 am CST).
 * Users can toggle it on/off and configure leftovers, favourites, and modifiers.
 */

import { useState, useEffect } from 'react';
import { CalendarClock, CheckCircle, Loader2, Save, Tag, X, Leaf, Star, Zap, Play, FlaskConical } from 'lucide-react';
import Button from '../components/ui/Button';
import { ModifierManagementModal } from '../components/modifiers/ModifierManagementModal';
import { aiPlannerService } from '../api/aiPlanner';
import { PlanModifierResponse } from '../types/Meal';

function modifierTextColor(hex: string): string {
  const rgb = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex || '#ec4899');
  if (!rgb) return '#ffffff';
  const lum = (0.299 * parseInt(rgb[1], 16) + 0.587 * parseInt(rgb[2], 16) + 0.114 * parseInt(rgb[3], 16)) / 255;
  return lum < 0.5 ? '#ffffff' : '#000000';
}

interface NumInputProps { label: React.ReactNode; value: number; min?: number; max?: number; hint?: string; onChange: (n: number) => void; }
function NumInput({ label, value, min = 0, max = 999, hint, onChange }: NumInputProps) {
  const [raw, setRaw] = useState(String(value));
  useEffect(() => { setRaw(String(value)); }, [value]);
  const commit = (str: string) => {
    const n = parseInt(str, 10);
    if (!isNaN(n)) { const c = Math.max(min, Math.min(max, n)); onChange(c); setRaw(String(c)); }
    else setRaw(String(value));
  };
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
      <input type="number" inputMode="numeric" min={min} max={max} value={raw}
        onChange={e => setRaw(e.target.value)}
        onBlur={e => commit(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && commit((e.target as HTMLInputElement).value)}
        className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-pink-500"
      />
      {hint && <p className="text-xs text-gray-400 mt-0.5">{hint}</p>}
    </div>
  );
}

export function SchedulePage() {
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [isTriggering, setIsTriggering] = useState(false);
  const [triggerResult, setTriggerResult] = useState<{
    tasks_queued: number;
    task_ids: number[];
    message: string;
  } | null>(null);
  const [triggerError, setTriggerError] = useState<string | null>(null);

  const [isTesting, setIsTesting] = useState(false);
  const [testResult, setTestResult] = useState<{
    success: boolean;
    provider: string;
    model: string;
    seed: number;
    response: string;
    error?: string;
  } | null>(null);

  const [isScheduled, setIsScheduled] = useState(false);
  const [leftoversCount, setLeftoversCount] = useState(0);
  const [favoritesCount, setFavoritesCount] = useState(0);
  const [autoApprove, setAutoApprove] = useState(true);
  const [selectedModifiers, setSelectedModifiers] = useState<PlanModifierResponse[]>([]);
  const [showModifierModal, setShowModifierModal] = useState(false);

  useEffect(() => {
    aiPlannerService.getSchedule()
      .then(s => {
        setIsScheduled(s.is_scheduled);
        setLeftoversCount(s.leftovers_count ?? 0);
        setFavoritesCount(s.favorites_count ?? 0);
        setAutoApprove(s.auto_approve ?? true);
      })
      .catch(e => setError(e.message))
      .finally(() => setIsLoading(false));
  }, []);

  const handleSave = async () => {
    setIsSaving(true);
    setError(null);
    setSaved(false);
    try {
      await aiPlannerService.saveSchedule({
        is_scheduled: isScheduled,
        leftovers_count: leftoversCount,
        favorites_count: favoritesCount,
        auto_approve: autoApprove,
        modifier_ids: selectedModifiers.map(m => m.id),
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save');
    } finally {
      setIsSaving(false);
    }
  };

  const handleTrigger = async () => {
    setIsTriggering(true);
    setTriggerResult(null);
    setTriggerError(null);
    try {
      const result = await aiPlannerService.triggerScheduler();
      setTriggerResult(result);
      setTimeout(() => setTriggerResult(null), 10000);
    } catch (e) {
      setTriggerError(e instanceof Error ? e.message : 'Failed to trigger scheduler');
    } finally {
      setIsTriggering(false);
    }
  };

  const handleTestAI = async () => {
    setIsTesting(true);
    setTestResult(null);
    try {
      const result = await aiPlannerService.testSchedulerAI();
      setTestResult(result);
    } catch (e) {
      setTestResult({
        success: false, provider: 'unknown', model: 'unknown',
        seed: 0, response: '', error: e instanceof Error ? e.message : 'Failed',
      });
    } finally {
      setIsTesting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="p-6 flex items-center justify-center min-h-64">
        <Loader2 className="w-8 h-8 animate-spin text-pink-500" />
      </div>
    );
  }

  return (
    <div className="p-6 max-w-2xl">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <CalendarClock className="w-8 h-8 text-pink-600" />
          Scheduled Generation
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          When enabled, a new meal plan is automatically generated every <strong>Sunday at 2 am CST</strong> — ready when you open the app.
        </p>
      </div>

      {error && (
        <div className="mb-4 bg-red-50 border-l-4 border-red-500 p-3 rounded text-sm text-red-700">
          {error}
        </div>
      )}

      {saved && (
        <div className="mb-4 bg-green-50 border-l-4 border-green-500 p-3 rounded flex items-center gap-2 text-sm text-green-800">
          <CheckCircle className="w-4 h-4 flex-shrink-0" />
          Settings saved.
        </div>
      )}

      {/* Enable toggle */}
      <div className="bg-white rounded-lg shadow p-6 mb-4">
        <label className="flex items-center justify-between cursor-pointer">
          <div>
            <p className="font-semibold text-gray-900">Enable automatic generation</p>
            <p className="text-sm text-gray-500 mt-0.5">
              Runs every Sunday at 2 am CST (07:00 UTC)
            </p>
          </div>
          <div
            onClick={() => setIsScheduled(v => !v)}
            className={`relative w-12 h-6 rounded-full transition-colors cursor-pointer ${isScheduled ? 'bg-pink-600' : 'bg-gray-300'}`}
          >
            <span className={`absolute top-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${isScheduled ? 'translate-x-6' : 'translate-x-0.5'}`} />
          </div>
        </label>
      </div>

      {/* Generation preferences */}
      <div className={`bg-white rounded-lg shadow p-6 mb-4 space-y-4 ${!isScheduled ? 'opacity-50 pointer-events-none' : ''}`}>
        <h2 className="font-semibold text-gray-900">Generation preferences</h2>

        <div className="grid grid-cols-2 gap-4">
          <NumInput
            label={<span className="flex items-center gap-1"><Leaf className="w-4 h-4 text-green-500" /> Leftover meals</span>}
            value={leftoversCount} min={0} max={7} hint="meals reused per week"
            onChange={setLeftoversCount}
          />
          <NumInput
            label={<span className="flex items-center gap-1"><Star className="w-4 h-4 text-yellow-500" /> Favourite meals</span>}
            value={favoritesCount} min={0} max={7} hint="crowd-pleasers per week"
            onChange={setFavoritesCount}
          />
        </div>

        {/* Modifiers */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <label className="block text-sm font-medium text-gray-700">Plan Modifiers</label>
            <Button variant="outline" size="sm" onClick={() => setShowModifierModal(true)} leftIcon={<Tag className="w-4 h-4" />}>
              Manage
            </Button>
          </div>
          {selectedModifiers.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {selectedModifiers.map(m => (
                <span key={m.id}
                  className="inline-flex items-center gap-1 pl-2.5 pr-1 py-1 rounded-full text-xs font-medium"
                  style={{ backgroundColor: m.color || '#ec4899', color: modifierTextColor(m.color || '#ec4899') }}
                >
                  <Tag className="w-3 h-3" />
                  {m.text}
                  <button onClick={() => setSelectedModifiers(prev => prev.filter(x => x.id !== m.id))}
                    className="ml-0.5 rounded-full hover:opacity-70 p-0.5">
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          ) : (
            <p className="text-xs text-gray-400 italic">No modifiers — click Manage to add constraints</p>
          )}
        </div>
      </div>

      {/* Auto-approve */}
      <div className={`bg-white rounded-lg shadow p-6 mb-6 ${!isScheduled ? 'opacity-50 pointer-events-none' : ''}`}>
        <label className="flex items-start gap-3 cursor-pointer">
          <div className="mt-0.5">
            <div
              onClick={() => setAutoApprove(v => !v)}
              className={`relative w-12 h-6 rounded-full transition-colors cursor-pointer ${autoApprove ? 'bg-pink-600' : 'bg-gray-300'}`}
            >
              <span className={`absolute top-0.5 w-5 h-5 bg-white rounded-full shadow transition-transform ${autoApprove ? 'translate-x-6' : 'translate-x-0.5'}`} />
            </div>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <p className="font-semibold text-gray-900">Auto-approve with recipe search</p>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-pink-100 text-pink-700 text-xs rounded-full font-medium">
                <Zap className="w-3 h-3" /> Recommended
              </span>
            </div>
            <p className="text-sm text-gray-500 mt-0.5">
              After generating meal titles, automatically search the web for each recipe via MCP and fill in full ingredients and instructions.
            </p>
          </div>
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-3 mb-4">
        <Button onClick={handleSave} isLoading={isSaving} size="lg" leftIcon={<Save className="w-5 h-5" />}>
          Save
        </Button>
        <Button
          onClick={handleTrigger}
          isLoading={isTriggering}
          size="lg"
          variant="outline"
          leftIcon={<Play className="w-5 h-5" />}
        >
          Trigger Now
        </Button>
        <Button
          onClick={handleTestAI}
          isLoading={isTesting}
          size="lg"
          variant="outline"
          leftIcon={<FlaskConical className="w-5 h-5" />}
        >
          Test AI
        </Button>
      </div>

      {testResult && (
        <div className={`mb-4 border-l-4 p-3 rounded text-sm ${
          testResult.success ? 'bg-green-50 border-green-500 text-green-800' : 'bg-red-50 border-red-500 text-red-700'
        }`}>
          <div className="flex items-start gap-2">
            <FlaskConical className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <div className="min-w-0">
              {testResult.success ? (
                <>
                  <p className="font-semibold mb-0.5">
                    AI reachable — {testResult.provider} / {testResult.model} (seed {testResult.seed})
                  </p>
                  <p className="break-words italic">&ldquo;{testResult.response}&rdquo;</p>
                </>
              ) : (
                <>
                  <p className="font-semibold mb-0.5">AI test failed</p>
                  <p className="break-words">{testResult.error}</p>
                </>
              )}
            </div>
            <button className="ml-auto flex-shrink-0" onClick={() => setTestResult(null)}>
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {triggerError && (
        <div className="mb-4 bg-red-50 border-l-4 border-red-500 p-3 rounded text-sm text-red-700">
          <strong>Trigger failed:</strong> {triggerError}
        </div>
      )}
      {triggerResult && (
        <div className={`mb-4 border-l-4 p-3 rounded text-sm ${
          triggerResult.tasks_queued > 0
            ? 'bg-green-50 border-green-500 text-green-800'
            : 'bg-yellow-50 border-yellow-500 text-yellow-800'
        }`}>
          <div className="flex items-start gap-2">
            {triggerResult.tasks_queued > 0
              ? <CheckCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
              : <Zap className="w-4 h-4 flex-shrink-0 mt-0.5" />
            }
            <div>
              <p className="font-semibold mb-0.5">
                {triggerResult.tasks_queued > 0
                  ? `${triggerResult.tasks_queued} task(s) queued`
                  : 'No tasks queued'}
              </p>
              <p>{triggerResult.message}</p>
              {triggerResult.task_ids.length > 0 && (
                <p className="mt-1 text-xs opacity-75">Task IDs: {triggerResult.task_ids.join(', ')}</p>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="mt-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
        <h3 className="font-semibold text-blue-900 mb-2">How scheduled generation works</h3>
        <ul className="text-sm text-blue-800 space-y-1 list-disc list-inside">
          <li>Runs every Sunday at 2 am CST — no need to have the app open</li>
          <li>Titles are generated first, then each meal is approved with a live web recipe search</li>
          <li>When you open the app your plan is already complete with ingredients and instructions</li>
          <li>You can still drag meals between days, reroll individual meals, or regenerate the whole week</li>
        </ul>
      </div>

      <ModifierManagementModal
        isOpen={showModifierModal}
        onClose={() => setShowModifierModal(false)}
        selectedModifierIds={selectedModifiers.map(m => m.id)}
        onToggleModifier={(modifier, selected) => {
          setSelectedModifiers(prev =>
            selected ? [...prev.filter(m => m.id !== modifier.id), modifier] : prev.filter(m => m.id !== modifier.id)
          );
        }}
      />
    </div>
  );
}

export default SchedulePage;
