<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../Icon.svelte';
  import TaskEvidence from '../TaskEvidence.svelte';
  import {
    isProcessing,
    taskStatus,
    agentStatuses,
    agentStatusSource,
    speechState,
    logs,
    vaultLocked,
  } from '../../store';
  import { taskRuns, taskRunLabel, rackAvailability } from '../../lib/taskRunStatus';
  import { channelStatusText } from '../../lib/channelStatus';
  import { activeTab } from '../../lib/theme';

  export let SOVEREIGNS: any[] = [];
  export let FIELD_AGENTS: any[] = [];
  export let PILLARS: any[] = [];

  export let targetUrl: string = '';
  export let isAdultDeclared: boolean = false;
  export let showContextInputs: boolean = false;
  export let contextRituals: string = '';
  export let contextPlaylist: string = '';
  export let contextEnvies: string = '';
  export let userRituals: string = '';
  export let userPlaylist: string = '';
  export let userEnvies: string = '';

  export let phoneConsentGiven: boolean = false;
  export let isProbingPhone: boolean = false;
  export let phoneProbeResult: any = null;

  export let launchNotice: { tone: 'err' | 'warn' | 'ok'; text: string } | null = null;

  // [GENESIS G2] Ham metin yapıştırma modu — URL yoksa doğrudan analiz
  export let manualMode: boolean = false;
  export let manualText: string = '';
  export let manualBio: string = '';
  export let setManualMode: (on: boolean) => void = () => {};
  export let launchManualAnalysis: () => void = () => {};
  export let isManualProcessing: boolean = false;
  export let platformWarning: string | null = null;
  export let legalNotice: any = null;

  export let selectedAgentId: string | null = 'aspasia';
  export let chatMessages: Array<{ ts: string; sender: string; text: string }> = [];
  export let inputMessage: string = '';
  export let isSending: boolean = false;

  export let injectType: string = 'twin_url';
  export let injectValue: string = '';
  export let injectTargetAgent: string = 'all';
  export let injectNote: string = '';
  export let isInjecting: boolean = false;
  export let injectHistory: Array<{ type: string; value: string; target: string; note: string; ts: string }> = [];

  export let overrideFact: string = '';
  export let overrideTag: string = 'operator_note';
  export let overrideBusy: boolean = false;
  export let overrideNotice: string = '';

  export let routingData: any = null;
  export let statusSourceText: string = 'none';
  export let sourceDescriptions: Record<string, string> = {};
  export let jurors: any = null;

  export let isPhoneInput: (val: string) => boolean = () => false;
  export let isCompanyDomainInput: (val: string) => boolean = () => false;
  export let getPillarHasData: (id: string) => boolean = () => false;
  export let pillarSummaries: Record<string, any> = {};
  export let launchAnalysis: () => void = () => {};
  export let probePhoneAction: () => void = () => {};
  export let selectAgent: (id: string) => void = () => {};
  export let formatPresetWithTarget: (p: string) => string = (p) => p;
  export let sendAspasiaMessage: () => void = () => {};
  export let injectCommanderEvidence: () => void = () => {};
  export let submitOperatorOverride: () => void = () => {};
  export let openHistoryModal: (tab: 'tasks' | 'reports') => void = () => {};
  export let openTermsModal: () => void = () => {};
  export let openSettingsModal: () => void = () => {};
  export let routeChain: (id: string) => string = () => '';
  export let routeTier: (id: string) => string = () => '';
  export let routeSource: (id: string) => string = () => '';

  let guideOpen = true;
  let guideStep: 1 | 2 | 3 = 1;
  let logsOpen = false;
  let manualOpen = false;
  let expertPanelsOpen = false;
  let pillarsPreviewOpen = false;

  onMount(() => {
    try {
      if (localStorage.getItem('pineal_guide_dismissed') === '1') {
        guideOpen = false;
      }
    } catch {
      /* sessizce geç */
    }
  });

  function toggleGuide() {
    guideOpen = !guideOpen;
    if (guideOpen) guideStep = 1;
    try {
      localStorage.setItem('pineal_guide_dismissed', guideOpen ? '0' : '1');
    } catch {
      /* sessizce geç */
    }
  }

  function dismissGuide() {
    guideOpen = false;
    try {
      localStorage.setItem('pineal_guide_dismissed', '1');
    } catch {
      /* sessizce geç */
    }
  }

  $: scopedRuns = taskRuns($taskStatus);
  $: liveRunModels = Object.entries(scopedRuns)
    .filter(([, run]) => (run as any)?.model)
    .map(([agent, run]) => ({ agent, model: (run as any).model }));

  $: activeTaskAgentIds = (() => {
    const ids = new Set<string>(Object.keys(scopedRuns));
    for (const a of $taskStatus?.planned_agents || []) if (a) ids.add(String(a));
    for (const a of $taskStatus?.completed_agents || []) if (a) ids.add(String(a));
    if ($taskStatus?.current_agent) ids.add(String($taskStatus.current_agent));
    return Array.from(ids);
  })();

  $: followerAudit = $taskStatus?.follower_audit || null;
  $: timingForensics = $taskStatus?.timing_forensics || null;
  $: depthReport = $taskStatus?.depth_report || null;
  $: visualEvidence = $taskStatus?.visual_evidence || null;
  $: shadowProfile = $taskStatus?.shadow_profile || null;
  $: osintFootprint = $taskStatus?.osint_footprint || null;
  $: resonanceCalc = $taskStatus?.resonance_calc || $taskStatus?.reso || null;
  $: lifeRupture = $taskStatus?.life_rupture || null;
  $: taskChanges = $taskStatus?.changes || null;
  $: evidenceChain = Array.isArray($taskStatus?.evidence_chain) ? $taskStatus.evidence_chain : [];
  $: channelStatusList = Array.isArray($taskStatus?.channel_status) ? $taskStatus.channel_status : [];
  $: hasAnyPillarData = PILLARS.some((p) => getPillarHasData(p.id) || Boolean(pillarSummaries[p.id]?.hasData));
  $: hasActiveOrLoadedTask =
    Boolean($taskStatus?.task_id) || $isProcessing || hasAnyPillarData || evidenceChain.length > 0 || Boolean(lifeRupture);

  $: if ($isProcessing || activeTaskAgentIds.length > 0) {
    expertPanelsOpen = true;
  }

  $: if (hasActiveOrLoadedTask) {
    pillarsPreviewOpen = true;
  }

  function formatWindowRange(startRaw: unknown, endRaw: unknown): string {
    const s = typeof startRaw === 'string' && startRaw.length >= 10 ? startRaw.slice(0, 10) : '';
    const e = typeof endRaw === 'string' && endRaw.length >= 10 ? endRaw.slice(0, 10) : '';
    if (s && e) return `${s} → ${e}`;
    return s || e || 'Belirtilmedi';
  }

  const COMPUTED_ENGINE_TOKENS = [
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
  ];

  // [P0 · EPİSTEMİK KAPI] 'GÖZLEM' varsayılan DEĞİLDİR. GÖZLEM yalnız
  // observation + en az bir kaynak referansı (provenance_refs / source_urls).
  // Kaynaksız ajan iddiası (scope bayrağı) 'YORUM'; bayraksız ama referansı
  // olmayan 'observation' 'KAYNAKSIZ' rozeti alır ve eksik kanıt sütununda görünür.
  type EpistemicBadge = 'GÖZLEM' | 'ÖLÇÜM' | 'YORUM' | 'EKSİK' | 'KAYIT' | 'KAYNAKSIZ';
  function hasSourceRefs(item: any): boolean {
    const lists = [item?.provenance_refs, item?.provenance?.refs, item?.source_urls, item?.evidence_ids];
    return lists.some((refs) => Array.isArray(refs) && refs.some((ref: unknown) => typeof ref === 'string' && ref.trim() !== ''));
  }
  function epistemicBadgeLabel(item: any): EpistemicBadge {
    const ep = String(item?.epistemic_type || item?.evidence_type || '').toLowerCase();
    const src = String(item?.provenance?.engine || item?.source_engine || item?.agent || '').toLowerCase();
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

  $: keyEngineCoverageText = (() => {
    const kr = ($taskStatus as any)?.key_report || ($taskStatus as any)?.wave2?.key || null;
    if (!kr) return '';
    const summaryObj = kr.pillar_summary && typeof kr.pillar_summary === 'object' ? kr.pillar_summary : null;
    if (summaryObj) {
      const vals = Object.values(summaryObj).map((v) => String(v || '').toLowerCase());
      const activeCount = vals.filter((v) => v && !v.includes('insufficient') && !v.includes('yetersiz')).length;
      return `${activeCount}/6 motor ölçüldü`;
    }
    if (typeof kr.confidence === 'number' && Number.isFinite(kr.confidence)) {
      return `${Math.round(kr.confidence * 6)}/6 motor ölçüldü`;
    }
    return '';
  })();

  function lifeRuptureStatusLabel(rawStatus: string | undefined): string {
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

  $: rackSlotSummary = (() => {
    const values = Object.values($agentStatuses || {});
    const labels = values.map((v: any) => rackAvailability(v?.status));
    return {
      total: labels.length,
      active: labels.filter((l) => l === 'ACTIVE').length,
      ready: labels.filter((l) => l === 'READY').length,
    };
  })();

  const PILLAR_TITLES_TR: Record<string, string> = {
    follower: 'Takipçi Kalitesi',
    timing: 'Zamanlama Düzeni',
    depth: 'İçerik Derinliği',
    visual: 'Görsel Tutarlılık',
    shadow: 'Gölge & Koordinasyon',
    osint: 'Açık Kaynak (OSINT)',
    resonance: 'Uyum & Rezonans',
  };

  let rawEvidenceOpen = false;

  function channelPlainName(raw: string): string {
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

  function channelReasonPlain(reason: unknown): string {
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

  function taskStatePlain(rawStatus: unknown, processing: boolean): string {
    if (processing) return 'İnceleme Devam Ediyor';
    const s = String(rawStatus || '').toLowerCase();
    if (s === 'completed') return 'İnceleme Tamamlandı';
    if (s === 'running' || s === 'initialized') return 'İnceleme Devam Ediyor';
    if (s === 'halted_evidence') return 'Kanıt Yetersizliğinden Durduruldu';
    if (s === 'halted_frequency') return 'Uyum Eşiği Altında Olduğu İçin Durduruldu';
    if (s.startsWith('halted') || s === 'failed') return 'Veri veya Güvenlik Engeliyle Durduruldu';
    return 'Özet Görünümü';
  }

  $: canonicalItems = (() => {
    const adapterRows = evidenceChain.filter((row: any) => row?.agent === 'pillar_evidence_adapter');
    const last = adapterRows.length ? adapterRows[adapterRows.length - 1] : null;
    const list = last?.result?.items;
    return Array.isArray(list) ? list.filter((it: any) => it && typeof it.content === 'string') : [];
  })();

  $: decisionView = (() => {
    const tp = $taskStatus?.target_profile || {};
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

    // 1) Doğrudan Gözlemler (Kesin Ölçülenler)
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
    // Kaynaksız "gözlem" beyanları kaybolmaz; 3. sütunda (eksik kanıt) KAYNAKSIZ
    // rozetiyle görünür, ama "Ne biliyoruz?" listesine giremez.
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

    // 2) Olası Yorumlar (Kesin Kanıt Değildir)
    const interpretations: string[] = [];
    if (typeof depthReport?.essence_one_liner === 'string' && depthReport.essence_one_liner.trim()) {
      interpretations.push(depthReport.essence_one_liner.trim());
    }
    const semInf = Array.isArray($taskStatus?.semantic_inferences) ? $taskStatus.semantic_inferences : [];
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

    // 3) Kanıtı Eksik Kalan veya Doğrulanamayan Noktalar
    const evidenceGaps: string[] = [];
    if (typeof $taskStatus?.halted_reason === 'string' && $taskStatus.halted_reason.trim()) {
      evidenceGaps.push(`İnceleme durdurma nedeni: ${$taskStatus.halted_reason.trim()}`);
    }
    evidenceGaps.push(...unsourcedClaims);
    for (const c of skippedOrFailedChannels.slice(0, 4)) {
      evidenceGaps.push(
        `${channelPlainName(c.channel)} çalışmadı (${channelReasonPlain(c.reason)}) — bu durum hedefte iz olmadığı anlamına gelmez.`,
      );
    }
    const stillUnknown = Array.isArray($taskStatus?.investigation?.still_unknown)
      ? $taskStatus.investigation.still_unknown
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

    const rawState = String($taskStatus?.status || '').toLowerCase();
    const isHalted = rawState.startsWith('halted') || rawState === 'failed';
    const isRunning = $isProcessing || rawState === 'running' || rawState === 'initialized';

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
      stateLabel: taskStatePlain($taskStatus?.status, $isProcessing),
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
  })();
</script>

<div class="home-wrap">
  <!-- 1. KARŞILAMA: Bu site ne işe yarar? (ilk açılışta, kapanana kadar) -->
  <section class="card guide-card" aria-label="Karşılama">
    {#if guideOpen}
      <div class="welcome-hero">
        <div class="welcome-crest">
          <Icon name="diamond" size={2.2} />
        </div>
        <h2 class="welcome-title">Pineal Epifiz</h2>
        <p class="welcome-sub">Bir sosyal hesabın görünmeyen katmanlarını ölçen analiz masası.</p>
        <div class="welcome-body">
          <p>
            Burada incelemek istediğiniz kişiyi (profil linki, kullanıcı adı veya telefon)
            ya da elinizdeki ham metni (gönderi, biyografi, yazışma) girersiniz.
            Sistem bu veriyi <strong>7 dalga motoru</strong> ile tarar:
          </p>
          <ul class="welcome-bullets">
            <li><strong>Frekans</strong> — ne sıklıkta, hangi saatlerde paylaşır</li>
            <li><strong>Sismik</strong> — ani sessizlik, patlama, üslup kırılması</li>
            <li><strong>Boşluk</strong> — hiç açılmayan konular, eksik alanlar</li>
            <li><strong>Katman</strong> — geçmişte kalmış temalar, kimlik kayması</li>
            <li><strong>Çekim</strong> — en çok nereye odaklanır (çekirdek tema)</li>
            <li><strong>Nabız</strong> — ritim imzası, geceleri ne yapar</li>
            <li><strong>Sentez</strong> — hepsinin tek cümlelik özeti + yaklaşım önerisi</li>
          </ul>
          <p>
            Sonuçlar <strong>Yaşam Kırılması</strong> filtresinden geçer: hedefte son haftalarda
            büyük bir değişim (iş, ilişki, konum) olmuş mu? Ayrıca <strong>Aspasia</strong>
            tüm sonuçları sizin için sade dille özetler, sorularınızı yanıtlar.
          </p>
          <p class="welcome-note">
            İnceleme yalnızca <em>18 yaşını doldurmuş</em> ve <em>açık rıza</em> beyanıyla başlar.
            {#if $vaultLocked}
              Kasa şu an <strong>kilitli</strong>:
              <button type="button" class="inline-link" on:click={openSettingsModal}>anahtar ekleyin</button>.
            {:else}
              Kasa açık — analiz hazır.
            {/if}
          </p>
        </div>
        <button type="button" class="btn btn-primary welcome-dismiss" on:click={dismissGuide}>
          Anladım, Hedefi Gir
        </button>
      </div>
    {:else}
      <div class="guide-collapsed" on:click={() => guideOpen = true} role="button" tabindex="0">
        <Icon name="help" size={0.9} />
        <span>Bu site ne işe yarar? · detayları aç</span>
      </div>
    {/if}

    {#if legalNotice?.headline}
      <div class="legal-strip">
        <Icon name="shield" size={0.9} />
        <span>{legalNotice.headline}</span>
        <button type="button" class="inline-link" on:click={openTermsModal}>Detayları Gör</button>
      </div>
    {/if}
  </section>

  <style>
    .welcome-hero { display: flex; flex-direction: column; gap: 12px; padding: 16px; }
    .welcome-crest { display: flex; justify-content: center; color: var(--accent, #10b981); }
    .welcome-title { font-family: var(--font-serif, 'Cormorant Garamond', serif); font-size: 1.6rem; text-align: center; margin: 0; }
    .welcome-sub { text-align: center; color: var(--text-dim, #9ca3af); font-size: 0.9rem; margin: 0; }
    .welcome-body { font-size: 0.92rem; line-height: 1.55; }
    .welcome-body p { margin: 6px 0; }
    .welcome-bullets { list-style: none; padding: 0; margin: 8px 0; display: grid; grid-template-columns: 1fr 1fr; gap: 4px 16px; }
    .welcome-bullets li { padding-left: 0; }
    .welcome-note { font-size: 0.82rem; color: var(--text-dim, #9ca3af); border-top: 1px solid var(--border, rgba(255,255,255,.06)); padding-top: 8px; margin-top: 12px; }
    .welcome-dismiss { align-self: center; margin-top: 4px; }
    .guide-collapsed { display: flex; align-items: center; gap: 8px; padding: 10px 14px; cursor: pointer; color: var(--text-dim, #9ca3af); font-size: 0.85rem; }
    .guide-collapsed:hover { color: var(--accent, #10b981); }
  </style>

  <!-- 2. ANA HEDEF ANALİZ KARTI -->
  <section class="card hero-card">
    <div class="hero-top">
      <div>
        <p class="atelier-kicker">MASA · BUGÜNKÜ İŞ</p>
        <h2 class="hero-title">Kimi veya hangi hesabı araştırmak istiyorsunuz?</h2>
        <p class="section-intro">
          Sosyal medya adresi, <span class="code-mono">@kullanıcı</span> veya telefon numarası yazın — sistem ne girdiğinizi otomatik tanır.
        </p>
      </div>
      {#if $taskStatus?.task_id}
        <span class="pill pill-indigo code-mono">Görev: {$taskStatus.task_id}</span>
      {/if}
    </div>

    <div class="calm-three-step-bar" data-testid="calm-three-step-bar" aria-label="Üç adımlı kullanım sırası">
      <div class="calm-step" class:done={Boolean(targetUrl.trim())}>
        <span class="calm-step-badge">1</span>
        <span>Hedefi Girin</span>
      </div>
      <div class="calm-step" class:done={isAdultDeclared}>
        <span class="calm-step-badge">2</span>
        <span>18+ ve Açık Rızayı Onaylayın</span>
      </div>
      <div class="calm-step" class:done={hasActiveOrLoadedTask}>
        <span class="calm-step-badge">3</span>
        <span>Kanıtlı Özet ve Değişimi İnceleyin</span>
      </div>
      {#if $vaultLocked}
        <button type="button" class="inline-link calm-vault-link" on:click={openSettingsModal}>
          Kasa Kilitli · Anahtar Ekle
        </button>
      {/if}
    </div>

    <!-- [GENESIS G2] Yazılı Analiz modu: URL yoksa ham metni doğrudan yapıştır -->
    <div class="mode-toggle-row" data-testid="manual-mode-toggle">
      <button
        type="button"
        class="btn btn-ghost btn-sm"
        class:active={!manualMode}
        on:click={() => setManualMode(false)}
      >
        <Icon name="target" size={0.85} />
        <span>Profil / Telefon</span>
      </button>
      <button
        type="button"
        class="btn btn-ghost btn-sm"
        class:active={manualMode}
        on:click={() => setManualMode(true)}
        data-testid="manual-text-mode-btn"
      >
        <Icon name="file" size={0.85} />
        <span>Yazılı Analiz (Metni Yapıştır)</span>
      </button>
    </div>

    {#if manualMode}
      <div class="manual-paste-panel" data-testid="manual-paste-panel">
        <label class="field-label">
          <span>Biyografi (isteğe bağlı)</span>
          <input
            type="text"
            class="field-input"
            bind:value={manualBio}
            placeholder="Hedefin Instagram/X biyografisini buraya yapıştırın..."
          />
        </label>
        <label class="field-label">
          <span>Gönderiler / Yazışmalar (satır başına bir gönderi)</span>
          <textarea
            class="field-textarea"
            rows="6"
            bind:value={manualText}
            placeholder="Buraya gönderi metinlerini veya yazışmaları yapıştırın — her satır bir gönderi olarak alınır."
          ></textarea>
        </label>
        <p class="manual-hint">
          Bu modda URL, cookie veya API anahtarı gerekmez. 7 dalga motoru
          ve Yaşam Kırılması doğrudan bu metinlerden çalışır.
        </p>
      </div>
    {:else}
      <div class="target-input-row">
        <div class="target-input-box">
          <span class="input-prefix"><Icon name="target" size={1.05} /></span>
          <input
            type="text"
            class="target-main-input"
            bind:value={targetUrl}
            placeholder="Hedef Profil URL, @kullanıcı veya Telefon (05XX XXX XX XX)..."
            disabled={$isProcessing || isProbingPhone}
            on:input={() => { 
            isAdultDeclared = false; phoneConsentGiven = false;
            // [GENESIS G2] Otomatik algılama: link veya @kullanıcı adı OLMAYAN her metin
            // (kısa biyografi dahil, tek satır bile olsa) ham metin kabul edilir.
            const val = targetUrl.trim();
            const hasLink = /https?:\/\//i.test(val);
            const hasHandle = /@[a-z0-9_.]+/i.test(val);
            const isPhone = isPhoneInput(val);
            const isDomain = /^[a-z0-9.-]+\.(com|net|org|tr|io|dev|co|us|uk|de|fr|nl|at|ch|se|fi|dk|no|pl|es|it|pt|be|ca|au|jp|in|br|mx|ru|ua|kr|nl|ae|sa|sg|my|th|ph|id|vn|nz|hu|cz|ro|bg|hr|sk|si|lt|lv|ee|is|mk|rs|ba|me|al|am|az|ge|kz|mn|kg|tj|tm|uz)$/i.test(val);
            if (val && !hasLink && !hasHandle && !isPhone && !isDomain) {
              manualText = val;
              setManualMode(true);
              targetUrl = '';
            }
          }}
            on:keydown={(e) => {
              if (e.key === 'Enter') {
                if (isPhoneInput(targetUrl)) probePhoneAction();
                else launchAnalysis();
              }
            }}
          />
        </div>
      </div>
    {/if}

    <div class="launch-controls-row">
      {#if !isPhoneInput(targetUrl)}
      <label class="adult-consent-badge" title="Hedef kişinin 18 yaşından büyük (reşit) ve KVKK kapsamında işlenebilir olduğu beyanı">
        <input type="checkbox" bind:checked={isAdultDeclared} />
        <span>18+ Reşit &amp; KVKK Açık Rıza Beyanı</span>
      </label>

      <button
        type="button"
        class="btn btn-primary launch-main-btn"
        on:click={() => manualMode ? launchManualAnalysis() : launchAnalysis()}
        disabled={
          $isProcessing || isManualProcessing ||
          (manualMode ? !manualText.trim() : !targetUrl.trim()) ||
          !isAdultDeclared
        }
        data-testid={manualMode ? 'manual-launch-btn' : 'url-launch-btn'}
      >
        <Icon name={$isProcessing || isManualProcessing ? 'refresh' : 'play'} size={0.9} />
        <span>
          {($isProcessing || isManualProcessing) ? 'ANALİZ EDİLİYOR...' :
           manualMode ? 'YAZILI ANALİZİ BAŞLAT' : 'ANALİZİ BAŞLAT'}
        </span>
      </button>

      {/if}
      <button
        type="button"
        class="btn btn-secondary"
        on:click={() => (showContextInputs = !showContextInputs)}
      >
        <Icon name={showContextInputs ? 'chevron-down' : 'sparkle'} size={0.9} />
        <span>{showContextInputs ? 'Ek Bilgileri Gizle' : 'Ek Bilgi Ekle (İsteğe Bağlı)'}</span>
      </button>

      <button
        type="button"
        class="btn btn-ghost"
        on:click={() => activeTab.set('cross')}
      >
        <Icon name="search" size={0.9} />
        <span>Çapraz Taramaya Git</span>
      </button>
    </div>

    {#if showContextInputs}
      <div class="context-drawer">
        <div class="context-col">
          <div class="context-heading">Hedef Hakkında Bilinenler (İsteğe Bağlı)</div>
          <div class="context-grid">
            <label class="field-label">
              <span>Alışkanlıklar / İlgi Alanları</span>
              <input type="text" class="field-input" bind:value={contextRituals} placeholder="Örn: Gece okumaları, felsefe, kahve..." />
            </label>
            <label class="field-label">
              <span>Müzik / Çalma Listesi</span>
              <input type="text" class="field-input" bind:value={contextPlaylist} placeholder="Örn: Klasik müzik, caz, rock..." />
            </label>
            <label class="field-label">
              <span>Amaç / Odak Notu</span>
              <input type="text" class="field-input" bind:value={contextEnvies} placeholder="Örn: İş birliği kurmak, ortak zemin bulmak..." />
            </label>
          </div>
        </div>

        <div class="context-col">
          <div class="context-heading">OPERATÖR VERİSİ (Kendi Profiliniz — İsteğe Bağlı)</div>
          <div class="context-grid">
            <label class="field-label">
              <span>Kendi Alışkanlıklarınız</span>
              <input type="text" class="field-input" bind:value={userRituals} placeholder="Kendi ilgi alanlarınız..." />
            </label>
            <label class="field-label">
              <span>Müzik Tarzınız</span>
              <input type="text" class="field-input" bind:value={userPlaylist} placeholder="Sevdiğiniz müzikler..." />
            </label>
            <label class="field-label">
              <span>Hedefiniz</span>
              <input type="text" class="field-input" bind:value={userEnvies} placeholder="Yaklaşım amacınız..." />
            </label>
          </div>
        </div>
      </div>
    {/if}

    {#if isPhoneInput(targetUrl)}
      <div class="phone-action-strip">
        <label class="consent-check-label">
          <input type="checkbox" bind:checked={phoneConsentGiven} />
          <span>AÇIK RIZA ALINDI — Bu telefon numarasının sahibinin 18 yaşını doldurduğunu ve kendisinden KVKK kapsamında açık rıza alındığını beyan ederim</span>
        </label>
        <button
          type="button"
          class="btn btn-secondary"
          on:click={probePhoneAction}
          disabled={isProbingPhone || !phoneConsentGiven}
        >
          <Icon name="phone" size={0.9} />
          <span>{isProbingPhone ? 'TARANIYOR...' : 'NUMARAYI SORGULA'}</span>
        </button>
      </div>
    {/if}

    {#if isCompanyDomainInput(targetUrl)}
      <div class="alert-banner ok" style="margin-top: 10px;" role="status" data-testid="company-redirect-banner">
        <Icon name="building" size={0.95} />
        <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; flex-wrap: wrap;">
          <span>Bu adres bir internet sitesi veya alan adı gibi görünüyor. Kişisel profil incelemesi internet siteleri için uygun değildir; temel site yüzeyi kontrol aracını açabilirsiniz.</span>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            data-testid="goto-company-scan-btn"
            on:click={() => activeTab.set('company')}
          >
            Site Kontrol Aracını Aç
          </button>
        </div>
      </div>
    {/if}

    {#if platformWarning}
      <div class="alert-banner warn" style="margin-top: 10px;" role="status">
        <Icon name="warning" size={0.95} />
        <span>{platformWarning}</span>
      </div>
    {/if}

    {#if launchNotice}
      <div class="alert-banner {launchNotice.tone}" style="margin-top: 10px;" role="alert">
        <Icon name={launchNotice.tone === 'ok' ? 'check' : 'warning'} size={0.95} />
        <span>{launchNotice.text}</span>
      </div>
    {/if}
  </section>

  <!-- TELEFON SONUÇ KARTI -->
  {#if phoneProbeResult}
    <section class="card phone-result-card">
      <div class="section-head">
        <div>
          <h3>TELEFON OSINT İSTİHBARATI — {phoneProbeResult.metadata?.e164 || phoneProbeResult.phone_input}</h3>
          <p class="section-intro">Numaranın operatör, bölge ve açık mesajlaşma kanalı bilgileri</p>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" on:click={() => (phoneProbeResult = null)} aria-label="Telefon kartını kapat">
          <Icon name="close" size={0.9} />
        </button>
      </div>

      <div class="phone-meta-grid">
        <div class="card-elevated">
          <span class="meta-lbl">Operatör / Şebeke</span>
          <strong>{phoneProbeResult.metadata?.carrier_name || 'Bilinmiyor'}</strong>
        </div>
        <div class="card-elevated">
          <span class="meta-lbl">Ülke &amp; Bölge</span>
          <strong>{phoneProbeResult.metadata?.country_name || 'Bilinmiyor'}</strong>
        </div>
        <div class="card-elevated">
          <span class="meta-lbl">Hat Türü</span>
          <strong>{phoneProbeResult.metadata?.line_type || 'Bilinmiyor'}</strong>
        </div>
        <div class="card-elevated">
          <span class="meta-lbl">Geçerlilik</span>
          <strong>{phoneProbeResult.metadata?.is_valid ? 'Geçerli numara formatı' : 'Doğrulanamadı'}</strong>
        </div>
      </div>

      {#if (phoneProbeResult.messaging_probes || []).length > 0}
        <div class="phone-links-row">
          {#each phoneProbeResult.messaging_probes as mp}
            <a href={mp.url} target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">
              <Icon name="arrow-right" size={0.8} />
              <span>{mp.platform} Profilini Aç</span>
            </a>
          {/each}
        </div>
      {/if}

      {#if (phoneProbeResult.associated_handles || []).length > 0}
        <div class="phone-links-row">
          <span class="meta-lbl">Aday kullanıcı adları:</span>
          {#each phoneProbeResult.associated_handles as handle}
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              on:click={() => {
                targetUrl = handle;
                launchAnalysis();
              }}
            >
              @{handle} Analize Al
            </button>
          {/each}
        </div>
      {/if}

      <div style="margin-top: 10px;">
        <button
          type="button"
          class="btn btn-primary btn-sm"
          on:click={() => {
            injectType = 'phone';
            injectValue = `${phoneProbeResult.metadata?.e164 || phoneProbeResult.phone_input} (${phoneProbeResult.metadata?.carrier_name || 'Bilinmiyor'})`;
            injectCommanderEvidence();
          }}
        >
          <Icon name="check" size={0.85} />
          <span>Bu Numarayı Kanıt Olarak Kaydet</span>
        </button>
      </div>
    </section>
  {/if}

  <!-- 3. ANA 2 SÜTUNLU ÇALIŞMA ALANI -->
  <div class="main-two-col">
    <!-- SOL SÜTUN: DANIŞMANLAR + SOHBET + AJANLAR + MANUEL KANIT -->
    <div class="col-stack">
      <!-- Danışman Seçimi & Hızlı Sohbet -->
      <section class="card">
        <div class="section-head">
          <div>
            <h3 class="block-title">Danışmanlar &amp; Canlı Sohbet</h3>
            <p class="section-intro">Sorularınızı Aspasia'ya sorun veya ilk temas/büyüme için Lilith'i seçin.</p>
          </div>
          <span class="pill" class:pill-ok={$speechState === 'speaking'}>
            {$speechState === 'speaking'
              ? 'Konuşuyor'
              : $speechState === 'listening'
                ? 'Dinliyor'
                : $speechState === 'denied'
                  ? 'Ses Motoru Yok'
                  : 'Sohbet durumu bilinmiyor'}
          </span>
        </div>

        <div class="advisors-row">
          <div
            class="advisor-card aspasia-station"
            class:selected={selectedAgentId === 'aspasia'}
            role="button"
            tabindex="0"
            aria-pressed={selectedAgentId === 'aspasia'}
            on:click={() => selectAgent('aspasia')}
            on:keydown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                selectAgent('aspasia');
              }
            }}
          >
            <div class="adv-head">
              <span class="pill pill-ok"><Icon name="diamond" size={0.85} /> ASPASIA</span>
              <button type="button" class="inline-link" on:click|stopPropagation={() => activeTab.set('aspasia')}>
                Tam Ekran Aç →
              </button>
            </div>
            <p class="adv-desc">Baş strateji danışmanı: hedefi özetler, sorularınızı yanıtlar, yaklaşım kurar.</p>
          </div>

          <div
            class="advisor-card lilith-station"
            class:selected={selectedAgentId === 'lilith'}
            role="button"
            tabindex="0"
            aria-pressed={selectedAgentId === 'lilith'}
            on:click={() => selectAgent('lilith')}
            on:keydown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                selectAgent('lilith');
              }
            }}
          >
            <div class="adv-head">
              <span class="pill pill-pink"><Icon name="sparkle" size={0.85} /> LILITH</span>
              <button type="button" class="inline-link" on:click|stopPropagation={() => activeTab.set('lilith')}>
                Stüdyoyu Aç →
              </button>
            </div>
            <p class="adv-desc">Büyüme ve ilk mesaj uzmanı: dikkat çekici açılış mesajı ve karşı hamle üretir.</p>
          </div>
        </div>

        <div class="preset-chips">
          {#each (selectedAgentId === 'lilith' ? SOVEREIGNS[1]?.presets : SOVEREIGNS[0]?.presets) || [] as preset}
            <button
              type="button"
              class="chip-btn"
              on:click={() => {
                inputMessage = formatPresetWithTarget(preset);
              }}
            >
              {preset}
            </button>
          {/each}
        </div>

        <div class="chat-feed">
          {#each chatMessages.slice(-40) as msg}
            <div class="chat-bubble" class:user={msg.sender === 'SÖZ'} class:lilith={msg.sender === 'Lilith'}>
              <div class="bubble-meta">
                <strong>{msg.sender === 'SÖZ' ? 'Siz' : msg.sender}</strong>
                <span>{msg.ts}</span>
              </div>
              <div class="bubble-text">{msg.text}</div>
            </div>
          {/each}
        </div>

        <div class="chat-input-area">
          <input
            type="text"
            class="field-input"
            bind:value={inputMessage}
            placeholder="Aspasia veya Lilith'e mesaj yazın, soru sorun..."
            disabled={isSending}
            on:keydown={(e) => {
              if (e.key === 'Enter') sendAspasiaMessage();
            }}
          />
          <button
            type="button"
            class="btn btn-primary"
            on:click={sendAspasiaMessage}
            disabled={isSending || !inputMessage.trim()}
          >
            <Icon name={isSending ? 'refresh' : 'send'} size={0.9} />
            <span>Gönder</span>
          </button>
        </div>
      </section>

      <!-- UZMAN GÖRÜNÜMÜ: AJAN RAFI + MANUEL KANIT GİRİŞİ (İlk açılışta kalabalık yaratmaması için katlanabilir) -->
      <details class="card expert-panels-fold" data-testid="expert-home-fold" bind:open={expertPanelsOpen}>
        <summary class="expert-fold-summary" data-testid="toggle-expert-home">
          <span>Uzman Detayları: Ajan Rafı ve Elle Kanıt Girişi ({activeTaskAgentIds.length || FIELD_AGENTS.length} ajan)</span>
          <span class="ag-meta">{expertPanelsOpen ? 'Daralt' : 'Görmek için tıklayın'}</span>
        </summary>

        <div class="expert-fold-body">
          <!-- 12 Saha Ajanı & Model Kaynağı -->
          <section class="card">
        <div class="section-head">
          <div>
            <h3 class="block-title">Analiz Ajanları ({activeTaskAgentIds.length || FIELD_AGENTS.length})</h3>
            <p class="section-intro">Görev sırasında hangi uzmanın hangi modelle çalıştığını gerçek zamanlı izleyin.</p>
          </div>
          <div style="display: flex; gap: 6px; flex-wrap: wrap; align-items: center;">
            {#if routingData?.has_openrouter || (routingData?.provider_keys_set || []).length > 0 || routingData?.use_local}
              <span class="pill pill-ok">Model Hattı Hazır</span>
            {/if}
            <span class="pill" title="Sunucudaki ajan durum kaynağı">
              KAYNAK: {sourceDescriptions[statusSourceText] || statusSourceText}
              {#if rackSlotSummary.total > 0}
                · {rackSlotSummary.active} aktif / {rackSlotSummary.ready} hazır
              {/if}
            </span>
          </div>
        </div>

        {#if liveRunModels.length > 0}
          <div class="live-models-strip">
            <span class="meta-lbl">ÇALIŞMA MODELİ:</span>
            {#each liveRunModels as lm}
              <span class="pill pill-indigo code-mono">{lm.agent}: {lm.model}</span>
            {/each}
          </div>
        {/if}

        {#if activeTaskAgentIds.length > 0}
          <div class="agents-grid">
            {#each activeTaskAgentIds as agId}
              {@const agMeta = FIELD_AGENTS.find((a) => a.id === agId)}
              {@const run = scopedRuns[agId]}
              {@const rStatus = run ? taskRunLabel(run) : $taskStatus?.current_agent === agId ? 'RUNNING' : 'PLANNED'}
              <button
                type="button"
                class="agent-card"
                class:selected={selectedAgentId === agId}
                on:click={() => selectAgent(agId)}
              >
                <div class="ag-top">
                  <strong>{agMeta?.name || agId}</strong>
                  <span class="pill" class:pill-ok={rStatus === 'DONE' || rStatus === 'READY'} class:pill-warn={rStatus === 'ACTIVE' || rStatus === 'RUNNING'}>
                    {rStatus}
                  </span>
                </div>
                <div class="ag-meta code-mono">{run?.model || 'model bekleniyor'}</div>
                <div class="ag-meta">
                  {#if Array.isArray(run?.call_ids) && run.call_ids.length > 0}
                    Çağrı: {run.call_ids.slice(0, 2).join(', ')}
                  {:else}
                    {routeChain(agId)}
                  {/if}
                </div>
                <div class="ag-tier">{routeTier(agId)} · {routeSource(agId)}</div>
              </button>
            {/each}
          </div>
        {:else}
          <div class="empty-state">
            Bu görevde henüz çalışmış ajan yok. Yukarıdan hedef girip <strong>ANALİZİ BAŞLAT</strong>'a bastığınızda çalışan ajanlar burada canlı görünür.
          </div>
        {/if}

        <details class="catalog-fold">
          <summary>Sistemdeki Tüm Uzman Ajanlar ({FIELD_AGENTS.length} ajan)</summary>
          <div class="agents-grid" style="margin-top: 10px;">
            {#each FIELD_AGENTS as ag}
              <button
                type="button"
                class="agent-card"
                class:selected={selectedAgentId === ag.id}
                on:click={() => selectAgent(ag.id)}
              >
                <div class="ag-top">
                  <strong>{ag.name}</strong>
                  <span class="pill">{routeTier(ag.id)}</span>
                </div>
                <div class="ag-desc">{ag.desc}</div>
                <div class="ag-meta code-mono" title={routeChain(ag.id)}>{routeChain(ag.id)}</div>
              </button>
            {/each}
          </div>
        </details>

        {#if channelStatusList.length > 0}
          <div class="channels-block">
            <div class="context-heading">Veri Kanalları ({channelStatusList.length})</div>
            <div class="channels-list">
              {#each channelStatusList as ch}
                <div class="channel-row" class:ok={ch?.status === 'ok'}>
                  <span>{channelStatusText(ch)}</span>
                </div>
              {/each}
            </div>
          </div>
        {/if}
      </section>

      <!-- Manuel Kanıt Ekle & Not Mühürle -->
      <section class="card">
        <div class="guide-head">
          <div>
            <h3 class="block-title">Manuel Kanıt &amp; Operatör Notu</h3>
            <p class="section-intro">Kendi bulduğunuz ek bilgiyi veya hesabı doğrudan ajan hafızasına kaydedin.</p>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" on:click={() => (manualOpen = !manualOpen)}>
            {manualOpen ? 'Daralt' : 'Aç'}
          </button>
        </div>

        {#if manualOpen}
          <div class="manual-grid">
            <div class="manual-pair">
              <label class="field-label">
                <span>Bilgi Türü</span>
                <select class="field-select" bind:value={injectType}>
                  <option value="twin_url">Eş Profil URL</option>
                  <option value="phone">Telefon Numarası</option>
                  <option value="bio_fact">Biyografi / Meslek Bilgisi</option>
                  <option value="ground_truth">Doğrulanmış Bilgi</option>
                  <option value="note">Önemli Not</option>
                </select>
              </label>
              <label class="field-label">
                <span>İlgili Ajan</span>
                <select class="field-select" bind:value={injectTargetAgent}>
                  <option value="all">Tüm Ajanlar</option>
                  <option value="lilith">Lilith</option>
                  <option value="osint_investigator">OSINT Uzmanı</option>
                  <option value="depth_analyst">Derinlik Uzmanı</option>
                </select>
              </label>
            </div>
            <input
              type="text"
              class="field-input"
              bind:value={injectValue}
              placeholder="Bulduğunuz kanıtı yazın (örn: https://x.com/hesap veya 'Mimar')..."
            />
            <input
              type="text"
              class="field-input"
              bind:value={injectNote}
              placeholder="Kısa açıklama (isteğe bağlı)..."
            />
            <button
              type="button"
              class="btn btn-secondary"
              on:click={injectCommanderEvidence}
              disabled={isInjecting || !injectValue.trim()}
            >
              <Icon name="check" size={0.9} />
              <span>{isInjecting ? 'Kaydediliyor...' : 'Kanıtı Ajan Hafızasına Kaydet'}</span>
            </button>

            {#if injectHistory.length > 0}
              <div class="inject-list">
                {#each injectHistory.slice(0, 3) as h}
                  <div class="inject-item">
                    <span class="pill">{h.type}</span>
                    <span>{h.value}</span>
                  </div>
                {/each}
              </div>
            {/if}

            <div class="override-divider">
              <div class="context-heading">Doğrulanmış Operatör Notu Mühürle</div>
              <div class="manual-pair">
                <select class="field-select" bind:value={overrideTag} aria-label="Not türü">
                  <option value="operator_note">Genel Not</option>
                  <option value="verified_fact">Doğrulanmış Bilgi</option>
                  <option value="risk_warning">Dikkat Edilecek Sınır</option>
                </select>
                <input
                  type="text"
                  class="field-input"
                  bind:value={overrideFact}
                  placeholder="Kesin bilgi ekle (örn: Hedef İstanbul'da yaşıyor)"
                />
                <button
                  type="button"
                  class="btn btn-ghost"
                  on:click={submitOperatorOverride}
                  disabled={overrideBusy || !overrideFact.trim()}
                >
                  {overrideBusy ? 'Mühürleniyor...' : 'Notu Mühürle'}
                </button>
              </div>
              {#if overrideNotice}
                <div class="ag-meta">{overrideNotice}</div>
              {/if}
            </div>
          </div>
        {/if}
      </section>
        </div>
      </details>
    </div>

    <!-- SAĞ SÜTUN: TEK SAYFALIK SADE KARAR ÖZETİ + İSTEĞE BAĞLI AYRINTILAR -->
    <div class="col-stack">
      <section class="card decision-summary-card" data-testid="decision-summary-sheet" aria-label="Tek sayfalık karar özeti">
        <div class="section-head">
          <div>
            <p class="atelier-kicker">KARAR ÖZETİ · TEK BAKIŞ</p>
            <h3 class="block-title">İnceleme Sonucu ve Karar Özeti</h3>
            <p class="section-intro">
              Doğrudan gözlemleri, olası yorumları ve kanıtı eksik kalan noktaları birbirine karıştırmadan sade bir özetle sunar.
            </p>
          </div>
          {#if hasActiveOrLoadedTask}
            <span
              class="pill"
              class:pill-ok={decisionView.readinessTone === 'ok'}
              class:pill-warn={decisionView.readinessTone === 'warn'}
            >
              {decisionView.stateLabel}
            </span>
          {/if}
        </div>

        {#if !hasActiveOrLoadedTask}
          <div class="empty-state" data-testid="calm-empty-pillars-note">
            Henüz başlatılmış bir inceleme yok. Yukarıdan hedefi girip <strong>ANALİZİ BAŞLAT</strong> düğmesine bastığınızda sonuçlar burada <strong>1. Ne biliyoruz? · 2. Hangi kanıtla biliyoruz? · 3. Hangi adımı atabiliriz?</strong> başlıklarıyla tek sayfalık sade özet olarak açılır.
          </div>
        {:else}
          <div class="decision-three-blocks">
            <!-- BÖLÜM 1: NE BİLİYORUZ? -->
            <div class="decision-step-box" data-testid="decision-section-know">
              <div class="decision-step-head">
                <span class="decision-step-num">1</span>
                <div>
                  <h4>1. Ne biliyoruz?</h4>
                  <p class="ag-meta">
                    <strong>{decisionView.rawTarget}</strong> için {PILLARS.length} inceleme alanının
                    <strong>{decisionView.measuredPillarNames.length}</strong> tanesinde ölçüm oluştu{#if decisionView.okChannelCount > 0} ({decisionView.okChannelCount} kaynak çalıştı){/if}.
                  </p>
                </div>
              </div>

              {#if decisionView.directObservations.length > 0}
                <ul class="decision-bullet-list">
                  {#each decisionView.directObservations as fact}
                    <li>{fact}</li>
                  {/each}
                </ul>
              {:else if decisionView.measuredPillarNames.length > 0}
                <p class="decision-plain-line">
                  Ölçüm oluşan alanlar: <strong>{decisionView.measuredPillarNames.join(', ')}</strong>. Ayrıntılı değerleri aşağıdaki özet kartlarından inceleyebilirsiniz.
                </p>
              {:else}
                <p class="decision-plain-line muted">
                  Bu hedef için henüz doğrudan doğrulanmış bir gözlem kaydı oluşmadı.
                </p>
              {/if}

              {#if lifeRupture}
                <div class="life-rupture-inline" data-testid="life-rupture-card">
                  <div class="section-head" style="margin-bottom: 4px;">
                    <div>
                      <strong style="font-size: 13px;">Yaşam Kırılması &amp; Zaman İçindeki Değişim</strong>
                      <p class="ag-meta">
                        Kişiyi başkalarıyla değil, kendi geçmiş gözlem çizgisiyle karşılaştırır; psikolojik teşhis veya neden iddiası üretmez.
                      </p>
                    </div>
                    <span
                      class="pill"
                      class:pill-ok={['CONFIRMED_CLUSTER', 'RUPTURE_CONFIRMED', 'NO_CLUSTER', 'NO_RUPTURE'].includes(String(lifeRupture.status || '').toUpperCase())}
                      class:pill-warn={['INSUFFICIENT_EVIDENCE', 'INSUFFICIENT_DATA', 'INSUFFICIENT_BASELINE', 'CANDIDATE_CLUSTER', 'RUPTURE_CANDIDATE', 'RUPTURE_CONFOUNDED_BY_MEDIUM_CHANGE'].includes(String(lifeRupture.status || '').toUpperCase())}
                    >
                      {lifeRuptureStatusLabel(lifeRupture.status)}
                    </span>
                  </div>
                  <div class="rupture-metrics">
                    <span>Bağımsız Sinyal: <strong>{lifeRupture.confirmed_independent_signal_count ?? 0}</strong></span>
                    <span>İncelenen Eksen: <strong>{lifeRupture.family_count ?? 0}</strong></span>
                    {#if lifeRupture.persistence_days != null}
                      <span>Süreklilik: <strong>{lifeRupture.persistence_days} gün</strong></span>
                    {/if}
                    <span>Başlangıç Dönemi: <strong>{formatWindowRange(lifeRupture.baseline_window_start, lifeRupture.baseline_window_end)}</strong></span>
                    <span>Sapma Dönemi: <strong>{formatWindowRange(lifeRupture.cluster_window_start || lifeRupture.target_window_start, lifeRupture.cluster_window_end || lifeRupture.target_window_end)}</strong></span>
                  </div>
                  {#if lifeRupture.decision_summary || lifeRupture.summary}
                    <p class="rupture-summary">
                      {lifeRupture.decision_summary || (Array.isArray(lifeRupture.summary) ? lifeRupture.summary.join(' ') : lifeRupture.summary)}
                    </p>
                  {/if}
                  <p class="ag-meta" data-testid="life-rupture-nonclinical-strip" style="margin-top: 4px;">
                    <strong>Sınır:</strong> İçsel neden bilinemez ({lifeRupture.root_cause || 'UNKNOWN'}) · Bu görünüm tıbbi veya psikolojik teşhis değildir; yalnızca zaman damgalı açık paylaşım ritmindeki sapmayı ölçer.
                  </p>
                </div>
              {/if}

              {#if taskChanges?.available}
                <div class="life-rupture-inline" data-testid="change-diff-box" style="margin-top: 8px;">
                  <div class="section-head" style="margin-bottom: 4px;">
                    <div>
                      <strong style="font-size: 13px;">Önceki İncelemeden Bu Yana Ne Değişti?</strong>
                      <p class="ag-meta">
                        Aynı hedef için daha önce yapılmış inceleme kaydıyla anlık karşılaştırma özeti:
                      </p>
                    </div>
                    <span class="pill pill-ok">Karşılaştırıldı</span>
                  </div>
                  <div class="rupture-metrics">
                    <span>Yeni Bulgu: <strong>{(taskChanges.added || []).length}</strong></span>
                    <span>Değişen Bulgu: <strong>{(taskChanges.changed || []).length}</strong></span>
                    <span>Kalkan İz: <strong>{(taskChanges.removed || []).length}</strong></span>
                  </div>
                  {#if (taskChanges.added || []).length === 0 && (taskChanges.changed || []).length === 0 && (taskChanges.removed || []).length === 0}
                    <p class="rupture-summary">Önceki incelemeden bu yana yeni bir fark gözlenmedi.</p>
                  {:else if (taskChanges.added || []).length > 0}
                    <p class="rupture-summary">
                      Öne çıkan yeni bulgu: {(typeof taskChanges.added[0] === 'string' ? taskChanges.added[0] : (taskChanges.added[0]?.summary || taskChanges.added[0]?.value || '')).slice(0, 180)}
                    </p>
                  {/if}
                </div>
              {/if}
            </div>

            <!-- BÖLÜM 2: HANGİ KANITLA BİLİYORUZ? (GÖZLEM vs YORUM vs EKSİK KANIT) -->
            <div class="decision-step-box" data-testid="decision-section-evidence">
              <div class="decision-step-head">
                <span class="decision-step-num">2</span>
                <div>
                  <h4>2. Hangi kanıtla biliyoruz?</h4>
                  <p class="ag-meta">Gözlemler, olası yorumlar ve kanıtı eksik kalan noktalar aşağıda ayrı ayrı gösterilir:</p>
                </div>
              </div>

              <div class="epistemic-split-grid">
                <div class="epistemic-col obs" data-testid="epistemic-observations">
                  <div class="epistemic-col-title">
                    <span class="pill pill-ok">Gözlem ({decisionView.directObservations.length})</span>
                    <strong>Doğrudan Gözlemler</strong>
                  </div>
                  <p class="epistemic-hint">Kaynaktan doğrudan okunan veya matematiksel olarak ölçülen veriler.</p>
                  {#if decisionView.directObservations.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.directObservations as obs}
                        <li>{obs}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Doğrudan doğrulanmış gözlem kaydı henüz yok.</p>
                  {/if}
                </div>

                <div class="epistemic-col inf" data-testid="epistemic-inferences">
                  <div class="epistemic-col-title">
                    <span class="pill pill-indigo">Yorum ({decisionView.interpretations.length})</span>
                    <strong>Olası Yorumlar</strong>
                  </div>
                  <p class="epistemic-hint">Eldeki izlerden çıkarılan ön değerlendirmelerdir; tek başına kesin gerçek sayılmaz.</p>
                  {#if decisionView.interpretations.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.interpretations as inf}
                        <li>{inf}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Üretilmiş bir yorum veya ön değerlendirme bulunmuyor.</p>
                  {/if}
                </div>

                <div class="epistemic-col gap" data-testid="epistemic-gaps">
                  <div class="epistemic-col-title">
                    <span class="pill pill-warn">Eksik ({decisionView.evidenceGaps.length})</span>
                    <strong>Kanıtı Eksik Kalan Noktalar</strong>
                  </div>
                  <p class="epistemic-hint">Çalışmayan kaynaklar, ölçülemeyen alanlar ve yanıtı henüz bilinmeyen sorular.</p>
                  {#if decisionView.evidenceGaps.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.evidenceGaps as gap}
                        <li>{gap}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Kayıtlı açık kanıt eksiği bildirilmedi.</p>
                  {/if}
                </div>
              </div>
            </div>

            <!-- BÖLÜM 3: HANGİ ADIMI ATABİLİRİZ? -->
            <div class="decision-step-box" data-testid="decision-section-next-step">
              <div class="decision-step-head">
                <span class="decision-step-num">3</span>
                <div>
                  <h4>3. Hangi adımı atabiliriz?</h4>
                  <p class="ag-meta">Eldeki kanıt düzeyine göre önerilen hareket çerçevesi:</p>
                </div>
              </div>

              <div class="readiness-verdict" class:ok={decisionView.readinessTone === 'ok'} class:warn={decisionView.readinessTone === 'warn'}>
                <strong>{decisionView.readinessTitle}</strong>
                <p>{decisionView.readinessAdvice}</p>
              </div>

              <div class="decision-actions-row">
                <button type="button" class="btn btn-primary btn-sm" on:click={() => openHistoryModal('reports')}>
                  <Icon name="file" size={0.85} />
                  <span>Özeti Rapor Olarak Kaydet</span>
                </button>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => activeTab.set('aspasia')}>
                  <Icon name="chat" size={0.85} />
                  <span>Danışmanla Değerlendir</span>
                </button>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => activeTab.set('cross')}>
                  <Icon name="search" size={0.85} />
                  <span>Eksik Platform İzlerini Tara</span>
                </button>
                <button type="button" class="btn btn-ghost btn-sm" on:click={() => activeTab.set('lilith')}>
                  <Icon name="sparkle" size={0.85} />
                  <span>İletişim Taslağı Hazırla</span>
                </button>
              </div>
              <p class="ag-meta" style="margin-top: 8px;">
                Not: İletişim hazırlığı yalnızca sizin incelemeniz için taslak üretir; sistem hiçbir kişiye kendiliğinden mesaj göndermez.
              </p>
            </div>
          </div>
        {/if}
      </section>

      <!-- İSTEĞE BAĞLI AYRINTILI İNCELEME DÖKÜMÜ (7 ALAN KARTLARI + HAM KANIT KAYITLARI) -->
      <section class="card details-archive-card">
        <details class="pillars-preview-fold" data-testid="pillars-preview-fold" bind:open={pillarsPreviewOpen}>
          <summary class="expert-fold-summary">
            <span>
              {hasActiveOrLoadedTask ? 'Ayrıntılı 7 İnceleme Alanı Kartları (Ön Göstergeler)' : '7 İnceleme Alanı Kartlarını Önizle'}
            </span>
            <span style="display: inline-flex; gap: 6px; align-items: center;">
              {#if keyEngineCoverageText}
                <span class="pill pill-ok" data-testid="engine-coverage-pill">Kapsam: {keyEngineCoverageText}</span>
              {/if}
              {#if jurors !== null}
                <span class="pill pill-indigo">Jüri Koltuğu: {jurors}</span>
              {/if}
            </span>
          </summary>

        <p class="ag-meta" style="margin-top: 8px;">Bu özetler ön göstergedir; tek başına doğrulanmış kanıt değildir.</p>
        <div class="pillars-grid" style="margin-top: 10px;">
          {#each PILLARS as p}
            {@const summary = pillarSummaries[p.id]}
            {@const hasData = getPillarHasData(p.id) || Boolean(summary?.hasData)}
            <article class="pillar-column {p.id}-pillar" class:has-data={hasData}>
              <div class="pillar-head">
                <span class="pillar-name">
                  <Icon name={p.icon} size={0.95} />
                  <span>{PILLAR_TITLES_TR[p.id] || p.tr}</span>
                </span>
                <span class="pill" class:pill-ok={hasData}>
                  {hasData ? (summary?.evidenceCount ? `${summary.evidenceCount} Kayıt` : 'Ölçüldü') : 'VERİ YOK'}
                </span>
              </div>

              <div class="pillar-meta-row">
                <span>Kapsam: <strong>{summary?.evidenceCount ? `${summary.evidenceCount} kayıt` : (hasData ? 'ölçüldü' : 'ölçülmedi')}</strong></span>
                <span>Kaynak: <strong>{summary?.sources?.length ? summary.sources.slice(0, 2).join(', ') : 'yok'}</strong></span>
              </div>

              {#if hasData}
                <div class="pillar-body">
                  {#if p.id === 'follower' && followerAudit}
                    <div><strong>Ortalama:</strong> {followerAudit.avg_followers ?? '—'}</div>
                    <div><strong>Gerçeklik:</strong> {followerAudit.authenticity_score !== undefined ? followerAudit.authenticity_score + '%' : '—'}</div>
                    <div><strong>Bot Riski:</strong> {followerAudit.bot_risk !== undefined ? followerAudit.bot_risk + '%' : '—'}</div>
                  {:else if p.id === 'timing' && timingForensics}
                    <div><strong>Saat Dağılımı:</strong> {timingForensics.hour_distribution ? 'Mevcut' : '—'}</div>
                    <div><strong>Otomatik Skor:</strong> {timingForensics.automation_score !== undefined ? timingForensics.automation_score + '%' : '—'}</div>
                    <div><strong>Zaman Dilimi:</strong> {timingForensics.timezone_inferred || '—'}</div>
                  {:else if p.id === 'depth' && depthReport}
                    <div><strong>Gerçeklik Endeksi:</strong> {typeof depthReport.reality_index === 'number' ? depthReport.reality_index.toFixed(2) : '—'}</div>
                    <div><strong>Özet:</strong> {depthReport.essence_one_liner || '—'}</div>
                    <div><strong>Bulgu / Çelişki:</strong> {(depthReport.reality_findings?.length || 0) + ' / ' + (depthReport.contradictions?.length || 0)}</div>
                  {:else if p.id === 'visual' && visualEvidence}
                    <div><strong>Tutarlılık:</strong> {visualEvidence.consistency_score !== undefined ? visualEvidence.consistency_score + '%' : '—'}</div>
                    <div><strong>Deepfake Riski:</strong> {visualEvidence.deepfake_risk !== undefined ? visualEvidence.deepfake_risk + '%' : '—'}</div>
                    <div><strong>Estetik:</strong> {visualEvidence.aesthetic_signature || '—'}</div>
                  {:else if p.id === 'shadow' && shadowProfile}
                    <div><strong>Gölge Hesap:</strong> {shadowProfile.shadow_accounts?.length || 0}</div>
                    <div><strong>Bağlantı Ağırlığı:</strong> {shadowProfile.link_weight !== undefined ? shadowProfile.link_weight : '—'}</div>
                    <div><strong>Koordinasyon:</strong> {shadowProfile.coordination_score !== undefined ? shadowProfile.coordination_score + '%' : '—'}</div>
                  {:else if p.id === 'osint' && osintFootprint}
                    <div><strong>Kullanıcı Adları:</strong> {osintFootprint.usernames?.length || 0}</div>
                    <div><strong>E-posta Sızıntıları:</strong> {osintFootprint.email_leaks?.length || 0}</div>
                    <div><strong>Telefon:</strong> {osintFootprint.phone_exposed == null ? 'Bilinmiyor' : osintFootprint.phone_exposed ? 'Açık' : 'Kapalı'}</div>
                  {:else if p.id === 'resonance' && resonanceCalc}
                    <div><strong>Rezonans Açısı:</strong> {resonanceCalc.resonance_angle !== undefined ? resonanceCalc.resonance_angle + '°' : '—'}</div>
                    <div><strong>Uyum Skoru:</strong> {(resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score) !== undefined ? (resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score) + '%' : '—'}</div>
                    <div><strong>Vektör:</strong> {resonanceCalc.vector_dimensions || '—'} boyut</div>
                  {:else if summary?.chainEntries?.length}
                    <div>{JSON.stringify(summary.chainEntries[0]?.result ?? summary.chainEntries[0]).slice(0, 140)}</div>
                  {:else}
                    <div class="ag-meta">Yapılandırılmış özet bekleniyor...</div>
                  {/if}
                </div>
              {:else}
                <div class="pillar-empty">
                  Henüz veri yok. Analiz başladığında burası dolar.
                </div>
              {/if}
            </article>
          {/each}
        </div>
        </details>

        <details class="raw-evidence-fold" data-testid="raw-evidence-fold" bind:open={rawEvidenceOpen} style="margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border);">
          <summary class="expert-fold-summary">
            <span>Tüm Ham Kanıt Kayıtları ve Kaynak Dökümü ({evidenceChain.length} kayıt)</span>
            <span class="ag-meta">{rawEvidenceOpen ? 'Gizle' : 'Ayrıntıyı Gör'}</span>
          </summary>

          <div style="margin-top: 12px;">
            <div class="section-head">
              <div>
                <h3 class="block-title">CANLI KANIT ZİNCİRİ (evidence_chain — {evidenceChain.length})</h3>
                <p class="section-intro">Görev boyunca üretilen ham gözlem, ölçüm ve ajan çıkarım kayıtları epistemik sınıfıyla sıralanır.</p>
              </div>
              <div style="display: flex; gap: 8px; align-items: center;">
                <span class="pill pill-ok">KANIT ({evidenceChain.length})</span>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => openHistoryModal('reports')}>
                  <Icon name="file" size={0.85} />
                  <span>Rapor Üret</span>
                </button>
              </div>
            </div>

            {#if evidenceChain.length > 0}
              <div class="chain-list">
                {#each evidenceChain.slice(0, 12) as item, i}
                  {@const badge = epistemicBadgeLabel(item)}
                  {@const src = item?.provenance?.engine || item?.source_agent || item?.agent || 'bilinmiyor'}
                  <div class="chain-row">
                    <span class="chain-idx">{i + 1}</span>
                    <div class="chain-txt">
                      <strong>[{badge}]</strong> · <strong>{item?.agent || 'sistem'}</strong> · kaynak: {src}
                    </div>
                  </div>
                {/each}
              </div>
            {:else}
              <div class="empty-state">
                Henüz kaydedilmiş kanıt yok. Bir analiz başlatın veya <strong>Geçmiş &amp; Raporlar</strong>'dan eski bir görevi yükleyin.
              </div>
            {/if}

            <div style="margin-top: 14px;">
              <TaskEvidence task={$taskStatus} />
            </div>
          </div>
        </details>
      </section>
    </div>
  </div>

  <!-- 4. AÇILIR KAPANIR CANLI VERİ AKIŞI -->
  <section class="card logs-drawer">
    <button type="button" class="logs-toggle" on:click={() => (logsOpen = !logsOpen)}>
      <span style="display: inline-flex; align-items: center; gap: 8px;">
        <Icon name={logsOpen ? 'chevron-down' : 'chevron-up'} size={0.95} />
        <strong>Canlı Veri Akışı</strong>
        <span class="pill">{$logs.length} kayıt</span>
      </span>
      <span class="ag-meta">{logsOpen ? 'Gizle' : 'Son kayıtları görmek için tıklayın'}</span>
    </button>

    {#if logsOpen}
      <div class="logs-list">
        {#each $logs.slice(-40).reverse() as log}
          <div class="log-line">
            <span class="code-mono ag-meta">{log.ts}</span>
            <span class="pill" class:pill-danger={log.level === 'ERROR'} class:pill-warn={log.level === 'WARNING'}>{log.level}</span>
            <span>{log.msg}</span>
          </div>
        {:else}
          <div class="empty-state">Henüz canlı akış kaydı yok.</div>
        {/each}
      </div>
    {/if}
  </section>
</div>

<style>
  .home-wrap {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .guide-card {
    background: linear-gradient(135deg, var(--bg-surface), var(--bg-elevated));
  }

  .guide-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .guide-title-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .guide-head-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .guide-step-dots {
    display: inline-flex;
    gap: 5px;
  }

  .step-dot-btn {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 1px solid var(--border-strong);
    background: var(--bg-surface);
    color: var(--text-muted);
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
  }

  .step-dot-btn.active {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-contrast);
  }

  .guide-stage {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .guide-nav {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }

  .guide-sub {
    font-size: 13px;
    font-weight: 600;
    color: var(--text-primary);
  }

  .guide-steps {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 12px;
  }

  @media (max-width: 900px) {
    .guide-steps {
      grid-template-columns: 1fr;
    }
  }

  .guide-step {
    display: flex;
    gap: 10px;
    align-items: flex-start;
    padding: 10px 12px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--border);
  }

  .step-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: var(--accent);
    color: var(--accent-contrast);
    font-weight: 700;
    font-size: 12px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .guide-step strong {
    display: block;
    font-size: 13px;
    margin-bottom: 2px;
    color: var(--text-primary);
  }

  .guide-step p {
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.45;
  }

  .legal-strip {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    font-size: 12px;
    color: var(--text-muted);
  }

  .inline-link {
    background: none;
    border: none;
    padding: 0;
    color: var(--accent);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
    text-decoration: underline;
  }

  .hero-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }

  .hero-title {
    font-size: 18px;
    font-weight: 700;
    color: var(--text-primary);
  }

  .target-input-row {
    display: flex;
    gap: 10px;
  }

  .target-input-box {
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
  }

  .input-prefix {
    position: absolute;
    left: 13px;
    color: var(--text-muted);
    display: inline-flex;
    pointer-events: none;
  }

  .target-main-input {
    width: 100%;
    padding: 12px 14px 12px 38px;
    font-family: inherit;
    font-size: 14px;
    color: var(--text-primary);
    background: var(--bg-input);
    border: 1.5px solid var(--border-strong);
    border-radius: 10px;
    outline: none;
  }

  .target-main-input:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }

  .launch-controls-row {
    margin-top: 12px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .adult-consent-badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 8px;
    background: var(--bg-elevated);
    border: 1px solid var(--border-strong);
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-primary);
    cursor: pointer;
  }

  .adult-consent-badge input {
    accent-color: var(--accent);
    width: 15px;
    height: 15px;
  }

  .launch-main-btn {
    padding: 9px 18px;
  }

  .context-drawer {
    margin-top: 14px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .context-heading {
    font-size: 12px;
    font-weight: 700;
    color: var(--text-secondary);
    margin-bottom: 6px;
  }

  .context-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 900px) {
    .context-grid {
      grid-template-columns: 1fr;
    }
  }

  .phone-action-strip {
    margin-top: 12px;
    padding: 10px 12px;
    border-radius: 9px;
    background: var(--accent-2-soft);
    border: 1px solid rgba(99, 102, 241, 0.35);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .consent-check-label {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-primary);
    cursor: pointer;
  }

  .phone-meta-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 900px) {
    .phone-meta-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  .meta-lbl {
    display: block;
    font-size: 11px;
    color: var(--text-muted);
    margin-bottom: 2px;
  }

  .phone-links-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 10px;
  }

  .main-two-col {
    display: grid;
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }

  @media (max-width: 1120px) {
    .main-two-col {
      grid-template-columns: 1fr;
    }
  }

  .col-stack {
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }

  .block-title {
    font-size: 15px;
    font-weight: 700;
    color: var(--text-primary);
  }

  .advisors-row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 10px;
  }

  @media (max-width: 640px) {
    .advisors-row {
      grid-template-columns: 1fr;
    }
  }

  .advisor-card {
    padding: 11px 12px;
    border-radius: 10px;
    border: 1.5px solid var(--border);
    background: var(--bg-elevated);
    cursor: pointer;
    transition: border-color 0.15s ease, background-color 0.15s ease;
  }

  .advisor-card.selected {
    border-color: var(--accent);
    background: var(--accent-soft);
  }

  .lilith-station.selected {
    border-color: var(--pink);
    background: var(--pink-soft);
  }

  .adv-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 6px;
  }

  .adv-desc {
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.4;
  }

  .preset-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 10px;
  }

  .chip-btn {
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid var(--border-strong);
    background: var(--bg-elevated);
    color: var(--text-secondary);
    font-family: inherit;
    font-size: 11.5px;
    cursor: pointer;
    text-align: left;
  }

  .chip-btn:hover {
    border-color: var(--accent);
    color: var(--text-primary);
  }

  .chat-feed {
    max-height: 260px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 10px;
    border-radius: 10px;
    background: var(--bg-input);
    border: 1px solid var(--border);
    margin-bottom: 10px;
  }

  .chat-bubble {
    padding: 8px 11px;
    border-radius: 9px;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    font-size: 13px;
  }

  .chat-bubble.user {
    background: var(--accent-soft);
    border-color: rgba(16, 185, 129, 0.35);
    align-self: flex-end;
    max-width: 92%;
  }

  .chat-bubble.lilith {
    background: var(--pink-soft);
    border-color: rgba(236, 72, 153, 0.35);
  }

  .bubble-meta {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    font-size: 11px;
    color: var(--text-muted);
    margin-bottom: 3px;
  }

  .bubble-text {
    white-space: pre-wrap;
    word-break: break-word;
    color: var(--text-primary);
  }

  .chat-input-area {
    display: flex;
    gap: 8px;
  }

  .live-models-strip {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    margin-bottom: 10px;
  }

  .agents-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  @media (max-width: 680px) {
    .agents-grid {
      grid-template-columns: 1fr;
    }
  }

  .agent-card {
    text-align: left;
    padding: 9px 11px;
    border-radius: 9px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--text-primary);
    font-family: inherit;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .agent-card.selected {
    border-color: var(--accent);
    background: var(--accent-soft);
  }

  .ag-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    font-size: 12px;
  }

  .ag-desc,
  .ag-meta,
  .ag-tier {
    font-size: 11.5px;
    color: var(--text-muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .catalog-fold {
    margin-top: 10px;
    font-size: 12.5px;
    color: var(--text-secondary);
  }

  .catalog-fold summary {
    cursor: pointer;
    font-weight: 600;
  }

  .channels-block {
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
  }

  .channels-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .channel-row {
    font-size: 12px;
    padding: 5px 8px;
    border-radius: 6px;
    background: var(--bg-elevated);
    border-left: 3px solid var(--warning);
  }

  .channel-row.ok {
    border-left-color: var(--accent);
  }

  .manual-grid {
    margin-top: 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .manual-pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }

  @media (max-width: 640px) {
    .manual-pair {
      grid-template-columns: 1fr;
    }
  }

  .inject-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .inject-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--text-secondary);
  }

  .override-divider {
    margin-top: 8px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
  }

  .pillars-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 640px) {
    .pillars-grid {
      grid-template-columns: 1fr;
    }
  }

  .pillar-column {
    padding: 11px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .pillar-column.has-data {
    border-color: rgba(16, 185, 129, 0.45);
    background: var(--accent-soft);
  }

  .pillar-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }

  .pillar-name {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 700;
    color: var(--text-primary);
  }

  .pillar-meta-row {
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 11px;
    color: var(--text-muted);
  }

  .pillar-body {
    font-size: 12px;
    color: var(--text-secondary);
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .pillar-empty {
    font-size: 12px;
    color: var(--text-muted);
  }

  .chain-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .chain-row {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    padding: 7px 9px;
    border-radius: 8px;
    background: var(--bg-elevated);
    font-size: 12.5px;
  }

  .chain-idx {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: var(--accent-soft);
    color: var(--accent);
    font-size: 11px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .logs-drawer {
    padding: 8px 14px;
  }

  .logs-toggle {
    width: 100%;
    background: transparent;
    border: none;
    color: var(--text-primary);
    font-family: inherit;
    font-size: 13px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    cursor: pointer;
    padding: 4px 0;
  }

  .logs-list {
    margin-top: 10px;
    max-height: 210px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 5px;
    border-top: 1px solid var(--border);
    padding-top: 8px;
  }

  .log-line {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--text-secondary);
  }

  .calm-three-step-bar {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    padding: 8px 12px;
    margin-bottom: 10px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    font-size: 12.5px;
  }

  .calm-step {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--text-muted);
  }

  .calm-step.done {
    color: var(--text-primary);
    font-weight: 600;
  }

  .calm-step-badge {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    border: 1px solid var(--border-strong);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 11px;
    font-weight: 700;
  }

  .calm-step.done .calm-step-badge {
    background: var(--accent-soft);
    border-color: var(--accent);
    color: var(--accent);
  }

  .calm-vault-link {
    margin-left: auto;
    font-size: 12px;
  }

  .expert-panels-fold {
    padding: 12px 14px;
  }

  .expert-fold-summary {
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
    font-weight: 600;
    color: var(--text-secondary);
    user-select: none;
  }

  .expert-fold-body {
    margin-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .life-rupture-card {
    border-color: var(--accent);
  }

  .rupture-metrics {
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
    font-size: 12.5px;
    color: var(--text-secondary);
    margin-top: 6px;
  }

  .rupture-summary {
    margin-top: 8px;
    font-size: 13px;
    line-height: 1.5;
    color: var(--text-primary);
  }

  .decision-summary-card {
    border-color: var(--border-strong);
  }

  .decision-three-blocks {
    display: flex;
    flex-direction: column;
    gap: 14px;
    margin-top: 6px;
  }

  .decision-step-box {
    padding: 14px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
  }

  .decision-step-head {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    margin-bottom: 10px;
  }

  .decision-step-head h4 {
    margin: 0 0 2px;
    font-size: 15px;
    font-weight: 700;
    color: var(--text-primary);
  }

  .decision-step-num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: var(--accent-soft);
    border: 1px solid var(--accent);
    color: var(--accent);
    font-size: 12px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .decision-bullet-list {
    margin: 6px 0 0;
    padding-left: 18px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 13px;
    line-height: 1.5;
    color: var(--text-primary);
  }

  .decision-bullet-list.compact {
    font-size: 12.5px;
  }

  .decision-plain-line {
    margin: 6px 0 0;
    font-size: 13px;
    line-height: 1.5;
    color: var(--text-primary);
  }

  .decision-plain-line.muted {
    color: var(--text-muted);
  }

  .life-rupture-inline {
    margin-top: 12px;
    padding: 12px;
    border-radius: 10px;
    border: 1px solid var(--accent);
    background: var(--bg-card, transparent);
  }

  .epistemic-split-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 10px;
  }

  .epistemic-col {
    padding: 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-card, transparent);
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .epistemic-col-title {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    font-size: 13px;
  }

  .epistemic-hint {
    margin: 0;
    font-size: 11.5px;
    line-height: 1.4;
    color: var(--text-muted);
  }

  .epistemic-empty {
    margin: 4px 0 0;
    font-size: 12px;
    color: var(--text-muted);
  }

  .readiness-verdict {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    margin-bottom: 10px;
    font-size: 13px;
    line-height: 1.5;
  }

  .readiness-verdict.ok {
    border-color: var(--accent);
  }

  .readiness-verdict p {
    margin: 4px 0 0;
    color: var(--text-secondary);
    font-size: 12.5px;
  }

  .decision-actions-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  /* [GENESIS G2] Yazılı analiz modu */
  .mode-toggle-row {
    display: flex;
    gap: 6px;
    margin-bottom: 10px;
    flex-wrap: wrap;
  }
  .mode-toggle-row .btn-ghost.active {
    background: var(--accent-dim, rgba(16,185,129,.15));
    border-color: var(--accent, #10b981);
    color: var(--text-strong, #fff);
  }
  .manual-paste-panel {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 14px;
    background: var(--surface-2, #111827);
    border: 1px solid var(--border, rgba(255,255,255,.08));
    border-radius: 10px;
  }
  .field-textarea {
    width: 100%;
    background: var(--surface-1, #0f172a);
    border: 1px solid var(--border, rgba(255,255,255,.08));
    border-radius: 6px;
    color: var(--text, #e5e7eb);
    font-family: var(--font-mono, 'JetBrains Mono', monospace);
    font-size: 0.85rem;
    line-height: 1.5;
    padding: 8px 10px;
    resize: vertical;
    min-height: 90px;
  }
  .field-textarea:focus {
    outline: none;
    border-color: var(--accent, #10b981);
    box-shadow: 0 0 0 2px rgba(16,185,129,.2);
  }
  .manual-hint {
    font-size: 0.78rem;
    color: var(--text-dim, #9ca3af);
    line-height: 1.4;
    margin: 0;
  }
</style>
