import { useState, useEffect } from 'react';
import { aiConfigService } from '../api/aiConfig';
import { AIProvider, AIConfigUpdate } from '../types/AIConfig';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { Settings, Eye, EyeOff, CheckCircle, XCircle, Loader, Infinity, CalendarClock, Cpu, Star } from 'lucide-react';

const PROVIDER_LABELS: Record<AIProvider, string> = {
  openai: 'OpenAI',
  gemini: 'Google Gemini',
  openrouter: 'OpenRouter',
  llamacpp: 'LlamaCpp (Local)',
};

const PROVIDER_DESCRIPTIONS: Record<AIProvider, string> = {
  openai: 'GPT-4o, GPT-4o-mini and other OpenAI models via API key.',
  gemini: 'Google Gemini 1.5 Flash/Pro models via API key.',
  openrouter: 'Access 200+ models from one endpoint via OpenRouter.',
  llamacpp: 'Run a local model on your own hardware via llama.cpp server.',
};

const MASKED = '********';

interface ApiKeyFieldProps {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}

function ApiKeyField({ label, value, onChange, placeholder = 'Enter API key...' }: ApiKeyFieldProps) {
  const [visible, setVisible] = useState(false);
  const isMasked = value === MASKED;

  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
      <div className="relative">
        <input
          type={visible ? 'text' : 'password'}
          value={value}
          placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)}
          onFocus={() => { if (isMasked) onChange(''); }}
          className="w-full px-3 py-2 pr-10 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-500 focus:border-pink-500 text-sm font-mono"
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
          tabIndex={-1}
        >
          {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
        </button>
      </div>
      {isMasked && (
        <p className="text-xs text-gray-500 mt-1">Key is saved. Click the field to replace it.</p>
      )}
    </div>
  );
}

export function AISettingsPage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'idle' | 'success' | 'error'>('idle');
  const [testStatus, setTestStatus] = useState<{ healthy: boolean; message: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Local form state — keys start as MASKED, user replaces to update
  const [provider, setProvider] = useState<AIProvider>('llamacpp');
  const [openaiKey, setOpenaiKey] = useState(MASKED);
  const [geminiKey, setGeminiKey] = useState(MASKED);
  const [openrouterKey, setOpenrouterKey] = useState(MASKED);
  const [llamaKey, setLlamaKey] = useState(MASKED);
  const [llamaUrl, setLlamaUrl] = useState('http://192.168.1.198:8080');
  const [openaiModel, setOpenaiModel] = useState('gpt-4o-mini');
  const [geminiModel, setGeminiModel] = useState('gemini-1.5-flash');
  const [openrouterModel, setOpenrouterModel] = useState('google/gemini-2.0-flash-exp:free');
  const [llamaModel, setLlamaModel] = useState('llama-3.1-8b-instruct');
  const [temperature, setTemperature] = useState(0.7);
  const [maxTokens, setMaxTokens] = useState(4000);
  // Raw string so the user can backspace freely without the field snapping
  const [maxTokensRaw, setMaxTokensRaw] = useState('4000');
  const [llamaUseMcpSearch, setLlamaUseMcpSearch] = useState(false);
  
  // Auto-generation settings state
  const [autoGenEnabled, setAutoGenEnabled] = useState(false);
  const [autoGenLeftoversCount, setAutoGenLeftoversCount] = useState(2);
  const [autoGenFavoritesCount, setAutoGenFavoritesCount] = useState(1);
  const [autoGenAutoApprove, setAutoGenAutoApprove] = useState(true);

  useEffect(() => {
    aiConfigService.getConfig()
      .then((cfg) => {
        setProvider(cfg.preferred_provider);
        setOpenaiKey(cfg.openai_api_key || MASKED);
        setGeminiKey(cfg.gemini_api_key || MASKED);
        setOpenrouterKey(cfg.openrouter_api_key || MASKED);
        setLlamaKey(cfg.llama_cpp_api_key || MASKED);
        setLlamaUrl(cfg.llama_cpp_url || 'http://localhost:8080');
        setOpenaiModel(cfg.openai_model || 'gpt-4o-mini');
        setGeminiModel(cfg.gemini_model || 'gemini-1.5-flash');
        setOpenrouterModel(cfg.openrouter_model || 'google/gemini-2.0-flash-exp:free');
        setLlamaModel(cfg.llama_cpp_model || 'llama-3.1-8b-instruct');
        setTemperature(cfg.temperature ?? 0.7);
        const mt = cfg.max_tokens ?? 4000;
        setMaxTokens(mt);
        setMaxTokensRaw(String(mt));
        setLlamaUseMcpSearch(cfg.llama_cpp_use_mcp_search ?? false);
        // Auto-generation settings with defaults
        setAutoGenEnabled(cfg.auto_generation_enabled ?? false);
        setAutoGenLeftoversCount(cfg.auto_gen_leftovers_count ?? 2);
        setAutoGenFavoritesCount(cfg.auto_gen_favorites_count ?? 1);
        setAutoGenAutoApprove(cfg.auto_gen_auto_approve ?? true);
      })
      .catch(() => setError('Failed to load AI configuration.'))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setSaveStatus('idle');
    setError(null);

    const payload: AIConfigUpdate = {
      preferred_provider: provider,
      temperature,
      max_tokens: maxTokens,
      llama_cpp_url: llamaUrl,
      openai_model: openaiModel,
      gemini_model: geminiModel,
      openrouter_model: openrouterModel,
      llama_cpp_model: llamaModel,
      llama_cpp_use_mcp_search: llamaUseMcpSearch,
      auto_generation_enabled: autoGenEnabled,
      auto_gen_leftovers_count: autoGenLeftoversCount,
      auto_gen_favorites_count: autoGenFavoritesCount,
      auto_gen_auto_approve: autoGenAutoApprove,
    };

    // Only send API keys if the user actually typed a new value
    if (openaiKey !== MASKED && openaiKey !== '') payload.openai_api_key = openaiKey;
    if (geminiKey !== MASKED && geminiKey !== '') payload.gemini_api_key = geminiKey;
    if (openrouterKey !== MASKED && openrouterKey !== '') payload.openrouter_api_key = openrouterKey;
    if (llamaKey !== MASKED && llamaKey !== '') payload.llama_cpp_api_key = llamaKey;

    try {
      await aiConfigService.saveConfig(payload);
      setSaveStatus('success');
      setTimeout(() => setSaveStatus('idle'), 3000);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to save configuration.');
      setSaveStatus('error');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestStatus(null);
    try {
      const result = await aiConfigService.testProvider();
      setTestStatus({
        healthy: result.healthy,
        message: result.healthy
          ? `Connected to ${result.provider ?? provider} (${result.model ?? 'unknown model'})`
          : result.error ?? 'Provider health check failed.',
      });
    } catch {
      setTestStatus({ healthy: false, message: 'Could not reach the provider. Check your settings.' });
    } finally {
      setTesting(false);
    }
  };

  if (loading) {
    return (
      <div className="p-6 flex items-center justify-center min-h-64">
        <Loader className="w-8 h-8 animate-spin text-pink-500" />
      </div>
    );
  }

  return (
    <div className="p-6 max-w-3xl">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
          <Settings className="w-7 h-7 text-pink-600" />
          AI Provider Settings
        </h1>
        <p className="text-sm text-gray-600 mt-1">
          Configure which AI provider powers your meal generation.
        </p>
      </div>

      {error && (
        <div className="mb-4 bg-red-50 border-l-4 border-red-500 p-4 rounded flex items-start gap-2">
          <XCircle className="w-5 h-5 text-red-500 mt-0.5 shrink-0" />
          <p className="text-sm text-red-700">{error}</p>
        </div>
      )}

      {/* Provider selector */}
      <div className="bg-white rounded-lg shadow p-6 mb-6">
        <h2 className="text-base font-semibold text-gray-900 mb-4">Active Provider</h2>
        <div className="grid sm:grid-cols-2 gap-3">
          {(Object.keys(PROVIDER_LABELS) as AIProvider[]).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setProvider(p)}
              className={`text-left p-4 rounded-lg border-2 transition-colors ${
                provider === p
                  ? 'border-pink-500 bg-pink-50'
                  : 'border-gray-200 hover:border-gray-300'
              }`}
            >
              <p className={`font-medium text-sm ${provider === p ? 'text-pink-700' : 'text-gray-900'}`}>
                {PROVIDER_LABELS[p]}
              </p>
              <p className="text-xs text-gray-500 mt-1">{PROVIDER_DESCRIPTIONS[p]}</p>
            </button>
          ))}
        </div>
      </div>

      {/* Provider-specific settings */}
      <div className="bg-white rounded-lg shadow p-6 mb-6 space-y-5">
        <h2 className="text-base font-semibold text-gray-900">
          {PROVIDER_LABELS[provider]} Settings
        </h2>

        {provider === 'openai' && (
          <>
            <ApiKeyField label="OpenAI API Key" value={openaiKey} onChange={setOpenaiKey} placeholder="sk-..." />
            <Input
              label="Model"
              value={openaiModel}
              onChange={(e) => setOpenaiModel(e.target.value)}
              placeholder="gpt-4o-mini"
            />
            <p className="text-xs text-gray-500">
              Common models: <code>gpt-4o-mini</code>, <code>gpt-4o</code>, <code>gpt-3.5-turbo</code>
            </p>
          </>
        )}

        {provider === 'gemini' && (
          <>
            <ApiKeyField label="Gemini API Key" value={geminiKey} onChange={setGeminiKey} placeholder="AIza..." />
            <Input
              label="Model"
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
              placeholder="gemini-1.5-flash"
            />
            <p className="text-xs text-gray-500">
              Common models: <code>gemini-1.5-flash</code>, <code>gemini-1.5-pro</code>, <code>gemini-2.0-flash-exp</code>
            </p>
          </>
        )}

        {provider === 'openrouter' && (
          <>
            <ApiKeyField label="OpenRouter API Key" value={openrouterKey} onChange={setOpenrouterKey} placeholder="sk-or-..." />
            <Input
              label="Model"
              value={openrouterModel}
              onChange={(e) => setOpenrouterModel(e.target.value)}
              placeholder="google/gemini-2.0-flash-exp:free"
            />
            <p className="text-xs text-gray-500">
              Browse models at{' '}
              <a href="https://openrouter.ai/models" target="_blank" rel="noreferrer" className="text-pink-600 hover:underline">
                openrouter.ai/models
              </a>
              . Example: <code>meta-llama/llama-3-8b-instruct:free</code>
            </p>
          </>
        )}

        {provider === 'llamacpp' && (
          <>
            <Input
              label="LlamaCpp Server URL"
              value={llamaUrl}
              onChange={(e) => setLlamaUrl(e.target.value)}
              placeholder="http://192.168.1.198:8080"
            />
            <ApiKeyField
              label="API Key (optional)"
              value={llamaKey}
              onChange={setLlamaKey}
              placeholder="Leave blank if not required"
            />
            <Input
              label="Model Name"
              value={llamaModel}
              onChange={(e) => setLlamaModel(e.target.value)}
              placeholder="llama-3.1-8b-instruct"
            />
           <p className="text-xs text-gray-500">
               The model name must match what your llama.cpp server reports at <code>/v1/models</code>.
             </p>
            <div className="mt-3">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={llamaUseMcpSearch}
                  onChange={(e) => setLlamaUseMcpSearch(e.target.checked)}
                  className="w-4 h-4 text-pink-600 border-gray-300 rounded focus:ring-pink-500"
                />
                <span className="text-sm text-gray-700">
                  Enable MCP Brave search for recipe grounding
                </span>
              </label>
              <p className="text-xs text-gray-500 mt-1">
                Use real web recipes when approving meals instead of AI-generated content.
              </p>
            </div>
           </>
         )}
       </div>

       {/* Generation parameters */}
      <div className="bg-white rounded-lg shadow p-6 mb-6">
        <h2 className="text-base font-semibold text-gray-900 mb-4">Generation Parameters</h2>
        <div className="grid sm:grid-cols-2 gap-6">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Temperature <span className="text-gray-400 font-normal">({temperature})</span>
            </label>
            <input
              type="range"
              min="0"
              max="2"
              step="0.1"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="w-full accent-pink-500"
            />
            <div className="flex justify-between text-xs text-gray-400 mt-1">
              <span>Precise (0)</span>
              <span>Creative (2)</span>
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Max Tokens{' '}
              <span className="text-gray-400 font-normal">
                {maxTokens === -1 ? '(unlimited)' : `(${maxTokens})`}
              </span>
            </label>
            <div className="flex gap-2">
              <input
                type="number"
                min="100"
                max="32000"
                step="100"
                value={maxTokensRaw}
                disabled={maxTokens === -1}
                onChange={(e) => setMaxTokensRaw(e.target.value)}
                onBlur={(e) => {
                  const v = parseInt(e.target.value, 10);
                  if (!isNaN(v) && v >= 100) {
                    setMaxTokens(v);
                    setMaxTokensRaw(String(v));
                  } else {
                    setMaxTokensRaw(String(maxTokens));
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
                }}
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-pink-500 focus:border-pink-500 text-sm disabled:bg-gray-100 disabled:text-gray-400"
              />
              <button
                type="button"
                onClick={() => {
                  if (maxTokens === -1) {
                    setMaxTokens(4000);
                    setMaxTokensRaw('4000');
                  } else {
                    setMaxTokens(-1);
                    setMaxTokensRaw('-1');
                  }
                }}
                title={maxTokens === -1 ? 'Switch to limited' : 'Set unlimited (recommended for thinking models)'}
                className={`flex items-center gap-1.5 px-3 py-2 rounded-lg border text-sm font-medium transition-colors ${
                  maxTokens === -1
                    ? 'bg-pink-600 text-white border-pink-600 hover:bg-pink-700'
                    : 'bg-white text-gray-600 border-gray-300 hover:bg-gray-50'
                }`}
              >
                <Infinity className="w-4 h-4" />
                {maxTokens === -1 ? 'Unlimited' : 'Set unlimited'}
              </button>
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Unlimited is recommended for thinking models (Qwen3, DeepSeek-R1).
            </p>
          </div>
        </div>
      </div>

{/* Auto-Generation Settings */}
      <div className="bg-white rounded-lg shadow p-6 mb-6">
        <div className="flex items-center gap-2 mb-4">
          <CalendarClock className="w-5 h-5 text-pink-600" />
          <h2 className="text-base font-semibold text-gray-900">Auto-Generation Settings</h2>
        </div>
        
        {/* Toggle */}
        <div className="mb-6">
          <label className="flex items-center gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={autoGenEnabled}
              onChange={(e) => setAutoGenEnabled(e.target.checked)}
              className="w-5 h-5 text-pink-600 border-gray-300 rounded focus:ring-pink-500"
            />
            <div>
              <p className="text-sm font-medium text-gray-900">Enable Weekly Auto-Generation</p>
              <p className="text-xs text-gray-500">Generate meal plans every Sunday at 7:00 AM UTC (~1-2 AM CST)</p>
            </div>
          </label>
        </div>
        
        {/* Settings - disabled when toggle is off */}
        <div className={`space-y-5 transition-opacity ${autoGenEnabled ? 'opacity-100' : 'opacity-40 pointer-events-none'}`}>
          {/* Leftovers slider */}
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Cpu className="w-4 h-4 text-pink-600" />
              <label className="text-sm font-medium text-gray-700">
                Leftovers Count <span className="text-gray-400 font-normal">({autoGenLeftoversCount})</span>
              </label>
            </div>
            <input
              type="range"
              min="0"
              max="7"
              step="1"
              value={autoGenLeftoversCount}
              onChange={(e) => setAutoGenLeftoversCount(parseInt(e.target.value, 10))}
              className="w-full accent-pink-500"
            />
            <div className="flex justify-between text-xs text-gray-400 mt-1">
              <span>None (0)</span>
              <span>All Days (7)</span>
            </div>
          </div>
          
          {/* Favorites slider */}
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Star className="w-4 h-4 text-pink-600" />
              <label className="text-sm font-medium text-gray-700">
                Favorites Count <span className="text-gray-400 font-normal">({autoGenFavoritesCount})</span>
              </label>
            </div>
            <input
              type="range"
              min="0"
              max="7"
              step="1"
              value={autoGenFavoritesCount}
              onChange={(e) => setAutoGenFavoritesCount(parseInt(e.target.value, 10))}
              className="w-full accent-pink-500"
            />
            <div className="flex justify-between text-xs text-gray-400 mt-1">
              <span>None (0)</span>
              <span>All Days (7)</span>
            </div>
          </div>
          
          {/* Auto-approve checkbox */}
          <div>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={autoGenAutoApprove}
                onChange={(e) => setAutoGenAutoApprove(e.target.checked)}
                className="w-4 h-4 text-pink-600 border-gray-300 rounded focus:ring-pink-500"
              />
              <span className="text-sm text-gray-700">
                Auto-approve generated meals (use last-used settings)
              </span>
            </label>
            <p className="text-xs text-gray-500 mt-1">
              When enabled, meals are automatically approved and added to your plan without review.
            </p>
          </div>
        </div>
      </div>

       {/* Test result */}
      {testStatus && (
        <div className={`mb-4 p-4 rounded-lg border-l-4 flex items-start gap-2 ${
          testStatus.healthy
            ? 'bg-green-50 border-green-500'
            : 'bg-red-50 border-red-500'
        }`}>
          {testStatus.healthy
            ? <CheckCircle className="w-5 h-5 text-green-600 mt-0.5 shrink-0" />
            : <XCircle className="w-5 h-5 text-red-500 mt-0.5 shrink-0" />}
          <p className={`text-sm ${testStatus.healthy ? 'text-green-800' : 'text-red-700'}`}>
            {testStatus.message}
          </p>
        </div>
      )}

      {/* Save status */}
      {saveStatus === 'success' && (
        <div className="mb-4 p-4 bg-green-50 border-l-4 border-green-500 rounded flex items-center gap-2">
          <CheckCircle className="w-5 h-5 text-green-600 shrink-0" />
          <p className="text-sm text-green-800">Configuration saved successfully.</p>
        </div>
      )}

      {/* Action buttons */}
      <div className="flex gap-3">
        <Button onClick={handleSave} isLoading={saving} disabled={saving || testing}>
          Save Configuration
        </Button>
        <Button
          variant="outline"
          onClick={handleTest}
          isLoading={testing}
          disabled={saving || testing}
        >
          Test Connection
        </Button>
      </div>
    </div>
  );
}

export default AISettingsPage;
