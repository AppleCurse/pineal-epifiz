<script lang="ts">
  import Icon from '../Icon.svelte';
  import { agentStatuses, agentStatusSource, speechState, taskStatus } from '../../store';
  import { taskRunLabel, rackAvailability } from '../../lib/taskRunStatus';
  import { activeTab } from '../../lib/theme';
  import { channelStatusText } from '../../lib/channelStatus';

  export let SOVEREIGNS: any[] = [];
  export let FIELD_AGENTS: any[] = [];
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
  export let expertPanelsOpen: boolean = false;
  export let manualOpen: boolean = false;
  export let scopedRuns: Record<string, any> = {};
  export let activeTaskAgentIds: string[] = [];
  export let liveRunModels: Array<{ agent: string; model: any }> = [];
  export let channelStatusList: any[] = [];
  export let rackSlotSummary: { total: number; active: number; ready: number } = { total: 0, active: 0, ready: 0 };

  export let selectAgent: (id: string) => void = () => {};
  export let formatPresetWithTarget: (p: string) => string = (p) => p;
  export let sendAspasiaMessage: () => void = () => {};
  export let injectCommanderEvidence: () => void = () => {};
  export let submitOperatorOverride: () => void = () => {};
  export let routeChain: (id: string) => string = () => '';
  export let routeTier: (id: string) => string = () => '';
  export let routeSource: (id: string) => string = () => '';
</script>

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
                  : $speechState === 'interrupted'
                    ? 'Kesildi'
                    : 'Hazır'}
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
