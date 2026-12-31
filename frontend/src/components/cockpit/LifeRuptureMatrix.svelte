<script lang="ts">
  import { lifeRuptureStatusLabel } from '../../lib/epistemic';

  export let lifeRupture: any = null;
  export let waveEngines: any = null;

  const AXIS_LABELS: Record<string, string> = {
    temporal_rhythm: 'Zamansal Ritim',
    linguistic_affect: 'Dilsel Duygulanım',
    lexical_diversity: 'Sözcük Çeşitliliği',
    social_graph: 'Sosyal Etkileşim',
    visual_cadence: 'Görsel Tempo',
    semantic_shift: 'Anlamsal Kayma',
    volume_burst: 'Yoğunluk Patlaması',
  };

  function formatWindowRange(start?: string, end?: string): string {
    if (!start && !end) return '—';
    const s = start ? String(start).slice(0, 10) : '?';
    const e = end ? String(end).slice(0, 10) : '?';
    return `${s} → ${e}`;
  }

  $: axisEntries = (() => {
    const raw =
      lifeRupture?.axes ||
      lifeRupture?.family_statuses ||
      lifeRupture?.families ||
      null;
    if (!raw || typeof raw !== 'object') return [];
    return Object.entries(raw).map(([key, val]: [string, any]) => ({
      key,
      label: AXIS_LABELS[key] || key,
      status: typeof val === 'string' ? val : String(val?.status || val?.state || '—'),
      score: typeof val === 'object' && val?.z_score != null ? Number(val.z_score) : null,
      detail: typeof val === 'object' ? (val?.summary || val?.reason || '') : '',
    }));
  })();

  $: isShortHorizon = Boolean(
    waveEngines?.short_horizon_exploratory ||
      waveEngines?.spectrum?.short_horizon_exploratory ||
      lifeRupture?.short_horizon_exploratory
  );
</script>

{#if lifeRupture}
  <div class="life-rupture-inline" data-testid="life-rupture-card">
    <div class="section-head" style="margin-bottom: 4px;">
      <div>
        <strong style="font-size: 13px;">Yaşam Kırılması &amp; Zaman İçindeki Değişim</strong>
        <p class="ag-meta">
          Kişiyi başkalarıyla değil, kendi geçmiş gözlem çizgisiyle karşılaştırır; psikolojik teşhis veya neden iddiası üretmez.
        </p>
      </div>
      <div style="display: flex; gap: 6px; align-items: center; flex-wrap: wrap;">
        {#if isShortHorizon}
          <span class="pill pill-warn" data-testid="short-horizon-badge">Kısa Ufuk (Keşifsel)</span>
        {/if}
        <span
          class="pill"
          class:pill-ok={['CONFIRMED_CLUSTER', 'RUPTURE_CONFIRMED', 'NO_CLUSTER', 'NO_RUPTURE'].includes(String(lifeRupture.status || '').toUpperCase())}
          class:pill-warn={['INSUFFICIENT_EVIDENCE', 'INSUFFICIENT_DATA', 'INSUFFICIENT_BASELINE', 'CANDIDATE_CLUSTER', 'RUPTURE_CANDIDATE', 'RUPTURE_CONFOUNDED_BY_MEDIUM_CHANGE'].includes(String(lifeRupture.status || '').toUpperCase())}
        >
          {lifeRuptureStatusLabel(lifeRupture.status)}
        </span>
      </div>
    </div>

    <div class="rupture-metrics">
      <span>Bağımsız Sinyal: <strong>{lifeRupture.confirmed_independent_signal_count ?? 0}</strong></span>
      <span>İncelenen Eksen: <strong>{lifeRupture.family_count ?? (axisEntries.length || 0)}</strong></span>
      {#if lifeRupture.persistence_days != null}
        <span>Süreklilik: <strong>{lifeRupture.persistence_days} gün</strong></span>
      {/if}
      <span>Başlangıç Dönemi: <strong>{formatWindowRange(lifeRupture.baseline_window_start, lifeRupture.baseline_window_end)}</strong></span>
      <span>Sapma Dönemi: <strong>{formatWindowRange(lifeRupture.cluster_window_start || lifeRupture.target_window_start, lifeRupture.cluster_window_end || lifeRupture.target_window_end)}</strong></span>
    </div>

    {#if axisEntries.length > 0}
      <div class="axes-matrix" data-testid="life-rupture-axes-matrix">
        {#each axisEntries as ax}
          <div class="axis-cell">
            <span class="axis-name">{ax.label}</span>
            <span class="axis-status code-mono">{ax.status}</span>
            {#if ax.score !== null && Number.isFinite(ax.score)}
              <span class="axis-score code-mono">z={ax.score.toFixed(2)}</span>
            {/if}
          </div>
        {/each}
      </div>
    {/if}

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

<style>
  .axes-matrix {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(155px, 1fr));
    gap: 6px;
    margin: 8px 0;
  }
  .axis-cell {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 6px 8px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--bg-surface);
    font-size: 11.5px;
  }
  .axis-name {
    font-weight: 600;
    color: var(--text-primary);
  }
  .axis-status {
    font-size: 10.5px;
    color: var(--text-secondary);
  }
  .axis-score {
    font-size: 10.5px;
    color: var(--accent);
  }
</style>
