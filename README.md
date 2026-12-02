# Yatırım Terminali (Trading Assistant)

Terminal tabanlı (TUI) piyasa takip, teknik analiz ve finansal veri görüntüleme uygulaması.

## Özellikler

- **Terminal Arayüzü (TUI):** `textual` tabanlı modern terminal arayüzü
- **Piyasa Verileri:** Yahoo Finance, TCMB ve SEC EDGAR entegrasyonları
- **Teknik Analiz:** Temel teknik göstergeler ve terminal grafikleri
- **Yerel Önbellek & Veritabanı:** Hızlı veri erişimi için yerel depolama desteği

---

## Kurulum ve Başlatma

### 1. Gereksinimler

- Python 3.10 veya üzeri

### 2. Sanal Ortam ve Bağımlılıklar

Proje dizininde bir sanal ortam oluşturup bağımlılıkları yükleyin:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Uygulamayı Başlatma

Sanal ortam aktifken uygulamayı doğrudan Python ile başlatabilirsiniz:

```powershell
python -m src.main
```

### 4. Çalıştırılabilir Dosya (.exe) Oluşturma (İsteğe Bağlı)

Uygulamayı tek bir `.exe` dosyası olarak paketlemek için:

```powershell
python scripts/build_exe.py
```

Oluşturulan `YatirimTerminali.exe` dosyasını çift tıklayarak veya terminalden doğrudan çalıştırabilirsiniz.

---

## Testleri Çalıştırma

Projedeki testleri çalıştırmak için:

```powershell
pytest
```

---

## Sorumluluk Reddi Beyanı (Disclaimer)

**ÖNEMLİ UYARI:**

Bu uygulama yalnızca bilgilendirme, veri görselleştirme ve eğitim amaçlı geliştirilmiştir. Uygulama içerisinde yer alan hiçbir veri, grafik, teknik analiz göstergesi veya bilgi **kesinlikle yatırım tavsiyesi niteliği taşımaz**.

- Finansal piyasalarda yapılan işlemler yüksek risk içerir ve sermaye kaybına yol açabilir.
- Uygulama üzerinden sunulan verilerde gecikme, eksiklik veya hata olabilir; verilerin doğruluğu ve güncelliği garanti edilmez.
- Bu uygulamayı kullanarak alacağınız tüm yatırım kararlarından ve bu kararlar sonucunda doğabilecek her türlü kar veya zarardan **tüm sorumluluk tamamen yatırımcının kendisine aittir**.
- Geliştirici(ler), bu yazılımın kullanımından kaynaklanabilecek doğrudan veya dolaylı hiçbir maddi/manevi zarardan sorumlu tutulamaz.
