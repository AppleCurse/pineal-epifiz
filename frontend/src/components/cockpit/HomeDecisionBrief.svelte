<script lang="ts">
  import Icon from '../Icon.svelte';
  import TaskEvidence from '../TaskEvidence.svelte';
  import LifeRuptureMatrix from './LifeRuptureMatrix.svelte';
  import { epistemicBadgeLabel } from '../../lib/epistemic';
  import { PILLAR_TITLES_TR, formatWindowRange } from '../../lib/decisionBrief';
  import { channelStatusText } from '../../lib/channelStatus';
  import { activeTab } from '../../lib/theme';
  import { isProcessing, taskStatus } from '../../store';

  export let PILLARS: any[] = [];
  export let pillarSummaries: Record<string, any> = {};
  export let getPillarHasData: (id: string) => boolean = () => false;
  export let openHistoryModal: (tab: 'tasks' | 'reports') => void = () => {};
  export let jurors: any = null;

  export let decisionView: any;
  export let hasActiveOrLoadedTask: boolean = false;
  export let pillarsPreviewOpen: boolean = false;
  export let rawEvidenceOpen: boolean = false;
  export let followerAudit: any = null;
  export let timingForensics: any = null;
  export let depthReport: any = null;
  export let visualEvidence: any = null;
  export let shadowProfile: any = null;
  export let osintFootprint: any = null;
  export let resonanceCalc: any = null;
  export let lifeRupture: any = null;
  export let taskChanges: any = null;
  export let evidenceChain: any[] = [];
  export let keyEngineCoverageText: string = '';
</script>

    <div class="col-stack">
      <section class="card decision-summary-card" data-testid="decision-summary-sheet" aria-label="Tek sayfalık karar özeti">
        <div class="section-head">
          <div>
            <p class="atelier-kicker">KARAR ÖZETİ · TEK BAKIŞ</p>
            <h3 class="block-title">İnceleme Sonucu ve Karar Özeti</h3>
            <p class="section-intro">
              Doğrudan gözlemleri, olası yorumları ve kanıtı eksik kalan noktaları birbirine karıştırmadan sade bir özetle sunar.
            </p>
          </div>
          {#if hasActiveOrLoadedTask}
            <span
              class="pill"
              class:pill-ok={decisionView.readinessTone === 'ok'}
              class:pill-warn={decisionView.readinessTone === 'warn'}
            >
              {decisionView.stateLabel}
            </span>
          {/if}
        </div>

        {#if !hasActiveOrLoadedTask}
          <div class="empty-state" data-testid="calm-empty-pillars-note">
            Henüz başlatılmış bir inceleme yok. Yukarıdan hedefi girip <strong>ANALİZİ BAŞLAT</strong> düğmesine bastığınızda sonuçlar burada <strong>1. Ne biliyoruz? · 2. Hangi kanıtla biliyoruz? · 3. Hangi adımı atabiliriz?</strong> başlıklarıyla tek sayfalık sade özet olarak açılır.
          </div>
        {:else}
          <div class="decision-three-blocks">
            <!-- BÖLÜM 1: NE BİLİYORUZ? -->
            <div class="decision-step-box" data-testid="decision-section-know">
              <div class="decision-step-head">
                <span class="decision-step-num">1</span>
                <div>
                  <h4>1. Ne biliyoruz?</h4>
                  <p class="ag-meta">
                    <strong>{decisionView.rawTarget}</strong> için {PILLARS.length} inceleme alanının
                    <strong>{decisionView.measuredPillarNames.length}</strong> tanesinde ölçüm oluştu{#if decisionView.okChannelCount > 0} ({decisionView.okChannelCount} kaynak çalıştı){/if}.
                  </p>
                </div>
              </div>

              {#if decisionView.directObservations.length > 0}
                <ul class="decision-bullet-list">
                  {#each decisionView.directObservations as fact}
                    <li>{fact}</li>
                  {/each}
                </ul>
              {:else if decisionView.measuredPillarNames.length > 0}
                <p class="decision-plain-line">
                  Ölçüm oluşan alanlar: <strong>{decisionView.measuredPillarNames.join(', ')}</strong>. Ayrıntılı değerleri aşağıdaki özet kartlarından inceleyebilirsiniz.
                </p>
              {:else}
                <p class="decision-plain-line muted">
                  Bu hedef için henüz doğrudan doğrulanmış bir gözlem kaydı oluşmadı.
                </p>
              {/if}

              <LifeRuptureMatrix
                {lifeRupture}
                waveEngines={($taskStatus as any)?.wave_engines || null}
              />

              {#if taskChanges?.available}
                <div class="life-rupture-inline" data-testid="change-diff-box" style="margin-top: 8px;">
                  <div class="section-head" style="margin-bottom: 4px;">
                    <div>
                      <strong style="font-size: 13px;">Önceki İncelemeden Bu Yana Ne Değişti?</strong>
                      <p class="ag-meta">
                        Aynı hedef için daha önce yapılmış inceleme kaydıyla anlık karşılaştırma özeti:
                      </p>
                    </div>
                    <span class="pill pill-ok">Karşılaştırıldı</span>
                  </div>
                  <div class="rupture-metrics">
                    <span>Yeni Bulgu: <strong>{(taskChanges.added || []).length}</strong></span>
                    <span>Değişen Bulgu: <strong>{(taskChanges.changed || []).length}</strong></span>
                    <span>Kalkan İz: <strong>{(taskChanges.removed || []).length}</strong></span>
                  </div>
                  {#if (taskChanges.added || []).length === 0 && (taskChanges.changed || []).length === 0 && (taskChanges.removed || []).length === 0}
                    <p class="rupture-summary">Önceki incelemeden bu yana yeni bir fark gözlenmedi.</p>
                  {:else if (taskChanges.added || []).length > 0}
                    <p class="rupture-summary">
                      Öne çıkan yeni bulgu: {(typeof taskChanges.added[0] === 'string' ? taskChanges.added[0] : (taskChanges.added[0]?.summary || taskChanges.added[0]?.value || '')).slice(0, 180)}
                    </p>
                  {/if}
                </div>
              {/if}
            </div>

            <!-- BÖLÜM 2: HANGİ KANITLA BİLİYORUZ? (GÖZLEM vs YORUM vs EKSİK KANIT) -->
            <div class="decision-step-box" data-testid="decision-section-evidence">
              <div class="decision-step-head">
                <span class="decision-step-num">2</span>
                <div>
                  <h4>2. Hangi kanıtla biliyoruz?</h4>
                  <p class="ag-meta">Gözlemler, olası yorumlar ve kanıtı eksik kalan noktalar aşağıda ayrı ayrı gösterilir:</p>
                </div>
              </div>

              <div class="epistemic-split-grid">
                <div class="epistemic-col obs" data-testid="epistemic-observations">
                  <div class="epistemic-col-title">
                    <span class="pill pill-ok">Gözlem ({decisionView.directObservations.length})</span>
                    <strong>Doğrudan Gözlemler</strong>
                  </div>
                  <p class="epistemic-hint">Kaynaktan doğrudan okunan veya matematiksel olarak ölçülen veriler.</p>
                  {#if decisionView.directObservations.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.directObservations as obs}
                        <li>{obs}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Doğrudan doğrulanmış gözlem kaydı henüz yok.</p>
                  {/if}
                </div>

                <div class="epistemic-col inf" data-testid="epistemic-inferences">
                  <div class="epistemic-col-title">
                    <span class="pill pill-indigo">Yorum ({decisionView.interpretations.length})</span>
                    <strong>Olası Yorumlar</strong>
                  </div>
                  <p class="epistemic-hint">Eldeki izlerden çıkarılan ön değerlendirmelerdir; tek başına kesin gerçek sayılmaz.</p>
                  {#if decisionView.interpretations.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.interpretations as inf}
                        <li>{inf}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Üretilmiş bir yorum veya ön değerlendirme bulunmuyor.</p>
                  {/if}
                </div>

                <div class="epistemic-col gap" data-testid="epistemic-gaps">
                  <div class="epistemic-col-title">
                    <span class="pill pill-warn">Eksik ({decisionView.evidenceGaps.length})</span>
                    <strong>Kanıtı Eksik Kalan Noktalar</strong>
                  </div>
                  <p class="epistemic-hint">Çalışmayan kaynaklar, ölçülemeyen alanlar ve yanıtı henüz bilinmeyen sorular.</p>
                  {#if decisionView.evidenceGaps.length > 0}
                    <ul class="decision-bullet-list compact">
                      {#each decisionView.evidenceGaps as gap}
                        <li>{gap}</li>
                      {/each}
                    </ul>
                  {:else}
                    <p class="epistemic-empty">Kayıtlı açık kanıt eksiği bildirilmedi.</p>
                  {/if}
                </div>
              </div>
            </div>

            <!-- BÖLÜM 3: HANGİ ADIMI ATABİLİRİZ? -->
            <div class="decision-step-box" data-testid="decision-section-next-step">
              <div class="decision-step-head">
                <span class="decision-step-num">3</span>
                <div>
                  <h4>3. Hangi adımı atabiliriz?</h4>
                  <p class="ag-meta">Eldeki kanıt düzeyine göre önerilen hareket çerçevesi:</p>
                </div>
              </div>

              <div class="readiness-verdict" class:ok={decisionView.readinessTone === 'ok'} class:warn={decisionView.readinessTone === 'warn'}>
                <strong>{decisionView.readinessTitle}</strong>
                <p>{decisionView.readinessAdvice}</p>
              </div>

              <div class="decision-actions-row">
                <button type="button" class="btn btn-primary btn-sm" on:click={() => openHistoryModal('reports')}>
                  <Icon name="file" size={0.85} />
                  <span>Özeti Rapor Olarak Kaydet</span>
                </button>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => activeTab.set('aspasia')}>
                  <Icon name="message" size={0.85} />
                  <span>Danışmanla Değerlendir</span>
                </button>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => activeTab.set('cross')}>
                  <Icon name="search" size={0.85} />
                  <span>Eksik Platform İzlerini Tara</span>
                </button>
                <button type="button" class="btn btn-ghost btn-sm" on:click={() => activeTab.set('lilith')}>
                  <Icon name="sparkle" size={0.85} />
                  <span>İletişim Taslağı Hazırla</span>
                </button>
              </div>
              <p class="ag-meta" style="margin-top: 8px;">
                Not: İletişim hazırlığı yalnızca sizin incelemeniz için taslak üretir; sistem hiçbir kişiye kendiliğinden mesaj göndermez.
              </p>
            </div>
          </div>
        {/if}
      </section>

      <!-- İSTEĞE BAĞLI AYRINTILI İNCELEME DÖKÜMÜ (7 ALAN KARTLARI + HAM KANIT KAYITLARI) -->
      <section class="card details-archive-card">
        <details class="pillars-preview-fold" data-testid="pillars-preview-fold" bind:open={pillarsPreviewOpen}>
          <summary class="expert-fold-summary">
            <span>
              {hasActiveOrLoadedTask ? 'Ayrıntılı 7 İnceleme Alanı Kartları (Ön Göstergeler)' : '7 İnceleme Alanı Kartlarını Önizle'}
            </span>
            <span style="display: inline-flex; gap: 6px; align-items: center;">
              {#if keyEngineCoverageText}
                <span class="pill pill-ok" data-testid="engine-coverage-pill">Kapsam: {keyEngineCoverageText}</span>
              {/if}
              {#if jurors !== null}
                <span class="pill pill-indigo">Jüri Koltuğu: {jurors}</span>
              {/if}
            </span>
          </summary>

        <p class="ag-meta" style="margin-top: 8px;">Bu özetler ön göstergedir; tek başına doğrulanmış kanıt değildir.</p>
        <div class="pillars-grid" style="margin-top: 10px;">
          {#each PILLARS as p}
            {@const summary = pillarSummaries[p.id]}
            {@const hasData = getPillarHasData(p.id) || Boolean(summary?.hasData)}
            <article class="pillar-column {p.id}-pillar" class:has-data={hasData}>
              <div class="pillar-head">
                <span class="pillar-name">
                  <Icon name={p.icon} size={0.95} />
                  <span>{PILLAR_TITLES_TR[p.id] || p.tr}</span>
                </span>
                <span class="pill" class:pill-ok={hasData}>
                  {hasData ? (summary?.evidenceCount ? `${summary.evidenceCount} Kayıt` : 'Ölçüldü') : 'VERİ YOK'}
                </span>
              </div>

              <div class="pillar-meta-row">
                <span>Kapsam: <strong>{summary?.evidenceCount ? `${summary.evidenceCount} kayıt` : (hasData ? 'ölçüldü' : 'ölçülmedi')}</strong></span>
                <span>Kaynak: <strong>{summary?.sources?.length ? summary.sources.slice(0, 2).join(', ') : 'yok'}</strong></span>
              </div>

              {#if hasData}
                <div class="pillar-body">
                  {#if p.id === 'follower' && followerAudit}
                    <div><strong>Ortalama:</strong> {followerAudit.avg_followers ?? '—'}</div>
                    <div><strong>Gerçeklik:</strong> {followerAudit.authenticity_score !== undefined ? followerAudit.authenticity_score + '%' : '—'}</div>
                    <div><strong>Bot Riski:</strong> {followerAudit.bot_risk !== undefined ? followerAudit.bot_risk + '%' : '—'}</div>
                  {:else if p.id === 'timing' && timingForensics}
                    <div><strong>Saat Dağılımı:</strong> {timingForensics.hour_distribution ? 'Mevcut' : '—'}</div>
                    <div><strong>Otomatik Skor:</strong> {timingForensics.automation_score !== undefined ? timingForensics.automation_score + '%' : '—'}</div>
                    <div><strong>Zaman Dilimi:</strong> {timingForensics.timezone_inferred || '—'}</div>
                  {:else if p.id === 'depth' && depthReport}
                    <div><strong>Gerçeklik Endeksi:</strong> {typeof depthReport.reality_index === 'number' ? depthReport.reality_index.toFixed(2) : '—'}</div>
                    <div><strong>Özet:</strong> {depthReport.essence_one_liner || '—'}</div>
                    <div><strong>Bulgu / Çelişki:</strong> {(depthReport.reality_findings?.length || 0) + ' / ' + (depthReport.contradictions?.length || 0)}</div>
                  {:else if p.id === 'visual' && visualEvidence}
                    <div><strong>Tutarlılık:</strong> {visualEvidence.consistency_score !== undefined ? visualEvidence.consistency_score + '%' : '—'}</div>
                    <div><strong>Deepfake Riski:</strong> {visualEvidence.deepfake_risk !== undefined ? visualEvidence.deepfake_risk + '%' : '—'}</div>
                    <div><strong>Estetik:</strong> {visualEvidence.aesthetic_signature || '—'}</div>
                  {:else if p.id === 'shadow' && shadowProfile}
                    <div><strong>Gölge Hesap:</strong> {shadowProfile.shadow_accounts?.length || 0}</div>
                    <div><strong>Bağlantı Ağırlığı:</strong> {shadowProfile.link_weight !== undefined ? shadowProfile.link_weight : '—'}</div>
                    <div><strong>Koordinasyon:</strong> {shadowProfile.coordination_score !== undefined ? shadowProfile.coordination_score + '%' : '—'}</div>
                  {:else if p.id === 'osint' && osintFootprint}
                    <div><strong>Kullanıcı Adları:</strong> {osintFootprint.usernames?.length || 0}</div>
                    <div><strong>E-posta Sızıntıları:</strong> {osintFootprint.email_leaks?.length || 0}</div>
                    <div><strong>Telefon:</strong> {osintFootprint.phone_exposed == null ? 'Bilinmiyor' : osintFootprint.phone_exposed ? 'Açık' : 'Kapalı'}</div>
                  {:else if p.id === 'resonance' && resonanceCalc}
                    <div><strong>Rezonans Açısı:</strong> {resonanceCalc.resonance_angle !== undefined ? resonanceCalc.resonance_angle + '°' : '—'}</div>
                    <div><strong>Uyum Skoru:</strong> {(resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score) !== undefined ? (resonanceCalc.alignment_score ?? resonanceCalc.compatibility_score) + '%' : '—'}</div>
                    <div><strong>Vektör:</strong> {resonanceCalc.vector_dimensions || '—'} boyut</div>
                  {:else if summary?.chainEntries?.length}
                    <div>{JSON.stringify(summary.chainEntries[0]?.result ?? summary.chainEntries[0]).slice(0, 140)}</div>
                  {:else}
                    <div class="ag-meta">Yapılandırılmış özet bekleniyor...</div>
                  {/if}
                </div>
              {:else}
                <div class="pillar-empty">
                  Henüz veri yok. Analiz başladığında burası dolar.
                </div>
              {/if}
            </article>
          {/each}
        </div>
        </details>

        <details class="raw-evidence-fold" data-testid="raw-evidence-fold" bind:open={rawEvidenceOpen} style="margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border);">
          <summary class="expert-fold-summary">
            <span>Tüm Ham Kanıt Kayıtları ve Kaynak Dökümü ({evidenceChain.length} kayıt)</span>
            <span class="ag-meta">{rawEvidenceOpen ? 'Gizle' : 'Ayrıntıyı Gör'}</span>
          </summary>

          <div style="margin-top: 12px;">
            <div class="section-head">
              <div>
                <h3 class="block-title">CANLI KANIT ZİNCİRİ (evidence_chain — {evidenceChain.length})</h3>
                <p class="section-intro">Görev boyunca üretilen ham gözlem, ölçüm ve ajan çıkarım kayıtları epistemik sınıfıyla sıralanır.</p>
              </div>
              <div style="display: flex; gap: 8px; align-items: center;">
                <span class="pill pill-ok">KANIT ({evidenceChain.length})</span>
                <button type="button" class="btn btn-secondary btn-sm" on:click={() => openHistoryModal('reports')}>
                  <Icon name="file" size={0.85} />
                  <span>Rapor Üret</span>
                </button>
              </div>
            </div>

            {#if evidenceChain.length > 0}
              <div class="chain-list">
                {#each evidenceChain.slice(0, 12) as item, i}
                  {@const badge = epistemicBadgeLabel(item)}
                  {@const src = item?.provenance?.engine || item?.source_agent || item?.agent || 'bilinmiyor'}
                  <div class="chain-row">
                    <span class="chain-idx">{i + 1}</span>
                    <div class="chain-txt">
                      <strong>[{badge}]</strong> · <strong>{item?.agent || 'sistem'}</strong> · kaynak: {src}
                    </div>
                  </div>
                {/each}
              </div>
            {:else}
              <div class="empty-state">
                Henüz kaydedilmiş kanıt yok. Bir analiz başlatın veya <strong>Geçmiş &amp; Raporlar</strong>'dan eski bir görevi yükleyin.
              </div>
            {/if}

            <div style="margin-top: 14px;">
              <TaskEvidence task={$taskStatus} />
            </div>
          </div>
        </details>
      </section>
    </div>
