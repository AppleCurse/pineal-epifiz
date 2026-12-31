import { writable, get } from 'svelte/store';
import { apiFetch, clientId, vaultLocked, agentStatuses } from '../store';

// ============================================================
// CANLI SİSTEM TELEMETRİSİ — göstergelerin DÜRÜST veri kaynağı.
//
// İlke: ibreler yalnızca gerçekten ölçülen değerleri gösterir.
// Backend'e ulaşılamazsa ok=false olur, ibreler park konumuna
// çekilir ve okuma "—" basar. ASLA sentetik/uydurma değer yok.
// ============================================================

export type UplinkState = 'ONLINE' | 'OFFLINE';
export const uplinkState = writable<UplinkState>('OFFLINE');
export const rawTelemetry = writable<any>(null);

// [P0 · DOĞRULAMA 2026-11-23] Sunucu "token gerekli" mi diyor, yoksa gerçekten
// ulaşılamıyor mu? Eskiden ikisi de aynı `catch` bloğuna düşüyordu; sonuç:
// token'sız ziyaretçi "KASA DURUMU BİLİNMİYOR" görüyordu — oysa kasa hakkında
// hiçbir şey bilinmiyordu, durum "erişim yok" idi. Bu store ikisini ayırır.
export const apiAuthRequired = writable(false);

export interface HealthSnapshot {
  ok: boolean;
  status: string; // ready | degraded | failed | unreachable
  ready: number;
  total: number;
  integrityPct: number; // 0..100
  latencyMs: number | null; // son /health ping süresi
  updatedAt: number;
}

export const health = writable<HealthSnapshot>({
  ok: false,
  status: 'unknown',
  ready: 0,
  total: 0,
  integrityPct: 0,
  latencyMs: null,
  updatedAt: 0,
});

export interface SysTelemetry {
  ok: boolean;
  gateway: boolean; // LLM geçidi canlı mı
  scraper: boolean; // kazıyıcı yeteneği
  browser: boolean; // chromium kurulu mu
  vault: boolean; // kasada çerez/anahtar var mı
  instagramSession: boolean; // canlı IG oturumu mühürlü mü
  spendUsd: number;
  spendCapUsd: number;
  activeReservations: number;
  taskRuns: number;
  // [P0 · DENETİM 2026-10-16] X sensörü + sebebi. "Kapalı" demek yetmez;
  // NEDEN kapalı olduğu da bilinir.
  xSensorReady: boolean;
  xSensorReason: string | null;
}

export const sysTelemetry = writable<SysTelemetry>({
  ok: false,
  gateway: false,
  scraper: false,
  browser: false,
  vault: false,
  instagramSession: false,
  spendUsd: 0,
  spendCapUsd: 0,
  activeReservations: 0,
  taskRuns: 0,
  xSensorReady: false,
  xSensorReason: null,
});

// THROTTLE düğmesi: ping aralığı (saniye) detentleri.
export const THROTTLE_DETENTS = [5, 10, 30];
export const throttleIdx = writable(1); // varsayılan 10 sn

// MIXTURE düğmesi: Aspasia TTS konuşma hızı detentleri.
export const TTS_DETENTS = [0.8, 1.0, 1.25];
export const ttsRate = writable(1.0);

let timer: ReturnType<typeof setInterval> | null = null;
let lastTick = 0;
let ticking = false;

async function pollOnce() {
  if (ticking) return;
  ticking = true;
  try {
    // 1) /api/health/detail — bütünlük + gecikme ölçümü
    //    (2026-11-21: herkese açık /health artık yalnız status taşır;
    //    ayrıntı kimlikli uçtadır, apiFetch token'ı zaten ekler.)
    const t0 = performance.now();
    let healthAuthRequired = false;
    try {
      const res = await apiFetch('/api/health/detail');
      const ms = Math.round(performance.now() - t0);
      if (!res.ok) {
        healthAuthRequired = res.status === 401;
        if (healthAuthRequired) apiAuthRequired.set(true);
        const status = res.status === 401 ? 'auth_required' : res.status === 403 ? 'forbidden' : 'server_error';
        health.update((h) => ({ ...h, ok: false, status, latencyMs: ms, updatedAt: Date.now() }));
      } else {
        const data = await res.json();
        const deps: Array<{ status?: string }> = Array.isArray(data.dependencies) ? data.dependencies : [];
        const ready = deps.filter((d) => d && d.status === 'ready').length;
        const total = deps.length;
        health.set({
          ok: true,
          status: String(data.status || 'unknown'),
          ready,
          total,
          integrityPct: total > 0 ? Math.round((ready / total) * 100) : 0,
          latencyMs: ms,
          updatedAt: Date.now(),
        });
      }
    } catch {
      // Başarısız ping: son iyi değerler korunur ama ok=false → ibreler park eder.
      health.update((h) => ({ ...h, ok: false, status: 'unreachable', latencyMs: null }));
    }

    // 2) /api/telemetry — geçit/kazıyıcı/harcama bayrakları
    try {
      const res = await apiFetch(`/api/telemetry?client_id=${encodeURIComponent(get(clientId) || 'default')}`);
      if (res.status === 401) {
        // 401 = kimlik doğrulaması gerekli; ağ hatası değildir.
        apiAuthRequired.set(true);
        rawTelemetry.set(null);
        sysTelemetry.update((s) => ({ ...s, ok: false }));
        return;
      }
      if (!res.ok) {
        apiAuthRequired.set(healthAuthRequired);
        rawTelemetry.set(null);
        sysTelemetry.update((s) => ({ ...s, ok: false }));
        return;
      }
      apiAuthRequired.set(healthAuthRequired);
      const t = await res.json();
      rawTelemetry.set(t);
      sysTelemetry.set({
        ok: true,
        gateway: !!t.gateway,
        scraper: !!(t.scraper || t.instagram_scraper),
        browser: !!t.browser_installed,
        vault: !!t.vault,
        instagramSession: !!t.instagram_session,
        spendUsd: Number(t.llm_spend_usd || 0),
        spendCapUsd: Number(t.llm_spend_cap_usd || 0),
        activeReservations: Number(t.llm_active_reservations || 0),
        taskRuns: Number((t.task_lifecycle || {}).runs || 0),
        // [P0] X sensörü: hazır mı + NEDEN değil.
        xSensorReady: !!t.x_scraper,
        xSensorReason: t.x_scraper_reason ? String(t.x_scraper_reason) : null,
      });
      if (t.vault_locked !== undefined) {
        vaultLocked.set(!!t.vault_locked);
      }
      if (t.agent_statuses && Object.keys(t.agent_statuses).length > 0) {
        const mapped: Record<string, any> = {};
        for (const [k, v] of Object.entries(t.agent_statuses)) {
          const val: any = v;
          mapped[k] = {
            status: val?.status || 'Wait',
            updatedAt: Date.now(),
            metadata: val?.metadata || {},
          };
        }
        if (Object.keys(mapped).length > 0) {
          agentStatuses.update((s) => ({ ...s, ...mapped }));
        }
      }
    } catch {
      rawTelemetry.set(null);
      sysTelemetry.update((s) => ({ ...s, ok: false }));
    }
  } finally {
    ticking = false;
  }
}

export function startHealthPoll() {
  stopHealthPoll();
  lastTick = 0;
  // 1 sn çözünürlüklü zamanlayıcı; detent değişince aralığı kendisi uyarlar.
  timer = setInterval(() => {
    const intervalMs = THROTTLE_DETENTS[get(throttleIdx)] * 1000;
    if (Date.now() - lastTick >= intervalMs) {
      lastTick = Date.now();
      void pollOnce();
    }
  }, 1000);
  void pollOnce();
}

export function stopHealthPoll() {
  if (timer) clearInterval(timer);
  timer = null;
}
