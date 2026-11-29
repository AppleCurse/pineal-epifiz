import { get } from 'svelte/store';
import { apiFetch, clientId, formatApiError, taskStatus } from '../store';

export interface ActiveDossierFinding {
  sourceLabel: string;
  evidenceType: string;
  summary: string;
  epistemicType?: 'observation' | 'inference';
}

/**
 * Yan odalarda (Çapraz Tarama, Medya & Ses, Jüri) üretilen bulguyu
 * hem sunucu tarafındaki operatör odasına (/api/commander/inject) kaydeder
 * hem de Ana Ekrandaki aktif Karar Özeti'ne ($taskStatus.evidence_chain) ekler.
 */
export async function attachFindingToActiveTask(
  finding: ActiveDossierFinding
): Promise<{ ok: boolean; message: string }> {
  const value = (finding.summary || '').trim();
  if (!value) {
    return { ok: false, message: 'Eklenecek bulgu özeti boş.' };
  }

  const cid = get(clientId) || 'default';
  try {
    const res = await apiFetch('/api/commander/inject', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        client_id: cid,
        evidence_type: finding.evidenceType || 'cross_room_note',
        value: value.slice(0, 1800),
        target_agent: 'all',
        note: finding.sourceLabel,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return {
        ok: false,
        message: formatApiError(data, `Aktif incelemeye eklenemedi (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, message: 'Sunucuyla bağlantı kurulamadı.' };
  }

  const nowIso = new Date().toISOString();
  const entry = {
    agent: finding.sourceLabel,
    epistemic_type: finding.epistemicType || 'observation',
    content: `[${finding.sourceLabel}] ${value}`,
    summary: `[${finding.sourceLabel}] ${value}`,
    timestamp: nowIso,
  };

  taskStatus.update((prev: any) => {
    const base = prev && typeof prev === 'object' ? prev : { task_id: 'aktif_dosya', status: 'active' };
    const prevChain = Array.isArray(base.evidence_chain) ? base.evidence_chain : [];
    return {
      ...base,
      evidence_chain: [...prevChain, entry],
    };
  });

  return { ok: true, message: 'Bulgu aktif incelemeye ve Karar Özetine eklendi.' };
}
