// ============================================================
// EPİSTEMİK SINIFLANDIRICI — Tek Kaynak (Single Source of Truth)
//
// İlke: 'GÖZLEM' varsayılan DEĞİLDİR. GÖZLEM yalnızca
// `epistemic_type === 'observation'` VE en az bir kaynak referansı
// (`provenance_refs` / `source_urls` / `evidence_ids`) varsa verilir.
// Kaynaksız observation 'KAYNAKSIZ' rozeti alır; eksik kanıt sütununda kalır.
// ============================================================

export const COMPUTED_ENGINE_TOKENS = [
  'spectrum',
  'frequency',
  'seismos',
  'void',
  'strata',
  'gravity',
  'pulse',
  'key',
  'timing',
  'media',
  'resonance_calc',
  'life_rupture',
  'deterministic_core',
];

export type EpistemicBadge = 'GÖZLEM' | 'ÖLÇÜM' | 'YORUM' | 'EKSİK' | 'KAYIT' | 'KAYNAKSIZ';

export function hasSourceRefs(item: any): boolean {
  const lists = [
    item?.provenance_refs,
    item?.provenance?.refs,
    item?.source_urls,
    item?.evidence_ids,
  ];
  return lists.some(
    (refs) =>
      Array.isArray(refs) &&
      refs.some((ref: unknown) => typeof ref === 'string' && ref.trim() !== '')
  );
}

export function epistemicBadgeLabel(item: any): EpistemicBadge {
  const ep = String(item?.epistemic_type || item?.evidence_type || '').toLowerCase();
  const src = String(
    item?.provenance?.engine || item?.source_engine || item?.agent || ''
  ).toLowerCase();

  if (ep === 'absence') return 'EKSİK';
  if (ep === 'inference' || ep === 'hypothesis' || ep === 'agent_output') return 'YORUM';
  if (COMPUTED_ENGINE_TOKENS.some((tok) => src.includes(tok))) return 'ÖLÇÜM';

  const unreferenced =
    item?.scope?.item_provenance === 'not_provided_by_agent_output' ||
    item?.scope?.unreferenced_agent_assertion === true;

  if (ep === 'observation') {
    if (unreferenced) return 'YORUM';
    return hasSourceRefs(item) ? 'GÖZLEM' : 'KAYNAKSIZ';
  }
  if (ep === 'canonical_evidence' || ep === 'verification' || ep === 'gate_decision') {
    return 'KAYIT';
  }
  return 'YORUM';
}

export function lifeRuptureStatusLabel(rawStatus: string | undefined): string {
  switch ((rawStatus || '').toUpperCase()) {
    case 'CONFIRMED_CLUSTER':
    case 'RUPTURE_CONFIRMED':
      return 'Doğrulanmış Değişim Kümesi';
    case 'CANDIDATE_CLUSTER':
    case 'RUPTURE_CANDIDATE':
      return 'Aday Değişim Kümesi';
    case 'RUPTURE_CONFOUNDED_BY_MEDIUM_CHANGE':
    case 'CONFOUNDED':
      return 'Mecra / Üretim Biçimi Değişimiyle Karışık';
    case 'NO_CLUSTER':
    case 'NO_RUPTURE':
      return 'Belirgin Kırılma Kümesi Yok';
    case 'INSUFFICIENT_EVIDENCE':
    case 'INSUFFICIENT_DATA':
    case 'INSUFFICIENT_BASELINE':
      return 'Yeterli Geçmiş Gözlem Yok';
    case 'UNAVAILABLE':
      return 'Ölçülemedi';
    default:
      return rawStatus || 'Değerlendiriliyor';
  }
}
