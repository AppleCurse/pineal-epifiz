/**
 * Tek tıkla örnek deterministik inceleme için yerleşik, klinik olmayan
 * zaman damgalı örnek arşiv üreticisi (0 LLM · çevrimdışı).
 */
export function buildSampleArchivePayload(): {
  archive_filename: string;
  archive_text: string;
  subject: string;
} {
  const baseMs = Date.UTC(2026, 9, 1, 9, 0, 0);
  const sampleTexts = [
    'Sabah toplantısı öncesi haftalık notları ve teslim takvimini güncelledik.',
    'Yeni mimari şemada gereksiz adımları sadeleştirdik, ekip hızı belirgin arttı.',
    'Bugün sadece ölçülebilir veriye dayalı karar alma üzerine kısa bir değerlendirme yazdım.',
    'Akşam yürüyüşü sonrası ertesi günün öncelik listesini temize çektim.',
    'Proje tesliminde gecikmeye yol açan eski bağımlılıklar tamamen temizlendi.',
    'Hafta sonu okuma notları: karmaşık sistemlerde sadelik en güçlü sigortadır.',
    'Yeni dönem planlamasında belirsiz varsayımlar yerine kanıtlı hedefler seçtik.',
    'Sabah erken saatlerde odak blokları kurmak iş kalitesini doğrudan yükseltti.',
    'Son iki haftadır çalışma düzeninde belirgin bir tempo ve saat kayması başladı.',
    'Gece geç saatlere sarkan revizyonlar nedeniyle günlük uyku düzeni şaştı.',
    'Plan dışı acil talepler yüzünden ana takvimdeki üç başlığı ertelemek zorunda kaldık.',
    'Yoğun toplantı trafiği arasında odaklanmak zorlaşıyor, yeni bir denge kurmam şart.',
    'Kısa bir mola sonrası tüm açık maddeleri yeniden sınıflandırıp sadeleştirdik.',
    'Ekip içi görev paylaşımını netleştirince tekrar eden hatalar hızla azaldı.',
    'Raporlama sürecinde her iddiayı doğrudan kaynak satırına bağlayan yeni düzen yayında.',
    'Haftalık değerlendirmede önceki aya göre daha istikrarlı bir ritme döndüğümüz görülüyor.',
  ];

  const posts = sampleTexts.map((text, idx) => {
    const dayOffset = idx * 2;
    const hourOffset = idx >= 8 && idx <= 11 ? 14 : 0; // 8-11 arası belirgin saat kayması örneği
    const ts = new Date(baseMs + (dayOffset * 24 + hourOffset) * 3600 * 1000).toISOString();
    return {
      id: `sample_${idx + 1}`,
      timestamp: ts,
      created_at: ts,
      text,
      platform: 'sample',
    };
  });

  return {
    subject: 'ornek_analiz',
    archive_filename: 'ornek_arsiv.json',
    archive_text: JSON.stringify({ username: 'ornek_analiz', posts }),
  };
}
