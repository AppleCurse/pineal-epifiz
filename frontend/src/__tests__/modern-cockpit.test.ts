import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/svelte';
import UnifiedPinealCockpit from '../components/UnifiedPinealCockpit.svelte';
import { activeTab, theme } from '../lib/theme';
import { armEngaged, clientId, formatApiError, isProcessing, powerEngaged, recordEngaged, taskStatus } from '../store';

function installMemoryStorage() {
  const mem = new Map<string, string>();
  const storageStub = {
    getItem: (k: string) => (mem.has(k) ? mem.get(k)! : null),
    setItem: (k: string, v: string) => {
      mem.set(k, String(v));
    },
    removeItem: (k: string) => {
      mem.delete(k);
    },
    clear: () => mem.clear(),
    key: (i: number) => Array.from(mem.keys())[i] ?? null,
    get length() {
      return mem.size;
    },
  };
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: storageStub,
  });
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: storageStub,
  });
}

installMemoryStorage();

type Call = { path: string; method: string; body?: any };

function jsonResponse(body: any, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

function installFetch(route: (path: string, init: RequestInit) => Response | undefined): Call[] {
  const calls: Call[] = [];
  globalThis.fetch = vi.fn(async (input: any, init: RequestInit = {}) => {
    const url = new URL(String(input), 'http://localhost');
    const path = url.pathname + url.search;
    const method = String(init.method || 'GET').toUpperCase();
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : undefined;
    calls.push({ path, method, body });
    return route(path, init) ?? (path === '/api/target/preflight' ? jsonResponse({ eligible: true }) : jsonResponse({}));
  }) as unknown as typeof fetch;
  return calls;
}

beforeEach(() => {
  localStorage.clear();
  theme.set('dark');
  activeTab.set('home');
  clientId.set('test_room');
  powerEngaged.set(true);
  armEngaged.set(false);
  recordEngaged.set(true);
  isProcessing.set(false);
  taskStatus.set(null);
});

afterEach(() => {
  activeTab.set('home');
  theme.set('dark');
});

describe('Modern modular cockpit', () => {
  it('toggles dark/light theme and persists choice to DOM and localStorage', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: true });
      return undefined;
    });

    render(UnifiedPinealCockpit);
    expect(document.documentElement.dataset.theme).toBe('dark');

    const toggleBtn = screen.getByTestId('theme-toggle-btn');
    await fireEvent.click(toggleBtn);
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.getItem('pineal_theme')).toBe('light');

    await fireEvent.click(toggleBtn);
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('pineal_theme')).toBe('dark');
  });

  it('navigates smoothly across all 9 sidebar sections', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/brain/capabilities')) return jsonResponse({ capabilities: [] });
      if (path === '/api/company/status') return jsonResponse({ any_available: true, modes: [] });
      if (path === '/api/media/status') return jsonResponse({ tools: {} });
      if (path === '/api/speech/status') return jsonResponse({ available: false, reason: 'no_engine' });
      if (path.startsWith('/api/browser/state')) return jsonResponse({ open: false });
      if (path.startsWith('/api/hook/archetypes')) return jsonResponse({ archetypes: [] });
      if (path.startsWith('/api/tasks')) return jsonResponse({ tasks: [] });
      if (path === '/api/report/status') return jsonResponse({ formats: [] });
      if (path.startsWith('/api/report/list')) return jsonResponse({ reports: [] });
      if (path === '/api/public/demo-reports') return jsonResponse({ reports: [] });
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    const navBtn = (tab: string) => {
      const btn = container.querySelector<HTMLButtonElement>(`button[data-tab="${tab}"]`);
      if (!btn) throw new Error(`Sidebar button not found for tab: ${tab}`);
      return btn;
    };

    await fireEvent.click(navBtn('cross'));
    expect(await screen.findByText(/Çapraz Tarama & Kimlik İz Sürme/i)).toBeTruthy();

    await fireEvent.click(navBtn('aspasia'));
    expect(await screen.findByText(/Aspasia ile Sohbet & Danışman/i)).toBeTruthy();

    await fireEvent.click(navBtn('lilith'));
    expect(await screen.findByText(/İlk Mesaj Üretici/i)).toBeTruthy();

    await fireEvent.click(navBtn('company'));
    expect(await screen.findByText(/Şirket & İnternet Sitesi Taraması/i)).toBeTruthy();

    await fireEvent.click(navBtn('media'));
    expect(await screen.findByText(/Video, Görsel ve Ses Merkezi/i)).toBeTruthy();

    await fireEvent.click(navBtn('browser'));
    expect(await screen.findByText(/Canlı Tarayıcı ve Oturum Girişi/i)).toBeTruthy();

    await fireEvent.click(navBtn('reports'));
    expect(await screen.findByText(/Raporlar, Geçmiş ve Hafıza Arşivi/i)).toBeTruthy();

    await fireEvent.click(navBtn('system'));
    expect(await screen.findByText(/28 Yetenek Durum Tablosu/i)).toBeTruthy();

    await fireEvent.click(navBtn('home'));
    expect(await screen.findByPlaceholderText(/Hedef Profil URL/i)).toBeTruthy();
  });

  it('triggers Maigret username scan and Holehe email scan from CrossScanTab', async () => {
    const calls = installFetch((path, init) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/brain/capabilities')) return jsonResponse({ capabilities: [] });
      if (path === '/api/experimental/maigret/scan' && init?.method === 'POST') {
        return jsonResponse({ username: 'ornekuser', found_count: 1, results: [{ site: 'GitHub', url: 'https://github.com/ornekuser' }] });
      }
      if (path === '/api/experimental/holehe/scan' && init?.method === 'POST') {
        return jsonResponse({ email: 'deneme@alan.com', used_services: [{ name: 'Spotify' }] });
      }
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    const crossBtn = container.querySelector<HTMLButtonElement>('button[data-tab="cross"]');
    expect(crossBtn).toBeTruthy();
    await fireEvent.click(crossBtn!);

    const userInput = await screen.findByPlaceholderText(/Örn: ornek_kullanici/i);
    await fireEvent.input(userInput, { target: { value: 'ornekuser' } });
    await fireEvent.click(screen.getByLabelText(/Kullanıcı adı sahibinin 18 yaşını/i));
    await fireEvent.click(screen.getByRole('button', { name: /Kullanıcı Adını Tara/i }));

    const emailInput = screen.getByPlaceholderText(/ornek@alanadi\.com/i);
    await fireEvent.input(emailInput, { target: { value: 'deneme@alan.com' } });
    await fireEvent.click(screen.getByLabelText(/E-posta sahibinin 18 yaşını/i));
    await fireEvent.click(screen.getByRole('button', { name: /E-postayı Tara/i }));

    await waitFor(() => {
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/experimental/maigret/scan')).toBe(true);
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/experimental/holehe/scan')).toBe(true);
    });
  });

  it('loads hook archetypes and generates opening hooks in LilithStudioTab', async () => {
    const calls = installFetch((path, init) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path === '/api/hook/archetypes') {
        return jsonResponse({
          archetypes: [
            { id: 'authentic_connection', title: 'Samimi Köprü', description: 'Doğal başlangıç' },
          ],
        });
      }
      if (path === '/api/hook/generate' && init?.method === 'POST') {
        return jsonResponse({
          opening_message: 'Merhaba, paylaştığın fotoğraf çok tanıdık geldi.',
          rationale: 'Doğal ortak zemin',
          branches: [{ condition: 'Olumlu yanıt', reply: 'Devam sorusu' }],
        });
      }
      return undefined;
    });

    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /Lilith & İlk Mesaj/i }));

    expect(await screen.findByText(/Samimi Köprü/i)).toBeTruthy();

    await fireEvent.click(screen.getByRole('button', { name: /İLK MESAJ ÜRET/i }));

    await waitFor(() => {
      expect(calls.some((c) => c.method === 'GET' && c.path === '/api/hook/archetypes')).toBe(true);
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/hook/generate')).toBe(true);
    });
    expect(await screen.findByText(/paylaştığın fotoğraf çok tanıdık geldi/i)).toBeTruthy();
  });

  it('filters and searches capabilities in SystemToolsTab using /api/telemetry', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/telemetry')) {
        return jsonResponse({
          capabilities: [
            { id: 'sensor.identity.maigret', available: true, reason: null },
            { id: 'voice.tts.local', available: false, reason: 'no_engine' },
          ],
        });
      }
      if (path.startsWith('/api/brain/capabilities')) return jsonResponse({ profiles: {}, wired_pipelines: {} });
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    const sysBtn = container.querySelector<HTMLButtonElement>('button[data-tab="system"]');
    await fireEvent.click(sysBtn!);

    expect(await screen.findByText(/Tümü \(2\)/i)).toBeTruthy();
    expect(screen.getByText(/Hazır \(1\)/i)).toBeTruthy();
    expect(screen.getByText(/Eksik \(1\)/i)).toBeTruthy();

    await fireEvent.click(screen.getByRole('button', { name: /Hazır \(1\)/i }));
    expect(screen.queryByText(/no_engine/i)).toBeNull();
    expect(container.querySelectorAll('.cap-card')).toHaveLength(1);

    await fireEvent.click(screen.getByRole('button', { name: /Eksik \(1\)/i }));
    expect((await screen.findAllByText(/no_engine/i)).length).toBeGreaterThanOrEqual(1);
    expect(container.querySelectorAll('.cap-card')).toHaveLength(1);

    await fireEvent.click(screen.getByRole('button', { name: /Tümü \(2\)/i }));
    expect(container.querySelectorAll('.cap-card')).toHaveLength(2);
    const searchInput = screen.getByPlaceholderText(/Yetenek veya eksik nedeni ara/i);
    await fireEvent.input(searchInput, { target: { value: 'no_engine' } });
    expect(screen.getAllByText(/no_engine/i).length).toBeGreaterThanOrEqual(1);
    expect(container.querySelectorAll('.cap-card')).toHaveLength(1);
  });

  it('renders JuryConsensusPanel empty state and populated jury output', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/telemetry')) return jsonResponse({ capabilities: [] });
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    const sysBtn = container.querySelector<HTMLButtonElement>('button[data-tab="system"]');
    await fireEvent.click(sysBtn!);

    expect(await screen.findByText(/Henüz jüri raporu yayınlanmadı/i)).toBeTruthy();

    taskStatus.set({
      task_id: 'tsk-jury-1',
      status: 'completed',
      output_summary: {
        status: 'verified',
        confidence: 0.88,
        data_confidence: true,
        unknown_claims: 1,
        jurors: ['juror-alpha', 'juror-beta'],
        dropped_juror: ['juror-gamma'],
        consensus: {
          claims_audited: 4,
          mismatches: 0,
          quorum_met_claims: 4,
          quorum_required: 2,
          mean_strength: 0.91,
          binding: true,
          machine_note: 'Oy birliği sağlandı.',
        },
        vote_accounting: { evet: 2, hayir: 0 },
        decision_rule: 'Çoğunluk esası',
        verifications: [{ claim: 'Hesap aktif', verdict: 'verified', note: 'Son paylaşım güncel' }],
      },
    });

    expect(await screen.findByText('juror-alpha')).toBeTruthy();
    expect(screen.getByText('juror-gamma')).toBeTruthy();
    expect(screen.getByText(/Oy birliği sağlandı/i)).toBeTruthy();
    expect(screen.getByText(/Hesap aktif/i)).toBeTruthy();
  });

  it('shows the single-screen welcome and dismisses it', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: true });
      return undefined;
    });

    render(UnifiedPinealCockpit);
    // New single-screen welcome: explains what the system does + 7 wave engines
    // "Pineal Epifiz" appears in both the sidebar crest and the welcome <h2>
    const pinealTitles = await screen.findAllByText(/Pineal Epifiz/i);
    expect(pinealTitles.length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/7 dalga motoru/i)).toBeTruthy();

    await fireEvent.click(screen.getByRole('button', { name: /Anladım, Hedefi Gir/i }));
    // After dismiss, the welcome hero is replaced by the collapsed line
    expect(screen.queryByText(/7 dalga motoru/i)).toBeNull();
    expect(screen.getByText(/Bu site ne işe yarar/i)).toBeTruthy();
    expect(localStorage.getItem('pineal_guide_dismissed')).toBe('1');
  });

  it('formats FastAPI 422 detail arrays and error objects cleanly without [object Object]', () => {
    const out422 = formatApiError(
      { detail: [{ loc: ['body', 'evidence'], msg: 'Input should be a valid string', type: 'string_type' }] },
      'Fallback'
    );
    expect(out422).toContain('evidence: Input should be a valid string');
    expect(out422).not.toContain('[object Object]');

    expect(formatApiError({ error: { message: 'Kasa kilitli' }, detail: 'ignored' }, 'Fallback')).toBe('Kasa kilitli');
    expect(formatApiError({ detail: 'Geçersiz istek' }, 'Fallback')).toBe('Geçersiz istek');
    expect(formatApiError({}, 'Fallback mesajı')).toBe('Fallback mesajı');
  });

  it('sends client_id query parameter when ACIL DUR halt button is clicked', async () => {
    const calls = installFetch((path) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/tasks/task_xyz/halt')) return jsonResponse({ halted: true });
      return undefined;
    });

    taskStatus.set({ task_id: 'task_xyz', status: 'running' });
    isProcessing.set(true);
    render(UnifiedPinealCockpit);

    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/tasks/task_xyz/halt?client_id=test_room')).toBe(true);
    });
  });

  it('sends string evidence to /api/jury/vote and structured target_profile to shadow endpoints', async () => {
    const calls = installFetch((path, init) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/telemetry')) return jsonResponse({ capabilities: [] });
      if (path === '/api/jury/vote' && init?.method === 'POST') return jsonResponse({ available: true, consensus: true });
      if (path === '/api/experimental/shadow/analyze' && init?.method === 'POST') return jsonResponse({ narcissism: 0 });
      if (path === '/api/experimental/shadow/generate' && init?.method === 'POST') return jsonResponse({ strategy: 'mirroring' });
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    const sysBtn = container.querySelector<HTMLButtonElement>('button[data-tab="system"]');
    await fireEvent.click(sysBtn!);

    // Jury vote payload contract
    await fireEvent.input(screen.getByPlaceholderText(/Doğrulanacak iddia/i), { target: { value: 'Örnek iddia' } });
    await fireEvent.input(screen.getByPlaceholderText(/Dayanak kanıt metni/i), { target: { value: 'Somut gözlem' } });
    await fireEvent.click(screen.getByRole('button', { name: /Jüriye Sor/i }));

    await waitFor(() => {
      const req = calls.find((c) => c.path === '/api/jury/vote' && c.method === 'POST');
      expect(req).toBeTruthy();
      expect(typeof req!.body.evidence).toBe('string');
      expect(req!.body.evidence).toBe('Somut gözlem');
    });

    // Shadow analyze payload contract
    await fireEvent.input(screen.getByPlaceholderText(/Kişi \/ konu/i), { target: { value: 'ornek_kisi' } });
    await fireEvent.input(screen.getByPlaceholderText(/Örnek yazılar veya üslup notu/i), {
      target: { value: 'Birinci paylaşım\nİkinci paylaşım' },
    });
    await fireEvent.click(screen.getByRole('button', { name: /Çalıştır/i }));

    await waitFor(() => {
      const req = calls.find((c) => c.path === '/api/experimental/shadow/analyze' && c.method === 'POST');
      expect(req).toBeTruthy();
      expect(req!.body.posts).toEqual(['Birinci paylaşım', 'İkinci paylaşım']);
      expect(req!.body.recent_texts).toBeUndefined();
    });

    // Shadow generate payload contract
    const selects = container.querySelectorAll<HTMLSelectElement>('select.field-select');
    const shadowSelect = Array.from(selects).find((s) =>
      Array.from(s.options).some((o) => o.value === 'generate')
    );
    expect(shadowSelect).toBeTruthy();
    await fireEvent.change(shadowSelect!, { target: { value: 'generate' } });
    await fireEvent.input(await screen.findByPlaceholderText(/Bu mesajda amacınız nedir/i), {
      target: { value: 'Doğal merhaba' },
    });
    await fireEvent.click(screen.getByRole('button', { name: /Çalıştır/i }));

    await waitFor(() => {
      const req = calls.find((c) => c.path === '/api/experimental/shadow/generate' && c.method === 'POST');
      expect(req).toBeTruthy();
      expect(req!.body.target_profile).toEqual({
        username: 'ornek_kisi',
        bio: 'Birinci paylaşım\nİkinci paylaşım',
        posts: ['Birinci paylaşım', 'İkinci paylaşım'],
      });
      expect(req!.body.goal).toBe('Doğal merhaba');
    });
  });

  it('renders structured demo report cards without raw JSON dump and uses corrected SENTETİK label', async () => {
    installFetch((path) => {
      if (path === '/api/public/demo-reports') {
        return jsonResponse({
          synthetic: true,
          notice: 'Bu raporlar SENTETİKTİR; gerçek kişi/kurum verisi taşımaz.',
          reports: [
            {
              id: 'bireysel-acik-profil',
              title: 'Örnek Rapor #1 — Açık Sosyal Medya Profili',
              subtitle: '7 sütunlu analiz çıktısı.',
              subject_label: '@ornek-kullanici (SENTETİK)',
              synthetic: true,
            },
          ],
        });
      }
      if (path === '/api/public/demo-reports/bireysel-acik-profil') {
        return jsonResponse({
          id: 'bireysel-acik-profil',
          title: 'Örnek Rapor #1 — Açık Sosyal Medya Profili',
          subtitle: '7 sütunlu analiz çıktısı.',
          scenario: 'Bireysel profil — açık kaynak OSINT',
          subject_label: '@ornek-kullanici (SENTETİK)',
          notice: 'Bu rapor SENTETİK bir örnektir.',
          confidence: { label: 'Yüksek kapsam (6/7 sütun veri üretti)', caveat: 'Yalnızca açık paylaşımlar.' },
          findings: [
            { id: 'f1', severity: 'medium', title: 'Paylaşım ritmi gece saatlerinde yoğunlaşıyor', quote: 'Son 30 gönderinin 19 tanesi gece paylaşılmış.' },
          ],
          pillars: [
            { id: 'chronos', label: 'ZAMAN', status: 'OBSERVED', summary: 'Gece yoğunluklu ritim.' },
          ],
          limitations: ['Özel mesajlar taranmaz.'],
        });
      }
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByTestId('open-demo-btn'));
    const reportBtn = await screen.findByText(/Örnek Rapor #1/i);
    await fireEvent.click(reportBtn);

    const card = await screen.findByTestId('demo-report-card');
    expect(card.textContent).toContain('Öne Çıkan Bulgular');
    expect(card.textContent).toContain('İnceleme Alanları Özeti');
    expect(card.textContent).toContain('Bilinen Sınırlar');
    expect(card.textContent).toContain('@ornek-kullanici (SENTETİK)');
    expect(container.querySelector('pre.json-pre')).toBeNull();
  });

  it('keeps specialist sidebar tools grouped under Uzman Araçları and guides bare website domains honestly on Home screen', async () => {
    installFetch(() => undefined);
    const { container } = render(UnifiedPinealCockpit);

    const advToggle = screen.getByTestId('toggle-advanced-nav');
    expect(advToggle.textContent).toContain('Uzman Araçları');

    // Primary 3 tabs are home, cross, reports; company lives inside Uzman Araçları
    const crossNav = container.querySelector<HTMLButtonElement>('button[data-tab="cross"]');
    expect(crossNav?.closest('details')).toBeNull();
    const companyNav = container.querySelector<HTMLButtonElement>('button[data-tab="company"]');
    expect(companyNav?.closest('details')).not.toBeNull();

    const targetInput = screen.getByPlaceholderText(/Hedef Profil URL/i);
    await fireEvent.input(targetInput, { target: { value: 'ornek-sirket.com.tr' } });

    const banner = await screen.findByTestId('company-redirect-banner');
    expect(banner.textContent).toContain('internet sitesi veya alan adı');

    const gotoBtn = screen.getByTestId('goto-company-scan-btn');
    await fireEvent.click(gotoBtn);

    expect(companyNav?.classList.contains('active')).toBe(true);
  });

  it('starts in calm 3-step view, renders Life Rupture longitudinal card on task update, and shows 3-tier capability honesty strip', async () => {
    installFetch((path) => {
      if (path.startsWith('/api/telemetry')) {
        return jsonResponse({
          capabilities: [
            { id: 'extractor.identity.socid', available: true, reason: null },
            { id: 'sensor.x.twscrape', available: false, reason: 'policy:gate_disabled' },
            { id: 'sensor.company.harvester', available: false, reason: 'dependency_missing:theHarvester' },
          ],
        });
      }
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);

    const stepBar = screen.getByTestId('calm-three-step-bar');
    expect(stepBar.textContent).toContain('Hedefi Girin');
    expect(stepBar.textContent).toContain('18+ ve Açık Rızayı Onaylayın');
    expect(stepBar.textContent).toContain('Kanıtlı Özet ve Değişimi İnceleyin');

    const expertFold = screen.getByTestId('expert-home-fold') as HTMLDetailsElement;
    const pillarsFold = screen.getByTestId('pillars-preview-fold') as HTMLDetailsElement;
    expect(expertFold.open).toBe(false);
    expect(pillarsFold.open).toBe(false);

    taskStatus.set({
      task_id: 'tsk-rupture-1',
      status: 'completed',
      life_rupture: {
        status: 'CANDIDATE_CLUSTER',
        confirmed_independent_signal_count: 2,
        family_count: 3,
        persistence_days: 18,
        decision_summary: 'Son 18 günde iki bağımsız eksende paylaşım ritmi değişimi gözlendi.',
      },
    });

    const ruptureCard = await screen.findByTestId('life-rupture-card');
    expect(ruptureCard.textContent).toContain('Yaşam Kırılması');
    expect(ruptureCard.textContent).toContain('Aday Değişim Kümesi');
    expect(ruptureCard.textContent).toContain('Son 18 günde iki bağımsız eksende');
    expect(pillarsFold.open).toBe(true);

    const sysBtn = container.querySelector<HTMLButtonElement>('button[data-tab="system"]');
    await fireEvent.click(sysBtn!);

    const honestyStrip = await screen.findByTestId('capability-honesty-strip');
    expect(honestyStrip.textContent).toContain('Doğrudan Hazır');
    expect(honestyStrip.textContent).toContain('İzin / Kasa Bekliyor');
    expect(honestyStrip.textContent).toContain('Ek Kurulum Gerekiyor');
  });

  it('renders single-page 3-section Decision Summary separating observations, interpretations, and missing evidence', async () => {
    installFetch(() => undefined);
    render(UnifiedPinealCockpit);

    taskStatus.set({
      task_id: 'tsk-decision-42',
      status: 'completed',
      target_profile: {
        username: 'selin_ornek',
        posts_count: 14,
        followers_count: 320,
        bio: 'Tasarım ve fotoğraf notları',
      },
      depth_report: {
        essence_one_liner: 'Gece saatlerinde üretime odaklanan sakin bir anlatım dili var.',
      },
      channel_status: [
        { channel: 'instagram', status: 'ok' },
        { channel: 'sensor.x.twscrape', status: 'not_run', reason: 'policy:gate_disabled' },
      ],
      investigation: {
        still_unknown: ['Son üç aydaki paylaşım aralığının nedeni doğrulanamadı'],
      },
      evidence_chain: [
        {
          agent: 'pillar_evidence_adapter',
          evidence_type: 'canonical_evidence',
          result: {
            schema_version: 'evidence-item-v1',
            items: [
              {
                evidence_id: 'ev-obs-1',
                epistemic_type: 'observation',
                content: 'Paylaşımların %70 kadarı 22:00 sonrasında yapılmış.',
                provenance_refs: ['target_profile.post_times'],
                confidence: 0.9,
              },
              {
                evidence_id: 'ev-obs-unsourced',
                epistemic_type: 'observation',
                content: 'Hedef her hafta sonu dağa çıkıyor.',
                confidence: 0.9,
              },
              {
                evidence_id: 'ev-inf-1',
                epistemic_type: 'inference',
                content: 'Gece çalışma alışkanlığı baskın görünüyor.',
                confidence: 0.65,
              },
            ],
          },
        },
      ],
    });

    const sheet = await screen.findByTestId('decision-summary-sheet');
    expect(sheet.textContent).toContain('1. Ne biliyoruz?');
    expect(sheet.textContent).toContain('2. Hangi kanıtla biliyoruz?');
    expect(sheet.textContent).toContain('3. Hangi adımı atabiliriz?');

    const obsCol = screen.getByTestId('epistemic-observations');
    const infCol = screen.getByTestId('epistemic-inferences');
    const gapCol = screen.getByTestId('epistemic-gaps');

    expect(obsCol.textContent).toContain('Açık profilde 14 gönderi kaydı okundu.');
    expect(obsCol.textContent).toContain('Paylaşımların %70 kadarı 22:00 sonrasında yapılmış.');
    // [P0] Kaynaksız "gözlem" GÖZLEM sütununa giremez; eksik kanıt sütununda KAYNAKSIZ görünür.
    expect(obsCol.textContent).not.toContain('Hedef her hafta sonu dağa çıkıyor.');

    expect(infCol.textContent).toContain('Gece saatlerinde üretime odaklanan sakin bir anlatım dili var.');
    expect(infCol.textContent).toContain('Gece çalışma alışkanlığı baskın görünüyor.');

    expect(gapCol.textContent).toContain('X (Twitter) açık gönderileri çalışmadı');
    expect(gapCol.textContent).toContain('hedefte iz olmadığı anlamına gelmez');
    expect(gapCol.textContent).toContain('Son üç aydaki paylaşım aralığının nedeni doğrulanamadı');
    expect(gapCol.textContent).toContain('[KAYNAKSIZ] Hedef her hafta sonu dağa çıkıyor.');

    const rawFold = screen.getByTestId('raw-evidence-fold') as HTMLDetailsElement;
    expect(rawFold.open).toBe(false);

    // Kanıt yetersizliğinden durdurulan görevde net uyarı verilmeli
    taskStatus.set({
      task_id: 'tsk-halted-1',
      status: 'halted_evidence',
      halted_reason: 'Yeterli açık gönderi bulunamadı',
      evidence_chain: [],
    });

    const nextStep = await screen.findByTestId('decision-section-next-step');
    expect(nextStep.textContent).toContain('Eldeki Kanıt Kesin Karar İçin Yetersiz');
  });

  it('unlocks research mode & cross fallback from Settings, shows change diff on main screen, bridges side-room findings, and translates Lilith hormone labels', async () => {
    const calls = installFetch((path, init) => {
      if (path.startsWith('/api/vault/status')) return jsonResponse({ locked: false });
      if (path.startsWith('/api/llm/routing')) {
        return jsonResponse({
          has_openrouter: true,
          capability_profile: 'strict',
          allow_cross_platform_fallback: false,
          routing: {},
        });
      }
      if (path === '/api/vault' && init?.method === 'POST') {
        return jsonResponse({ status: 'secured' });
      }
      if (path === '/api/commander/inject' && init?.method === 'POST') {
        return jsonResponse({ status: 'injected' });
      }
      if (path === '/api/experimental/maigret/scan' && init?.method === 'POST') {
        return jsonResponse({
          available: true,
          found_sites: [{ site: 'GitHub', url: 'https://github.com/ada_ornek' }],
        });
      }
      if (path === '/api/lilith/strategy' && init?.method === 'POST') {
        return jsonResponse({
          status: 'ok',
          lilith: { hook: 'Sade açılış cümlesi', psychological_angle: 'Ortak üretim ritmi' },
          neuro_metrics: { viral_coefficient_score: 7.2, dominant_neurotransmitter: 'dopamine' },
          counter_moves: [],
        });
      }
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);

    // 1) Ayarlardan Tam Araştırma Kipi + açık kaynak geçişi kaydı
    const settingsBtn = screen.getByTestId('open-settings-btn');
    await fireEvent.click(settingsBtn);
    const modeSelect = (await screen.findByLabelText(/Çalışma kipi seçimi/i)) as HTMLSelectElement;
    await fireEvent.change(modeSelect, { target: { value: 'research_operator' } });
    const crossCheck = screen.getByLabelText(/Açık kaynak ve çapraz aramaya otomatik geç/i) as HTMLInputElement;
    await fireEvent.click(crossCheck);
    await fireEvent.click(screen.getByRole('button', { name: /KAYDET VE UYGULA/i }));

    await waitFor(() => {
      const vaultCall = calls.find((c) => c.path === '/api/vault' && c.method === 'POST');
      expect(vaultCall).toBeTruthy();
      expect(vaultCall!.body.capability_profile).toBe('research_operator');
      expect(vaultCall!.body.allow_cross_platform_fallback).toBe(true);
    });
    await fireEvent.click(screen.getAllByRole('button', { name: /^Kapat$/i })[0]);

    // 2) Çapraz Tarama odasından Aktif İncelemeye Ekle köprüsü
    const crossTab = container.querySelector<HTMLButtonElement>('button[data-tab="cross"]');
    await fireEvent.click(crossTab!);
    const usernameInput = await screen.findByPlaceholderText(/ornek_kullanici/i);
    await fireEvent.input(usernameInput, { target: { value: 'ada_ornek' } });
    await fireEvent.click(screen.getByLabelText(/Kullanıcı adı sahibinin 18 yaşını/i));
    await fireEvent.click(screen.getByRole('button', { name: /Kullanıcı Adını Tara/i }));

    const attachBtn = await screen.findByTestId('attach-maigret-btn');
    await fireEvent.click(attachBtn);
    await waitFor(() => {
      expect(calls.some((c) => c.path === '/api/commander/inject' && c.method === 'POST')).toBe(true);
    });

    // Ana Ekranda hem eklenen yan oda bulgusu hem önceki incelemeyle fark kutusu görünür
    taskStatus.update((prev: any) => ({
      ...prev,
      task_id: 'scan_t2',
      status: 'completed',
      target_profile: { username: 'ada_ornek' },
      changes: {
        available: true,
        previous_task_id: 'scan_t1',
        added: [{ summary: 'GitHub profili doğrulandı' }],
        changed: [],
        removed: [],
      },
    }));
    const homeTab = container.querySelector<HTMLButtonElement>('button[data-tab="home"]');
    await fireEvent.click(homeTab!);

    const knowSection = await screen.findByTestId('decision-section-know');
    expect(knowSection.textContent).toContain('@ada_ornek için 1 olasılıklı aday platform eşleşmesi bulundu.');
    const diffBox = await screen.findByTestId('change-diff-box');
    expect(diffBox.textContent).toContain('Önceki İncelemeden Bu Yana Ne Değişti?');
    expect(diffBox.textContent).toContain('GitHub profili doğrulandı');

    // 3) Lilith iletişim ekranında sahte hormon etiketi yerine dürüst Türkçe gösterge ve metodoloji notu basılır
    const lilithTab = container.querySelector<HTMLButtonElement>('button[data-tab="lilith"]');
    await fireEvent.click(lilithTab!);
    const lilithUsers = await screen.findAllByPlaceholderText(/@kullanici/i);
    await fireEvent.input(lilithUsers[lilithUsers.length - 1], { target: { value: 'ada_ornek' } });
    const goalInput = await screen.findByPlaceholderText(/Ne tür bir ilk mesaj/i);
    await fireEvent.input(goalInput, { target: { value: 'Tanışma mesajı' } });
    await fireEvent.click(screen.getByRole('button', { name: /STRATEJİ ÜRET/i }));

    expect(await screen.findByText(/Merak ve Dikkat Gücü/)).toBeTruthy();
    expect((await screen.findByTestId('lilith-methodology-note')).textContent).toContain('beyin kimyası ölçümü değildir');
    expect(screen.queryByText(/Baskın Tetik:/)).toBeNull();
  });

  it('enforces Aspasia command consent UI, surfaces N/6 engine coverage, Life Rupture windows, and separates Media measurement from inference', async () => {
    const calls = installFetch((path, init) => {
      if (path.startsWith('/api/aspasia/command') && init?.method === 'POST') {
        const body = JSON.parse(String(init.body || '{}'));
        if (!body.subject_consent) {
          return jsonResponse(
            { error: { code: 'CONSENT_REQUIRED', message: 'Açık rıza beyanı gerekli' } },
            423,
          );
        }
        return jsonResponse({ command_id: 'cmd_1', accepted: true, intent: 'run_profile_analysis', task_id: 'op_cmd_1' });
      }
      if (path.startsWith('/api/media/analyze') && init?.method === 'POST') {
        return jsonResponse({
          source: '/tmp/sample.mp4',
          evidence_total: 2,
          modes: {
            frames: {
              available: true,
              notes: { sha256: 'abc123', fps: 30 },
              evidence: [
                {
                  evidence_id: 'ev_1',
                  epistemic_type: 'observation',
                  measurement_layer: 'technical_measurement',
                  content: 'Kare parlaklık ortalaması: 124.2 · sahne kesmesi: 3',
                },
              ],
            },
          },
        });
      }
      return undefined;
    });

    const { container } = render(UnifiedPinealCockpit);

    // Ana ekranda Lilith kartında sahte beyin kimyası başlıkları kalmamalı
    expect(container.textContent).not.toContain('Dopamin Kancası');
    expect(container.textContent).not.toContain('Amigdala Uyarımı');

    // N/6 motor kapsamı ve Yaşam Kırılması dönem/sınır şeridi
    taskStatus.set({
      task_id: 'task_honesty_1',
      status: 'completed',
      target_profile: { username: 'deniz_k', posts_count: 14 },
      key_report: {
        confidence: 4 / 6,
        pillar_summary: {
          frequency: 'ok',
          seismos: 'ok',
          void: 'ok',
          strata: 'ok',
          gravity: 'INSUFFICIENT_DATA',
          pulse: 'INSUFFICIENT_DATA',
        },
      },
      life_rupture: {
        status: 'RUPTURE_CONFIRMED',
        confirmed_independent_signal_count: 3,
        family_count: 3,
        persistence_days: 84,
        baseline_window_start: '2023-01-10T10:00:00+00:00',
        baseline_window_end: '2023-04-10T10:00:00+00:00',
        cluster_window_start: '2024-02-01T10:00:00+00:00',
        cluster_window_end: '2024-05-01T10:00:00+00:00',
        root_cause: 'UNKNOWN',
        decision_summary: 'Üç bağımsız sinyalde kalıcı ritim değişimi gözlendi.',
      },
    } as any);

    const coveragePill = await screen.findByTestId('engine-coverage-pill');
    expect(coveragePill.textContent).toContain('Kapsam: 4/6 motor ölçüldü');
    const ruptureCard = await screen.findByTestId('life-rupture-card');
    expect(ruptureCard.textContent).toContain('2023-01-10 → 2023-04-10');
    expect(ruptureCard.textContent).toContain('2024-02-01 → 2024-05-01');
    expect((await screen.findByTestId('life-rupture-nonclinical-strip')).textContent).toContain('psikolojik teşhis değildir');

    // Aspasia doğal dil komutu: rıza yoksa 423, rıza işaretlenince kabul edilir
    const aspasiaTab = container.querySelector<HTMLButtonElement>('button[data-tab="aspasia"]');
    await fireEvent.click(aspasiaTab!);
    expect(container.textContent).not.toContain('şirket sorgularını doğrudan konuşarak');
    const cmdBox = await screen.findByTestId('aspasia-command-box');
    const cmdInput = cmdBox.querySelector('input[type="text"]') as HTMLInputElement;
    await fireEvent.input(cmdInput, { target: { value: 'https://www.instagram.com/deniz_k/ profilini incele' } });
    await fireEvent.click(await screen.findByTestId('aspasia-command-submit'));
    expect(await screen.findByText(/Açık rıza beyanı gerekli/)).toBeTruthy();

    await fireEvent.click(await screen.findByTestId('aspasia-command-consent'));
    await fireEvent.click(await screen.findByTestId('aspasia-command-submit'));
    expect(await screen.findByText(/op_cmd_1/)).toBeTruthy();
    expect(calls.filter((c) => c.path === '/api/aspasia/command').length).toBe(2);

    // Medya ekranı: kesin teknik ölçüm ile görsel yorum kutusu ayrıdır
    const mediaTab = container.querySelector<HTMLButtonElement>('button[data-tab="media"]');
    await fireEvent.click(mediaTab!);
    const mediaInput = await screen.findByPlaceholderText(/sunucunun erişebildiği adres/i);
    await fireEvent.input(mediaInput, { target: { value: '/tmp/sample.mp4' } });
    await fireEvent.click(screen.getByRole('button', { name: /Medyayı İncele/i }));
    expect((await screen.findByTestId('media-technical-measurements')).textContent).toContain('Kare parlaklık ortalaması');
    expect((await screen.findByTestId('media-semantic-inferences')).textContent).toContain('görsel anlam yorumu karıştırılmadı');
  });
});
