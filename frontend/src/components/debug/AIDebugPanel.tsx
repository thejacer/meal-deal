import { useState } from 'react';
import { ChevronDown, ChevronUp, Terminal, Copy, Check } from 'lucide-react';
import { TaskStatusResponse } from '../../types/AIPlanner';

interface AIDebugPanelProps {
  lastTask: TaskStatusResponse | null;
}

export function AIDebugPanel({ lastTask }: AIDebugPanelProps) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = (text: string) => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  const statusColor: Record<string, string> = {
    completed: 'text-green-600',
    failed: 'text-red-600',
    processing: 'text-yellow-600',
    queued: 'text-blue-600',
    pending: 'text-gray-500',
  };

  return (
    <div className="mt-4 border border-gray-200 rounded-lg overflow-hidden text-sm font-mono">
      {/* Header — always visible */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center gap-2 px-4 py-2 bg-gray-50 hover:bg-gray-100 transition-colors text-left"
      >
        <Terminal className="w-4 h-4 text-gray-500 flex-shrink-0" />
        <span className="font-semibold text-gray-700 text-xs">AI Debug Output</span>
        {lastTask && (
          <span className={`ml-2 text-xs ${statusColor[lastTask.status] ?? 'text-gray-500'}`}>
            Task #{lastTask.id} — {lastTask.status}
          </span>
        )}
        <span className="ml-auto text-gray-400">
          {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </span>
      </button>

      {open && (
        <div className="divide-y divide-gray-200">
          {!lastTask ? (
            <p className="px-4 py-3 text-xs text-gray-400">No task run yet.</p>
          ) : (
            <>
              {/* Task meta */}
              <div className="px-4 py-2 bg-white space-y-0.5 text-xs text-gray-600">
                <div><span className="text-gray-400">type:</span> {lastTask.task_type}</div>
                <div><span className="text-gray-400">provider:</span> {lastTask.provider_used ?? '—'}</div>
                {lastTask.started_at && lastTask.completed_at && (
                  <div>
                    <span className="text-gray-400">duration:</span>{' '}
                    {(
                      (new Date(lastTask.completed_at).getTime() -
                        new Date(lastTask.started_at).getTime()) /
                      1000
                    ).toFixed(1)}s
                  </div>
                )}
              </div>

              {/* Error */}
              {lastTask.error_message && (
                <div className="px-4 py-2 bg-red-50">
                  <p className="text-xs font-semibold text-red-700 mb-1">Error</p>
                  <pre className="text-xs text-red-800 whitespace-pre-wrap break-words">
                    {lastTask.error_message}
                  </pre>
                </div>
              )}

              {/* Raw LLM response */}
              <div className="bg-gray-900">
                <div className="flex items-center justify-between px-4 py-1.5 border-b border-gray-700">
                  <span className="text-xs text-gray-400">Raw LLM response</span>
                  {lastTask.raw_response && (
                    <button
                      onClick={() => handleCopy(lastTask.raw_response!)}
                      className="flex items-center gap-1 text-xs text-gray-400 hover:text-white transition-colors"
                    >
                      {copied ? <Check className="w-3 h-3 text-green-400" /> : <Copy className="w-3 h-3" />}
                      {copied ? 'Copied' : 'Copy'}
                    </button>
                  )}
                </div>
                <pre className="px-4 py-3 text-xs text-green-300 whitespace-pre-wrap break-words max-h-96 overflow-y-auto">
                  {lastTask.raw_response
                    ? lastTask.raw_response
                    : <span className="text-gray-500 italic">No raw response captured (task may have failed before the LLM was called)</span>
                  }
                </pre>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default AIDebugPanel;
