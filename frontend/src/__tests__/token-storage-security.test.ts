import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const key = 'pineal_api_token';

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  vi.resetModules();
});
afterEach(() => vi.restoreAllMocks());

describe('API key storage policy', () => {
  it('removes legacy persistent credentials without silently restoring them', async () => {
    localStorage.setItem(key, 'old-secret');
    const store = await import('../store');
    expect(localStorage.getItem(key)).toBeNull();
    expect(store.currentApiToken()).toBe('');
  });

  it('uses a runtime-only credential for API calls and forgets it on reload', async () => {
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response('{}', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    const store = await import('../store');
    store.setApiToken(' secret ');
    await store.apiFetch('/api/test');
    const headers = fetchMock.mock.calls[0][1]?.headers as Headers;
    expect(headers.get('X-API-Key')).toBe('secret');
    expect(localStorage.getItem(key)).toBeNull();
    expect(sessionStorage.getItem(key)).toBeNull();
    vi.resetModules();
    const reloaded = await import('../store');
    expect(reloaded.currentApiToken()).toBe('');
    await reloaded.apiFetch('/api/test');
    expect((fetchMock.mock.calls[1][1]?.headers as Headers).has('X-API-Key')).toBe(false);
    vi.unstubAllGlobals();
  });
});
