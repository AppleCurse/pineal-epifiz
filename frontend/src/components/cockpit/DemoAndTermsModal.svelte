<script lang="ts">
  import Icon from '../Icon.svelte';

  export let showDemoModal: boolean = false;
  export let demoLoading: boolean = false;
  export let demoError: string = '';
  export let legalError: string = '';
  export let onRetryDemo: () => void = () => {};
  export let onRetryLegal: () => void = () => {};
  export let demoData: any = null;
  export let selectedDemoReport: any = null;
  export let showTermsModal: boolean = false;
  export let legalNotice: any = null;

  export let onCloseDemo: () => void = () => {};
  export let onSelectDemoReport: (id: string) => void = () => {};
  export let onCloseTerms: () => void = () => {};

  function pillarStatusLabel(status: string): string {
    switch ((status || '').toUpperCase()) {
      case 'OBSERVED':
        return 'Veri Alındı';
      case 'PARTIAL':
      case 'WEAK':
        return 'Kısmi Veri';
      case 'LOW_POWER':
        return 'Düşük Örneklem';
      case 'NOT_OBSERVED_IN_SAMPLE':
        return 'Örneklemde Görülmedi';
      case 'NO_DATA':
      case 'INSUFFICIENT_DATA':
        return 'Veri Yok';
      default:
        return status || 'Belirsiz';
    }
  }

  function severityLabel(sev: string): string {
    switch ((sev || '').toUpperCase()) {
      case 'HIGH':
        return 'Yüksek Önem';
      case 'MEDIUM':
        return 'Orta Önem';
      case 'LOW':
        return 'Düşük Önem';
      default:
        return sev || 'Not';
    }
  }
</script>

{#if showDemoModal}
  <div class="modal-backdrop" role="presentation" on:click|self={onCloseDemo}>
    <div class="modal-dialog" role="dialog" aria-modal="true" aria-label="Örnek Raporlar ve Vitrin">
      <header class="modal-header">
        <div>
          <h3>Örnek Çalışmalar (Demo Vitrini)</h3>
          <p class="modal-sub">Herhangi bir anahtar veya kurulum gerektirmeden sistemin nasıl sonuç çıkardığını görebilirsiniz.</p>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" on:click={onCloseDemo} aria-label="Kapat">
          <Icon name="close" size={1} />
        </button>
      </header>

      <div class="modal-body">
        {#if demoError}<div role="alert">{demoError} <button type="button" on:click={onRetryDemo}>Tekrar Dene</button></div>{/if}
        {#if demoLoading}
          <div class="empty-state">Örnek vitrin yükleniyor...</div>
        {:else if demoData}
          {#if demoData.headline || demoData.summary}
            <div class="alert-banner ok">
              <div>
                {#if demoData.headline}<strong>{demoData.headline}</strong>{/if}
                {#if demoData.summary}<p>{demoData.summary}</p>{/if}
              </div>
            </div>
          {/if}

          {#if Array.isArray(demoData.reports) && demoData.reports.length > 0}
            <div class="demo-list">
              {#each demoData.reports as rep}
                <button
                  type="button"
                  class="demo-card"
                  class:selected={selectedDemoReport?.id === (rep.id || rep.report_id)}
                  on:click={() => onSelectDemoReport(rep.id || rep.report_id)}
                >
                  <strong>{rep.title || rep.name || rep.id}</strong>
                  <span>{rep.subtitle || rep.summary || 'İçeriği açmak için tıklayın'}</span>
                </button>
              {/each}
            </div>
          {/if}

          {#if selectedDemoReport}
            <div class="detail-box" data-testid="demo-report-card">
              <div class="demo-report-head">
                <div>
                  <h4>{selectedDemoReport.title || 'Örnek Rapor İçeriği'}</h4>
                  {#if selectedDemoReport.subtitle}
                    <p class="demo-report-sub">{selectedDemoReport.subtitle}</p>
                  {/if}
                </div>
                {#if selectedDemoReport.subject_label}
                  <span class="demo-pill">{selectedDemoReport.subject_label}</span>
                {/if}
              </div>

              {#if selectedDemoReport.notice}
                <div class="alert-banner warn">
                  <span>{selectedDemoReport.notice}</span>
                </div>
              {/if}

              {#if selectedDemoReport.confidence}
                <div class="demo-section">
                  <div class="demo-meta-row">
                    <strong>{selectedDemoReport.confidence.label || 'Kapsam Özeti'}</strong>
                    {#if selectedDemoReport.scenario}
                      <span>{selectedDemoReport.scenario}</span>
                    {/if}
                  </div>
                  {#if selectedDemoReport.confidence.caveat}
                    <p class="demo-caveat">{selectedDemoReport.confidence.caveat}</p>
                  {/if}
                </div>
              {/if}

              {#if Array.isArray(selectedDemoReport.findings) && selectedDemoReport.findings.length > 0}
                <div class="demo-section">
                  <h5>Öne Çıkan Bulgular</h5>
                  <div class="demo-findings-list">
                    {#each selectedDemoReport.findings as f}
                      <div class="demo-finding-card">
                        <div class="demo-finding-top">
                          <strong>{f.title}</strong>
                          <span class="demo-badge">{severityLabel(f.severity)}</span>
                        </div>
                        {#if f.quote}
                          <p class="demo-quote">“{f.quote}”</p>
                        {/if}
                      </div>
                    {/each}
                  </div>
                </div>
              {/if}

              {#if Array.isArray(selectedDemoReport.pillars) && selectedDemoReport.pillars.length > 0}
                <div class="demo-section">
                  <h5>İnceleme Alanları Özeti</h5>
                  <div class="demo-pillar-grid">
                    {#each selectedDemoReport.pillars as p}
                      <div class="demo-pillar-item">
                        <div class="demo-finding-top">
                          <strong>{p.label}</strong>
                          <span class="demo-status">{pillarStatusLabel(p.status)}</span>
                        </div>
                        <p>{p.summary}</p>
                      </div>
                    {/each}
                  </div>
                </div>
              {/if}

              {#if Array.isArray(selectedDemoReport.limitations) && selectedDemoReport.limitations.length > 0}
                <div class="demo-section">
                  <h5>Bilinen Sınırlar</h5>
                  <ul class="demo-limits">
                    {#each selectedDemoReport.limitations as lim}
                      <li>{lim}</li>
                    {/each}
                  </ul>
                </div>
              {/if}
            </div>
          {/if}
        {:else if !demoError}
          <div class="empty-state">Gösterilecek örnek kayıt bulunamadı.</div>
        {/if}
      </div>

      <footer class="modal-footer">
        <button type="button" class="btn btn-ghost" on:click={onCloseDemo}>Kapat</button>
      </footer>
    </div>
  </div>
{/if}

{#if showTermsModal}
  <div class="modal-backdrop" role="presentation" on:click|self={onCloseTerms}>
    <div class="modal-dialog" role="dialog" aria-modal="true" aria-label="Kullanım Kuralları ve Yasal Uyarı">
      <header class="modal-header">
        <div>
          <h3>Kullanım Kuralları ve Sorumluluk Beyanı</h3>
          <p class="modal-sub">Bu sistemi kullanırken uyulması gereken temel gizlilik ve güvenlik ilkeleri.</p>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" on:click={onCloseTerms} aria-label="Kapat">
          <Icon name="close" size={1} />
        </button>
      </header>

      <div class="modal-body">
        {#if legalError}<div role="alert">{legalError} <button type="button" on:click={onRetryLegal}>Tekrar Dene</button></div>{/if}
        {#if legalNotice}
          <div class="terms-stack">
            {#if legalNotice.headline}
              <div class="alert-banner warn"><strong>{legalNotice.headline}</strong></div>
            {/if}
            {#if legalNotice.consent_declaration}
              <div class="term-item">
                <strong>Açık Rıza İlkesi</strong>
                <p>{legalNotice.consent_declaration}</p>
              </div>
            {/if}
            {#if legalNotice.minor_protection}
              <div class="term-item">
                <strong>18 Yaş Altı Koruması</strong>
                <p>{legalNotice.minor_protection}</p>
              </div>
            {/if}
            {#if legalNotice.usage_terms}
              <div class="term-item">
                <strong>Kullanım Şartları</strong>
                <p>{legalNotice.usage_terms}</p>
              </div>
            {/if}
            {#if legalNotice.disclaimer}
              <div class="term-item">
                <strong>Sorumluluk Bildirimi</strong>
                <p>{legalNotice.disclaimer}</p>
              </div>
            {/if}
          </div>
        {:else if !legalError}
          <div class="empty-state">Yasal bildirim metni sunucudan alınamadı; yine de analiz için açık rıza ve 18+ beyanı gereklidir.</div>
        {/if}
      </div>

      <footer class="modal-footer">
        <button type="button" class="btn btn-primary" on:click={onCloseTerms}>Okudum, Anladım</button>
      </footer>
    </div>
  </div>
{/if}

<style>
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(2, 6, 23, 0.7);
    backdrop-filter: blur(4px);
    z-index: 65;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }

  .modal-dialog {
    width: 100%;
    max-width: 700px;
    max-height: 86vh;
    background: var(--bg-surface);
    backdrop-filter: blur(18px);
    border: 1px solid var(--border-strong);
    border-radius: 14px;
    box-shadow: var(--shadow-md);
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  :global([data-theme='dark']) .modal-dialog {
    background: rgba(30, 14, 11, 0.92);
  }

  .modal-header {
    padding: 16px 20px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .modal-header h3 {
    font-size: 16px;
    font-weight: 700;
  }

  .modal-sub {
    margin-top: 4px;
    font-size: 12.5px;
    color: var(--text-muted);
  }

  .modal-body {
    padding: 18px 20px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .demo-list,
  .terms-stack {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .demo-card,
  .term-item {
    text-align: left;
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    color: var(--text-primary);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .demo-card {
    cursor: pointer;
  }

  .demo-card:hover {
    border-color: var(--accent);
    background: var(--bg-hover);
  }

  .demo-card span,
  .term-item p {
    font-size: 12.5px;
    color: var(--text-secondary);
    line-height: 1.5;
  }

  .detail-box {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 14px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
  }

  .demo-card.selected {
    border-color: var(--accent);
  }

  .demo-report-head,
  .demo-finding-top,
  .demo-meta-row {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .demo-report-head h4 {
    font-size: 15px;
    font-weight: 700;
  }

  .demo-report-sub,
  .demo-caveat {
    font-size: 12px;
    color: var(--text-muted);
    margin-top: 3px;
  }

  .demo-pill,
  .demo-badge,
  .demo-status {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--bg-input);
    color: var(--text-secondary);
  }

  .demo-section {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .demo-section h5 {
    font-size: 12.5px;
    font-weight: 700;
    color: var(--accent);
  }

  .demo-findings-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .demo-finding-card,
  .demo-pillar-item {
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--bg-input);
    font-size: 12.5px;
    line-height: 1.45;
  }

  .demo-quote {
    margin-top: 4px;
    color: var(--text-secondary);
    font-style: italic;
  }

  .demo-pillar-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 8px;
  }

  .demo-pillar-item p {
    margin-top: 4px;
    font-size: 12px;
    color: var(--text-secondary);
  }

  .demo-limits {
    padding-left: 18px;
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.5;
  }

  .modal-footer {
    padding: 14px 20px;
    border-top: 1px solid var(--border);
    display: flex;
    justify-content: flex-end;
    background: var(--bg-elevated);
  }
</style>
