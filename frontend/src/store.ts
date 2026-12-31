import { writable, get } from 'svelte/store';

// API adresi tek yerden yönetilir:
//  - Üretimde (FastAPI aynı origin'de servis eder): window.location.origin kullanılır.
//  - Geliştirmede (vite:5173 -> backend:8000): frontend/.env içinde VITE_API_BASE=http://127.0.0.1:8000 tanımlanır.
const envBase = (import.meta.env && (import.meta.env as any).VITE_API_BASE) as string | undefined;
const origin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000';

export const API_BASE = (envBase && envBase.trim()) || origin;
export const WS_BASE = API_BASE.replace(/^http/, 'ws');

// Erişim anahtarı yalnız bu sayfanın belleğinde tutulur; yeniden yükleme veya
// sekme kapatılınca tekrar girilmelidir. Eski sürümün kalıcı kaydını sileriz;
// onu otomatik geri yüklemek güvensiz saklama davranışını sürdürürdü.
const TOKEN_STORAGE_KEY = 'pineal_api_token';
try {
  if (typeof localStorage !== 'undefined') localStorage.removeItem(TOKEN_STORAGE_KEY);
} catch {
  // Depolama erişimi engelliyse anahtar yine de hiçbir depolamaya yazılmaz.
}

export const apiToken = writable<string>('');

export function currentApiToken(): string {
  return get(apiToken).trim();
}

export function setApiToken(value: string): void {
  apiToken.set((value || '').trim());
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  const token = currentApiToken();
  if (token) headers.set('X-API-Key', token);
  return fetch(`${API_BASE}${path}`, { ...init, headers });
}

// 401/403 yanıtını ağ hatasından ayırır; arayüzün dürüst mesaj basması için tek yardımcı.
export function isAuthFailure(res: Response): boolean {
  return res.status === 401 || res.status === 403;
}

/** Format FastAPI/backend JSON error payloads safely without `[object Object]`. */
export function formatApiError(data: any, fallback: string): string {
  const errMsg = data?.error?.message;
  if (typeof errMsg === 'string' && errMsg.trim()) return errMsg.trim();

  const detail = data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail) && detail.length > 0) {
    const formatted = detail
      .map((entry: any) => {
        if (typeof entry === 'string') return entry.trim();
        if (entry && typeof entry === 'object') {
          const loc = Array.isArray(entry.loc)
            ? entry.loc.filter((part: any) => part !== 'body').join('.')
            : '';
          const msg = typeof entry.msg === 'string' ? entry.msg.trim() : '';
          if (loc && msg) return `${loc}: ${msg}`;
          if (msg) return msg;
          try {
            return JSON.stringify(entry);
          } catch {
            return '';
          }
        }
        return String(entry ?? '');
      })
      .filter(Boolean);
    if (formatted.length > 0) return formatted.join(' · ');
  }
  if (detail && typeof detail === 'object') {
    if (typeof detail.message === 'string' && detail.message.trim()) return detail.message.trim();
    try {
      return JSON.stringify(detail);
    } catch {
      /* fallback below */
    }
  }

  const msg = data?.message;
  if (typeof msg === 'string' && msg.trim()) return msg.trim();
  return fallback;
}

export function wsUrl(clientId: string): string {
  // Secrets never enter URLs or proxy/access logs. The socket authenticates
  // with its first message instead.
  return `${WS_BASE}/ws/${clientId}`;
}

// Benzersiz bir istemci kimliği (session/tarayıcı boyunca sabit kalır)
function randomClientSuffix(): string {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
      const bytes = new Uint8Array(8);
      crypto.getRandomValues(bytes);
      return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    }
  } catch {
    /* fallback below */
  }
  return Date.now().toString(16);
}

function getOrCreateClientId(): string {
  try {
    if (typeof localStorage !== 'undefined') {
      let stored = localStorage.getItem('pineal_client_id');
      if (!stored) {
        stored = `client_${randomClientSuffix()}`;
        localStorage.setItem('pineal_client_id', stored);
      }
      return stored;
    }
  } catch (_e) {}
  return `client_${randomClientSuffix()}`;
}
export const clientId = writable(getOrCreateClientId());

// Global state
export const logs = writable<Array<{ts: string, level: string, msg: string}>>([]);
export const taskStatus = writable<any>(null);

/** Never carry task runs into a different or unidentified WS task frame. */
export function mergeTaskSnapshot(previous: any, incoming: any): any {
  if (typeof incoming?.task_id !== 'string' || !incoming.task_id.trim()) return previous;
  const base = previous?.task_id === incoming.task_id ? previous : {};
  return { ...base, task_phase: 'unknown', task_outcome: 'unknown', decision_state: 'unknown', ...incoming, runs: incoming.runs || {} };
}
export const isProcessing = writable(false);
export const telemetryEvents = writable<any[]>([]);
export const agentStatuses = writable<Record<string, { status: string; updatedAt: number; metadata?: any }>>({});
// [RÖNTGEN 2026-09-23] Ajan durumlarının GERÇEK kaynağı (backend beyanı):
//   'redis_bus'  -> Redis Pub/Sub canlı
//   'fallback'   -> Redis yok, süreç-içi bellek
//   'error'      -> tracker okunamadı
//   'unreachable'-> API'ye hiç ulaşılamadı
//   'none'       -> henüz hiçbir yanıt yok
// UI bu etiketi basar; "REDIS PUB/SUB" yazısı artık varsayılan SÜS değil.
export const agentStatusSource = writable<'redis_bus' | 'in_memory' | 'fallback' | 'error' | 'unreachable' | 'none'>('none');
export const vaultLocked = writable<boolean>(true);
// [FAZ C · C2/C3] KONUŞMA DURUMU: tek kaynak backend'dir (WS "speech" çerçevesi).
// 'idle' -> suskun · 'speaking' -> konuşuyor · 'denied' -> motor yok/reddedildi.
export const speechState = writable<
  'idle' | 'speaking' | 'listening' | 'interrupted' | 'denied'
>('idle');
export const lastSpeech = writable<any>(null);
// Sesli yanıt ana şalteri (kullanıcı kapatabilir; varsayılan açık).
function _initialVoice(): boolean {
  try {
    if (typeof localStorage !== 'undefined') {
      const stored = localStorage.getItem('pineal_voice_enabled');
      if (stored !== null) return stored === '1';
    }
  } catch (_e) {}
  return true;
}
export const voiceEnabled = writable<boolean>(_initialVoice());
if (typeof localStorage !== 'undefined') {
  voiceEnabled.subscribe((v) => {
    try { localStorage.setItem('pineal_voice_enabled', v ? '1' : '0'); } catch (_e) {}
  });
}
// [P6 · CANLI PANEL] Üçüncü görünüm: 'control' → LiveControlPanel (canlı
// kontrol paneli). 'warroom' | 'cockpit' | 'control'.
export type ViewMode = 'observatory' | 'atlas' | 'warroom' | 'cockpit' | 'control' | 'spiderfoot';
export const activeViewMode = writable<ViewMode>('cockpit');
export const inspectedAgentId = writable<string | null>(null);
export const activeTargetUrl = writable<string>('');
export const missionElapsed = writable<number>(0);

// Scraper vb. state'ler
export const scrapedUsername = writable('');
export const scrapedBio = writable('');
export const scrapedPosts = writable<string[]>([]);
export const isScraping = writable(false);
export const autoTriggerLLM = writable(false);

// ==========================================
// ANALOG KONSOL KONTROLLERİ (POWER · SIGINT)
// ==========================================
export const armEngaged = writable<boolean>(false);
export const sigintEngaged = writable<boolean>(false);
export const recordEngaged = writable<boolean>(true);
export const keyUnlocked = writable<boolean>(false);
// POWER: uplink (WebSocket) ana şalteri. Kapalıysa soket kapatılır ve
// otomatik yeniden bağlanma durur (App.svelte abonesi yönetir).
export const powerEngaged = writable<boolean>(true);


// ── [B0 · DESTEK AKIŞI] Kokpitte açık destek talepleri ─────────────────────
// Kaynak: kalıcı checkpoint (`GET /api/tasks/{id}/support`). WS kopup
// yeniden bağlandığında `refreshSupport` bunu REST'ten GERİ YÜKLER — açık
// talepler bağlantı kopmasıyla kaybolmaz. Hassas alan (input/anahtar/çerez)
// sunucu zaten döndürmez; burada da tutulmaz.
export const supportRequests = writable<Array<any>>([]);
export const supportTaskId = writable<string | null>(null);

export async function refreshSupport(taskId: string | null | undefined): Promise<void> {
  if (!taskId) return;
  try {
    const res = await apiFetch(`/api/tasks/${encodeURIComponent(taskId)}/support`);
    if (!res.ok) {
      // 403/404 dürüst: panel boşalır, eski veri bayat gösterilmez.
      supportRequests.set([]);
      return;
    }
    const data = await res.json();
    supportTaskId.set(data.task_id || taskId);
    supportRequests.set(Array.isArray(data.support_requests) ? data.support_requests : []);
  } catch {
    supportRequests.set([]);
  }
}
