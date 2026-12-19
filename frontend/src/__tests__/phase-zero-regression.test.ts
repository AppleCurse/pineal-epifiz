import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import UnifiedPinealCockpit from '../components/UnifiedPinealCockpit.svelte';
import CrossScanTab from '../components/cockpit/CrossScanTab.svelte';
import CockpitHeader from '../components/cockpit/CockpitHeader.svelte';
import { apiAuthRequired, health } from '../lib/telemetry';
import { activeTab } from '../lib/theme';
import { armEngaged, clientId, isProcessing, taskStatus } from '../store';

function json(data: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => data } as Response;
}

beforeEach(() => {
  activeTab.set('home');
  clientId.set('test_room');
  isProcessing.set(false);
  armEngaged.set(false);
  taskStatus.set(null);
  apiAuthRequired.set(false);
  globalThis.fetch = vi.fn(async () => json({})) as typeof fetch;
});

describe('Phase 0 regression: real API contracts', () => {
  it('opens settings on authentication failure without toggling the vault', async () => {
    const openSettings = vi.fn();
    const toggleVault = vi.fn();
    apiAuthRequired.set(true);
    health.update((h) => ({ ...h, status: 'auth_required', ok: false }));
    render(CockpitHeader, { onOpenSettings: openSettings, onToggleVault: toggleVault });
    await fireEvent.click(screen.getByRole('button', { name: 'Erişim Anahtarı Gir' }));
    expect(openSettings).toHaveBeenCalledOnce();
    expect(toggleVault).not.toHaveBeenCalled();
    expect(screen.queryByText('Bağlantı Yok')).toBeNull();
  });

  it.each([401, 403, 404, 500])('does not claim a halt on HTTP %s', async (status) => {
    globalThis.fetch = vi.fn(async (input) => String(input).includes('/halt?') ? json({ error: 'failed' }, status) : json({})) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    armEngaged.set(true);
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText(/Durdurma doğrulanamadı; işlem devam ediyor olabilir/i);
    expect(get(isProcessing)).toBe(true);
    expect(get(armEngaged)).toBe(true);
  });

  it('does not treat an unverified 200 response as a halt', async () => {
    globalThis.fetch = vi.fn(async (input) => String(input).includes('/halt?') ? json({ status: 'processing', task_id: 'test-task' }) : json({})) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText(/Durdurma doğrulanamadı/);
    expect(get(isProcessing)).toBe(true);
  });

  it('rejects an unconsented phone Enter and uses no automatic bridge', async () => {
    const calls: Array<{url: string; body: any}> = [];
    globalThis.fetch = vi.fn(async (input, init) => {
      const url = String(input);
      calls.push({ url, body: typeof init?.body === 'string' ? JSON.parse(init.body) : null });
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    const input = screen.getByPlaceholderText(/Hedef Profil URL/i);
    await fireEvent.input(input, { target: { value: '+905551112233' } });
    expect(screen.queryByRole('button', { name: /ANALİZİ BAŞLAT/i })).toBeNull();
    await fireEvent.keyDown(input, { key: 'Enter' });
    await screen.findByText(/Telefon sorgusu için açık rıza beyanı gereklidir/);
    expect(calls.some((call) => call.url.endsWith('/api/commander/phone-probe'))).toBe(false);
    await fireEvent.click(screen.getByLabelText(/Bu telefon numarasının sahibinin 18 yaşını/));
    await fireEvent.click(screen.getByRole('button', { name: /NUMARAYI SORGULA/i }));
    const phoneCall = calls.find((call) => call.url.endsWith('/api/commander/phone-probe'));
    expect(phoneCall?.body.subject_consent).toBe(true);
    expect(phoneCall?.body.auto_bridge_social).toBe(false);
  });

  it('preserves the running state when a halt request times out', async () => {
    const nativeSetTimeout = globalThis.setTimeout;
    vi.spyOn(globalThis, 'setTimeout').mockImplementation(((fn: TimerHandler, delay?: number, ...args: any[]) =>
      nativeSetTimeout(fn, delay === 10000 ? 10 : delay, ...args)) as typeof setTimeout);
    globalThis.fetch = vi.fn(async (input, init) => {
      if (String(input).includes('/halt?')) {
        return new Promise<Response>((_resolve, reject) => init?.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError'))));
      }
      return json({});
    }) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText(/Durdurma doğrulanamadı/);
    expect(get(isProcessing)).toBe(true);
  });

  it.each([
    [401, 'Erişim Anahtarı Gerekli'],
    [403, 'Erişim Yetkisi Yok'],
    [500, 'Sunucu Hatası'],
  ])('distinguishes health HTTP %s from a network outage', async (status, label) => {
    globalThis.fetch = vi.fn(async (input) => {
      const url = String(input);
      if (url.includes('/api/health/detail') || url.includes('/api/telemetry')) return json({}, status);
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await screen.findByText(label);
    expect(screen.queryByText('Bağlantı Yok')).toBeNull();
    expect(screen.queryByText('Sohbet Hazır')).toBeNull();
  });

  it('reports a real health network failure as unreachable', async () => {
    globalThis.fetch = vi.fn(async (input) => {
      if (String(input).includes('/api/health/detail')) throw new TypeError('network');
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await screen.findByText('Bağlantı Yok');
  });

  it('does not claim a halt on network failure', async () => {
    globalThis.fetch = vi.fn(async (input) => {
      if (String(input).includes('/halt?')) throw new TypeError('network');
      return json({});
    }) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText(/Durdurma doğrulanamadı; işlem devam ediyor olabilir/i);
    expect(get(isProcessing)).toBe(true);
  });

  it('accepts only the server-confirmed halt for the current task', async () => {
    globalThis.fetch = vi.fn(async (input) => String(input).includes('/halt?')
      ? json({ status: 'halted_user', task_id: 'test-task' }) : json({})) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText('Görev durduruldu.');
    expect(get(isProcessing)).toBe(false);
  });

  it('renders both scanners’ found_sites and partial error counts', async () => {
    globalThis.fetch = vi.fn(async (input) => {
      const url = String(input);
      if (url.includes('/maigret/scan')) return json({ available: true, found_sites: [{ site: 'GitHub', url: 'https://github.com/example' }], scanned_count: 10, error_count: 2 });
      if (url.includes('/holehe/scan')) return json({ available: true, found_sites: [{ site: 'Example', domain: 'example.org' }], scanned_count: 8, error_count: 3 });
      return json({});
    }) as typeof fetch;
    render(CrossScanTab, { targetUrl: '@example' });
    expect((screen.getByPlaceholderText('Örn: ornek_kullanici') as HTMLInputElement).value).toBe('example');
    await fireEvent.click(screen.getByLabelText(/Kullanıcı adı sahibinin 18 yaşını/i));
    await fireEvent.click(screen.getByRole('button', { name: 'Kullanıcı Adını Tara' }));
    await screen.findByText(/1 aday eşleşme/);
    expect(screen.getByText(/Taranan: 10 · Hatalı: 2/)).toBeTruthy();
    await fireEvent.input(screen.getByPlaceholderText('ornek@alanadi.com'), { target: { value: 'person@example.org' } });
    await fireEvent.click(screen.getByLabelText(/E-posta sahibinin 18 yaşını/i));
    await fireEvent.click(screen.getByRole('button', { name: 'E-postayı Tara' }));
    await screen.findByText('Aday Eşleşmeler: 1');
    expect(screen.getByText(/Taranan: 8 · Hatalı: 3/)).toBeTruthy();
    expect(screen.queryByText(/üyeliği doğrulandı/i)).toBeNull();
  });

  it('sends subject and operator context separately without discarding either', async () => {
    const calls: Array<{url: string; body: any}> = [];
    globalThis.fetch = vi.fn(async (input, init) => {
      const url = String(input);
      calls.push({ url, body: typeof init?.body === 'string' ? JSON.parse(init.body) : null });
      if (url.endsWith('/api/target/preflight')) return json({ eligible: true });
      if (url.endsWith('/api/initiate')) return json({ task_id: 'context-task' });
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.input(screen.getByPlaceholderText(/Hedef Profil URL/i), { target: { value: '@example' } });
    await fireEvent.click(screen.getByRole('button', { name: /Ek Bilgi Ekle/i }));
    const values = [
      ['Örn: Gece okumaları, felsefe, kahve...', 'subject rituals'],
      ['Örn: Klasik müzik, caz, rock...', 'subject playlist'],
      ['Örn: İş birliği kurmak, ortak zemin bulmak...', 'subject goal'],
      ['Kendi ilgi alanlarınız...', 'operator rituals'],
      ['Sevdiğiniz müzikler...', 'operator playlist'],
      ['Yaklaşım amacınız...', 'operator goal'],
    ];
    for (const [placeholder, value] of values) await fireEvent.input(screen.getByPlaceholderText(placeholder), { target: { value } });
    await fireEvent.click(screen.getByLabelText(/18\+ Reşit & KVKK Açık Rıza Beyanı/i));
    await fireEvent.click(screen.getByRole('button', { name: /ANALİZİ BAŞLAT/i }));
    await screen.findByText(/Görev kabul edildi/);
    const body = calls.find((c) => c.url.endsWith('/api/initiate'))?.body;
    expect(body.operator_context).toEqual({ rituals: 'operator rituals', playlist: 'operator playlist', envies: 'operator goal' });
    expect(body.subject_context).toEqual({ rituals: 'subject rituals', playlist: 'subject playlist', envies: 'subject goal' });
    expect(body.rituals).toBe('operator rituals');
  });

  it.each([null, {}, { eligible: 'true' }])('rejects malformed preflight %j', async (preflight) => {
    const calls: string[] = [];
    globalThis.fetch = vi.fn(async (input) => {
      const url = String(input); calls.push(url);
      return url.endsWith('/api/target/preflight') ? json(preflight) : json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.input(screen.getByPlaceholderText(/Hedef Profil URL/i), { target: { value: '@example' } });
    await fireEvent.click(screen.getByLabelText(/18\+ Reşit & KVKK Açık Rıza Beyanı/i));
    await fireEvent.click(screen.getByRole('button', { name: /ANALİZİ BAŞLAT/i }));
    await screen.findByText(/Ön kontrol yanıtı doğrulanamadı/);
    expect(calls.some((url) => url.endsWith('/api/initiate'))).toBe(false);
  });

  it('keeps social bridge unchecked in the cross-scan phone form', () => {
    render(CrossScanTab);
    const checkbox = screen.getByLabelText(/Aday kullanıcı adlarını otomatik sosyal platformlarda yokla/i) as HTMLInputElement;
    expect(checkbox.checked).toBe(false);
  });

  it('blocks initiation when preflight is rejected', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).includes('/api/target/preflight') ? json({}, 503) : json({}));
    globalThis.fetch = fetchMock as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.input(screen.getByPlaceholderText(/Hedef Profil URL/i), { target: { value: '@example' } });
    await fireEvent.click(screen.getByLabelText(/18\+ Reşit & KVKK Açık Rıza Beyanı/i));
    await fireEvent.click(screen.getByRole('button', { name: /ANALİZİ BAŞLAT/i }));
    await screen.findByText(/Ön kontrol tamamlanamadı \(503\)/i);
    expect(get(isProcessing)).toBe(false);
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/api/initiate'))).toBe(false);
  });

  it('blocks initiation on preflight network failure', async () => {
    const calls: string[] = [];
    globalThis.fetch = vi.fn(async (input) => {
      const url = String(input); calls.push(url);
      if (url.endsWith('/api/target/preflight')) throw new TypeError('network');
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.input(screen.getByPlaceholderText(/Hedef Profil URL/i), { target: { value: '@example' } });
    await fireEvent.click(screen.getByLabelText(/18\+ Reşit & KVKK Açık Rıza Beyanı/i));
    await fireEvent.click(screen.getByRole('button', { name: /ANALİZİ BAŞLAT/i }));
    await screen.findByText(/Sunucuyla bağlantı kurulamadı/);
    expect(calls.some((url) => url.endsWith('/api/initiate'))).toBe(false);
    expect(get(isProcessing)).toBe(false);
  });

  it('shows a failed halt outside the home tab', async () => {
    globalThis.fetch = vi.fn(async (input) => String(input).includes('/halt?') ? json({}, 503) : json({})) as typeof fetch;
    taskStatus.set({ task_id: 'test-task', status: 'processing' });
    isProcessing.set(true);
    activeTab.set('cross');
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByRole('button', { name: /ACİL DUR/i }));
    await screen.findByText(/Durdurma doğrulanamadı; işlem devam ediyor olabilir/);
    expect(get(isProcessing)).toBe(true);
  });

  it('clears phone consent when the target changes', async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL) => json({}));
    globalThis.fetch = fetchMock as typeof fetch;
    render(UnifiedPinealCockpit);
    const input = screen.getByPlaceholderText(/Hedef Profil URL/i);
    await fireEvent.input(input, { target: { value: '+905551112233' } });
    await fireEvent.click(screen.getByLabelText(/Bu telefon numarasının sahibinin 18 yaşını/));
    await fireEvent.input(input, { target: { value: '+905551112234' } });
    expect((screen.getByLabelText(/Bu telefon numarasının sahibinin 18 yaşını/) as HTMLInputElement).checked).toBe(false);
    await fireEvent.keyDown(input, { key: 'Enter' });
    await screen.findByText(/Telefon sorgusu için açık rıza beyanı gereklidir/);
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/api/commander/phone-probe'))).toBe(false);
  });


  it('retries the failed selected demo report rather than the showcase list', async () => {
    let reportCalls = 0;
    let listCalls = 0;
    globalThis.fetch = vi.fn(async (input) => {
      const url = String(input);
      if (url.endsWith('/api/public/demo-reports')) {
        listCalls++;
        return json({ reports: [{ id: 'demo', title: 'Örnek test raporu' }] });
      }
      if (url.endsWith('/api/public/demo-reports/demo')) {
        reportCalls++;
        return reportCalls === 1 ? json({}, 503) : json({ id: 'demo', title: 'Yüklenen rapor' });
      }
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByTestId('open-demo-btn'));
    await fireEvent.click(await screen.findByText('Örnek test raporu'));
    await screen.findByText(/Örnek rapor yüklenemedi.*503/);
    await fireEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }));
    expect((await screen.findByTestId('demo-report-card')).textContent).toContain('Yüklenen rapor');
    expect(reportCalls).toBe(2);
    expect(listCalls).toBe(1);
  });

  it('reports legal notice failure and retries successfully', async () => {
    let fail = true;
    globalThis.fetch = vi.fn(async (input) => {
      if (String(input).endsWith('/api/public/notice')) return fail ? json({}, 503) : json({ headline: 'Güncel yasal bildirim' });
      return json({});
    }) as typeof fetch;
    render(UnifiedPinealCockpit);
    await fireEvent.click(screen.getByTestId('open-terms-btn'));
    await screen.findByText(/Yasal bildirim yüklenemedi.*503/);
    fail = false;
    await fireEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }));
    await screen.findAllByText('Güncel yasal bildirim');
    expect(screen.queryByText(/Yasal bildirim yüklenemedi/)).toBeNull();
  });


  it('requires and clears consent separately for username and email scans', async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL) => json({ available: true, found_sites: [] }));
    globalThis.fetch = fetchMock as typeof fetch;
    render(CrossScanTab);
    const username = screen.getByPlaceholderText('Örn: ornek_kullanici');
    const email = screen.getByPlaceholderText('ornek@alanadi.com');
    await fireEvent.input(username, { target: { value: 'example' } });
    await fireEvent.input(email, { target: { value: 'person@example.org' } });
    const userButton = screen.getByRole('button', { name: 'Kullanıcı Adını Tara' }) as HTMLButtonElement;
    const emailButton = screen.getByRole('button', { name: 'E-postayı Tara' }) as HTMLButtonElement;
    expect(userButton.disabled).toBe(true);
    expect(emailButton.disabled).toBe(true);
    await fireEvent.click(screen.getByLabelText(/Kullanıcı adı sahibinin 18 yaşını/));
    expect(userButton.disabled).toBe(false);
    expect(emailButton.disabled).toBe(true);
    await fireEvent.input(username, { target: { value: 'different' } });
    expect(userButton.disabled).toBe(true);
    await fireEvent.click(screen.getByLabelText(/E-posta sahibinin 18 yaşını/));
    expect(emailButton.disabled).toBe(false);
    await fireEvent.input(email, { target: { value: 'other@example.org' } });
    expect(emailButton.disabled).toBe(true);
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/scan'))).toBe(false);
  });

});
