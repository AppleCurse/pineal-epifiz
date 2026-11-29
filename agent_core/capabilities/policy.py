"""PolicyKernel — her yeteneğin geçmek zorunda olduğu güvenlik/politika kapısı.

Tek kural: **bilinmeyen kapı = ret.** Bir yetenek, çekirdeğin tanımadığı bir
kapı (gate) bildiriyorsa çalıştırılmaz; bu, "yeni bir depo eklendi, kimse
hangi kapılardan geçtiğini okumadı" senaryosunu yapısal olarak imkânsız kılar.

Kapı sözlüğü:
    ``vault``    — kasa mandalı açık olmalı (kilitliyken dış ağa çıkış yok)
    ``consent``  — kişisel veri işleyen yetenekler için AÇIK RIZA beyanı.
                   [KVKK uyumu · 2026-11-23] Eskiden bu satırda "hedef rızası
                   diye bir kapı YOKTUR — karar mercii operatördür" yazıyordu.
                   Bu ifade 6698 sayılı KVKK md.5/6 (özel nitelikli kişisel
                   veri) ve md.4 (açık rıza) ile uyumlu değildi: rıza, kodun
                   gözlemleyebileceği bir gerçek DEĞİLDİR, dolayısıyla çekirdek
                   onu doğrulayamaz — ama bu, rızayı yok saymak için bir gerekçe
                   olamaz. Doğru tasarım: çekirdek, operatörün **beyanını**
                   taşır (`PolicyState.subject_consent`) ve beyan yoksa
                   **fail-closed** reddeder. Beyanın doğruluğu hukuki sorumluluk
                   olarak operatörde kalır (bkz. `agent_core/legal/notice.py`).
    ``budget``   — görev bütçesi aşılmamış olmalı
    ``rate``     — hız durumu biliniyor ve izin veriyor olmalı (bilinmiyorsa RET)
    ``ENABLE_*`` — env anahtarı açık olmalı (örn. ``ENABLE_MAIGRET``); anahtar
                   ``MANAGED_GATE_FLAGS`` listesinde DEĞİLSE ``unknown_gate``
                   (fail-closed): yazım hatası "sadece kapalı" gibi görünemez

Bu modül harici bağımlılık içermez ve hiçbir ortam değişkenini kendisi
okumaz: durum dışarıdan ``PolicyState`` ile verilir (test edilebilirlik +
"örtük kaynak" yasağı).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

__all__ = [
    "PolicyDecision",
    "PolicyState",
    "PolicyKernel",
    "BUILTIN_GATES",
    "MANAGED_GATE_FLAGS",
    "LOCAL_CORE_FLAGS",
    "EXTERNAL_KEYED_FLAGS",
    "CONSENT_ONLY_FLAGS",
]


#: Çekirdeğin bildiği yapısal kapılar. Bunun dışındaki her şey fail-closed reddedilir.
BUILTIN_GATES = frozenset({"vault", "consent", "budget", "rate"})

#: YÖNETİLEN env kapıları — TEK KAYNAK BURASIDIR (denetim 2026-10-14, bulgu B1/B2).
#: ``agent_core.capabilities.state`` bu listeyi yeniden ihraç eder; ikinci bir liste
#: tutmak "kapı koda yazıldı ama duruma hiç girmedi" kusurunu doğuruyordu:
#: ``ENABLE_LOCAL_TTS``/``ENABLE_LOCAL_STT`` adaptörlerde kapı olarak vardı ama
#: listede olmadığı için üretim durumu onları HİÇ taşımıyordu → yetenek
#: ``availability()=True`` derken ``PolicyKernel`` kalıcı ``gate_disabled``
#: veriyordu (iki farklı gerçek). Yeni bir ``ENABLE_*`` kapısı kullanan yetenek
#: eklenirse ADI BURAYA da yazılır; yazılmazsa çekirdek onu ``unknown_gate`` ile
#: reddeder — sessizce "kapalı" gibi görünmez.
MANAGED_GATE_FLAGS: tuple[str, ...] = (
    "ENABLE_MAIGRET",
    # [2026-10-23] Native çapraz platform yoklaması (sensor.identity.handle_probe).
    # Kapı listede olmazsa PolicyKernel onu `unknown_gate` ile reddeder ve
    # yetenek "açık" görünürken kalıcı kapalı kalır (B1/B2 dersi).
    "ENABLE_CROSS_PLATFORM",
    "ENABLE_HOLEHE",
    "ENABLE_CRAWL4AI",
    "ENABLE_SCRAPLING",
    "ENABLE_X_SENSOR",
    "ENABLE_IG_SECONDARY",
    "ENABLE_AGENT_REACH",
    "ENABLE_SEARXNG",
    # [FAZ D · D4] Çeviri yerel motora bağlıdır; varsayılan KAPALI.
    "ENABLE_LOCAL_TRANSLATE",
    # [FAZ D · D2] Yerel jüri: yerel modeller hazır olana kadar varsayılan KAPALI.
    "ENABLE_LOCAL_JURY",
    # [FAZ D · D6] Kurum hedefi: theHarvester/ağ koşusu; varsayılan KAPALI.
    "ENABLE_COMPANY_TARGETING",
    # [FAZ D · D5] Rapor fabrikası: kanıt dışa aktarımı; varsayılan KAPALI.
    "ENABLE_REPORT_FACTORY",
    # [GÖLGE DENETİMİ 2026-10-24] `ENABLE_INTERPRETER` GERÇEK bir kapıydı ama
    # yönetilen listede değildi: dört ayrı yerde `os.getenv(...).lower()=="true"`
    # ile doğrudan okunuyor, bu yüzden `policy_state()` ve dolayısıyla
    # `/api/mcp/status` + telemetri onu HİÇ görmüyordu (operatöre "böyle bir
    # şalter yok" gibi görünüyordu). Liste dışı kalan bir bayrak aynı zamanda
    # `PolicyKernel`'de `unknown_gate` üretir. Artık tek kaynaktan yönetilir ve
    # okuma `state.flag_enabled()` üzerinden yapılır (kabul edilen doğru
    # değerler: 1/true/yes/on/enabled — büyük-küçük harf duyarsız).
    "ENABLE_INTERPRETER",
    # [FAZ D · D3] Medya adli hattı: indirme/kare/transkript; varsayılan KAPALI.
    "ENABLE_MEDIA_FORENSICS",
    # [DENETİM 2026-10-14 · B1] Ses kapıları adaptörlerde vardı, listede YOKTU:
    # `/api/speech/*` kendi durumunu elle kurduğu için çalışıyordu ama MCP ve
    # `policy_state()` çağıran her yol bu yetenekleri KALICI kapalı görüyordu.
    "ENABLE_LOCAL_TTS",
    "ENABLE_LOCAL_STT",
)

#: Profil 1 — Anahtarsız / Yerel Çekirdek kapıları.
#: Harici ücretli API anahtarı veya operatör hesap şifresi istemeyen,
#: `PINEAL_CAPABILITY_PROFILE=local_core` ile tek şalterde açılabilen modüller.
#: DİKKAT: "anahtarsız" ≠ "ağsız" — bunların tamamı ağı kullanır (bkz. .env.example
#: UYARI). Kasa (vault) yine de sürgüdür: kapı açık olsa bile dış-çıkış kapısı
#: kilitliyse hiçbiri koşmaz.
#: `ENABLE_CROSS_PLATFORM` BİLEREK bu profilden çıkarılmıştır: çapraz platform
#: yoklaması, görevi o görevi veren operatörün AÇIK ONAYINA bağlıdır
#: (`with_operator_consent`); tek şalterle veya profille açılamaz.
LOCAL_CORE_FLAGS: tuple[str, ...] = (
    "ENABLE_COMPANY_TARGETING",
    "ENABLE_REPORT_FACTORY",
    "ENABLE_MAIGRET",
    "ENABLE_HOLEHE",
    "ENABLE_CRAWL4AI",
    "ENABLE_SCRAPLING",
    "ENABLE_MEDIA_FORENSICS",
)

#: Profil 1b — Kurumsal / Alan Adi Istihbarati (CRE-14).
#: Kisisel kimlik tarayicilari veya medya adli hatti olmadan yalniz
#: sirket/domain kesfi, web cikarma ve rapor fabrikasini acar.
CORPORATE_OSINT_FLAGS: tuple[str, ...] = (
    "ENABLE_COMPANY_TARGETING",
    "ENABLE_CRAWL4AI",
    "ENABLE_SCRAPLING",
    "ENABLE_REPORT_FACTORY",
)

#: Profil 1c — Tam Arastirma Operatoru (CRE-14).
#: Yerel cekirdek + yerel juri/ses/ceviri + SearXNG kapilarini acar;
#: CONSENT_ONLY_FLAGS (ENABLE_CROSS_PLATFORM) ve kimlik/sifre isteyen
#: X/IG/Interpreter kapilarina yine dokunmaz.
RESEARCH_OPERATOR_FLAGS: tuple[str, ...] = (
    *LOCAL_CORE_FLAGS,
    "ENABLE_SEARXNG",
    "ENABLE_LOCAL_JURY",
    "ENABLE_LOCAL_TTS",
    "ENABLE_LOCAL_STT",
    "ENABLE_LOCAL_TRANSLATE",
)

#: Profil dışı, YALNIZCA açık operatör onayıyla açılabilen kapılar.
#: Profil mekanizması bu bayraklara DOKUNAMAZ; yalnız env'de açık `true` ya da
#: görev bazlı oda onayı (`with_operator_consent`) açar.
CONSENT_ONLY_FLAGS: tuple[str, ...] = (
    "ENABLE_CROSS_PLATFORM",
)

#: Profil 2 — Hesap / Harici Servis / Yerel Model / Kod Çalıştırma kapıları.
#: Operatör hesabı, ayrı servis, yerel model ağırlığı veya sandbox gerektirenler.
EXTERNAL_KEYED_FLAGS: tuple[str, ...] = (
    "ENABLE_X_SENSOR",
    "ENABLE_IG_SECONDARY",
    "ENABLE_AGENT_REACH",
    "ENABLE_SEARXNG",
    "ENABLE_LOCAL_TRANSLATE",
    "ENABLE_LOCAL_JURY",
    "ENABLE_INTERPRETER",
    "ENABLE_LOCAL_TTS",
    "ENABLE_LOCAL_STT",
)


@dataclass(frozen=True)
class PolicyDecision:
    """Kapı değerlendirmesinin sonucu."""

    allowed: bool
    gate: str | None = None
    reason: str | None = None

    @classmethod
    def allow(cls) -> "PolicyDecision":
        return cls(allowed=True, gate=None, reason=None)

    @classmethod
    def deny(cls, gate: str, reason: str) -> "PolicyDecision":
        return cls(allowed=False, gate=gate, reason=reason)


@dataclass(frozen=True)
class PolicyState:
    """Kapıların değerlendirileceği durum (çağıran sağlar)."""

    vault_locked: bool = False
    spent_usd: float = 0.0
    budget_usd: float | None = None
    rate_ok: bool | None = None          # None = bilinmiyor → "rate" kapısı RET
    enabled_flags: Mapping[str, bool] = field(default_factory=dict)
    #: Çocuk vakası bağlamı. subject_is_minor=True ise runner, politika
    #: kapılarından ÖNCE çocuk kilidini uygular (küresel, istisnasız).
    minor_case: Any | None = None
    #: [KVKK · 2026-11-23] Hedef kişinin açık rızasının operatör tarafından
    #: BEYAN edilip edilmediği. Üç durum:
    #:   True  → rıza beyan edildi (yasal sorumluluk operatörde)
    #:   False → rıza yok / reddedildi → ``consent`` kapısı RET
    #:   None  → beyan hiç taşınmadı → ``consent`` kapısı RET (fail-closed;
    #:           "unutuldu" asla "varsayıldı" gibi görünmez)
    subject_consent: bool | None = None


class PolicyKernel:
    """Yetenek kapılarını değerlendirir (durumsuz, deterministik)."""

    KNOWN_GATES = BUILTIN_GATES
    #: Yönetilen env bayrakları (state.py ile AYNI kaynak: MANAGED_GATE_FLAGS).
    KNOWN_GATE_FLAGS = frozenset(MANAGED_GATE_FLAGS)

    #: Kapı değerlendirme ÖNCELİĞİ (alfabetik DEĞİL — güvenlik sırası):
    #: bilinmeyen kapı (en gürültülü, fail-closed) → kasa → bütçe →
    #: hız → env bayrakları. Önemli: kasa kilidi, env bayrağı kapalı olsa bile
    #: ÖNCE reddedilir; aksi halde denetim izinde "gate_disabled" görünür ve
    #: kasa ihlali maskelenir (Tüzük Md.4.1: kasa istisnasızdır).
    _GATE_ORDER = {"vault": 1, "consent": 2, "budget": 3, "rate": 4}

    @classmethod
    def _gate_rank(cls, gate: str) -> int:
        if gate.startswith("ENABLE_"):
            # Yönetilmeyen bir ENABLE_* adı en önce reddedilir (yazım hatası,
            # "sadece kapalı" gibi görünmesin): bilinmeyen kapıyla aynı sıra.
            return 5 if gate in cls.KNOWN_GATE_FLAGS else 0
        if gate not in cls.KNOWN_GATES:
            return 0  # bilinmeyen kapı en önce reddedilir
        return cls._GATE_ORDER[gate]

    def evaluate(self, gates: frozenset[str] | set[str], state: PolicyState) -> PolicyDecision:
        """Kapıları **öncelik** sırasında değerlendirir; ilk ret kararı kesindir."""
        for gate in sorted(gates or (), key=self._gate_rank):
            if gate.startswith("ENABLE_"):
                # [DENETİM 2026-10-14 · B2] ÖNCE "bu bayrak yönetiliyor mu?" —
                # eskiden bu denetim yoktu ve uydurma/yanlış yazılmış bir bayrak
                # adı bile `gate_disabled` dönüyordu: operatör onu açmaya
                # çalışıp başarısız olur, denetim izi de yanlış sınıflanırdı.
                if gate not in self.KNOWN_GATE_FLAGS:
                    return PolicyDecision.deny(gate, "unknown_gate")
                if not bool(state.enabled_flags.get(gate, False)):
                    return PolicyDecision.deny(gate, "gate_disabled")
                continue

            if gate not in self.KNOWN_GATES:
                # Fail-closed: tanınmayan kapı asla "yok sayılmaz".
                return PolicyDecision.deny(gate, "unknown_gate")

            if gate == "vault" and state.vault_locked:
                return PolicyDecision.deny(gate, "vault_locked")

            if gate == "consent":
                # Fail-closed: beyan yoksa (None) veya ret ise kapı kapalıdır.
                # Kasa mandalından SONRA gelir: kasa ihlali denetim izinde
                # maskelenmesin (Tüzük Md.4.1 sırası korunur).
                if state.subject_consent is None:
                    return PolicyDecision.deny(gate, "consent_not_declared")
                if not state.subject_consent:
                    return PolicyDecision.deny(gate, "consent_missing")

            if gate == "budget":
                if state.budget_usd is not None and state.spent_usd >= state.budget_usd:
                    return PolicyDecision.deny(gate, "budget_exhausted")

            if gate == "rate":
                if state.rate_ok is None:
                    return PolicyDecision.deny(gate, "rate_state_missing")
                if not state.rate_ok:
                    return PolicyDecision.deny(gate, "rate_limited")

        return PolicyDecision.allow()
