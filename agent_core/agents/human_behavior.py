"""Deterministic evidence collection for the human-behaviour analysis agent.

The LLM is only given observations produced here; it is not used to invent
visual or temporal evidence.  The module deliberately describes signals as
observations rather than diagnoses.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Mapping, Optional

try:
    import cv2
except ImportError:  # deterministic-only runtime without OpenCV
    cv2 = None  # type: ignore[assignment]
import asyncio
from agent_core.capabilities.egress import open_client, httpx
import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from urllib.parse import urlparse

from agent_core.services.upstream_findings import upstream_findings_block
from agent_core.services.confidence import normalize_confidence
# [P0 · DENETİM 2026-10-16] Kanıt tipi ayrımı: yazım tarzı ↔ arama sonucu.
from agent_core.domain.content_basis import EVIDENCE_PLATFORM_POST, extract_public_text


class HumanBehaviorPayload(BaseModel):
    """[AUDIT E-GÖZ1-5] ``execute()`` girdi şeması.

    Bilinen alanlar TİP doğrulamasından geçer; ek alanlar korunur
    (``extra="allow"`` — executor'ın görev bağlamı silinmez). Doğrulama
    başarısızlık ÜRETMEDEN ajanı görünür şekilde ``failed`` taşır
    (``ValidationError`` yukarıya yükselir; sessiz yutma yok).
    """

    model_config = ConfigDict(extra="allow")

    target_profile: Optional[Dict[str, Any]] = None
    user_profile: Optional[Dict[str, Any]] = None
    sacred_rules: Optional[str] = ""
    user_authenticity_score: Optional[float] = None


class MicroSignal(BaseModel):
    """A single deterministic micro-observation.  Not a diagnosis."""
    signal_type: str  # tension, contradiction, void, authentic, defense, insomnia_isolation
    confidence: float = Field(ge=0.0, le=1.0)
    location: str  # image_bg / shoulder_region / text_subtext / temporal / linguistic
    evidence: str
    psychological_weight: float  # Aşil Tendonu ağırlığı; legacy integrations may use 0-100 scale


class DigitalColdReading(BaseModel):
    observations: List[str] = Field(default_factory=list, description="Somut gözlemler")
    possible_interpretations: List[str] = Field(default_factory=list, description="Gözlemlerin olası psikolojik anlamları")
    confidence: float = Field(ge=0.0, le=1.0)
    alternative_interpretations: List[str] = Field(default_factory=list, description="Farklı bağlamlarda olası alternatif yorumlar")
    unsupported_claims: List[str] = Field(default_factory=list, description="Kanıtla desteklenmeyen veya çelişen varsayımlar")
    micro_signals: List[MicroSignal] = Field(default_factory=list)
    achilles_score: float = Field(default=0.0, ge=0.0, le=100.0)
    resonance_potential: float = Field(default=0.0, ge=0.0, le=1.0)
    data_confidence: bool = False
    fallback_reason: Optional[str] = None

    model_config = ConfigDict(extra="forbid")


class HumanBehaviorAnalyzer:
    """
    Dijital Cold Reading & Mikro-Analiz Ajanı
    Görev: Görünenin altını kazımak, boşlukları okumak
    """

    MAX_IMAGES = 3
    MAX_IMAGE_BYTES = 10 * 1024 * 1024

    # ------------------------------------------------------------------ #
    # Public entrypoint
    # ------------------------------------------------------------------ #
    async def execute(
        self, input_data: Mapping[str, Any], memory: Any, llm_gateway: Any
    ) -> DigitalColdReading:
        # [AUDIT E-GÖZ1-5] Şema kapısı: bilinen alanlar doğrulanır, bilinmeyen
        # alanlar korunur. dict(...) başarısızsa / ValidationError çıkarsa
        # ajan görünür şekilde failed olur — uydurma varsayılanla devam yok.
        input_data = HumanBehaviorPayload.model_validate(dict(input_data)).model_dump()
        profile = input_data.get("target_profile") or {}
        sacred_rules = input_data.get("sacred_rules") or ""
    # [BOSS-9] Diğer ajanların doğrulanmamış bulguları prompt'a referans olarak girer
    # (tek kaynak: agent_core.services.upstream_findings); boşsa metin boş kalır.
        upstream_block = upstream_findings_block(input_data)

        bio = self._as_text(profile.get("bio", ""))
        # [P0 · DENETİM 2026-10-16] Dilbilimsel/ritmik analiz HEDEFİN KENDİ
        # YAZDIĞI metne bakar. Arama sonucu (snippet) üçüncü taraf metnidir →
        # "hedefin yazım tarzı" iddiası için kullanılmaz. Kanıt tipi etiketi
        # kaybolmaz.
        posts = [
            item.text
            for item in extract_public_text(profile, kinds=(EVIDENCE_PLATFORM_POST,))
        ]
        post_times = profile.get("post_times") or []
        images = profile.get("images") or []

        # 1. Temporal forensics
        temporal_signals = self._temporal_forensics(post_times)

        # 2. Text / linguistic forensics
        text_data = self._linguistic_forensics(bio, posts)
        text_signals = text_data["signals"]

        # 3. Visual micro-analysis (remote URLs only; capped)
        visual_signals: List[MicroSignal] = []

        from agent_core.utils.security import UnsafeURLError, safe_get

        async def _fetch_and_analyze_image(client: httpx.AsyncClient, image_url: str) -> List[MicroSignal]:
            if not self._is_http_url(image_url):
                return []
            response = None
            try:
                response = await safe_get(
                    client,
                    image_url,
                    max_redirects=3,
                    stream=True,
                )
                if response.status_code != 200:
                    return []

                ctype = response.headers.get("Content-Type", "")
                if not ctype.startswith("image/"):
                    return []

                clength = response.headers.get("Content-Length")
                if clength and int(clength) > self.MAX_IMAGE_BYTES:
                    return []

                chunks = []
                downloaded = 0
                async for chunk in response.aiter_bytes(8192):
                    downloaded += len(chunk)
                    if downloaded > self.MAX_IMAGE_BYTES:
                        return []
                    chunks.append(chunk)

                content = b"".join(chunks)
                arr = np.frombuffer(content, dtype=np.uint8)
                image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if image is not None:
                    return self._analyze_visual_micro_img(image)
                return []
            except UnsafeURLError as exc:
                logging.warning("SSRF prevention blocked visual URL: %s", exc.reason)
                return []
            except Exception as exc:
                logging.warning("Visual analysis request failed: %s", type(exc).__name__)
                return []
            finally:
                if response is not None:
                    await response.aclose()

        local_paths = [
            p for p in images[: self.MAX_IMAGES]
            if isinstance(p, str) and not self._is_http_url(p) and os.path.isfile(p)
        ]
        if local_paths:
            visual_signals.extend(self._analyze_visual_micro(local_paths))

        http_urls = [u for u in images[: self.MAX_IMAGES] if self._is_http_url(u)]
        if http_urls:
            try:
                async with open_client(
                    purpose="media",
                    follow_redirects=False,
                    timeout=httpx.Timeout(10.0, connect=5.0),
                ) as client:
                    # Use a shared httpx.AsyncClient to enable connection pooling for concurrent requests
                    tasks = [_fetch_and_analyze_image(client, url) for url in http_urls]
                    # [E7-muaf] İç coroutine (`_fetch_and_analyze_image`) her
                    # hatayı yakalar ve [] döner; düşen URL diğerlerini düşürmez.
                    results = await asyncio.gather(*tasks)
                    for res in results:
                        visual_signals.extend(res)
            except httpx.HTTPError as exc:
                logging.warning("Unable to initialize visual analysis client: %s", exc)

        # 4. Combine and mine contradictions
        all_signals = temporal_signals + text_signals + visual_signals
        contradictions = self._mine_contradictions(visual_signals, text_data)

        hard_data = {
            "signals": [s.model_dump() for s in all_signals],
            "contradictions": contradictions,
        }

        # 5. Evidence gate: hiç gözlem yoksa LLM'e "yorum" ürettirmek yok.
        if not all_signals and not contradictions and not bio.strip():
            return DigitalColdReading(
                observations=[ ],
                possible_interpretations=[ ], confidence=0, alternative_interpretations=[ ],
                unsupported_claims=[ ],
                micro_signals=[],
                achilles_score=0.0,
                resonance_potential=0.0,
                data_confidence=False,
                fallback_reason="target_evidence_unavailable",
            )

        # 6. Construct the observation-only prompt (no invented evidence)
        declared_category = str(
            profile.get("category")
            or profile.get("category_name")
            or profile.get("business_category_name")
            or ""
        ).strip()
        sampling_window = input_data.get("sampling_window") or profile.get("sampling_window") or {}
        raw_units = input_data.get("post_units") or profile.get("post_units") or []
        structured_post_cards = []
        if isinstance(raw_units, list):
            for u in raw_units[:12]:
                if isinstance(u, dict):
                    structured_post_cards.append({
                        "index": u.get("index"),
                        "timestamp": u.get("timestamp"),
                        "caption": str(u.get("caption_body") or "")[:240],
                        "hashtags": (u.get("hashtags") or [])[:8],
                        "likes": u.get("likes"),
                        "comments": u.get("comments"),
                    })
        id_ctx = input_data.get("identity_context") if isinstance(input_data.get("identity_context"), dict) else {}
        role_note = ""
        if declared_category or id_ctx.get("clusters"):
            role_note = (
                f"Kamusal Rol / Meslek Bağlamı: kategori='{declared_category or 'belirtilmemiş'}' · "
                f"açık-web çapalı kaynak sayısı={id_ctx.get('independent_source_count', 0)}. "
                "Mesleki vitrin / sahne / prodüksiyon paylaşımlarını özel hayat patolojisi gibi yorumlama; "
                "rol sınırı (ROLE_BOUNDARY) ile kişisel ifadeyi ayır.\n"
            )
        sample_note = ""
        if isinstance(sampling_window, dict) and sampling_window:
            sample_note = (
                f"Örneklem Penceresi: incelenen={sampling_window.get('captured_post_count')} / "
                f"toplam={sampling_window.get('declared_total_posts')} gönderi · "
                f"not={sampling_window.get('coverage_note', '')}\n"
            )

        prompt = (
            "Sen 'Human Behavior Analyzer' ajanısın. Görevin hedefin kamusal iletişim örüntülerini, "
            "rol sınırlarını ve kanıtlı çelişkilerini incelemektir.\n"
            "Yalnızca verilen gözlemlere dayan; gözlemleri klinik tanı, tıbbi/kas gerginliği tespiti veya "
            "kesin kişilik yargısı gibi sunma. İncelenen gönderi örnekleminin tüm hayatı kapsamadığını unutma.\n\n"
            f"Hedef Profili:\nBio: {bio}\n"
            f"{role_note}"
            f"{sample_note}"
            f"Gönderiler (ham metin, en fazla 12): {[p[:260] for p in posts[:12]]}\n"
            f"Yapılandırılmış Gönderi Kartları (caption vs hashtag ayrıştırılmış): "
            f"{json.dumps(structured_post_cards, ensure_ascii=False)}\n\n"
            "GERÇEK METRİKLER (OpenCV Piksel Ölçümü ve Dilbilimsel Analiz Sonuçları):\n"
            f"{json.dumps(hard_data, ensure_ascii=False, indent=2)}\n\n"
            f"{sacred_rules}\n\n"
            f"{upstream_block}\n\n"
            "Bu verileri analiz et, mikro sinyalleri yakala ve davranışsal yorumunu gözlem/hipotez şeklinde "
            "tespit et. SADECE şu alanları içeren geçerli bir JSON nesnesi döndür (ekstra alan ekleme):\n"
            "- observations: string listesi\n"
            "- possible_interpretations: string listesi\n"
            "- confidence: 0.0 ile 1.0 arası sayı\n"
            "- alternative_interpretations: string listesi\n"
            "- unsupported_claims: string listesi\n"
            "- micro_signals: [{signal_type, confidence, location, evidence, psychological_weight}] listesi\n"
            "- achilles_score: 0.0 ile 100.0 arası sayı\n"
            "- resonance_potential: 0.0 ile 1.0 arası sayı"
        )

        try:
            # F-3: tek-model tier-default yerine agent kimlikli zincir
            result = await llm_gateway.query_json_chain(
                prompt, DigitalColdReading, task="depth", agent_name="human_behavior"
            )
        except Exception as exc:
            # [022] Yorum katmanı üretilemediyse sahte "Aşil tespiti" YOK:
            # gözlemler (deterministik sinyaller) korunur, yorum alanları
            # 'interpretation_unavailable' + data_confidence=False olur.
            logging.warning(
                "HumanBehavior: LLM yorumu üretilemedi (%s); yalnızca "
                "gözlemler döndürülüyor.", type(exc).__name__,
            )
            return DigitalColdReading(
                observations=[ ],
                possible_interpretations=[ ], confidence=0, alternative_interpretations=[ ],
                unsupported_claims=[ ],
                micro_signals=all_signals,
                achilles_score=0.0,
                resonance_potential=0.0,
                data_confidence=False,
                fallback_reason="llm_unavailable",
            )
        # LLM cevabı geldiyse kanıt sözleşmesi gereği işaretle.
        # Model dışı çıktı typed failure sayılır (executor TypeError kapısı).
        if not isinstance(result, DigitalColdReading):
            raise TypeError(
                "HumanBehavior gecersiz cikti: " + type(result).__name__
            )
        # [056] fix: Testlerde test edilip canlıda çağrılmayan _calculate_achilles
        # fonksiyonunu üretim akışına bağla. Achilles skoru LLM cevabında pozitif
        # değilse veya yorum üretilemediğinde deterministik çelişki matrisinden hesaplanır.
        grounded_achilles = self._calculate_achilles(contradictions, text_data)
        final_achilles = (
            result.achilles_score
            if (isinstance(getattr(result, "achilles_score", None), (int, float)) and result.achilles_score > 0.0)
            else grounded_achilles
        )

        # [059] fix: data_confidence körü körüne True yapılmaz. Gerçek gözlem
        # veya biyografi verisi varsa True olur, yoksa fail-closed kalır.
        has_real_evidence = bool(all_signals or contradictions or (bio and bio.strip()))
        # Presence of observations does not calibrate or raise model confidence.
        conf, confidence_valid = normalize_confidence(getattr(result, "confidence", None))
        has_valid_evidence = has_real_evidence and confidence_valid
        reason = (
            None if has_valid_evidence
            else "invalid_model_confidence" if not confidence_valid
            else "insufficient_behavioral_evidence"
        )
        return result.model_copy(update={
            "micro_signals": result.micro_signals if result.micro_signals else all_signals,
            "confidence": conf if has_valid_evidence else 0.0,
            "achilles_score": min(max(float(final_achilles), 0.0), 100.0),
            "data_confidence": has_valid_evidence,
            "fallback_reason": reason,
        })

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _as_text(value: Any) -> str:
        return value if isinstance(value, str) else str(value)

    @staticmethod
    def _is_http_url(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        parsed = urlparse(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    # ------------------------------------------------------------------ #
    # Visual forensics
    # ------------------------------------------------------------------ #
    def _analyze_visual_micro(self, images: List[str]) -> List[MicroSignal]:
        """Analyze local image paths (kept for callers and offline tests)."""
        signals: List[MicroSignal] = []
        for image_path in images or []:
            image = cv2.imread(image_path)
            if image is not None:
                signals.extend(self._analyze_visual_micro_img(image))
        return signals

    def _analyze_visual_micro_img(self, img: np.ndarray) -> List[MicroSignal]:
        signals: List[MicroSignal] = []
        if img is None or img.size == 0 or len(img.shape) < 2:
            return signals

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        height, width = img.shape[:2]

        # [057] fix: Fotoğrafta gerçek insan yüzü/bedeni var mı kontrol et.
        # Rastgele nesne, araba veya kahve fotoğraflarında omuz gerginliği uydurulamaz.
        faces = ()
        try:
            if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
                face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                face_cascade = cv2.CascadeClassifier(face_cascade_path)
                if not face_cascade.empty():
                    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(20, 20))
        except Exception:
            faces = ()

        # Yüz tespit edildiyse, omuz bölgesini tespit edilen yüzün anatomik konumundan türet
        shoulder_roi = None
        if len(faces) > 0:
            primary_face = max(faces, key=lambda f: f[2] * f[3])
            fx, fy, fw, fh = primary_face
            s_top = min(height - 1, fy + fh)
            s_bottom = min(height, fy + int(2.2 * fh))
            s_left = max(0, fx - int(0.5 * fw))
            s_right = min(width, fx + int(1.5 * fw))
            if s_bottom > s_top and s_right > s_left:
                shoulder_roi = img[s_top:s_bottom, s_left:s_right]
        elif getattr(self, "_force_legacy_crop_for_tests", False):
            shoulder_roi = img[
                int(height * 0.3) : int(height * 0.6), int(width * 0.2) : int(width * 0.8)
            ]

        if shoulder_roi is not None and shoulder_roi.size > 0:
            edges = cv2.Canny(shoulder_roi, 100, 200)
            edge_density = float(np.mean(edges))
            if edge_density > 50:
                signals.append(
                    MicroSignal(
                        signal_type="visual_edge_density",
                        confidence=min(edge_density / 100.0, 1.0),
                        location="lower_portrait_roi",
                        evidence=(
                            f"Portre alt bölgesinde yüksek yerel kenar/doku yoğunluğu "
                            f"(kıyafet/ışık/arka plan piksel gradyanı; kas gerginliği kanıtı değildir): {edge_density:.2f}"
                        ),
                        psychological_weight=0.25,
                    )
                )

        # Background blur / intentional obscurity (void)
        laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if laplacian_var < 100:
            signals.append(
                MicroSignal(
                    signal_type="void",
                    confidence=0.8,
                    location="background_blur",
                    evidence=f"Görüntü netliği düşük (Laplacian varyansı: {laplacian_var:.1f})",
                    psychological_weight=0.6,
                )
            )

        return signals

    # ------------------------------------------------------------------ #
    # Linguistic forensics
    # ------------------------------------------------------------------ #
    def _linguistic_forensics(self, bio: str, posts: List[str]) -> Dict[str, Any]:
        full_text = f"{bio} {' '.join(posts)}"
        signals: List[MicroSignal] = []

        # Emoji density (duyusal ifade ihtiyacı / subtext)
        emoji_count = sum(1 for char in full_text if ord(char) > 127000)
        if full_text and emoji_count > len(full_text) * 0.05:
            signals.append(
                MicroSignal(
                    signal_type="authentic",
                    confidence=0.75,
                    location="emoji_density",
                    evidence=f"Yüksek emoji kullanımı: {emoji_count}",
                    psychological_weight=0.5,
                )
            )

        # Passive voice markers (kontrol kaybı / ötekileştirme)
        passive_markers = ("oldu", "edildi", "yapıldı", "gerekiyor")
        passive_count = sum(full_text.lower().count(m) for m in passive_markers)
        if passive_count > 3:
            signals.append(
                MicroSignal(
                    signal_type="passive_voice_observation",
                    confidence=0.6,
                    location="linguistic",
                    evidence=f"Pasif kipi kullanım: {passive_count}",
                    psychological_weight=0.3,
                )
            )

        # Defense / boundary-drawing
        import re
        boundary_pattern = r"\b(sadece|asla|uzak durun|dm kapalı|rahatsız etmeyin|yargılamayın)\b"
        boundary_match = re.search(boundary_pattern, full_text.lower())
        if boundary_match:
            matched_term = boundary_match.group(1)
            signals.append(
                MicroSignal(
                    signal_type="defense",
                    confidence=0.85,
                    location="linguistic",
                    evidence=f"Sınır çizici/belirleyici dil kullanımı ('{matched_term}')",
                    psychological_weight=0.7,
                )
            )

        return {
            "signals": signals,
            "claimed_identity": self._extract_claimed_identity(bio),
        }

    # ------------------------------------------------------------------ #
    # Temporal forensics
    # ------------------------------------------------------------------ #
    def _temporal_forensics(self, post_times: List[str]) -> List[MicroSignal]:
        signals: List[MicroSignal] = []
        late_night_count = 0
        total_valid = 0

        for value in post_times or []:
            try:
                hour = int(str(value).strip().split(":", 1)[0])
                if 0 <= hour <= 23:
                    total_valid += 1
                    if hour >= 23 or hour <= 4:
                        late_night_count += 1
            except (TypeError, ValueError):
                continue

        if total_valid > 0:
            ratio = late_night_count / total_valid
            if ratio > 0.3:
                signals.append(
                    MicroSignal(
                        signal_type="insomnia_isolation",
                        confidence=min(ratio, 1.0),
                        location="temporal_post_distribution",
                        evidence=f"Gece (23:00-04:00) paylaşım oranı: %{ratio*100:.1f}",
                        psychological_weight=0.75,
                    )
                )

        return signals

    # ------------------------------------------------------------------ #
    # Contradiction mining
    # ------------------------------------------------------------------ #
    def _mine_contradictions(
        self, visual_signals: List[MicroSignal], text_signals: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        contradictions: List[Dict[str, Any]] = []
        signals = text_signals.get("signals", [])

        has_tension_or_void = any(
            s.signal_type in ("tension", "void") for s in visual_signals
        )
        has_positive_claim = any(
            s.signal_type in ("authentic", "defense") for s in signals
        )

        if has_tension_or_void and has_positive_claim:
            contradictions.append(
                {
                    "type": "visual_linguistic_mismatch",
                    "evidence": "Görsel sinyaller ile metinsel sunum arasında fark gözlendi",
                    "severity": 0.85,
                }
            )

        for s in signals:
            if s.signal_type == "contradiction":
                contradictions.append(
                    {
                        "type": "linguistic_contradiction",
                        "evidence": s.evidence,
                        "severity": s.psychological_weight,
                    }
                )

        return contradictions

    # ------------------------------------------------------------------ #
    # Identity / wound / resonance (bridge methods, not direct LLM input)
    # ------------------------------------------------------------------ #
    def _extract_claimed_identity(self, bio: str) -> str:
        if not bio:
            return "Unknown Identity"
        first_line = bio.split(".")[0].strip()
        return first_line[:60] or "Unknown Identity"

    def _calculate_achilles(
        self, contradictions: List[Dict], text_signals: Dict[str, Any]
    ) -> float:
        base_score = len(contradictions) * 15
        for signal in text_signals.get("signals", []):
            base_score += signal.psychological_weight * 10
        return min(base_score, 100.0)

    def _identify_wound_as_bridge(
        self, contradictions: List[Dict], text_signals: Dict[str, Any]
    ) -> Dict[str, Any]:
        if not contradictions:
            return {"type": "unknown", "defense": "unknown", "approach": "generic"}

        def sort_key(item: Dict) -> float:
            return item.get("severity", item.get("weight", 0))

        primary = max(contradictions, key=sort_key)
        wound_types = {
            "visual_linguistic_mismatch": {
                "type": "gözlemlenebilir_tutarsızlık",
                "defense": "yorumlanmadı",
                "approach": "kanıtla_sınırlı_iletişim",
            },
            "linguistic_contradiction": {
                "type": "gözlemlenebilir_tutarsızlık",
                "defense": "yorumlanmadı",
                "approach": "kanıtla_sınırlı_iletişim",
            },
            "social_vs_alone": {
                "type": "gözlemlenebilir_tutarsızlık",
                "defense": "yorumlanmadı",
                "approach": "kanıtla_sınırlı_iletişim",
            },
            "independent_vs_needy": {
                "type": "gözlemlenebilir_tutarsızlık",
                "defense": "yorumlanmadı",
                "approach": "kanıtla_sınırlı_iletişim",
            },
            "happy_vs_tired": {
                "type": "gözlemlenebilir_tutarsızlık",
                "defense": "yorumlanmadı",
                "approach": "kanıtla_sınırlı_iletişim",
            },
        }
        return wound_types.get(
            primary.get("type"), {"type": "gözlemlenebilir_tutarsızlık", "defense": "yorumlanmadı", "approach": "kanıtla_sınırlı_iletişim"}
        )

    def _calculate_resonance_potential(
        self, wound: Mapping[str, Any], input_data: Mapping[str, Any]
    ) -> float:
        authenticity = min(
            max(float(input_data.get("user_authenticity_score", 0.5)), 0.0), 1.0
        )
        defense_strength = float(wound.get("defense_strength", 0.5))
        openness = 1.0 - min(max(defense_strength, 0.0), 1.0)
        return float((authenticity * openness) ** 0.5)
