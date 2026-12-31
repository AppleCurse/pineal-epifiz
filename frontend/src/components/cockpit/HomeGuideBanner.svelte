<script lang="ts">
  import Icon from '../Icon.svelte';
  import { vaultLocked } from '../../store';

  export let guideOpen: boolean = true;
  export let guideStep: 1 | 2 | 3 = 1;
  export let legalNotice: any = null;
  export let toggleGuide: () => void = () => {};
  export let dismissGuide: () => void = () => {};
  export let openTermsModal: () => void = () => {};
  export let openSettingsModal: () => void = () => {};
</script>

  <section class="card guide-card" aria-label="Başlangıç rehberi">
    <div class="guide-head">
      <div class="guide-title-row">
        <span class="pill pill-ok"><Icon name="help" size={0.85} /> Hızlı Başlangıç (Adım {guideStep}/3)</span>
        <span class="guide-sub">İlk kez kullanıyorsanız tek tek bu 3 adımı izleyin:</span>
      </div>
      <div class="guide-head-actions">
        <div class="guide-step-dots" role="tablist" aria-label="Rehber adımları">
          {#each [1, 2, 3] as s}
            <button
              type="button"
              class="step-dot-btn"
              class:active={guideOpen && guideStep === s}
              on:click={() => {
                guideOpen = true;
                guideStep = s === 1 ? 1 : s === 2 ? 2 : 3;
              }}
              aria-label="Adım {s}"
            >
              {s}
            </button>
          {/each}
        </div>
        <button type="button" class="btn btn-ghost btn-sm" on:click={toggleGuide}>
          {guideOpen ? 'Rehberi Gizle' : 'Rehberi Göster'}
        </button>
      </div>
    </div>

    {#if guideOpen}
      <div class="guide-stage">
        {#if guideStep === 1}
          <div class="guide-step">
            <span class="step-num">1</span>
            <div>
              <strong>Anahtarı ve Kasayı Açın</strong>
              <p>
                Sağ üstteki <button type="button" class="inline-link" on:click={openSettingsModal}>Ayarlar</button>
                düğmesinden yapay zekâ anahtarınızı kaydedin. Şu an kasa:
                <strong>{$vaultLocked ? 'Kilitli' : 'Açık'}</strong>. (Anahtar olmadan da yerel ücretsiz araçları kullanabilirsiniz.)
              </p>
            </div>
          </div>
        {:else if guideStep === 2}
          <div class="guide-step">
            <span class="step-num">2</span>
            <div>
              <strong>Hedefi Yazıp Onay Verin</strong>
              <p>Aşağıdaki kutuya incelemek istediğiniz profil adresini, kullanıcı adını veya telefonu yazın; 18+ ve KVKK kutusunu işaretleyin.</p>
            </div>
          </div>
        {:else}
          <div class="guide-step">
            <span class="step-num">3</span>
            <div>
              <strong>Analizi Başlatın ve Odaları Gezin</strong>
              <p><strong>ANALİZİ BAŞLAT</strong>'a basın. Sonuçlar sağdaki 7 kategoriye canlı akar; soldaki numaralı menüden sohbet, çapraz tarama ve diğer araçları açabilirsiniz.</p>
            </div>
          </div>
        {/if}

        <div class="guide-nav">
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            disabled={guideStep === 1}
            on:click={() => { guideStep = guideStep === 3 ? 2 : 1; }}
          >
            Önceki
          </button>
          {#if guideStep < 3}
            <button
              type="button"
              class="btn btn-primary btn-sm"
              on:click={() => { guideStep = guideStep === 1 ? 2 : 3; }}
            >
              Sonraki
            </button>
          {:else}
            <button type="button" class="btn btn-primary btn-sm" on:click={dismissGuide}>
              Anladım, Gizle
            </button>
          {/if}
        </div>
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
