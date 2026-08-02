# Windows Sistem Sesi Transkripsiyon Uygulaması — Geliştirme Planı

**Belge türü:** MVP geliştirme planı  
**Platform:** Windows 10/11  
**Öncelik:** Transkripsiyon doğruluğu ve güvenilir ses kaydı  
**Çalışma biçimi:** Kayıt tamamlandıktan sonra yerel işleme  

## 1. Proje özeti

Bu proje, Windows'ta çalan sistem sesini ve isteğe bağlı olarak kullanıcının mikrofonunu iki bağımsız kanalda kaydeden; kayıt tamamlandıktan sonra konuşmayı yerel olarak İngilizce veya Türkçe metne dönüştüren bir masaüstü uygulamasıdır.

Temel kullanım alanları:

- İngilizce ders videolarını İngilizce transkripte dönüştürmek
- Türkçe Teams veya Zoom toplantılarını Türkçe transkripte dönüştürmek
- Sistem sesini ve kullanıcının mikrofonunu metinde ayırmak
- Sonucu düzenlenebilir DOCX ve TXT dosyaları olarak dışa aktarmak

Uygulama çeviri yapmayacaktır. İngilizce ses İngilizce, Türkçe ses Türkçe metne dönüştürülecektir.

## 2. Ürün hedefleri

### Birincil hedefler

1. Uzun oturumlarda sistem sesini kesintisiz ve kayıpsız yakalamak.
2. İngilizce derslerde ve Türkçe toplantılarda mümkün olan en doğru transkripti üretmek.
3. Sistem sesi ile mikrofonu ayrı kanallarda işleyerek `Sistem` ve `Ben` ayrımını güvenilir biçimde yapmak.
4. Tüm ses işleme ve transkripsiyonu kullanıcının bilgisayarında gerçekleştirmek.
5. Kullanıcının oluşturulan metni uygulama içinde kontrol edip düzenleyebilmesini sağlamak.

### İlk sürümde hedeflenmeyenler

- Canlı transkript
- Çeviri
- AI özeti ve görev çıkarma
- Toplantıdaki farklı uzak konuşmacıları isimleriyle ayırma
- Bulut hesabı veya senkronizasyon
- macOS ve Linux desteği
- Tarayıcı eklentisi
- Mobil uygulama
- Kullanıcıya gösterilen zaman damgaları

Zaman bilgileri, iki kanalı doğru sırada birleştirmek için yalnızca uygulama içinde tutulacaktır.

## 3. Temel kullanıcı senaryoları

### Senaryo A — İngilizce ders

1. Kullanıcı `İngilizce Ders` hazır ayarını seçer.
2. Sistem dili `English`, mikrofon varsayılan olarak kapalıdır.
3. Kullanıcı kaydı başlatıp videosunu oynatır.
4. Kayıt bitince uygulama sistem sesini İngilizce metne dönüştürür.
5. Kullanıcı metni düzenler ve DOCX olarak kaydeder.

### Senaryo B — Türkçe toplantı

1. Kullanıcı `Türkçe Toplantı` hazır ayarını seçer.
2. Sistem ve mikrofon dili `Türkçe` olur.
3. Sistem ve mikrofon ayrı WAV dosyalarına kaydedilir.
4. Kayıt bitince iki kanal ayrı ayrı transkribe edilir.
5. Sonuçlar içerideki zaman bilgilerine göre sıralanır.
6. Metin `Sistem` ve `Ben` etiketleriyle gösterilir.

Örnek:

```text
🔊 SİSTEM
Önümüzdeki hafta test sürecini tamamlamayı planlıyoruz.

🎤 BEN
Backend testlerini cuma gününe kadar tamamlayabilirim.
```

### Senaryo C — Özel ayarlar

Kullanıcı sistem ve mikrofon dillerini ayrı ayrı seçebilir. Örneğin sistem `English`, mikrofon `Türkçe` olabilir.

## 4. Önerilen teknik yaklaşım

### Mimari kararı

İlk sürümün tamamı Python ile geliştirilecektir. Bu, ses yakalama, yapay zekâ modeli ve arayüz arasında ek servis veya dil köprüsü kurma ihtiyacını azaltır.

| Katman | Önerilen teknoloji | Gerekçe |
| --- | --- | --- |
| Masaüstü arayüzü | PySide6 | Windows için modern Qt arayüzü; Python ile doğrudan bütünleşir |
| Sistem sesi | WASAPI Loopback + PyAudioWPatch | Hoparlör/kulaklık çıkışını dijital olarak yakalar |
| Mikrofon | PyAudioWPatch | Sistem sesiyle aynı ses altyapısını kullanır |
| Transkripsiyon | faster-whisper | Whisper modellerini yerel GPU/CPU üzerinde çalıştırır |
| Doğruluk modeli | Whisper `large-v3` | İlk doğruluk karşılaştırmasının ana modeli |
| Hız modeli | Whisper `turbo` | Daha hızlı alternatif ve karşılaştırma modeli |
| Ses dosyası | PCM WAV | Kayıplı sıkıştırmadan kaçınır |
| Oturum verisi | JSON manifest + SQLite | Kurtarma bilgileri ve oturum geçmişi |
| Word çıktısı | python-docx | Düzenlenebilir DOCX üretir |
| Paketleme | pyside6-deploy | Windows `.exe` oluşturmak için |
| Test | pytest | Birim ve entegrasyon testleri |

### Neden şimdilik C# veya Electron değil?

- C# ile WASAPI erişimi güçlüdür; ancak Python tabanlı transkripsiyon motoruyla ikinci bir süreç veya servis kurmak paketlemeyi zorlaştırır.
- Electron daha büyük kurulum boyutu ve ek JavaScript/Python iletişim katmanı oluşturur.
- Python + PySide6, ilk çalışan sürüme ulaşmak ve transkripsiyon deneylerini hızla tekrarlamak için daha düşük risklidir.

Belirli bir uygulamanın sesini seçme özelliğinde Python çözümü yetersiz kalırsa yalnızca ses yakalama katmanı ileride küçük bir C# yardımcı bileşeniyle değiştirilebilir. Uygulamanın diğer katmanları korunur.

## 5. Üst düzey mimari

```mermaid
flowchart TD
    A["Yeni oturum ve dil ayarları"] --> B["Sistem sesi kaydı"]
    A --> C["Mikrofon kaydı"]
    B --> D["Ayrı WAV dosyaları"]
    C --> D
    D --> E["Yerel transkripsiyon"]
    E --> F["Kronolojik birleştirme"]
    F --> G["Transkript düzenleyici"]
    G --> H["DOCX veya TXT"]
```

### Ana bileşenler

1. **Audio Device Manager**
   - Windows ses çıkışlarını ve mikrofonları listeler.
   - Varsayılan cihazı belirler.
   - Kayıt sırasında cihaz değişikliğini algılar.

2. **System Audio Recorder**
   - WASAPI loopback cihazından sistem sesini alır.
   - Sesi sürekli olarak WAV dosyasına yazar.
   - Sessizlik olsa bile oturum zaman çizelgesini korur.

3. **Microphone Recorder**
   - Seçilen mikrofonu ayrı dosyaya kaydeder.
   - Mikrofon kapalıysa hiç çalıştırılmaz.

4. **Session Manager**
   - Oturum klasörü ve manifest oluşturur.
   - Durumları `recording`, `processing`, `completed`, `failed` olarak saklar.
   - Uygulama çökerse tamamlanmamış kaydı kurtarmayı sağlar.

5. **Transcription Engine**
   - Her kanalı belirtilen dilde ayrı işler.
   - Ham segmentleri ve iç zaman bilgilerini JSON olarak saklar.
   - Model ve parametrelerin değiştirilerek yeniden işlenmesini destekler.

6. **Transcript Merger**
   - Sistem ve mikrofon segmentlerini başlangıç zamanlarına göre birleştirir.
   - Arka arkaya gelen aynı kaynağa ait kısa segmentleri okunabilir paragraflara dönüştürür.
   - Kullanıcıya zaman damgası göstermeden kaynak etiketi ekler.

7. **Transcript Editor and Exporter**
   - Kullanıcının metni düzenlemesini sağlar.
   - DOCX ve TXT çıktıları üretir.

## 6. Yerel oturum yapısı

Her kayıt için benzersiz bir klasör oluşturulması önerilir:

```text
sessions/
└── 2026-08-02_english-lesson_001/
    ├── session.json
    ├── system_raw.wav
    ├── microphone_raw.wav
    ├── system_segments.json
    ├── microphone_segments.json
    ├── transcript.json
    └── transcript.txt
```

`session.json` içinde bulunacak temel alanlar:

```json
{
  "session_id": "uuid",
  "title": "Machine Learning Lecture 4",
  "preset": "english_lesson",
  "system_language": "en",
  "microphone_enabled": false,
  "microphone_language": "tr",
  "status": "completed",
  "model": "large-v3",
  "created_at": "ISO-8601",
  "duration_seconds": 3420
}
```

Ham sesler, kullanıcı transkripti onaylayana kadar korunmalıdır. Ardından kullanıcı:

- Sesi ve transkripti saklayabilir.
- Yalnızca transkripti saklayabilir.
- Farklı model/ayarlarla yeniden işleyebilir.

## 7. Arayüz ekranları

### 7.1 Ana ekran

- `Yeni Kayıt` düğmesi
- Son oturumlar
- Yarım kalmış kayıt uyarıları

### 7.2 Yeni kayıt ekranı

- Oturum adı
- Hazır ayar: `İngilizce Ders`, `Türkçe Toplantı`, `Özel`
- Sistem ses cihazı
- Sistem dili
- Mikrofon açık/kapalı
- Mikrofon cihazı
- Mikrofon dili
- Kayıt klasörü
- Katılımcı izni hatırlatması

### 7.3 Kayıt ekranı

- Kayıt süresi
- Sistem ses seviyesi
- Mikrofon ses seviyesi
- Duraklat, devam et, bitir
- Kullanılabilir disk alanı
- `Sistem sesi alınıyor` ve `Mikrofon alınıyor` durumları

Canlı transkript gösterilmez.

### 7.4 İşleme ekranı

- Kullanılan model
- İşlenen kanal
- İlerleme durumu
- İptal et
- Hata oluşursa yeniden dene

### 7.5 Transkript ekranı

- Düzenlenebilir metin
- Kaynak etiketleri
- Bul/değiştir
- Yeniden transkribe et
- DOCX/TXT dışa aktar
- Ham sesleri sakla/sil

## 8. Doğruluk stratejisi

Doğruluk yalnızca model seçilerek çözülmemelidir. Bütün ses hattı birlikte ölçülmelidir.

### Kayıt kalitesi

- Sistem ve mikrofon ayrı PCM WAV dosyalarına yazılmalıdır.
- Kayıt sırasında ses verisi bellekte uzun süre bekletilmemeli; küçük bloklar hâlinde diske aktarılmalıdır.
- Model girişinden önce gerekli örnekleme dönüşümü yapılmalı, ham dosya değiştirilmemelidir.
- Ses taşması, boş cihaz, sessizlik ve paket kaybı algılanmalıdır.
- Mikrofon açıkken kulaklık kullanılması önerilmelidir; aksi hâlde sistem sesi mikrofona tekrar girebilir.

### Model ayarları

- Dil otomatik tahmin edilmek yerine kullanıcı seçimiyle modele verilmelidir.
- `large-v3` ile `turbo` aynı test dosyalarında karşılaştırılmalıdır.
- Beam size, VAD ve başlangıç prompt'u kontrollü deneylerle değerlendirilmelidir.
- Ders için teknik terim listesi girilebilmelidir.
- Varsayılan çıktı ham transkript olmalıdır; LLM ile sessizce kelime değiştirilmemelidir.

### Ham ve düzenlenmiş metin

İleride metin düzeltme özelliği eklenirse iki ayrı sürüm saklanmalıdır:

- **Ham transkript:** Modelin doğrudan çıktısı
- **Düzenlenmiş transkript:** Noktalama veya kullanıcı düzeltmeleri uygulanmış sürüm

Bu ayrım, otomatik düzeltmenin teknik terimleri yanlış değiştirmesini ve gerçekte söylenmeyen ifadeler eklemesini önler.

## 9. Doğruluğun ölçülmesi

`İyi görünüyor` değerlendirmesi yeterli değildir. Projede Word Error Rate (WER) ölçülmelidir.

### Test veri seti

Kullanıcının gerçek kullanımını temsil eden, elle doğrulanmış kısa bir özel test seti hazırlanmalıdır:

- 3 adet temiz İngilizce ders kesiti, her biri 5–10 dakika
- 3 adet Türkçe çevrim içi toplantı kesiti, her biri 5–10 dakika
- 1 adet Türkçe mikrofon kaydı
- En az bir teknik terim ağırlıklı kayıt

Gizli toplantı kayıtları GitHub'a yüklenmemelidir. Depoda yalnızca izinli, sentetik veya açık lisanslı kısa örnekler bulunmalıdır.

### Ölçümler

- WER: Yanlış, eksik ve fazla kelimeler
- Kayıp ses süresi
- 30/60 dakikalık kayıtta kesinti oluşup oluşmadığı
- Transkripsiyon süresi / ses süresi oranı
- GPU belleği ve RAM kullanımı
- Sistem ve mikrofon segmentlerinin doğru sıralanması

### Kalite kapısı

İlk ölçüm, projenin baseline'ı olacaktır. Sonraki her değişiklik aynı veri setinde çalıştırılmalı ve doğruluk gerilemesi varsa sürüm engellenmelidir.

Geçici hedefler:

- Temiz İngilizce ders kaydında hedef WER: `%8 veya daha düşük`
- Temiz Türkçe toplantı kaydında hedef WER: `%12 veya daha düşük`
- 60 dakikalık kayıtta kayıp ses bloğu: `0`
- Sistem/mikrofon kaynak etiketi doğruluğu: `%100` (kaynaklar ayrı kaydedildiği için)

Bu oranlar garanti değil, hedef değerlerdir. İlk gerçek testlerden sonra güncellenmelidir.

## 10. Geliştirme aşamaları

### M0 — Teknik fizibilite prototipi

**Tahmin:** 2–3 çalışma günü

Amaç, arayüz geliştirmeden önce en riskli iki noktayı doğrulamaktır.

Görevler:

- WASAPI loopback cihazlarını listele.
- Sistem sesini 10 dakika WAV olarak kaydet.
- Mikrofonu eş zamanlı ayrı WAV dosyasına kaydet.
- Kayıtları `large-v3` ve `turbo` ile işle.
- İngilizce ve Türkçe örneklerde sonuçları karşılaştır.
- 5070 Ti üzerinde hız, VRAM ve kurulum gereksinimlerini ölç.

Çıkış kriterleri:

- Sistem sesi kesintisiz kaydedilebiliyor.
- İki kanal birbirine karıştırılmadan saklanıyor.
- GPU üzerinde en az bir model başarıyla çalışıyor.
- Bir İngilizce ve bir Türkçe transkript üretilebiliyor.

### M1 — Proje iskeleti ve temel arayüz

**Tahmin:** 2–3 çalışma günü

Görevler:

- Katmanlı klasör yapısını oluştur.
- PySide6 ana pencereyi kur.
- İngilizce ders ve Türkçe toplantı hazır ayarlarını ekle.
- Ses cihazlarını ve dilleri seçme ekranını oluştur.
- Ayarları yerel olarak sakla.

Çıkış kriterleri:

- Uygulama Windows'ta açılıyor.
- Kullanıcı bir hazır ayar seçebiliyor.
- Çıkış ve mikrofon cihazları doğru listeleniyor.

### M2 — Güvenilir ses kayıt motoru

**Tahmin:** 4–6 çalışma günü

Görevler:

- Sistem ve mikrofon için bağımsız kayıt iş parçacıkları oluştur.
- Başlat, duraklat, devam et ve bitir durum makinesini geliştir.
- Dosyaya parça parça güvenli yazma uygula.
- Ses seviyesi göstergelerini ekle.
- Disk alanı, sessizlik ve cihaz kopması uyarılarını ekle.
- Çökme sonrası kurtarma manifestini oluştur.

Çıkış kriterleri:

- 60 dakikalık test kaydı kayıpsız tamamlanıyor.
- Bir kanal hata verirse kullanıcı açıkça bilgilendiriliyor.
- Program beklenmedik kapanırsa tamamlanmış ses blokları kaybolmuyor.

### M3 — Transkripsiyon motoru

**Tahmin:** 4–6 çalışma günü

Görevler:

- faster-whisper model yöneticisini oluştur.
- GPU kullanımı ve CPU fallback ekle.
- `large-v3` doğruluk, `turbo` hız modu ekle.
- Sistem ve mikrofon için ayrı dil parametrelerini uygula.
- Ham segmentleri JSON'a yaz.
- Teknik terim/başlangıç prompt'u desteği ekle.
- İşleme ilerlemesi ve iptal mekanizması geliştir.

Çıkış kriterleri:

- İngilizce ve Türkçe kanallar doğru dilde işleniyor.
- İşlem arayüzü dondurmuyor.
- Aynı oturum farklı model ayarıyla yeniden işlenebiliyor.

### M4 — Birleştirme ve transkript düzenleyici

**Tahmin:** 3–4 çalışma günü

Görevler:

- Segmentleri içerideki zamanlarına göre birleştir.
- Aynı kaynağa ait ardışık segmentleri okunabilir paragraflara dönüştür.
- `Sistem` ve `Ben` etiketlerini uygula.
- Mikrofon kapalı derslerde sade metin düzeni kullan.
- Düzenleyici, bul/değiştir ve kaydetme özelliklerini ekle.

Çıkış kriterleri:

- Sistem ve mikrofon konuşmaları doğru kronolojik sırada gösteriliyor.
- Kullanıcı metni düzenleyip uygulamayı kapattıktan sonra tekrar açabiliyor.

### M5 — Dışa aktarma ve oturum yönetimi

**Tahmin:** 3–4 çalışma günü

Görevler:

- DOCX şablonu oluştur.
- TXT dışa aktarmayı ekle.
- Oturum geçmişini ekle.
- Ham sesi saklama, silme ve yeniden işleme seçeneklerini ekle.
- Silme öncesi açık onay ve geri döndürülemez işlem uyarısı göster.

Çıkış kriterleri:

- DOCX Word ve Google Docs'ta düzgün açılıyor.
- Kaynak etiketleri ve paragraflar çıktıda korunuyor.
- Ham ses, kullanıcı istemeden silinmiyor.

### M6 — Doğruluk ve dayanıklılık çalışması

**Tahmin:** 4–6 çalışma günü

Görevler:

- Özel değerlendirme veri setini oluştur.
- WER hesaplama aracını ekle.
- Model ve parametre karşılaştırma tablosu çıkar.
- Uzun kayıt, sessizlik, Bluetooth kulaklık ve cihaz değişikliği testleri yap.
- Hata mesajlarını ve logları düzenle.

Çıkış kriterleri:

- Baseline doğruluk raporu oluşturuluyor.
- 60 dakikalık kesintisiz kayıt testi geçiyor.
- Bilinen sınırlamalar README'de belgeleniyor.

### M7 — Paketleme ve GitHub yayını

**Tahmin:** 3–5 çalışma günü

Görevler:

- Windows `.exe` paketini oluştur.
- Modeli uygulamaya gömmek yerine ilk kullanımda indirme akışı ekle.
- Temiz Windows ortamında kurulum testi yap.
- README, ekran görüntüleri ve kısa demo videosu hazırla.
- Lisans, gizlilik ve toplantı izni uyarılarını ekle.
- GitHub Actions ile birim testlerini çalıştır.
- İlk GitHub Release'i yayımla.

Çıkış kriterleri:

- Python kurulu olmayan test bilgisayarında uygulama açılıyor.
- Kullanıcı model indirme ve GPU/CPU seçimini anlayabiliyor.
- Repo kurulabilir, test edilebilir ve portföyde gösterilebilir durumda.

## 11. Önerilen zaman planı

| Hafta | Hedef |
| --- | --- |
| 1 | M0 fizibilite ve M1 proje iskeleti |
| 2 | M2 ses kayıt motoru |
| 3 | M3 transkripsiyon motoru |
| 4 | M4 birleştirme ve editör |
| 5 | M5 dışa aktarma ve oturum yönetimi |
| 6 | M6 kalite çalışması ve M7 paketleme |

Bu, haftada yaklaşık 8–12 saatlik kişisel çalışma için 5–7 haftalık gerçekçi bir MVP planıdır. En riskli kısım ses yakalama ve Windows'ta GPU paketlemesi olduğundan takvim M0 sonuçlarına göre güncellenmelidir.

## 12. Önerilen depo yapısı

```text
project-root/
├── src/
│   ├── app.py
│   ├── ui/
│   ├── audio/
│   │   ├── device_manager.py
│   │   ├── system_recorder.py
│   │   └── microphone_recorder.py
│   ├── transcription/
│   │   ├── model_manager.py
│   │   ├── transcriber.py
│   │   └── merger.py
│   ├── sessions/
│   ├── export/
│   └── common/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── scripts/
│   ├── benchmark_models.py
│   └── calculate_wer.py
├── docs/
│   ├── architecture.md
│   ├── privacy.md
│   └── screenshots/
├── assets/
├── pyproject.toml
├── README.md
├── LICENSE
└── .gitignore
```

Gerçek toplantı kayıtları, model dosyaları, kullanıcı transkriptleri ve yerel `sessions/` klasörü `.gitignore` içinde bulunmalıdır.

## 13. Test planı

### Birim testleri

- Dil ve hazır ayar eşleştirmeleri
- Oturum durum geçişleri
- Segment sıralama ve birleştirme
- Etiket ve paragraf üretimi
- DOCX/TXT çıktı oluşturma
- Dosya adı temizleme ve klasör yönetimi

### Entegrasyon testleri

- Sahte ses kaynağından WAV üretimi
- WAV → transkript → birleştirme → DOCX hattı
- Model indirme kesintisi ve yeniden deneme
- GPU bulunamadığında CPU fallback
- Mikrofon kapalı ve açık oturumlar

### Manuel Windows testleri

- YouTube/Chrome
- VLC veya yerel video oynatıcı
- Microsoft Teams
- Zoom
- Kablolu ve Bluetooth kulaklık
- Hoparlör + mikrofon yankı senaryosu
- Ses cihazının kayıt sırasında çıkarılması
- 60 ve 120 dakikalık oturumlar

Ses donanımı bulunmayan CI ortamında gerçek WASAPI testi yerine kayıt katmanı mock edilmelidir. Gerçek cihaz testleri Windows test makinesinde yapılmalıdır.

## 14. Başlıca riskler ve önlemler

| Risk | Etki | Önlem |
| --- | --- | --- |
| Sistem sesinde kesinti | Eksik transkript | Blokları anında diske yaz, kayıp paket sayacı tut, uzun kayıt testi yap |
| Mikrofon sistem sesini tekrar alır | Yinelenen metin | Kulaklık öner, seviye uyarısı ekle; yankı giderme özelliğini sonraya bırak |
| GPU/CUDA kurulumu zor olur | Kullanıcı uygulamayı çalıştıramaz | Sistem kontrol ekranı, belgelenmiş CUDA sürümü ve CPU fallback |
| Model dosyası çok büyük olur | Kurulum şişer | Modeli pakete gömme; ilk kullanımda indir ve ilerleme göster |
| Teknik terimler yanlış yazılır | Ders transkripti bozulur | Dil seçimi, terim listesi, prompt ve karşılaştırmalı test |
| Uygulama uzun kayıtta çöker | Veri kaybı | Crash-safe manifest, küçük bloklarla yazma ve kurtarma ekranı |
| Toplantı gizliliği ihlal edilir | Hukuki/etik sorun | Açık izin hatırlatması, yerel saklama, varsayılan paylaşmama |
| Otomatik düzeltme anlam değiştirir | Güvenilmez çıktı | Ham transkripti koru; AI düzeltmeyi ilk sürüme alma |

## 15. GitHub ve portföy teslimleri

Repo yayımlanırken şunlar hazırlanmalıdır:

- Problemi ve çözümü net anlatan README
- Özellik listesi ve desteklenen kullanım senaryoları
- Mimari diyagram
- Kurulum ve model indirme talimatları
- 60–90 saniyelik demo videosu veya GIF
- İngilizce ders ve Türkçe toplantı için temsili ekran görüntüleri
- Doğruluk benchmark tablosu
- Bilinen sınırlamalar
- Gizlilik yaklaşımı
- Katkı rehberi
- MIT veya uygun başka bir açık kaynak lisansı
- Versiyonlanmış GitHub Releases

README'de `near-perfect` veya `%100 accurate` gibi doğrulanamayacak ifadeler kullanılmamalıdır. Ölçülmüş WER sonuçları cihaz, model ve test setiyle birlikte açıklanmalıdır.

## 16. MVP tamamlanma tanımı

MVP aşağıdaki koşulların tamamı karşılandığında bitmiş sayılır:

- Windows'ta sistem sesi ve isteğe bağlı mikrofon ayrı kaydedilebiliyor.
- En az 60 dakikalık kayıt kayıp ses bloğu olmadan tamamlanıyor.
- İngilizce ve Türkçe, kullanıcı seçimine göre aynı dilde transkribe ediliyor.
- Kayıt bittikten sonra GPU üzerinde transkript oluşturuluyor.
- Sistem ve mikrofon metinleri doğru sırada ve doğru etiketle birleştiriliyor.
- Kullanıcı metni düzenleyebiliyor.
- DOCX ve TXT dışa aktarılabiliyor.
- Ham ses kullanıcı onayı olmadan silinmiyor.
- Uygulama Python kurulu olmayan temiz bir Windows ortamında çalışıyor.
- Testler, kurulum belgeleri, demo ve README GitHub'da bulunuyor.

## 17. İlk yapılacak çalışma

Kodlamaya doğrudan tam arayüzle başlanmamalıdır. İlk görev, aşağıdaki çıktıları üreten küçük bir komut satırı prototipidir:

```text
1. Varsayılan sistem ses cihazını bul
2. Sistem sesi ve mikrofonu ayrı ayrı 5–10 dakika kaydet
3. İki WAV dosyasını doğrula
4. Sistem kanalını English, mikrofon kanalını Turkish olarak işle
5. Segmentleri iç zamanlarına göre birleştir
6. TXT çıktısı üret
7. large-v3 ve turbo için WER, süre ve VRAM karşılaştırması yap
```

Bu prototip başarılı olmadan GUI, oturum geçmişi veya DOCX tasarımına geçilmemelidir.

## 18. Teknik kaynaklar

- [Microsoft — WASAPI Loopback Recording](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording)
- [Microsoft — Application Loopback Audio Capture Sample](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/)
- [OpenAI Whisper](https://github.com/openai/whisper)
- [SYSTRAN faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [PyAudioWPatch](https://github.com/s0d3s/PyAudioWPatch)
- [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/)
- [Qt for Python Deployment](https://doc.qt.io/qtforpython-6/deployment/)
- [python-docx](https://python-docx.readthedocs.io/)

