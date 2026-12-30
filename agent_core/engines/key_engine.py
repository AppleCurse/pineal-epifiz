"""KEY transparent rule-based synthesis."""

import asyncio

from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import KeyReport, ResonanceVector


class KeyEngine:
    async def analyze(self, freq, seismos, void, strata, gravity, pulse):
        return await asyncio.to_thread(self._sync, freq, seismos, void, strata, gravity, pulse)

    def _sync(self, freq, seismos, void, strata, gravity, pulse):
        names = ["frequency", "seismos", "void", "strata", "gravity", "pulse"]
        reports = [freq, seismos, void, strata, gravity, pulse]
        if all(x.status == EvidenceStatus.INSUFFICIENT_DATA for x in reports):
            return KeyReport(machine_note="KEY: Tüm motorlar yetersiz veri döndü — sentez yapılamadı.")

        rule_trace: list[str] = []
        if freq.status == EvidenceStatus.INSUFFICIENT_DATA:
            fs = "Frekans verisi yetersiz."
            timing_window = "Zaman verisi yetersiz."
            rule_trace.append("frequency=INSUFFICIENT_DATA -> timing_window='Zaman verisi yetersiz.'")
        elif freq.night_energy_share > 0.35:
            fs = "Gece ağırlıklı"
            timing_window = "Akşam/gece saatleri."
            rule_trace.append(f"frequency.night_energy_share={freq.night_energy_share:.3f}>0.35 -> Gece ağırlıklı")
        elif freq.night_energy_share < 0.1:
            fs = "Gündüz ağırlıklı"
            timing_window = "Gündüz saatleri."
            rule_trace.append(f"frequency.night_energy_share={freq.night_energy_share:.3f}<0.10 -> Gündüz ağırlıklı")
        else:
            fs = "Karma zaman dağılımı"
            timing_window = "Karma saatler (gündüz ve akşam dengeli)."
            rule_trace.append(f"frequency.night_energy_share={freq.night_energy_share:.3f} in [0.10,0.35] -> Karma")

        tension_parts = (
            ([f"Az ifade edilen alan: {void.top_voids[0]}"] if void.top_voids else [])
            + ([f"Geçmiş tema: {strata.fossils[0].topic}"] if strata.fossils else [])
            + (
                [f"Sismik kırılma: {seismos.event_count} olay (şiddet={seismos.max_intensity:.2f})"]
                if seismos.status == EvidenceStatus.OBSERVED and seismos.event_count > 0
                else []
            )
        )
        tension = " ↔ ".join(tension_parts) or "Belirgin bir çekirdek gerilim tespit edilemedi."

        dom = gravity.dominant_attractor
        gate = (
            f"'{dom}' teması üzerinden doğal, kısa ve dengeli bir sohbet açın."
            if dom
            else "Genel gözleme dayalı doğal ve düşük baskılı yaklaşım."
        )
        if dom:
            rule_trace.append(f"gravity.dominant_attractor='{dom}' -> gate_key anchored")

        walls = [f"Geçmişte kalan '{x.topic}' konusuna doğrudan yüklenmeyin." for x in strata.fossils[:2]]
        if seismos.status == EvidenceStatus.OBSERVED and seismos.event_count > 0:
            walls.append("Ani paylaşım sessizliği/patlaması dönemlerine baskı kurmadan yaklaşın.")
            rule_trace.append(f"seismos.event_count={seismos.event_count} -> volatility wall added")
        if not walls:
            walls = ["Belirgin sınır tespit edilemedi; dikkatli gözlem sürdürülmeli."]

        vectors = []
        if dom and gravity.wells:
            vectors.append(
                ResonanceVector(
                    dimension="approach",
                    approach=f"'{dom}' üzerinden açık uçlu sohbet.",
                    avoid="Varsayım ve baskıdan kaçının.",
                    confidence=min(1.0, float(gravity.wells[0].pull) / 3.0),
                    source_pillars=["gravity"],
                )
            )
        if pulse.rhythm_signature:
            pulse_conf = (
                1.0 if pulse.status == EvidenceStatus.OBSERVED
                else 0.5 if pulse.status == EvidenceStatus.WEAK
                else 0.0
            )
            vectors.append(
                ResonanceVector(
                    dimension="rhythm_match",
                    approach=f"{pulse.rhythm_signature} ritme uyumlu iletişim.",
                    avoid="Karşı tarafın hızını zorlamayın.",
                    confidence=pulse_conf,
                    source_pillars=["pulse"],
                )
            )
            rule_trace.append(f"pulse.rhythm_signature='{pulse.rhythm_signature}' (conf={pulse_conf:.2f})")
        if seismos.status == EvidenceStatus.OBSERVED and seismos.event_count > 0:
            vectors.append(
                ResonanceVector(
                    dimension="seismic_pacing",
                    approach=f"Sismik dalgalanma ({seismos.event_count} olay) dikkate alınarak esnek tempo.",
                    avoid="Sessizlik aralıklarını kişisel algılamayın.",
                    confidence=min(1.0, max(0.3, float(seismos.max_intensity) / 5.0)),
                    source_pillars=["seismos"],
                )
            )

        # [GENESIS G1.3] 3 adet LOW_POWER / WEAK motor tek başına OBSERVED senteze TERFİ EDEMEZ.
        strong_count = sum(
            x.status in (EvidenceStatus.OBSERVED, EvidenceStatus.NOT_OBSERVED_IN_SAMPLE)
            for x in reports
        )
        weak_count = sum(
            x.status in (EvidenceStatus.LOW_POWER, EvidenceStatus.WEAK)
            for x in reports
        )
        active = strong_count + weak_count
        weighted_score = (strong_count + 0.35 * weak_count) / 6.0
        conf = round(min(1.0, weighted_score), 4)
        synthesized_status = (
            EvidenceStatus.OBSERVED
            if (strong_count >= 2 and conf >= 0.45) or strong_count >= 3
            else (EvidenceStatus.LOW_POWER if all(x.status in (EvidenceStatus.LOW_POWER, EvidenceStatus.INSUFFICIENT_DATA) for x in reports) and weak_count > 0 else EvidenceStatus.WEAK)
        )
        rule_trace.append(
            f"status={synthesized_status.value} (strong={strong_count}, weak={weak_count}, conf={conf:.2f})"
        )

        summary = {
            k: x.machine_note or x.status.value
            for k, x in zip(names, reports)
        }
        seismos_suffix = (
            f" · sismik={seismos.event_count}" if seismos.status != EvidenceStatus.INSUFFICIENT_DATA else ""
        )
        return KeyReport(
            status=synthesized_status,
            frequency_signature=fs,
            core_tension=tension,
            gate_key=gate,
            walls=walls,
            rhythm_note=f"Ritim: {pulse.rhythm_signature or 'unknown'} (vol={pulse.baseline_volatility:.3f}){seismos_suffix}",
            channel_recommendation="Gönderi üzerine doğal yorum; karşılıklı ilgi oluşursa özel mesaja geçiş.",
            timing_window=timing_window,
            vectors=vectors,
            pillar_summary=summary,
            rule_trace=rule_trace,
            confidence=conf,
            # CRE-17: "güven=" yazılamaz — aktif motor oranı "kapsam=N/6"
            # olarak raporlanır; güven skoru yalnız confidence alanında taşınır.
            machine_note=f"KEY: Sentez tamamlandı · kapsam={active}/6 motor aktif (güçlü={strong_count}).",
            evidence_refs=["key:synthesized"],
        )
