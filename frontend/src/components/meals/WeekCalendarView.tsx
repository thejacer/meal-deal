import { useState, useEffect } from 'react';
import {
  DndContext, DragEndEvent, DragOverlay, DragStartEvent,
  PointerSensor, useSensor, useSensors, closestCenter,
  useDraggable, useDroppable,
} from '@dnd-kit/core';
import { CSS } from '@dnd-kit/utilities';
import {
  CheckCircle, Loader2, ChefHat, Eye, Leaf, ChevronDown, ChevronUp, ChevronLeft, ChevronRight, RefreshCw, RotateCcw,
} from 'lucide-react';

// ── Week-navigator helpers ────────────────────────────────────────────────────

function shiftWeek(d: Date, weeks: number): Date {
  const r = new Date(d);
  r.setDate(r.getDate() + weeks * 7);
  return r;
}

function formatWeekRange(monday: Date): string {
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  const startOpts: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' };
  const endOpts: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' };
  return `${monday.toLocaleDateString('en-GB', startOpts)} – ${sunday.toLocaleDateString('en-GB', endOpts)}`;
}
import { DraftMealInfo, GeneratedMealWithStatus } from '../../types/AIPlanner';
import { aiPlannerService } from '../../api/aiPlanner';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const DAY_ABBR: Record<string, string> = {
  Monday: 'Mon', Tuesday: 'Tue', Wednesday: 'Wed', Thursday: 'Thu',
  Friday: 'Fri', Saturday: 'Sat', Sunday: 'Sun',
};

// ── Meal card (pure display) ───────────────────────────────────────────────────
interface MealCardProps {
  meal: DraftMealInfo;
  slot: 'lunch' | 'dinner';
  completedMeal?: GeneratedMealWithStatus;
  isApproving: boolean;
  isRerolling: boolean;
  isUnapproving: boolean;
  onApprove: (mealId: number) => void;
  onViewRecipe: (meal: GeneratedMealWithStatus, title: string) => void;
  onReroll: (meal: DraftMealInfo) => void;
  onUnapprove: (mealId: number) => void;
  isDragging?: boolean;
}

function MealCard({
  meal, slot, completedMeal, isApproving, isRerolling, isUnapproving,
  onApprove, onViewRecipe, onReroll, onUnapprove, isDragging,
}: MealCardProps) {
  const [expanded, setExpanded] = useState(false);

  const slotBg   = slot === 'lunch' ? 'bg-blue-50 border-blue-200'   : 'bg-purple-50 border-purple-200';
  const slotText = slot === 'lunch' ? 'text-blue-700'                 : 'text-purple-700';
  const slotDot  = slot === 'lunch' ? 'bg-blue-400'                   : 'bg-purple-400';

  const isCompleted  = !!completedMeal || meal.status === 'completed';
  const isProcessing = (meal.status as string) === 'processing' || isApproving;

  // Auto-expand when recipe becomes available; user can collapse again afterward
  useEffect(() => {
    if (isCompleted) setExpanded(true);
  }, [isCompleted]);

  const handleViewRecipe = async () => {
    if (completedMeal) { onViewRecipe(completedMeal, meal.title); return; }
    try {
      const fetched = await aiPlannerService.getMealById(meal.id);
      onViewRecipe(fetched, meal.title);
    } catch { alert('Could not load recipe. Please try again.'); }
  };

  return (
    <div className={`rounded-lg border flex flex-col transition-all select-none ${
      isDragging ? 'opacity-50 shadow-lg scale-95' : ''
    } ${isCompleted ? 'bg-green-50 border-green-200' : slotBg}`}>
      {/* Collapsed header */}
      <button
        className="w-full text-left p-2 flex flex-col gap-0.5"
        onClick={() => !isProcessing && setExpanded(e => !e)}
      >
        <div className="flex items-center gap-1">
          <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${isCompleted ? 'bg-green-400' : slotDot}`} />
          <span className={`text-xs font-medium capitalize ${isCompleted ? 'text-green-700' : slotText}`}>{slot}</span>
          {meal.is_leftover && (
            <span className="ml-auto" title="Leftover"><Leaf className="w-3 h-3 text-green-500" /></span>
          )}
          {!isProcessing && (
            <span className="ml-auto text-gray-300">
              {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </span>
          )}
        </div>
        <p className="text-xs font-semibold text-gray-800 leading-tight line-clamp-2">{meal.title}</p>
        {meal.cuisine_type && <p className="text-xs text-gray-400">{meal.cuisine_type}</p>}
      </button>

      {/* Expanded body */}
      {(expanded || isProcessing) && (
        <div className="px-2 pb-2 flex flex-col gap-1.5 border-t border-black/5 pt-1.5">
          {meal.description && (
            <p className="text-xs text-gray-600 leading-snug">{meal.description}</p>
          )}

          {isCompleted ? (
            <div className="flex flex-col gap-0.5">
              <button onClick={handleViewRecipe}
                className="w-full flex items-center justify-center gap-1 text-xs text-green-700 hover:text-green-900 font-medium py-0.5">
                <Eye className="w-3 h-3" /> View Recipe
              </button>
              <button
                onClick={() => onUnapprove(meal.id)}
                disabled={isUnapproving}
                title="Unapprove to reroll"
                className="w-full flex items-center justify-center gap-1 text-xs text-gray-500 hover:text-orange-600 py-0.5 disabled:opacity-50"
              >
                {isUnapproving ? <Loader2 className="w-3 h-3 animate-spin" /> : <RotateCcw className="w-3 h-3" />}
                Unapprove
              </button>
            </div>
          ) : isProcessing ? (
            <div className="flex items-center justify-center gap-1 text-xs text-gray-400 py-0.5">
              <Loader2 className="w-3 h-3 animate-spin" /> Getting recipe…
            </div>
          ) : (
            <div className="flex gap-1">
              <button
                onClick={() => onApprove(meal.id)}
                className={`flex-1 flex items-center justify-center gap-1 text-xs font-semibold py-1 rounded-md transition-colors ${
                  slot === 'lunch'
                    ? 'bg-blue-100 text-blue-800 hover:bg-blue-200'
                    : 'bg-purple-100 text-purple-800 hover:bg-purple-200'
                }`}
              >
                <ChefHat className="w-3 h-3" /> Approve
              </button>
              <button
                onClick={() => onReroll(meal)}
                disabled={isRerolling}
                title="Reroll this meal"
                className="p-1 rounded-md bg-gray-100 hover:bg-gray-200 text-gray-600 transition-colors disabled:opacity-50"
              >
                {isRerolling
                  ? <Loader2 className="w-3 h-3 animate-spin" />
                  : <RefreshCw className="w-3 h-3" />}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Draggable wrapper ─────────────────────────────────────────────────────────
function DraggableMealCard(props: MealCardProps & { dragId: string }) {
  const { dragId, ...rest } = props;
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: dragId });
  const style = transform ? { transform: CSS.Translate.toString(transform) } : undefined;
  // Don't allow dragging while unapproving/approving
  const disabled = rest.isUnapproving || rest.isApproving;
  return (
    <div ref={setNodeRef} style={style} {...(!disabled ? listeners : {})} {...attributes} className="touch-none">
      <MealCard {...rest} isDragging={isDragging} />
    </div>
  );
}

// ── Droppable slot ────────────────────────────────────────────────────────────
function DroppableSlot({ id, children }: { id: string; children: React.ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({ id });
  return (
    <div ref={setNodeRef}
      className={`rounded-lg transition-all ${isOver ? 'ring-2 ring-pink-400 ring-offset-1 bg-pink-50/30' : ''}`}>
      {children}
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────
export interface WeekCalendarViewProps {
  generatedPlan: Record<string, Record<string, DraftMealInfo>>;
  completedMeals: Record<number, GeneratedMealWithStatus>;
  approvingMeals: Record<number, boolean>;
  weekPlanId?: number;
  weekStart?: Date;
  onWeekChange?: (newMonday: Date) => void;
  onApproveMeal: (mealId: number) => void;
  onUnapproveMeal: (mealId: number) => void;
  onApproveAll: () => void;
  onViewRecipe: (meal: GeneratedMealWithStatus, title: string) => void;
  onPlanUpdated?: (meals: DraftMealInfo[]) => void;
}

export function WeekCalendarView({
  generatedPlan, completedMeals, approvingMeals, weekPlanId,
  weekStart, onWeekChange,
  onApproveMeal, onUnapproveMeal, onApproveAll, onViewRecipe, onPlanUpdated,
}: WeekCalendarViewProps) {
  const [view, setView] = useState<'calendar' | 'list'>('list');
  const [rerollingMeals, setRerollingMeals] = useState<Record<number, boolean>>({});
  const [unapprovingMeals, setUnapprovingMeals] = useState<Record<number, boolean>>({});
  const [activeDragId, setActiveDragId] = useState<string | null>(null);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } })
  );

  const totalMeals    = DAYS.reduce((acc, day) => acc + Object.keys(generatedPlan[day] || {}).length, 0);
  const approvedCount = Object.keys(completedMeals).length;

  // Flat lookup: dragId → { meal, day, slot }
  const mealByDragId: Record<string, { meal: DraftMealInfo; day: string; slot: string }> = {};
  DAYS.forEach(day => {
    (['lunch', 'dinner'] as const).forEach(slot => {
      const meal = generatedPlan[day]?.[slot];
      if (meal) mealByDragId[`${day}-${slot}`] = { meal, day, slot };
    });
  });

  const handleDragStart = (event: DragStartEvent) => setActiveDragId(String(event.active.id));

  const handleDragEnd = async (event: DragEndEvent) => {
    setActiveDragId(null);
    const { active, over } = event;
    if (!over || active.id === over.id) return;

    // Resolve weekPlanId — if prop is null, fetch it on demand
    let planId = weekPlanId;
    if (!planId) {
      try {
        const current = await aiPlannerService.getCurrentWeekPlan();
        planId = current.week_plan?.id ?? undefined;
      } catch { /* ignore */ }
    }
    if (!planId) {
      console.error('[DnD] weekPlanId is null — cannot move');
      return;
    }

    const sourceInfo = mealByDragId[String(active.id)];
    if (!sourceInfo) return;

    // over.id format: "Day-slot" e.g. "Monday-lunch"
    const overId = String(over.id);
    const lastDash = overId.lastIndexOf('-');
    if (lastDash === -1) return;
    const targetDay  = overId.slice(0, lastDash);
    const targetSlot = overId.slice(lastDash + 1);
    if (sourceInfo.day === targetDay && sourceInfo.slot === targetSlot) return;

    try {
      const result = await aiPlannerService.moveMeal(
        planId, sourceInfo.meal.id, targetDay, targetSlot
      );
      onPlanUpdated?.(result.meals as DraftMealInfo[]);
    } catch (e) {
      console.error('[DnD] Move failed:', e);
    }
  };

  const handleReroll = async (meal: DraftMealInfo) => {
    setRerollingMeals(prev => ({ ...prev, [meal.id]: true }));
    try {
      await aiPlannerService.rerollMealSlot(meal.id, meal.id, meal.cuisine_type);
      const current = await aiPlannerService.getCurrentWeekPlan();
      if (current.meals.length) onPlanUpdated?.(current.meals);
    } catch (e) {
      alert('Reroll failed: ' + (e instanceof Error ? e.message : 'Unknown error'));
    } finally {
      setRerollingMeals(prev => ({ ...prev, [meal.id]: false }));
    }
  };

  const handleUnapprove = async (mealId: number) => {
    setUnapprovingMeals(prev => ({ ...prev, [mealId]: true }));
    try {
      await onUnapproveMeal(mealId);
    } finally {
      setUnapprovingMeals(prev => ({ ...prev, [mealId]: false }));
    }
  };

  const activeMealInfo = activeDragId ? mealByDragId[activeDragId] : null;

  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter}
      onDragStart={handleDragStart} onDragEnd={handleDragEnd}>
      <div>
        {/* Week date navigator — visible in both calendar and list views */}
        {(weekStart || onWeekChange) && (
          <div className="flex items-center justify-center gap-2 mb-3 py-1.5 px-3 bg-gray-50 rounded-lg border border-gray-200">
            <button
              onClick={() => weekStart && onWeekChange && onWeekChange(shiftWeek(weekStart, -1))}
              disabled={!weekStart || !onWeekChange}
              className="p-1 rounded hover:bg-gray-200 text-gray-600 transition-colors disabled:opacity-30"
              aria-label="Previous week"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="text-sm font-medium text-gray-700 min-w-[200px] text-center">
              {weekStart ? formatWeekRange(weekStart) : 'This week'}
            </span>
            <button
              onClick={() => weekStart && onWeekChange && onWeekChange(shiftWeek(weekStart, 1))}
              disabled={!weekStart || !onWeekChange}
              className="p-1 rounded hover:bg-gray-200 text-gray-600 transition-colors disabled:opacity-30"
              aria-label="Next week"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Stats + view toggle */}
        <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <span className="text-sm text-gray-600">
              <span className="font-semibold text-green-600">{approvedCount}</span>
              <span className="text-gray-400"> / </span>
              <span className="font-semibold">{totalMeals}</span>
              <span className="ml-1">approved</span>
            </span>
            {approvedCount > 0 && totalMeals > 0 && (
              <div className="h-2 w-24 bg-gray-200 rounded-full overflow-hidden">
                <div className="h-full bg-green-500 rounded-full transition-all"
                  style={{ width: `${(approvedCount / totalMeals) * 100}%` }} />
              </div>
            )}
            {approvedCount < totalMeals && (
              <button
                onClick={onApproveAll}
                disabled={Object.values(approvingMeals).some(Boolean)}
                className="flex items-center gap-1 px-2.5 py-1 text-xs font-semibold bg-green-50 text-green-700 hover:bg-green-100 rounded-lg border border-green-200 disabled:opacity-50 transition-colors"
              >
                <ChefHat className="w-3 h-3" />
                Approve All
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400 hidden sm:block">Drag to rearrange</span>
            <div className="flex gap-1 bg-gray-100 rounded-lg p-1">
              {(['calendar', 'list'] as const).map(v => (
                <button key={v} onClick={() => setView(v)}
                  className={`px-3 py-1 text-xs font-medium rounded-md transition-colors capitalize ${
                    view === v ? 'bg-white shadow text-gray-900' : 'text-gray-500 hover:text-gray-700'
                  }`}>{v}</button>
              ))}
            </div>
          </div>
        </div>

        {view === 'calendar' ? (
          <div className="overflow-x-auto -mx-1">
            <div className="min-w-[640px] px-1">
              <div className="grid grid-cols-7 gap-1 mb-1">
                {DAYS.map(day => (
                  <div key={day} className="text-center">
                    <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
                      {DAY_ABBR[day]}
                    </span>
                  </div>
                ))}
              </div>

              {(['lunch', 'dinner'] as const).map((slot, rowIdx) => (
                <div key={slot} className={`grid grid-cols-7 gap-1 ${rowIdx === 0 ? 'mb-1' : ''}`}>
                  {DAYS.map(day => {
                    const meal = generatedPlan[day]?.[slot];
                    const dropId = `${day}-${slot}`;
                    return (
                      <DroppableSlot key={dropId} id={dropId}>
                        {meal ? (
                          <DraggableMealCard
                            dragId={dropId} meal={meal} slot={slot}
                            completedMeal={completedMeals[meal.id]}
                            isApproving={!!approvingMeals[meal.id]}
                            isRerolling={!!rerollingMeals[meal.id]}
                            isUnapproving={!!unapprovingMeals[meal.id]}
                            onApprove={onApproveMeal}
                            onViewRecipe={onViewRecipe}
                            onReroll={handleReroll}
                            onUnapprove={handleUnapprove}
                          />
                        ) : (
                          <div className="rounded-lg border border-dashed border-gray-200 min-h-[72px] flex items-center justify-center">
                            <span className="text-xs text-gray-300">—</span>
                          </div>
                        )}
                      </DroppableSlot>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-3 max-h-[600px] overflow-y-auto pr-1">
            {DAYS.map(day => {
              const meals = generatedPlan[day] || {};
              if (!Object.keys(meals).length) return null;
              return (
                <div key={day} className="border border-gray-200 rounded-lg overflow-hidden">
                  <div className="bg-gray-50 px-4 py-2 border-b">
                    <h3 className="font-semibold text-gray-900 text-sm">{day}</h3>
                  </div>
                  <div className="divide-y divide-gray-100">
                    {(['lunch', 'dinner'] as const).map(slot => {
                      const meal = meals[slot];
                      if (!meal) return null;
                      const isCompleted   = !!completedMeals[meal.id] || meal.status === 'completed';
                      const isProcessing  = (meal.status as string) === 'processing' || !!approvingMeals[meal.id];
                      const completedMeal = completedMeals[meal.id];
                      return (
                        <div key={slot} className="px-4 py-3">
                          <div className="flex items-start gap-3">
                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2 mb-0.5">
                                <span className={`text-xs font-medium capitalize ${slot === 'lunch' ? 'text-blue-600' : 'text-purple-600'}`}>{slot}</span>
                                {meal.cuisine_type && <span className="text-xs text-gray-400">· {meal.cuisine_type}</span>}
                                {meal.is_leftover && <span className="text-xs text-green-600 flex items-center gap-0.5"><Leaf className="w-3 h-3" /> leftover</span>}
                              </div>
                              <p className="font-medium text-gray-900 text-sm">{meal.title}</p>
                              {meal.description && <p className="text-xs text-gray-500 mt-1 leading-snug">{meal.description}</p>}
                              {isCompleted && completedMeal && (
                                <div className="mt-1 text-xs text-gray-400 flex gap-3">
                                  {completedMeal.prep_time_minutes && <span>⏱ {completedMeal.prep_time_minutes} min</span>}
                                  {completedMeal.servings && <span>🍽 {completedMeal.servings} servings</span>}
                                </div>
                              )}
                            </div>
                            <div className="flex-shrink-0 flex flex-col items-end gap-1">
                              {isCompleted ? (
                                <>
                                  <CheckCircle className="w-5 h-5 text-green-500" />
                                  <button
                                    onClick={async () => {
                                      if (completedMeal) { onViewRecipe(completedMeal, meal.title); return; }
                                      try { const f = await aiPlannerService.getMealById(meal.id); onViewRecipe(f, meal.title); }
                                      catch { alert('Could not load recipe.'); }
                                    }}
                                    className="text-xs text-green-700 hover:text-green-900 font-medium flex items-center gap-1">
                                    <Eye className="w-3 h-3" /> Recipe
                                  </button>
                                  <button
                                    onClick={() => handleUnapprove(meal.id)}
                                    disabled={!!unapprovingMeals[meal.id]}
                                    className="flex items-center gap-1 text-xs text-gray-500 hover:text-orange-600 disabled:opacity-50">
                                    {unapprovingMeals[meal.id] ? <Loader2 className="w-3 h-3 animate-spin" /> : <RotateCcw className="w-3 h-3" />}
                                    Unapprove
                                  </button>
                                </>
                              ) : isProcessing ? (
                                <Loader2 className="w-5 h-5 text-gray-400 animate-spin" />
                              ) : (
                                <div className="flex gap-1">
                                  <button onClick={() => onApproveMeal(meal.id)}
                                    className="flex items-center gap-1 px-3 py-1.5 text-xs font-semibold bg-pink-50 text-pink-700 hover:bg-pink-100 rounded-lg border border-pink-200">
                                    <ChefHat className="w-3 h-3" /> Approve
                                  </button>
                                  <button onClick={() => handleReroll(meal)}
                                    disabled={!!rerollingMeals[meal.id]}
                                    className="p-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-600 border border-gray-200 disabled:opacity-50">
                                    {rerollingMeals[meal.id] ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                                  </button>
                                </div>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Drag overlay */}
      <DragOverlay>
        {activeMealInfo && (
          <div className="opacity-90 shadow-2xl pointer-events-none w-28 rotate-2">
            <MealCard
              meal={activeMealInfo.meal}
              slot={activeMealInfo.slot as 'lunch' | 'dinner'}
              completedMeal={completedMeals[activeMealInfo.meal.id]}
              isApproving={false} isRerolling={false} isUnapproving={false}
              onApprove={() => {}} onViewRecipe={() => {}} onReroll={() => {}} onUnapprove={() => {}}
            />
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}

export default WeekCalendarView;
