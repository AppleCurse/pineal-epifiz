<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../Icon.svelte';
  import HomeGuideBanner from './HomeGuideBanner.svelte';
  import HomeTargetLauncher from './HomeTargetLauncher.svelte';
  import HomeAdvisorAndAgents from './HomeAdvisorAndAgents.svelte';
  import HomeDecisionBrief from './HomeDecisionBrief.svelte';
  import './home-dashboard.css';
  import { buildDecisionView } from '../../lib/decisionBrief';
  import { isProcessing, taskStatus, agentStatuses, logs } from '../../store';
  import { taskRuns, rackAvailability } from '../../lib/taskRunStatus';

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
  let rawEvidenceOpen = false;
  let analysisMode: 'deterministic' | 'full_llm' = 'deterministic';

  onMount(() => {
    try {
      if (localStorage.getItem('pineal_guide_dismissed') === '1') guideOpen = false;
    } catch { /* sessizce geç */ }
  });

  function toggleGuide() {
    guideOpen = !guideOpen;
    if (guideOpen) guideStep = 1;
    try {
      localStorage.setItem('pineal_guide_dismissed', guideOpen ? '0' : '1');
    } catch { /* sessizce geç */ }
  }

  function dismissGuide() {
    guideOpen = false;
    try {
      localStorage.setItem('pineal_guide_dismissed', '1');
    } catch { /* sessizce geç */ }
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

  $: if ($isProcessing || activeTaskAgentIds.length > 0) expertPanelsOpen = true;
  $: if (hasActiveOrLoadedTask) pillarsPreviewOpen = true;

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

  $: rackSlotSummary = (() => {
    const values = Object.values($agentStatuses || {});
    const labels = values.map((v: any) => rackAvailability(v?.status));
    return {
      total: labels.length,
      active: labels.filter((l) => l === 'ACTIVE').length,
      ready: labels.filter((l) => l === 'READY').length,
    };
  })();

  $: canonicalItems = (() => {
    const adapterRows = evidenceChain.filter((row: any) => row?.agent === 'pillar_evidence_adapter');
    const last = adapterRows.length ? adapterRows[adapterRows.length - 1] : null;
    const list = last?.result?.items;
    return Array.isArray(list) ? list.filter((it: any) => it && typeof it.content === 'string') : [];
  })();

  $: decisionView = buildDecisionView({
    taskStatus: $taskStatus,
    isProcessing: $isProcessing,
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
  });
</script>

<div class="home-wrap">
  <HomeGuideBanner bind:guideOpen bind:guideStep {legalNotice} {toggleGuide} {dismissGuide} {openTermsModal} {openSettingsModal} />

  <HomeTargetLauncher
    bind:targetUrl
    bind:isAdultDeclared
    bind:showContextInputs
    bind:contextRituals
    bind:contextPlaylist
    bind:contextEnvies
    bind:userRituals
    bind:userPlaylist
    bind:userEnvies
    bind:phoneConsentGiven
    bind:analysisMode
    {isProbingPhone}
    {phoneProbeResult}
    {launchNotice}
    {platformWarning}
    {isPhoneInput}
    {isCompanyDomainInput}
    {hasActiveOrLoadedTask}
    bind:injectType
    bind:injectValue
    {injectCommanderEvidence}
    {launchAnalysis}
    {probePhoneAction}
    {openSettingsModal}
  />

  <div class="main-two-col">
    <div class="col-stack">
      <HomeAdvisorAndAgents
        {SOVEREIGNS}
        {FIELD_AGENTS}
        {selectedAgentId}
        {chatMessages}
        bind:inputMessage
        {isSending}
        bind:injectType
        bind:injectValue
        bind:injectTargetAgent
        bind:injectNote
        {isInjecting}
        {injectHistory}
        bind:overrideFact
        bind:overrideTag
        {overrideBusy}
        {overrideNotice}
        {routingData}
        {statusSourceText}
        {sourceDescriptions}
        bind:expertPanelsOpen
        bind:manualOpen
        {scopedRuns}
        {activeTaskAgentIds}
        {liveRunModels}
        {channelStatusList}
        {rackSlotSummary}
        {selectAgent}
        {formatPresetWithTarget}
        {sendAspasiaMessage}
        {injectCommanderEvidence}
        {submitOperatorOverride}
        {routeChain}
        {routeTier}
        {routeSource}
      />
    </div>

    <div class="col-stack">
      <HomeDecisionBrief
        {PILLARS}
        {pillarSummaries}
        {getPillarHasData}
        {openHistoryModal}
        {jurors}
        {decisionView}
        {hasActiveOrLoadedTask}
        bind:pillarsPreviewOpen
        bind:rawEvidenceOpen
        {followerAudit}
        {timingForensics}
        {depthReport}
        {visualEvidence}
        {shadowProfile}
        {osintFootprint}
        {resonanceCalc}
        {lifeRupture}
        {taskChanges}
        {evidenceChain}
        {keyEngineCoverageText}
      />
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
