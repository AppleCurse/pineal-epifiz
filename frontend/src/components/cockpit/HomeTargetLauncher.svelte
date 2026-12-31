<script lang="ts">
  import Icon from '../Icon.svelte';
  import DeterministicWorkbench from './DeterministicWorkbench.svelte';
  import { isProcessing, taskStatus, vaultLocked } from '../../store';
  import { activeTab } from '../../lib/theme';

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
  export let analysisMode: 'deterministic' | 'full_llm' = 'deterministic';

  export let isPhoneInput: (val: string) => boolean = () => false;
  export let isCompanyDomainInput: (val: string) => boolean = () => false;
  export let hasActiveOrLoadedTask: boolean = false;
  export let injectType: string = 'twin_url';
  export let injectValue: string = '';
  export let injectCommanderEvidence: () => void = () => {};
  export let launchAnalysis: () => void = () => {};
  export let probePhoneAction: () => void = () => {};
  export let openSettingsModal: () => void = () => {};
</script>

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

    <div class="target-input-row">
      <div class="target-input-box">
        <span class="input-prefix"><Icon name="target" size={1.05} /></span>
        <input
          type="text"
          class="target-main-input"
          bind:value={targetUrl}
          placeholder="Hedef Profil URL, @kullanıcı veya Telefon (05XX XXX XX XX)..."
          disabled={$isProcessing || isProbingPhone}
          on:input={() => { isAdultDeclared = false; phoneConsentGiven = false; }}
          on:keydown={(e) => {
            if (e.key === 'Enter') {
              if (isPhoneInput(targetUrl)) probePhoneAction();
              else launchAnalysis();
            }
          }}
        />
      </div>
    </div>

    <div class="launch-controls-row">
      {#if !isPhoneInput(targetUrl)}
      <label class="adult-consent-badge" title="Hedef kişinin 18 yaşından büyük (reşit) ve KVKK kapsamında işlenebilir olduğu beyanı">
        <input type="checkbox" bind:checked={isAdultDeclared} />
        <span>18+ Reşit &amp; KVKK Açık Rıza Beyanı</span>
      </label>

      <button
        type="button"
        class="btn btn-primary launch-main-btn"
        on:click={launchAnalysis}
        disabled={$isProcessing || !targetUrl.trim() || !isAdultDeclared}
      >
        <Icon name={$isProcessing ? 'refresh' : 'play'} size={0.9} />
        <span>{$isProcessing ? 'ANALİZ EDİLİYOR...' : 'ANALİZİ BAŞLAT'}</span>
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

    <DeterministicWorkbench
      bind:analysisMode
      subjectHandle={targetUrl}
      {isAdultDeclared}
      onNotice={(n) => (launchNotice = n)}
    />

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
