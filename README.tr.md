# LimitsHalo

[English](README.md) / [Türkçe](README.tr.md)

**Codex kullanım limitlerini doğrudan Windows görev çubuğunda gör.**

LimitsHalo, kalan **5 saatlik ve haftalık Codex limitlerini** görev çubuğunda gösterir. Limitlerini görmek için Codex'i açmana veya kullanımını ayrıca kontrol etmene gerek kalmaz.

Mevcut Codex Desktop oturumunu yerel olarak kullanır. **API anahtarı gerekmez.**

## Ekran görüntüleri

![Normal widget ve ayarlar](docs/screenshots/settings-normal.png)
![Kompakt widget ve ayarlar](docs/screenshots/settings-compact.png)
![Türkçe görev çubuğu widget'ı](docs/screenshots/widget-turkish.png)

## İndir

En güncel Windows kurulum dosyasını [GitHub Releases](https://github.com/arden-works/limits-halo/releases) sayfasından indirin.

> Kurulum dosyası şu anda dijital olarak imzalanmamıştır; Windows SmartScreen uyarı gösterebilir.

## Kullanım

- Kalan 5 saatlik ve haftalık limitlerin doğrudan Windows görev çubuğunda görünür.
- Codex simgesine tıklayarak Codex'i açabilir, öne getirebilir veya simge durumuna küçültebilirsin.
- Bildirim alanı menüsünden **Ayarlar**'a, kullanım verisini yenilemeye, başlangıçta çalıştırma seçeneğine ve LimitsHalo'dan çıkışa erişebilirsin.
- Ayarların bilgisayarında yerel olarak tutulur.
- Açık renk görev çubuğunda koyu yazı, çizgi ve barlar için Ayarlar → **Görev çubuğu → Açık** seçeneğini kullan. **Koyu** seçeneği mevcut görünümü korur. Bu seçim manueldir ve anında kaydedilir. Bu ayar güncel kaynak kodda bulunur; yayımlanmış `v0.1.0-beta` kurulum paketi henüz bu ayarı içermez.

## Gereksinimler

- Windows 11 (doğrulandı); Windows 10 henüz doğrulanmadı
- Codex Desktop kurulu ve oturum açılmış olmalı

## Kaynak koddan çalıştırma

Python 3.10 veya daha yeni bir sürüm gereklidir.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

İlk çalıştırmada `config.example.json`, dosya henüz yoksa yerel ve Git tarafından yok sayılan `config.json` dosyasına kopyalanır. Widget'ı kapatmak için `main.py --quit` komutunu çalıştırın. Geliştirme amaçlı `--mock` ve `--test` seçenekleri örnek verileri belirgin biçimde işaretler; `--test` ayrıca sağ tıklamayla örnek yüzdeler arasında geçiş yapmanızı sağlar.

## Ayarlar

Bildirim alanında LimitsHalo simgesine sağ tıklayıp Ayarlar’ı seçin. Aynı pencereyi Başlat menüsünden LimitsHalo Settings ile açabilirsiniz. Değişiklikler çalışan widget’lara hemen iletilir.

## Claude Code

LimitsHalo mevcutsa `~/.claude/session-board/limits.json` dosyasını salt okunur olarak kullanır. Bu dosya yoksa veya güncellenmiyorsa aşağıdaki isteğe bağlı bağlantıyı kullanabilirsiniz. Kayıt var ama süresi geçmişse Claude satırında “Güncel veri yok” görünür.

Python 3.10+ ile proje dizininde `python providers/claude.py --enable` çalıştırın. Mevcut özel durum satırı korunur. Claude Code’u yeniden açıp ilk yanıtı aldıktan sonra [durum satırı](https://code.claude.com/docs/en/statusline) limit bildirirse ikinci satır en geç 10 saniyede görünür. Komut bu klasöre bağlıdır. Taşımadan önce `python providers/claude.py --disable` çalıştırın.

Yalnızca kullanılan yüzdeler ve yenilenme zamanları `%LOCALAPPDATA%\LimitsHalo\claude-limits.json` dosyasına yazılır. Claude verisi son bildirilen değerdir. Güncelleme zamanı araç ipucunda görünür. Süresi dolan limitler gizlenir. İki satırda aynı zaman aralığı ayarları kullanılır.

## Bilinen sınırlamalar

- Her monitörde yatay Windows görev çubuğu açık olmalı ve solda yeterli boş alan bulunmalıdır.
- Windows 10 ve çoklu monitör davranışı henüz tam olarak doğrulanmadı.
- LimitsHalo yalnızca Codex ve Claude Code tarafından bildirilen limitleri gösterir; eksik kullanım verisini tahmin etmez.
- Bildirim animasyonu Windows'un yerel bildirim verilerine bağlıdır.

## Lisans

LimitsHalo kaynak kodu [Apache License 2.0](LICENSE) kapsamında lisanslanmıştır. Copyright (c) 2026 Arden Works; bkz. [NOTICE](NOTICE).

Üçüncü taraf bileşenler ve ticari markalar için [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyasına bakın.

LimitsHalo bağımsız bir projedir; OpenAI ile bağlantılı değildir ve OpenAI tarafından desteklenmemektedir.
