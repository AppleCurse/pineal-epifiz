<script lang="ts">
  import { get } from 'svelte/store';
  import Icon from './Icon.svelte';
  import { apiFetch, clientId, formatApiError, isProcessing, taskStatus } from '../store';
  import { buildSampleArchivePayload } from '../lib/sampleDossier';

  export let onEnter: () => void = () => {};

  const SHOWCASE_VIEWS = [
    {
      id: 'observatory',
      label: 'Gözlemevi',
      src: '/assets/observatory/observatory-hero.webp',
      alt: 'Pineal Epifiz ana konsol görünümü',
      caption: 'Kaynak · Bağlam · Korelasyon · Doğrulama ekseninde canlı gözlem.',
    },
    {
      id: 'core',
      label: 'Çekirdek',
      src: '/assets/observatory/observatory-core.png',
      alt: 'Pineal Core çok ajanlı analiz ve iz alanı görünümü',
      caption: 'Çok ajanlı iz alanı, zaman çizelgesi ve risk matrisi.',
    },
    {
      id: 'pillars',
      label: '7 Eksen',
      src: '/assets/observatory/observatory-v9.jpg',
      alt: 'Pineal v9 yedi sütun ve ajan zinciri konsolu',
      caption: 'Yedi dalga motoru ve yaşam kırılması katmanı.',
    },
    {
      id: 'telemetry',
      label: 'Telemetri',
      src: '/assets/observatory/observatory-telemetry.webp',
      alt: 'Pineal analog belirsizlik göstergeleri ve kasa kilidi',
      caption: 'Kasa mührü, belirsizlik kadranları ve donanım denetimi.',
    },
  ] as const;

  let activeViewIndex = 0;
  $: activeView = SHOWCASE_VIEWS[activeViewIndex];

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
      demoError = 'Sunucuya bağlanılamadı; yine de gözlemevine geçebilirsiniz.';
    } finally {
      runningDemo = false;
      isProcessing.set(false);
    }
  }
</script>

<section
  class="welcome-shell"
  aria-labelledby="welcome-heading"
  data-testid="welcome-landing"
  style="--hero-bg: url('/assets/observatory/observatory-hero.webp');"
>
  <div class="welcome-backdrop" aria-hidden="true"></div>

  <div class="observatory-frame">
    <div class="frame-left">
      <div class="welcome-eyebrow">
        <span class="status-led" aria-hidden="true"></span>
        <span>PİNEAL EPİFİZ</span>
      </div>

      <h1 id="welcome-heading" class="welcome-title">
        Tahmin yok. Uydurma yok.<br />Her adımda doğrulanabilir kanıt.
      </h1>

      <p class="welcome-lead">
        Sosyal medya arşivlerini veya zaman damgalı kayıtları yapay zekâya tahminde bulundurmadan
        inceler; aynı veriden her seferinde birebir aynı sonucu ve mühürlü raporu üretir.
      </p>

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
          class="btn-brass-primary"
          data-testid="welcome-demo-btn"
          disabled={runningDemo}
          on:click={runOneClickSample}
        >
          <Icon name="sparkle" size={0.95} />
          <span>{runningDemo ? 'Örnek İnceleme Hazırlanıyor...' : 'Tek Tıkla Örnek İnceleme Dene'}</span>
        </button>

        <button
          type="button"
          class="btn-brass-secondary"
          data-testid="welcome-enter-btn"
          disabled={runningDemo}
          on:click={markSeenAndEnter}
        >
          <span>Gözlemevine Gir</span>
          <Icon name="arrow-right" size={0.9} />
        </button>
      </div>
    </div>

    <div class="frame-right">
      <div class="viewport-bezel">
        <div class="viewport-header">
          <span class="viewport-tag">CANLI İSTASYON GÖRÜNÜMÜ</span>
          <div class="viewport-tabs" role="group" aria-label="İstasyon görünümleri">
            {#each SHOWCASE_VIEWS as view, idx}
              <button
                type="button"
                class="viewport-tab"
                class:active={activeViewIndex === idx}
                aria-pressed={activeViewIndex === idx}
                on:click={() => (activeViewIndex = idx)}
              >
                {view.label}
              </button>
            {/each}
          </div>
        </div>

        <div class="viewport-screen">
          <img
            src={activeView.src}
            alt={activeView.alt}
            class="viewport-img"
            loading="eager"
            decoding="async"
          />
          <div class="viewport-vignette" aria-hidden="true"></div>
          <p class="viewport-caption">{activeView.caption}</p>
        </div>
      </div>
    </div>
  </div>
</section>

<style>
  .welcome-shell {
    position: relative;
    flex: 1 1 auto;
    min-height: 100%;
    overflow-y: auto;
    display: grid;
    place-items: center;
    padding: clamp(18px, 3vw, 40px) clamp(14px, 3vw, 32px);
    background-color: #0b0706;
    background-image: var(--hero-bg);
    background-size: cover;
    background-position: center;
  }

  .welcome-backdrop {
    position: absolute;
    inset: 0;
    background:
      radial-gradient(circle at 50% 40%, rgba(16, 10, 8, 0.72) 0%, rgba(9, 5, 4, 0.94) 80%),
      linear-gradient(180deg, rgba(10, 6, 5, 0.85) 0%, rgba(10, 6, 5, 0.96) 100%);
    backdrop-filter: blur(6px);
    pointer-events: none;
  }

  .observatory-frame {
    position: relative;
    z-index: 1;
    width: min(1160px, 100%);
    display: grid;
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
    gap: clamp(20px, 3vw, 36px);
    align-items: center;
    background: rgba(18, 10, 8, 0.86);
    border: 1px solid rgba(212, 181, 106, 0.42);
    border-radius: 18px;
    padding: clamp(22px, 3.2vw, 38px);
    box-shadow:
      0 28px 80px -20px rgba(0, 0, 0, 0.92),
      inset 0 1px 0 rgba(236, 206, 134, 0.18),
      inset 0 0 40px rgba(0, 0, 0, 0.55);
  }

  .frame-left {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .welcome-eyebrow {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    width: fit-content;
    padding: 6px 13px;
    border-radius: 999px;
    background: rgba(212, 181, 106, 0.11);
    border: 1px solid rgba(212, 181, 106, 0.34);
    color: #e4c77b;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.09em;
  }

  .status-led {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #58d68d;
    box-shadow: 0 0 8px rgba(88, 214, 141, 0.9);
  }

  .welcome-title {
    margin: 0;
    font-size: clamp(1.55rem, 2.6vw, 2.2rem);
    line-height: 1.18;
    color: #f7efe0;
    font-weight: 700;
    letter-spacing: -0.01em;
  }

  .welcome-lead {
    margin: 0;
    font-size: 0.97rem;
    line-height: 1.6;
    color: #d6c8b2;
  }

  .welcome-pillars {
    list-style: none;
    margin: 4px 0 0;
    padding: 0;
    display: grid;
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .pillar-item {
    background: rgba(31, 18, 14, 0.78);
    border: 1px solid rgba(212, 181, 106, 0.22);
    border-left: 3px solid #d4b56a;
    border-radius: 10px;
    padding: 10px 14px;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .pillar-item strong {
    color: #f5ecdc;
    font-size: 0.9rem;
  }

  .pillar-item span {
    color: #b7a48c;
    font-size: 0.83rem;
    line-height: 1.4;
  }

  .welcome-error {
    margin: 0;
    padding: 10px 14px;
    border-radius: 10px;
    background: rgba(212, 100, 85, 0.16);
    border: 1px solid #d46455;
    color: #f8e5e2;
    font-size: 0.88rem;
  }

  .welcome-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 4px;
  }

  .btn-brass-primary,
  .btn-brass-secondary {
    min-height: 46px;
    padding: 10px 20px;
    border-radius: 10px;
    font-family: inherit;
    font-size: 0.93rem;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    cursor: pointer;
    transition: transform 140ms ease, filter 140ms ease, border-color 140ms ease;
  }

  .btn-brass-primary {
    background: linear-gradient(180deg, #e2c578 0%, #c49b46 100%);
    color: #17100a;
    border: 1px solid #f0d792;
    box-shadow: 0 6px 20px rgba(212, 181, 106, 0.25);
  }

  .btn-brass-primary:hover:not(:disabled) {
    filter: brightness(1.06);
    transform: translateY(-1px);
  }

  .btn-brass-secondary {
    background: rgba(34, 20, 15, 0.9);
    color: #f5ecdc;
    border: 1px solid rgba(212, 181, 106, 0.48);
  }

  .btn-brass-secondary:hover:not(:disabled) {
    background: rgba(212, 181, 106, 0.15);
    border-color: #e4c77b;
  }

  .btn-brass-primary:focus-visible,
  .btn-brass-secondary:focus-visible,
  .viewport-tab:focus-visible {
    outline: 2px solid #e4c77b;
    outline-offset: 2px;
  }

  .btn-brass-primary:disabled,
  .btn-brass-secondary:disabled {
    opacity: 0.65;
    cursor: wait;
  }

  .frame-right {
    display: flex;
    flex-direction: column;
  }

  .viewport-bezel {
    background: linear-gradient(180deg, #1b120f 0%, #100908 100%);
    border: 1px solid rgba(212, 181, 106, 0.46);
    border-radius: 14px;
    padding: 12px;
    box-shadow:
      0 20px 44px rgba(0, 0, 0, 0.72),
      inset 0 1px 0 rgba(238, 208, 134, 0.22);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .viewport-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }

  .viewport-tag {
    color: #c8ad72;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.1em;
  }

  .viewport-tabs {
    display: flex;
    gap: 4px;
    flex-wrap: wrap;
  }

  .viewport-tab {
    min-height: 28px;
    padding: 4px 10px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(212, 181, 106, 0.22);
    color: #cdbda6;
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
  }

  .viewport-tab.active {
    background: rgba(212, 181, 106, 0.22);
    border-color: #d4b56a;
    color: #f7efe0;
  }

  .viewport-screen {
    position: relative;
    border-radius: 10px;
    overflow: hidden;
    border: 1px solid rgba(212, 181, 106, 0.28);
    aspect-ratio: 16 / 10;
    background: #070404;
  }

  .viewport-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }

  .viewport-vignette {
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, transparent 52%, rgba(8, 5, 4, 0.92) 100%);
    pointer-events: none;
  }

  .viewport-caption {
    position: absolute;
    left: 12px;
    right: 12px;
    bottom: 10px;
    margin: 0;
    color: #efe3cf;
    font-size: 12px;
    font-weight: 600;
    text-shadow: 0 1px 4px rgba(0, 0, 0, 0.9);
  }

  @media (max-width: 920px) {
    .observatory-frame {
      grid-template-columns: 1fr;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .btn-brass-primary,
    .btn-brass-secondary {
      transition: none;
    }
  }
</style>
