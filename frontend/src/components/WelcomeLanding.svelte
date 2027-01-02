<script lang="ts">
  import Icon from './Icon.svelte';
  import { apiFetch, formatApiError } from '../store';

  export let onEnter: () => void = () => {};

  const SHOWCASE_VIEWS = [
    {
      id: 'observatory',
      label: 'Gözlemevi',
      src: '/assets/observatory/observatory-hero.webp',
      alt: 'Pineal Epifiz ana konsol görünümü',
      caption: 'Kaynak · Bağlam · Korelasyon · Doğrulama ekseninde canlı ölçüm.',
    },
    {
      id: 'core',
      label: 'Çekirdek',
      src: '/assets/observatory/observatory-core.png',
      alt: 'Pineal Epifiz çok ajanlı iz alanı görünümü',
      caption: 'Çok ajanlı iz alanı, zaman çizelgesi ve kanıt matrisi.',
    },
    {
      id: 'pillars',
      label: '7 Eksen',
      src: '/assets/observatory/observatory-v9.jpg',
      alt: 'Pineal Epifiz yedi eksen ve ajan zinciri konsolu',
      caption: 'Yedi dalga motoru ve yaşam kırılması katmanı.',
    },
    {
      id: 'telemetry',
      label: 'Telemetri',
      src: '/assets/observatory/observatory-telemetry.webp',
      alt: 'Pineal Epifiz belirsizlik göstergeleri ve kasa mührü',
      caption: 'Kasa mührü, belirsizlik kadranları ve donanım denetimi.',
    },
  ] as const;

  let activeViewIndex = 0;
  $: activeView = SHOWCASE_VIEWS[activeViewIndex];

  let loadingDemo = false;
  let demoError: string | null = null;
  let demoSummaries: Array<{ id: string; title: string; scenario?: string }> = [];
  let activeDemoReport: any = null;
  let showDemoPanel = false;

  function enterWithKey() {
    try {
      localStorage.setItem('pineal_welcome_seen', '1');
    } catch {
      /* gizli modda sessizce geç */
    }
    onEnter();
  }

  async function loadDemoDetail(reportId: string) {
    const res = await apiFetch(`/api/public/demo-reports/${encodeURIComponent(reportId)}`);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(formatApiError(data, `Örnek rapor yüklenemedi (${res.status}).`));
    }
    activeDemoReport = data;
  }

  async function openPublicDemo() {
    if (loadingDemo) return;
    loadingDemo = true;
    demoError = null;
    try {
      const listRes = await apiFetch('/api/public/demo-reports');
      const listData = await listRes.json().catch(() => ({}));
      if (!listRes.ok || !Array.isArray(listData?.reports) || listData.reports.length === 0) {
        demoError = formatApiError(listData, 'Örnek inceleme şu an yüklenemedi.');
        return;
      }
      demoSummaries = listData.reports;
      await loadDemoDetail(demoSummaries[0].id);
      showDemoPanel = true;
    } catch (err: any) {
      demoError = err?.message || 'Örnek inceleme yüklenirken bağlantı hatası oluştu.';
    } finally {
      loadingDemo = false;
    }
  }

  async function switchDemoReport(reportId: string) {
    if (loadingDemo || activeDemoReport?.id === reportId) return;
    loadingDemo = true;
    demoError = null;
    try {
      await loadDemoDetail(reportId);
    } catch (err: any) {
      demoError = err?.message || 'Örnek rapor değiştirilemedi.';
    } finally {
      loadingDemo = false;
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

      <h1 id="welcome-heading" class="welcome-title">Bakmaz. Ölçer.</h1>
      <p class="welcome-subtitle">Tahmin etmez, kanıtlar. Kanıt yetmezse susar.</p>

      <p class="welcome-lead">
        Pineal Epifiz, herkese açık profil verilerini inceler ve her bulgunun yanında kanıtını
        gösterir. Bilmediği yerde boşluk doldurmaz, "kanıt yetersiz" der.
      </p>

      <div class="welcome-cta-block">
        <div class="welcome-actions">
          <button
            type="button"
            class="btn-brass-primary"
            data-testid="welcome-demo-btn"
            disabled={loadingDemo}
            on:click={openPublicDemo}
          >
            <Icon name="sparkle" size={0.95} />
            <span>{loadingDemo ? 'Örnek İnceleme Açılıyor...' : 'Örnek incelemeyi aç'}</span>
          </button>

          <button
            type="button"
            class="btn-brass-quiet"
            data-testid="welcome-enter-btn"
            disabled={loadingDemo}
            on:click={enterWithKey}
          >
            <span>Erişim şifrem var</span>
          </button>
        </div>
        <p class="demo-disclaimer">Örnek veriler kurgudur, gerçek bir kişiye ait değildir.</p>
      </div>

      {#if demoError}
        <p class="welcome-error" role="alert">{demoError}</p>
      {/if}

      <ul class="welcome-pillars" aria-label="Temel ilkeler">
        <li class="pillar-item">
          <strong>Kanıtlı</strong>
          <span>Her sonucun dayanağını görürsün.</span>
        </li>
        <li class="pillar-item">
          <strong>Tutarlı</strong>
          <span>Aynı veriyle ölçüm aynı sonucu verir.</span>
        </li>
        <li class="pillar-item">
          <strong>Mühürlü</strong>
          <span>Rapor sonradan değiştirilirse anlaşılır.</span>
        </li>
      </ul>

      <p class="nonclinical-footer">Kişilik ya da ruh sağlığı teşhisi koymaz.</p>
    </div>

    <div class="frame-right">
      {#if showDemoPanel && activeDemoReport}
        <div class="demo-report-bezel" data-testid="welcome-demo-report">
          <div class="viewport-header">
            <span class="demo-badge">KURGU ÖRNEK · ŞİFRESİZ ÖNİZLEME</span>
            <button
              type="button"
              class="viewport-tab"
              on:click={() => (showDemoPanel = false)}
            >
              Görünüme Dön
            </button>
          </div>

          {#if demoSummaries.length > 1}
            <div class="viewport-tabs" role="tablist" aria-label="Örnek senaryolar">
              {#each demoSummaries as item, i}
                <button
                  type="button"
                  role="tab"
                  class="viewport-tab"
                  class:active={activeDemoReport.id === item.id}
                  aria-selected={activeDemoReport.id === item.id}
                  on:click={() => switchDemoReport(item.id)}
                >
                  Örnek {i + 1}
                </button>
              {/each}
            </div>
          {/if}

          <div class="demo-body">
            <h2 class="demo-title">{activeDemoReport.title}</h2>
            <p class="demo-sub">{activeDemoReport.subject_label} · {activeDemoReport.scenario}</p>

            {#if Array.isArray(activeDemoReport.evidence_chain)}
              <ul class="demo-evidence-list">
                {#each activeDemoReport.evidence_chain as ev}
                  <li class="demo-ev-card">
                    <div class="ev-top">
                      <span class="ev-agent">{ev.agent}</span>
                      <span class="ev-status">{ev.result?.verification || 'DOĞRULANDI'}</span>
                    </div>
                    <strong class="ev-claim">{ev.result?.claim}</strong>
                    <span class="ev-quote">"{ev.result?.quote}"</span>
                  </li>
                {/each}
              </ul>
            {/if}

            {#if Array.isArray(activeDemoReport.limitations) && activeDemoReport.limitations.length > 0}
              <div class="demo-limits">
                <span class="limits-title">Kanıt yetersiz / bilinçli sınırlar:</span>
                <ul>
                  {#each activeDemoReport.limitations.slice(0, 2) as lim}
                    <li>{lim}</li>
                  {/each}
                </ul>
              </div>
            {/if}
          </div>
        </div>
      {:else}
        <div class="viewport-bezel">
          <div class="viewport-header">
            <span class="viewport-tag">PİNEAL EPİFİZ</span>
            <div class="viewport-tabs" role="group" aria-label="Görünümler">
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
            <img src={activeView.src} alt={activeView.alt} class="viewport-img" decoding="async" />
            <div class="viewport-vignette" aria-hidden="true"></div>
            <p class="viewport-caption">{activeView.caption}</p>
          </div>
        </div>
      {/if}
    </div>
  </div>
</section>

<style>
  .welcome-shell { position: relative; flex: 1 1 auto; min-height: 100%; overflow-y: auto; display: grid; place-items: center; padding: clamp(16px, 3vw, 36px) clamp(14px, 3vw, 28px); background: #0b0706 var(--hero-bg) center / cover; }
  .welcome-backdrop { position: absolute; inset: 0; background: radial-gradient(circle at 45% 40%, rgba(16, 10, 8, 0.72) 0%, rgba(8, 4, 3, 0.95) 82%), linear-gradient(180deg, rgba(10, 6, 5, 0.84) 0%, rgba(8, 4, 3, 0.97) 100%); backdrop-filter: blur(6px); pointer-events: none; }
  .observatory-frame { position: relative; z-index: 1; width: min(1160px, 100%); display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: clamp(20px, 3vw, 36px); align-items: center; background: rgba(18, 10, 8, 0.88); border: 1px solid rgba(212, 181, 106, 0.44); border-radius: 18px; padding: clamp(22px, 3vw, 36px); box-shadow: 0 28px 80px -20px rgba(0, 0, 0, 0.94), inset 0 1px 0 rgba(236, 206, 134, 0.2), inset 0 0 40px rgba(0, 0, 0, 0.55); }
  .frame-left { display: flex; flex-direction: column; gap: 14px; }
  .welcome-eyebrow { display: inline-flex; align-items: center; gap: 8px; width: fit-content; padding: 5px 12px; border-radius: 999px; background: rgba(212, 181, 106, 0.12); border: 1px solid rgba(212, 181, 106, 0.36); color: #e4c77b; font-size: 11px; font-weight: 700; letter-spacing: 0.1em; }
  .status-led { width: 8px; height: 8px; border-radius: 50%; background: #58d68d; box-shadow: 0 0 8px rgba(88, 214, 141, 0.9); }
  .welcome-title { margin: 0; font-size: clamp(1.9rem, 3.2vw, 2.65rem); line-height: 1.1; color: #f9f2e4; font-weight: 800; letter-spacing: -0.02em; }

  .welcome-subtitle {
    margin: 0;
    font-size: clamp(1.02rem, 1.5vw, 1.18rem);
    font-weight: 600;
    color: #e4c77b;
  }

  .welcome-lead {
    margin: 0;
    font-size: 0.95rem;
    line-height: 1.6;
    color: #d7cab5;
  }

  .welcome-cta-block { display: flex; flex-direction: column; gap: 6px; margin-top: 2px; }
  .welcome-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }

  .btn-brass-primary {
    min-height: 46px;
    padding: 10px 22px;
    border-radius: 10px;
    font-family: inherit;
    font-size: 0.96rem;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    background: linear-gradient(180deg, #e7ca7e 0%, #c49a43 100%);
    color: #17100a;
    border: 1px solid #f2da97;
    box-shadow: 0 6px 22px rgba(212, 181, 106, 0.28);
    transition: transform 140ms ease, filter 140ms ease;
  }

  .btn-brass-primary:hover:not(:disabled) { filter: brightness(1.06); transform: translateY(-1px); }

  .btn-brass-quiet {
    min-height: 40px;
    padding: 8px 14px;
    border-radius: 9px;
    font-family: inherit;
    font-size: 0.85rem;
    font-weight: 600;
    cursor: pointer;
    background: rgba(34, 20, 15, 0.85);
    color: #dfd2bc;
    border: 1px solid rgba(212, 181, 106, 0.34);
  }

  .btn-brass-quiet:hover:not(:disabled) {
    background: rgba(212, 181, 106, 0.14);
    border-color: #e4c77b;
    color: #f9f2e4;
  }

  .btn-brass-primary:focus-visible,
  .btn-brass-quiet:focus-visible,
  .viewport-tab:focus-visible { outline: 2px solid #e4c77b; outline-offset: 2px; }

  .btn-brass-primary:disabled,
  .btn-brass-quiet:disabled { opacity: 0.65; cursor: wait; }

  .demo-disclaimer { margin: 0; font-size: 0.78rem; color: #a8967f; }

  .welcome-error {
    margin: 0;
    padding: 9px 13px;
    border-radius: 10px;
    background: rgba(212, 100, 85, 0.16);
    border: 1px solid #d46455;
    color: #f8e5e2;
    font-size: 0.86rem;
  }

  .welcome-pillars {
    list-style: none;
    margin: 4px 0 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .pillar-item {
    background: rgba(31, 18, 14, 0.8);
    border: 1px solid rgba(212, 181, 106, 0.24);
    border-top: 2px solid #d4b56a;
    border-radius: 10px;
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .pillar-item strong { color: #f5ecdc; font-size: 0.88rem; }
  .pillar-item span { color: #b7a48c; font-size: 0.8rem; line-height: 1.4; }
  .nonclinical-footer { margin: 2px 0 0; font-size: 0.79rem; color: #9a8872; }

  .viewport-bezel,
  .demo-report-bezel {
    background: linear-gradient(180deg, #1b120f 0%, #100908 100%);
    border: 1px solid rgba(212, 181, 106, 0.46);
    border-radius: 14px;
    padding: 12px;
    box-shadow: 0 20px 44px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(238, 208, 134, 0.22);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .viewport-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .viewport-tag, .demo-badge { color: #d4b56a; font-size: 10px; font-weight: 700; letter-spacing: 0.1em; }
  .viewport-tabs { display: flex; gap: 4px; flex-wrap: wrap; }

  .viewport-tab {
    min-height: 28px;
    padding: 4px 10px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(212, 181, 106, 0.24);
    color: #cdbda6;
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
  }

  .viewport-tab.active { background: rgba(212, 181, 106, 0.22); border-color: #d4b56a; color: #f7efe0; }

  .viewport-screen {
    position: relative;
    border-radius: 10px;
    overflow: hidden;
    border: 1px solid rgba(212, 181, 106, 0.28);
    aspect-ratio: 16 / 10;
    background: #070404;
  }

  .viewport-img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .viewport-vignette { position: absolute; inset: 0; background: linear-gradient(180deg, transparent 52%, rgba(8, 5, 4, 0.92) 100%); pointer-events: none; }
  .viewport-caption { position: absolute; left: 12px; right: 12px; bottom: 10px; margin: 0; color: #efe3cf; font-size: 12px; font-weight: 600; text-shadow: 0 1px 4px rgba(0, 0, 0, 0.9); }

  .demo-body { display: flex; flex-direction: column; gap: 10px; max-height: 410px; overflow-y: auto; padding-right: 2px; }
  .demo-title { margin: 0; font-size: 1rem; color: #f7efe0; }
  .demo-sub { margin: 0; font-size: 0.78rem; color: #b7a48c; }
  .demo-evidence-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .demo-ev-card { background: rgba(30, 18, 14, 0.85); border: 1px solid rgba(212, 181, 106, 0.2); border-radius: 8px; padding: 8px 10px; display: flex; flex-direction: column; gap: 3px; }
  .ev-top { display: flex; justify-content: space-between; font-size: 10px; font-weight: 700; color: #d4b56a; }
  .ev-status { color: #58d68d; }
  .ev-claim { font-size: 0.83rem; color: #f5ecdc; }
  .ev-quote { font-size: 0.78rem; color: #c7b69f; font-style: italic; }
  .demo-limits { background: rgba(224, 169, 79, 0.08); border: 1px solid rgba(224, 169, 79, 0.26); border-radius: 8px; padding: 8px 10px; font-size: 0.78rem; color: #dfd2bc; }
  .limits-title { font-weight: 700; color: #e0a94f; display: block; margin-bottom: 4px; }
  .demo-limits ul { margin: 0; padding-left: 16px; display: flex; flex-direction: column; gap: 2px; }

  @media (max-width: 920px) {
    .observatory-frame { grid-template-columns: 1fr; }
    .welcome-pillars { grid-template-columns: 1fr; }
  }

  @media (prefers-reduced-motion: reduce) {
    .btn-brass-primary { transition: none; }
  }
</style>
