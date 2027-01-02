<script lang="ts">
  import { get } from 'svelte/store';
  import Icon from './Icon.svelte';
  import { apiFetch, clientId, formatApiError, isProcessing, taskStatus } from '../store';
  import { buildSampleArchivePayload } from '../lib/sampleDossier';

  export let onEnter: () => void = () => {};

  let runningDemo = false;
  let demoError: string | null = null;

  function markSeenAndEnter() {
    try {
      localStorage.setItem('pineal_welcome_seen', '1');
    } catch {
      /* gizli modda sessizce geç */
    }
    onEnter();
  }

  async function runOneClickSample() {
    if (runningDemo) return;
    runningDemo = true;
    demoError = null;
    isProcessing.set(true);

    try {
      const sample = buildSampleArchivePayload();
      const cid = get(clientId) || 'default';
      const res = await apiFetch('/api/analyze/deterministic', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: cid,
          subject: sample.subject,
          subject_consent_declared: true,
          archive_filename: sample.archive_filename,
          archive_text: sample.archive_text,
          build_report: true,
          report_formats: ['markdown', 'pdf'],
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        demoError = formatApiError(data, `Örnek inceleme başlatılamadı (${res.status}).`);
        return;
      }
      taskStatus.set({
        ...data,
        task_phase: data.status === 'halted_evidence' ? 'halted_evidence' : 'completed',
        decision_state: data.status || 'completed',
      });
      markSeenAndEnter();
    } catch {
      demoError = 'Sunucuya bağlanılamadı; yine de çalışma alanına geçebilirsiniz.';
    } finally {
      runningDemo = false;
      isProcessing.set(false);
    }
  }
</script>

<section class="welcome-shell" aria-labelledby="welcome-heading" data-testid="welcome-landing">
  <div class="welcome-card">
    <div class="welcome-hero">
      <div class="welcome-copy">
        <div class="welcome-eyebrow">
          <Icon name="shield" size={0.9} />
          <span>ATLAS EPİFİZ · PİNEAL GÖZLEMEVİ</span>
        </div>

        <h1 id="welcome-heading" class="welcome-title">
          Tahmin yok. Uydurma yok. Her adımda doğrulanabilir kanıt.
        </h1>

        <p class="welcome-lead">
          Sosyal medya arşivlerini veya zaman damgalı kayıtları yapay zekâya tahminde bulundurmadan
          inceler; aynı veriden her seferinde birebir aynı sonucu ve mühürlü raporu üretir.
        </p>
      </div>

      <div class="observatory-seal" aria-hidden="true">
        <svg viewBox="0 0 180 180" class="seal-svg">
          <circle cx="90" cy="90" r="82" class="seal-ring-outer" />
          <circle cx="90" cy="90" r="64" class="seal-ring-mid" />
          <circle cx="90" cy="90" r="42" class="seal-ring-inner" />
          <circle cx="90" cy="90" r="18" class="seal-pupil" />
          <circle cx="90" cy="90" r="6" class="seal-core" />
          <text x="90" y="21" text-anchor="middle" class="seal-label">KAYNAK</text>
          <text x="162" y="94" text-anchor="middle" class="seal-label">BAĞLAM</text>
          <text x="90" y="168" text-anchor="middle" class="seal-label">DOĞRULAMA</text>
          <text x="18" y="94" text-anchor="middle" class="seal-label">ANALİZ</text>
        </svg>
      </div>
    </div>

    <ul class="welcome-pillars" aria-label="Temel özellikler">
      <li class="pillar-item">
        <strong>Kanıtsız hüküm vermez</strong>
        <span>Veri yetersizse uydurmak yerine açıkça durur ve nedenini söyler.</span>
      </li>
      <li class="pillar-item">
        <strong>Her seferinde aynı sonuç</strong>
        <span>Çekirdek analiz dış ağa kapalı ve matematiksel olarak tekrarlanabilirdir.</span>
      </li>
      <li class="pillar-item">
        <strong>Mühürlü PDF ve doğrulama</strong>
        <span>Üretilen rapor sonradan değiştirilmiş mi tek tıkla kontrol edilir.</span>
      </li>
    </ul>

    {#if demoError}
      <p class="welcome-error" role="alert">{demoError}</p>
    {/if}

    <div class="welcome-actions">
      <button
        type="button"
        class="btn-primary"
        data-testid="welcome-demo-btn"
        disabled={runningDemo}
        on:click={runOneClickSample}
      >
        <Icon name="sparkle" size={0.95} />
        <span>{runningDemo ? 'Örnek İnceleme Hazırlanıyor...' : 'Tek Tıkla Örnek İnceleme Dene'}</span>
      </button>

      <button
        type="button"
        class="btn-secondary"
        data-testid="welcome-enter-btn"
        disabled={runningDemo}
        on:click={markSeenAndEnter}
      >
        <span>Kendi Verimle Başla</span>
        <Icon name="arrow-right" size={0.9} />
      </button>
    </div>
  </div>
</section>

<style>
  .welcome-shell {
    flex: 1 1 auto;
    min-height: 100%;
    overflow-y: auto;
    display: grid;
    place-items: center;
    padding: clamp(20px, 4vw, 48px) clamp(16px, 3vw, 32px);
    background:
      radial-gradient(circle at 20% 15%, var(--accent-soft), transparent 48%),
      var(--bg-app);
  }

  .welcome-card {
    width: min(860px, 100%);
    background: var(--bg-surface);
    border: 1px solid var(--border-strong);
    border-radius: 16px;
    padding: clamp(24px, 4vw, 42px);
    box-shadow: var(--shadow-md);
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .welcome-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
    flex-wrap: wrap;
  }

  .welcome-copy {
    flex: 1 1 420px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .observatory-seal {
    flex: 0 0 156px;
    width: 156px;
    height: 156px;
    display: grid;
    place-items: center;
    margin-inline: auto;
  }

  .seal-svg {
    width: 100%;
    height: 100%;
  }

  .seal-ring-outer,
  .seal-ring-mid,
  .seal-ring-inner {
    fill: none;
    stroke: var(--accent);
  }

  .seal-ring-outer {
    stroke-width: 1.5;
    opacity: 0.45;
  }

  .seal-ring-mid {
    stroke-width: 2;
    stroke-dasharray: 6 4;
    opacity: 0.75;
  }

  .seal-ring-inner {
    stroke-width: 1.5;
    opacity: 0.55;
  }

  .seal-pupil {
    fill: var(--accent-soft);
    stroke: var(--accent);
    stroke-width: 1.5;
  }

  .seal-core {
    fill: var(--accent);
  }

  .seal-label {
    fill: var(--text-muted);
    font-size: 8px;
    font-weight: 700;
    letter-spacing: 0.14em;
  }

  .welcome-eyebrow {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    width: fit-content;
    padding: 6px 12px;
    border-radius: 999px;
    background: var(--accent-soft);
    border: 1px solid var(--border);
    color: var(--accent);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.06em;
  }

  .welcome-title {
    margin: 0;
    font-size: clamp(1.5rem, 3vw, 2.25rem);
    line-height: 1.2;
    color: var(--text-primary);
    font-weight: 700;
  }

  .welcome-lead {
    margin: 0;
    font-size: clamp(0.98rem, 1.4vw, 1.08rem);
    line-height: 1.6;
    color: var(--text-secondary);
    max-width: 65ch;
  }

  .welcome-pillars {
    list-style: none;
    margin: 4px 0 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 12px;
  }

  .pillar-item {
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .pillar-item strong {
    color: var(--text-primary);
    font-size: 0.95rem;
  }

  .pillar-item span {
    color: var(--text-muted);
    font-size: 0.87rem;
    line-height: 1.45;
  }

  .welcome-error {
    margin: 0;
    padding: 10px 14px;
    border-radius: 10px;
    background: var(--danger-soft);
    border: 1px solid var(--danger);
    color: var(--text-primary);
    font-size: 0.9rem;
  }

  .welcome-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 4px;
  }

  .btn-primary,
  .btn-secondary {
    min-height: 46px;
    padding: 10px 20px;
    border-radius: 10px;
    font-family: inherit;
    font-size: 0.95rem;
    font-weight: 600;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    cursor: pointer;
    transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease;
  }

  .btn-primary {
    background: var(--accent);
    color: var(--accent-contrast);
    border: 1px solid var(--accent);
  }

  .btn-primary:hover:not(:disabled) {
    background: var(--accent-hover);
    border-color: var(--accent-hover);
  }

  .btn-secondary {
    background: var(--bg-elevated);
    color: var(--text-primary);
    border: 1px solid var(--border-strong);
  }

  .btn-secondary:hover:not(:disabled) {
    background: var(--bg-hover);
    border-color: var(--accent);
  }

  .btn-primary:focus-visible,
  .btn-secondary:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  .btn-primary:disabled,
  .btn-secondary:disabled {
    opacity: 0.65;
    cursor: wait;
  }

  @media (prefers-reduced-motion: reduce) {
    .btn-primary,
    .btn-secondary {
      transition: none;
    }
  }
</style>
