<script lang="ts">
  import { get } from 'svelte/store';
  import Icon from '../Icon.svelte';
  import { apiFetch, clientId, formatApiError, isProcessing, taskStatus } from '../../store';

  export let analysisMode: 'deterministic' | 'full_llm' = 'deterministic';
  export let subjectHandle: string = '';
  export let isAdultDeclared: boolean = false;
  export let onNotice: (notice: { tone: 'err' | 'warn' | 'ok'; text: string } | null) => void = () => {};

  let intakeTab: 'handle' | 'archive' | 'dossier' = 'handle';
  let archiveText: string = '';
  let archiveFilename: string = '';
  let dossierJsonText: string = '';
  let runningDet: boolean = false;

  let verifyState: { ok: boolean; status?: string; sha256?: string; message?: string } | null = null;
  let verifying: boolean = false;
  let downloadingName: string | null = null;

  $: reportPkg = ($taskStatus as any)?.report_package || null;
  $: availableArtifacts = Array.isArray(reportPkg?.artifacts)
    ? (reportPkg.artifacts as Array<{ name?: string; available?: boolean }>).filter(
        (a) => Boolean(a?.available && a?.name)
      )
    : [];

  function onArchiveFileSelected(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input?.files?.[0];
    if (!file) return;
    archiveFilename = file.name;
    const reader = new FileReader();
    reader.onload = () => {
      archiveText = typeof reader.result === 'string' ? reader.result : '';
    };
    reader.readAsText(file);
  }

  async function runDeterministicAnalysis() {
    if (runningDet || !isAdultDeclared) return;
    const cid = get(clientId) || 'default';
    const body: Record<string, any> = {
      client_id: cid,
      subject: subjectHandle.trim().replace(/^@/, ''),
      subject_consent_declared: isAdultDeclared,
      build_report: true,
      report_formats: ['markdown', 'pdf'],
    };

    if (intakeTab === 'archive') {
      if (!archiveText.trim()) {
        onNotice({ tone: 'err', text: 'Lütfen bir arşiv dosyası seçin veya metin yapıştırın (JSON / tweets.js / CSV / JSONL).' });
        return;
      }
      body.archive_text = archiveText;
      body.archive_filename = archiveFilename || 'archive.json';
    } else if (intakeTab === 'dossier') {
      try {
        body.target_profile = JSON.parse(dossierJsonText || '{}');
      } catch {
        onNotice({ tone: 'err', text: 'Dossier JSON geçerli bir JSON nesnesi değil.' });
        return;
      }
    } else {
      if (!subjectHandle.trim()) {
        onNotice({ tone: 'err', text: 'Lütfen hedef @kullanıcı adını girin.' });
        return;
      }
      body.target_profile = { username: body.subject, posts: [] };
    }

    runningDet = true;
    isProcessing.set(true);
    verifyState = null;
    onNotice(null);

    try {
      const res = await apiFetch('/api/analyze/deterministic', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        onNotice({ tone: 'err', text: formatApiError(data, `Deterministik analiz hatası (${res.status}).`) });
        return;
      }
      taskStatus.set({
        ...data,
        task_phase: data.status === 'halted_evidence' ? 'halted_evidence' : 'completed',
        decision_state: data.status || 'completed',
      });
      onNotice({
        tone: data.status === 'halted_evidence' ? 'warn' : 'ok',
        text:
          data.status === 'halted_evidence'
            ? `Deterministik çekirdek durduruldu (${data.task_id}): yeterli zaman damgalı gönderi verisi yok.`
            : `Deterministik çekirdek tamamlandı (0 LLM · ${data.task_id}).`,
      });
    } catch {
      onNotice({ tone: 'err', text: 'Deterministik çekirdek sunucusuna bağlanılamadı.' });
    } finally {
      runningDet = false;
      isProcessing.set(false);
    }
  }

  async function verifyReportManifest(manifestName: string) {
    if (!manifestName || verifying) return;
    verifying = true;
    try {
      const cid = encodeURIComponent(get(clientId) || 'default');
      const res = await apiFetch(`/api/report/verify/${encodeURIComponent(manifestName)}?client_id=${cid}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        verifyState = { ok: false, message: formatApiError(data, `Doğrulama hatası (${res.status})`) };
        return;
      }
      verifyState = {
        ok: Boolean(data.valid ?? data.ok ?? true),
        status: data.attestation_status || (data.valid ? 'HMAC Doğrulandı' : 'Uyarı'),
        sha256: data.manifest_sha256 || reportPkg?.manifest_sha256,
        message: data.reason || '',
      };
    } catch {
      verifyState = { ok: false, message: 'Doğrulama isteği başarısız oldu.' };
    } finally {
      verifying = false;
    }
  }

  async function downloadReportFile(filename: string) {
    if (!filename || downloadingName) return;
    downloadingName = filename;
    try {
      const cid = encodeURIComponent(get(clientId) || 'default');
      const res = await apiFetch(`/api/report/file/${encodeURIComponent(filename)}?client_id=${cid}`);
      if (!res.ok) {
        onNotice({ tone: 'err', text: `Rapor indirilemedi (${res.status}).` });
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      onNotice({ tone: 'err', text: 'Rapor dosyası indirilirken ağ hatası oluştu.' });
    } finally {
      downloadingName = null;
    }
  }
</script>

<div class="det-workbench" data-testid="deterministic-workbench">
  <div class="det-mode-bar" role="group" aria-label="Analiz çalışma modu">
    <button
      type="button"
      class="mode-chip"
      class:active={analysisMode === 'deterministic'}
      data-testid="mode-deterministic-btn"
      on:click={() => (analysisMode = 'deterministic')}
    >
      <Icon name="shield" size={0.85} />
      <span>Deterministik Çekirdek (0 LLM · Çevrimdışı)</span>
    </button>
    <button
      type="button"
      class="mode-chip"
      class:active={analysisMode === 'full_llm'}
      data-testid="mode-full-llm-btn"
      on:click={() => (analysisMode = 'full_llm')}
    >
      <Icon name="sparkle" size={0.85} />
      <span>Tam Jüri Analizi (Çok Ajanlı LLM)</span>
    </button>
  </div>

  {#if analysisMode === 'deterministic'}
    <div class="det-intake-box">
      <div class="det-tabs" role="tablist">
        <button
          type="button"
          class="det-tab"
          class:active={intakeTab === 'handle'}
          on:click={() => (intakeTab = 'handle')}
        >
          @Kullanıcı
        </button>
        <button
          type="button"
          class="det-tab"
          class:active={intakeTab === 'archive'}
          on:click={() => (intakeTab = 'archive')}
        >
          Arşiv Yükle (JSON · tweets.js · CSV · JSONL)
        </button>
        <button
          type="button"
          class="det-tab"
          class:active={intakeTab === 'dossier'}
          on:click={() => (intakeTab = 'dossier')}
        >
          Dossier JSON
        </button>
      </div>

      {#if intakeTab === 'handle'}
        <p class="ag-meta">
          Yukarıdaki hedef kutusundaki <code>@kullanıcı</code> adı için LLM ve dış ağ olmadan deterministik kontrol çalıştırır (boş gönderi setinde dürüst <code>halted_evidence</code> döner).
        </p>
      {:else if intakeTab === 'archive'}
        <div class="det-archive-controls">
          <input
            type="file"
            accept=".json,.js,.csv,.jsonl,.txt"
            on:change={onArchiveFileSelected}
            aria-label="Arşiv dosyası seç"
          />
          <textarea
            class="field-input code-mono"
            rows="3"
            bind:value={archiveText}
            placeholder="Instagram JSON, X tweets.js, CSV veya JSONL içeriğini buraya yapıştırın..."
          ></textarea>
        </div>
      {:else}
        <textarea
          class="field-input code-mono"
          rows="4"
          bind:value={dossierJsonText}
          placeholder={'{"username": "ornek", "posts": [{"timestamp": "2026-01-10T21:15:00Z", "text": "..."}]}'}
        ></textarea>
      {/if}

      <div class="det-actions-row">
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          data-testid="run-deterministic-btn"
          disabled={runningDet || !isAdultDeclared}
          on:click={runDeterministicAnalysis}
        >
          <Icon name={runningDet ? 'refresh' : 'play'} size={0.85} />
          <span>{runningDet ? 'DETERMİNİSTİK ÇALIŞIYOR...' : 'DETERMİNİSTİK ÇEKİRDEĞİ ÇALIŞTIR (0 LLM)'}</span>
        </button>
      </div>
    </div>
  {/if}

  {#if reportPkg}
    <div class="det-report-bar" data-testid="deterministic-report-bar">
      <div class="det-report-head">
        <strong>Mühürlü Rapor Paketi</strong>
        {#if reportPkg.manifest_sha256}
          <span class="pill code-mono">SHA-256: {String(reportPkg.manifest_sha256).slice(0, 14)}…</span>
        {/if}
        {#if reportPkg.manifest_name}
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            disabled={verifying}
            on:click={() => verifyReportManifest(reportPkg.manifest_name)}
          >
            <Icon name="check" size={0.85} />
            <span>{verifying ? 'Doğrulanıyor...' : 'HMAC Mührünü Doğrula'}</span>
          </button>
        {/if}
      </div>

      <div class="det-download-row">
        {#each availableArtifacts as art}
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            disabled={downloadingName === art.name}
            on:click={() => art.name && downloadReportFile(art.name)}
          >
            <Icon name="download" size={0.85} />
            <span>{art.name?.endsWith('.pdf') ? 'PDF İndir' : art.name?.endsWith('.md') ? 'Markdown İndir' : art.name}</span>
          </button>
        {/each}
        {#if reportPkg.manifest_name}
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            disabled={downloadingName === reportPkg.manifest_name}
            on:click={() => downloadReportFile(reportPkg.manifest_name)}
          >
            <Icon name="file" size={0.85} />
            <span>JSON Manifest İndir</span>
          </button>
        {/if}
      </div>

      {#if verifyState}
        <p class="ag-meta" style="margin-top: 6px;">
          <strong>{verifyState.ok ? 'Doğrulandı:' : 'Uyarı:'}</strong> {verifyState.status || verifyState.message}
        </p>
      {/if}
    </div>
  {/if}
</div>

<style>
  .det-workbench {
    margin-top: 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .det-mode-bar {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .mode-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--bg-surface);
    color: var(--text-secondary);
    font-size: 12px;
    cursor: pointer;
  }
  .mode-chip.active {
    border-color: var(--accent);
    background: var(--accent-soft);
    color: var(--text-primary);
    font-weight: 600;
  }
  .det-intake-box,
  .det-report-bar {
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .det-tabs {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .det-tab {
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--bg-surface);
    color: var(--text-secondary);
    font-size: 11.5px;
    cursor: pointer;
  }
  .det-tab.active {
    border-color: var(--accent);
    color: var(--text-primary);
    font-weight: 600;
  }
  .det-archive-controls {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .det-actions-row,
  .det-report-head,
  .det-download-row {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
</style>
