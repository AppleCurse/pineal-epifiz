import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, fireEvent, waitFor } from '@testing-library/svelte';
import { epistemicBadgeLabel } from '../lib/epistemic';
import { clientId, taskStatus } from '../store';
import DeterministicWorkbench from '../components/cockpit/DeterministicWorkbench.svelte';
import LifeRuptureMatrix from '../components/cockpit/LifeRuptureMatrix.svelte';
import { get } from 'svelte/store';

describe('G3 Epistemic Classifier & Client ID', () => {
  it('never classifies source-less observation as GÖZLEM', () => {
    expect(epistemicBadgeLabel({ epistemic_type: 'observation' })).toBe('KAYNAKSIZ');
    expect(
      epistemicBadgeLabel({
        epistemic_type: 'observation',
        provenance_refs: ['ev_1234567890abcdef1234'],
      })
    ).toBe('GÖZLEM');
    expect(
      epistemicBadgeLabel({
        epistemic_type: 'observation',
        source_engine: 'spectrum',
      })
    ).toBe('ÖLÇÜM');
    expect(epistemicBadgeLabel({ epistemic_type: 'absence' })).toBe('EKSİK');
    expect(epistemicBadgeLabel({ epistemic_type: 'inference' })).toBe('YORUM');
  });

  it('generates clientId with random suffix', () => {
    expect(get(clientId)).toMatch(/^client_/);
  });
});

describe('G3 DeterministicWorkbench & LifeRuptureMatrix', () => {
  beforeEach(() => {
    taskStatus.set(null);
    vi.restoreAllMocks();
  });

  it('runs deterministic analysis and verifies/downloads sealed report package', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/api/analyze/deterministic')) {
        return new Response(
          JSON.stringify({
            task_id: 'det_abc123',
            status: 'completed',
            llm_calls: 0,
            egress_calls: 0,
            report_package: {
              manifest_name: 'det_abc123.manifest.json',
              manifest_sha256: 'deadbeef1234567890abcdef',
              artifacts: [{ name: 'det_abc123.pdf', available: true }],
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (url.includes('/api/report/verify/det_abc123.manifest.json')) {
        return new Response(
          JSON.stringify({ valid: true, attestation_status: 'HMAC Doğrulandı' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response('{}', { status: 404 });
    });
    vi.stubGlobal('fetch', fetchMock);

    const { getByTestId, getByText } = render(DeterministicWorkbench, {
      props: {
        analysisMode: 'deterministic',
        subjectHandle: '@ornek_hesap',
        isAdultDeclared: true,
      },
    });

    await fireEvent.click(getByTestId('run-deterministic-btn'));

    await waitFor(() => {
      expect(getByTestId('deterministic-report-bar')).toBeTruthy();
    });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/analyze/deterministic'),
      expect.objectContaining({ method: 'POST' })
    );

    await fireEvent.click(getByText('HMAC Mührünü Doğrula'));
    await waitFor(() => {
      expect(getByText('HMAC Doğrulandı')).toBeTruthy();
    });
  });

  it('renders 7-axis LifeRuptureMatrix and short_horizon_exploratory badge', () => {
    const { getByTestId } = render(LifeRuptureMatrix, {
      props: {
        waveEngines: { short_horizon_exploratory: true },
        lifeRupture: {
          status: 'CANDIDATE_CLUSTER',
          confirmed_independent_signal_count: 2,
          family_count: 7,
          persistence_days: 14,
          baseline_window_start: '2026-01-01T00:00:00Z',
          baseline_window_end: '2026-02-01T00:00:00Z',
          cluster_window_start: '2026-02-02T00:00:00Z',
          cluster_window_end: '2026-02-16T00:00:00Z',
          axes: {
            temporal_rhythm: { status: 'SHIFTED', z_score: 2.4 },
            linguistic_affect: { status: 'STABLE', z_score: 0.3 },
          },
        },
      },
    });

    expect(getByTestId('short-horizon-badge')).toBeTruthy();
    expect(getByTestId('life-rupture-axes-matrix')).toBeTruthy();
    expect(getByTestId('life-rupture-nonclinical-strip')).toBeTruthy();
  });
});
