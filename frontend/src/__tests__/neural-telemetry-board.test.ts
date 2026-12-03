// NeuralTelemetryBoard — "ASLA SİMÜLASYON YOK" sözleşmesi.
//
// Pano yalnız backend telemetrisiyle beslenir: veri yoksa OFFLINE der ve
// akışı durdurur; çalışan ajan sayısını ve ÇALIŞMAYAN yetenekleri (sebebiyle)
// gerçek nesneden okur. Bu test, MIMARI_HARITA'daki arayüz düğümünün
// render-kanıtıdır (S1).
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import NeuralTelemetryBoard from '../components/visualizers/NeuralTelemetryBoard.svelte';

describe('NeuralTelemetryBoard', () => {
  it('telemetri yokken OFFLINE gösterir ve sahte akış üretmez', () => {
    const { container } = render(NeuralTelemetryBoard, { props: { telemetry: null } });
    expect(screen.getByRole('alert').textContent).toContain('TELEMETRY OFFLINE');
    expect(container.querySelector('.telemetry-board')?.classList.contains('offline')).toBe(true);
    expect(container.querySelector('.cap-panel')).toBeNull();
  });

  it('çalışan ajan sayısını gerçek veriden okur', () => {
    render(NeuralTelemetryBoard, {
      props: {
        telemetry: {
          core: true,
          gateway: true,
          vault: false,
          agent_statuses: {
            a: { status: 'running' },
            b: { status: 'ready' },
            c: { status: 'idle' },
          },
          capabilities: [],
        },
      },
    });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByText(/PROCESSING \(1 AJAN\)/)).toBeTruthy();
  });

  it('çalışmayan yetenekleri sebebiyle listeler (kapı kapalı ≠ başarılı)', () => {
    const { container } = render(NeuralTelemetryBoard, {
      props: {
        telemetry: {
          core: true,
          agent_statuses: {},
          capabilities: [
            { id: 'sensor.x.twscrape', kind: 'sensor', license: '', available: false, reason: 'gate_disabled:ENABLE_X_SENSOR', gates: [], policy_allowed: null, policy_reason: null, policy_gate: null },
            { id: 'extractor.text.language', kind: 'extractor', license: '', available: true, reason: null, gates: [], policy_allowed: true, policy_reason: null, policy_gate: null },
          ],
        },
      },
    });
    expect(screen.getByText('STANDBY / READY')).toBeTruthy();
    const panel = container.querySelector('.cap-panel');
    expect(panel?.textContent).toContain('ÇALIŞMAYAN YETENEKLER (1)');
    expect(panel?.textContent).toContain('X sensörü');
    expect(panel?.textContent).toContain('bayrak kapalı: ENABLE_X_SENSOR');
    expect(panel?.textContent).not.toContain('extractor.text.language');
  });
});
