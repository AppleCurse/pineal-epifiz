import { epistemicBadgeLabel } from './epistemic';

export const PILLAR_TITLES_TR: Record<string, string> = {
  follower: 'Takipçi Kalitesi',
  timing: 'Zamanlama Düzeni',
  depth: 'İçerik Derinliği',
  visual: 'Görsel Tutarlılık',
  shadow: 'Gölge & Koordinasyon',
  osint: 'Açık Kaynak (OSINT)',
  resonance: 'Uyum & Rezonans',
};

export function formatWindowRange(startRaw: unknown, endRaw: unknown): string {
  const s = typeof startRaw === 'string' && startRaw.length >= 10 ? startRaw.slice(0, 10) : '';
  const e = typeof endRaw === 'string' && endRaw.length >= 10 ? endRaw.slice(0, 10) : '';
  if (s && e) return `${s} → ${e}`;
  return s || e || 'Belirtilmedi';
}

export function channelPlainName(raw: string): string {
  const key = String(raw || '').toLowerCase();
  if (key.includes('ig') || key.includes('instagram')) return 'Instagram açık profil verisi';
  if (key === 'x' || key.includes('twitter') || key.includes('twscrape')) return 'X (Twitter) açık gönderileri';
  if (key.includes('maigret') || key.includes('handle_probe') || key.includes('socid')) return 'Diğer platformlardaki kullanıcı adı izi';
  if (key.includes('holehe')) return 'E-posta üyelik kontrolü';
  if (key.includes('phone')) return 'Telefon numarası kontrolü';
  if (key.includes('searxng') || key.includes('web') || key.includes('agent_reach')) return 'Açık internet araması';
  if (key.includes('media') || key.includes('visual')) return 'Görsel ve medya incelemesi';
  return String(raw || 'Kaynak').replace(/[._-]+/g, ' ');
}

export function channelReasonPlain(reason: unknown): string {
  const r = String(reason || '').toLowerCase();
  if (!r) return 'çalıştırılmadı';
  if (r.includes('no_session_pool') || r.includes('session')) return 'canlı platform oturumu tanımlı değil';
  if (r.includes('vault')) return 'yetki kasası kilitli';
  if (r.includes('consent')) return 'açık rıza onayı eksik';
  if (r.includes('gate') || r.includes('policy')) return 'varsayılan güvenlik ayarında kapalı';
  if (r.includes('dependency') || r.includes('not_configured') || r.includes('no_engine')) return 'ek araç kurulumu yapılmamış';
  if (r.includes('timeout')) return 'kaynak zamanında yanıt vermedi';
  if (r.includes('rate')) return 'sorgu sınırı doldu';
  return String(reason).replace(/[._-]+/g, ' ');
}

export function taskStatePlain(rawStatus: unknown, processing: boolean): string {
  if (processing) return 'İnceleme Devam Ediyor';
  const s = String(rawStatus || '').toLowerCase();
  if (s === 'completed') return 'İnceleme Tamamlandı';
  if (s === 'running' || s === 'initialized') return 'İnceleme Devam Ediyor';
  if (s === 'halted_evidence') return 'Kanıt Yetersizliğinden Durduruldu';
  if (s === 'halted_frequency') return 'Uyum Eşiği Altında Olduğu İçin Durduruldu';
  if (s.startsWith('halted') || s === 'failed') return 'Veri veya Güvenlik Engeliyle Durduruldu';
  return 'Özet Görünümü';
}

export function buildDecisionView(params: {
  taskStatus: any;
  isProcessing: boolean;
  targetUrl: string;
  PILLARS: any[];
  getPillarHasData: (id: string) => boolean;
  pillarSummaries: Record<string, any>;
  channelStatusList: any[];
  canonicalItems: any[];
  evidenceChain: any[];
  timingForensics: any;
  osintFootprint: any;
  depthReport: any;
  followerAudit: any;
  visualEvidence: any;
  resonanceCalc: any;
  lifeRupture: any;
}) {
  const {
    taskStatus,
    isProcessing,
    targetUrl,
    PILLARS,
    getPillarHasData,
    pillarSummaries,
    channelStatusList,
    canonicalItems,
    evidenceChain,
    timingForensics,
    osintFootprint,
    depthReport,
    followerAudit,
    visualEvidence,
    resonanceCalc,
    lifeRupture,
  } = params;

  const tp = taskStatus?.target_profile || {};
  const rawTarget = tp.username
    ? '@' + String(tp.username).replace(/^@/, '')
    : tp.url || targetUrl.trim() || 'İncelenen hedef';

  const measuredPillarNames: string[] = [];
  const missingPillarNames: string[] = [];
  for (const p of PILLARS) {
    const has = getPillarHasData(p.id) || Boolean(pillarSummaries[p.id]?.hasData);
    const label = PILLAR_TITLES_TR[p.id] || p.tr;
    if (has) measuredPillarNames.push(label);
    else missingPillarNames.push(label);
  }

  const okChannels = channelStatusList.filter((c: any) => c?.status === 'ok');
  const skippedOrFailedChannels = channelStatusList.filter((c: any) => c && c.status !== 'ok');

  const directObservations: string[] = [];
  if (typeof tp.posts_count === 'number' || Array.isArray(tp.posts)) {
    const pCount = typeof tp.posts_count === 'number' ? tp.posts_count : tp.posts.length;
    directObservations.push(`[GÖZLEM] Açık profilde ${pCount} gönderi kaydı okundu.`);
  }
  if (typeof tp.followers_count === 'number') {
    directObservations.push(`[GÖZLEM] Açık profilde ${tp.followers_count} takipçi bilgisi görüldü.`);
  }
  if (typeof tp.bio === 'string' && tp.bio.trim()) {
    directObservations.push(`[GÖZLEM] Biyografi metni doğrudan kaynaktan okundu.`);
  }
  if (timingForensics?.timezone_inferred || timingForensics?.hour_distribution) {
    directObservations.push(
      `[ÖLÇÜM] Paylaşım saatlerinin dağılımı hesaplandı${timingForensics.timezone_inferred ? ` (${timingForensics.timezone_inferred})` : ''}.`,
    );
  }
  if (Array.isArray(osintFootprint?.usernames) && osintFootprint.usernames.length > 0) {
    directObservations.push(`[GÖZLEM] Açık kaynaklarda ${osintFootprint.usernames.length} aday kullanıcı adı izi bulundu.`);
  }
  for (const c of okChannels.slice(0, 3)) {
    directObservations.push(`[GÖZLEM] ${channelPlainName(c.channel)} kaynağı çalıştı ve veri döndürdü.`);
  }

  const unsourcedClaims: string[] = [];
  for (const item of canonicalItems) {
    const badge = epistemicBadgeLabel(item);
    if ((badge === 'GÖZLEM' || badge === 'ÖLÇÜM') && directObservations.length < 6) {
      directObservations.push(`[${badge}] ${item.content}`);
    } else if (badge === 'KAYNAKSIZ' && typeof item.content === 'string' && unsourcedClaims.length < 3) {
      unsourcedClaims.push(`[${badge}] ${item.content} — kaynak referansı yok, gözlem sayılmadı.`);
    }
  }
  for (const ev of evidenceChain) {
    const badge = epistemicBadgeLabel(ev);
    if (typeof ev?.summary !== 'string') continue;
    if ((badge === 'GÖZLEM' || badge === 'ÖLÇÜM') && directObservations.length < 6) {
      directObservations.push(`[${badge}] ${ev.summary}`);
    } else if (badge === 'KAYNAKSIZ' && unsourcedClaims.length < 3) {
      unsourcedClaims.push(`[${badge}] ${ev.summary} — kaynak referansı yok, gözlem sayılmadı.`);
    }
  }

  const interpretations: string[] = [];
  if (typeof depthReport?.essence_one_liner === 'string' && depthReport.essence_one_liner.trim()) {
    interpretations.push(depthReport.essence_one_liner.trim());
  }
  const semInf = Array.isArray(taskStatus?.semantic_inferences) ? taskStatus.semantic_inferences : [];
  for (const inf of semInf.slice(0, 3)) {
    const txt = typeof inf === 'string' ? inf : inf?.core || inf?.summary;
    if (typeof txt === 'string' && txt.trim()) interpretations.push(txt.trim());
  }
  for (const item of canonicalItems) {
    if ((item.epistemic_type === 'inference' || epistemicBadgeLabel(item) === 'YORUM') && interpretations.length < 5) {
      interpretations.push(item.content);
    }
  }
  if (followerAudit?.authenticity_score !== undefined) {
    interpretations.push(`Takipçi yapısı ön göstergesi: %${followerAudit.authenticity_score} doğallık tahmini.`);
  }
  if (visualEvidence?.aesthetic_signature) {
    interpretations.push(`Görsel üslup yorumu: ${visualEvidence.aesthetic_signature}.`);
  }
  if (resonanceCalc && (resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score) !== undefined) {
    interpretations.push(
      `İki profil arası tahmini uyum göstergesi: %${resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score}.`,
    );
  }

  const evidenceGaps: string[] = [];
  if (typeof taskStatus?.halted_reason === 'string' && taskStatus.halted_reason.trim()) {
    evidenceGaps.push(`İnceleme durdurma nedeni: ${taskStatus.halted_reason.trim()}`);
  }
  evidenceGaps.push(...unsourcedClaims);
  for (const c of skippedOrFailedChannels.slice(0, 4)) {
    evidenceGaps.push(
      `${channelPlainName(c.channel)} çalışmadı (${channelReasonPlain(c.reason)}) — bu durum hedefte iz olmadığı anlamına gelmez.`,
    );
  }
  const stillUnknown = Array.isArray(taskStatus?.investigation?.still_unknown)
    ? taskStatus.investigation.still_unknown
    : [];
  for (const q of stillUnknown.slice(0, 3)) {
    const qTxt = typeof q === 'string' ? q : q?.question || q?.title || q?.reason;
    if (typeof qTxt === 'string' && qTxt.trim()) evidenceGaps.push(`Yanıtlanamayan soru: ${qTxt.trim()}`);
  }
  const ruptureUnknowns = Array.isArray(lifeRupture?.unknowns) ? lifeRupture.unknowns : [];
  for (const u of ruptureUnknowns.slice(0, 2)) {
    if (typeof u === 'string' && u.trim()) evidenceGaps.push(`Geçmiş karşılaştırma eksiği: ${u.trim()}`);
  }
  if (lifeRupture?.status === 'INSUFFICIENT_EVIDENCE') {
    evidenceGaps.push('Zaman içindeki değişimi doğrulamak için yeterli geçmiş gözlem bulunmuyor.');
  }
  for (const item of canonicalItems) {
    if (item.epistemic_type === 'absence' && evidenceGaps.length < 6) {
      evidenceGaps.push(item.content);
    }
  }
  if (missingPillarNames.length > 0 && missingPillarNames.length < PILLARS.length) {
    evidenceGaps.push(`Henüz ölçüm alınamayan alanlar: ${missingPillarNames.join(', ')}.`);
  } else if (missingPillarNames.length === PILLARS.length) {
    evidenceGaps.push('7 inceleme alanının hiçbirinde henüz doğrulanmış ölçüm oluşmadı.');
  }

  const rawState = String(taskStatus?.status || '').toLowerCase();
  const isHalted = rawState.startsWith('halted') || rawState === 'failed';
  const isRunning = isProcessing || rawState === 'running' || rawState === 'initialized';

  let readinessTone: 'ok' | 'warn' | 'muted' = 'warn';
  let readinessTitle = 'Sınırlı Kanıtla Ön Değerlendirme Yapılabilir';
  let readinessAdvice =
    'Doğrudan gözlemlere dayanarak ön hazırlık yapabilirsiniz; ancak eksik kalan kaynakları doğrulamadan kesin karar vermeyin.';

  if (isRunning) {
    readinessTone = 'muted';
    readinessTitle = 'İnceleme Sürüyor — Tamamlanmasını Bekleyin';
    readinessAdvice = 'Veriler toplanırken özet güncellenir; nihai adımı inceleme bittiğinde belirleyin.';
  } else if (isHalted || (directObservations.length === 0 && measuredPillarNames.length === 0)) {
    readinessTone = 'warn';
    readinessTitle = 'Eldeki Kanıt Kesin Karar İçin Yetersiz';
    readinessAdvice =
      'Sistem yeterli kanıt bulamadığında hüküm kurmaz. Yorumlara dayanarak adım atmayın; önce eksik kalan açık kaynak izlerini tamamlayın.';
  } else if (evidenceGaps.length === 0 && directObservations.length >= 2) {
    readinessTone = 'ok';
    readinessTitle = 'Doğrulanmış Bulgular Üzerinden Adım Atılabilir';
    readinessAdvice = 'Gözlemler birden fazla kaynaktan teyit edildi; özeti raporlayabilir veya iletişim hazırlığına geçebilirsiniz.';
  }

  return {
    rawTarget,
    stateLabel: taskStatePlain(taskStatus?.status, isProcessing),
    measuredPillarNames,
    missingPillarNames,
    okChannelCount: okChannels.length,
    directObservations,
    interpretations,
    evidenceGaps,
    readinessTone,
    readinessTitle,
    readinessAdvice,
  };
}
