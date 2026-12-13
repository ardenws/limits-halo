# LimitsHalo

[English](README.md) / [Türkçe](README.tr.md)

**Codex ve Claude kullanım limitlerini doğrudan Windows görev çubuğunda gör.**

LimitsHalo, **Codex ve Claude için kalan 5 saatlik ve haftalık limitleri** görev çubuğunda gösterir. Limitlerini görmek için uygulamaları açmana veya kullanımını ayrıca kontrol etmene gerek kalmaz.

Codex limitlerini oturum açılmış Codex Desktop'tan, Claude limitlerini Claude Code'un yazdığı yerel dosyalardan okur ([Claude Code](#claude-code) bölümüne bak). Her şey bilgisayarında kalır. **API anahtarı gerekmez.**

*Claude ve Codex ile geliştirildi.*

## Ekran görüntüleri

![Türkçe widget: Hale, yan yana ve dolu gösterim](docs/screenshots/widget-turkish.png)
![Bütün stiller: Hale, Kapsül, Hücre, Klasik](docs/screenshots/widget-styles.png)
![Ayarlar: Görünüm](docs/screenshots/settings-appearance-tr.png)

## İndir

En güncel Windows kurulum dosyasını [GitHub Releases](https://github.com/ardenws/limits-halo/releases) sayfasından indirin.

> Kurulum dosyası şu anda dijital olarak imzalanmamıştır; Windows SmartScreen uyarı gösterebilir.

## Kullanım

- 5 saatlik ve haftalık limitlerin doğrudan Windows görev çubuğunda görünür: limit adı, yüzdesi, bir gösterge ve ne zaman sıfırlanacağı. Hesabının bildirmediği limitler (örneğin 5 saatlik pencere) gösterilmez.
- Codex ve Claude eşit ele alınır. Claude limit verisi varsa ([Claude Code](#claude-code) bölümüne bak) Claude da kendi amblemi ve değerleriyle Codex'in yanında yer alır. Ayarlar → **Uygulamalar ve limitler** sekmesinden hangi uygulamaların görüneceğini ve hangisinin önce geleceğini seçersin.
- **Yerleşim**: **Alt alta** uygulamaları iki satıra koyar, aynı limitler aynı sütunda durur; **Yan yana** tek satıra koyar. İkisi de **Normal** ya da **Kompakt** olabilir. Görev çubuğunda yer daralınca önce ↻ simgesi, sonra göstergeler, sonra sıfırlanma değerleri kalkar; yan yana düzen ayrıca kendiliğinden kompaktlaşır, yazı en son küçülür.
- **Stil** göstergeyi seçer: **Hale** (her uygulama ambleminin çevresinde ışıklı bir halka; varsayılan), **Kapsül** (ışıklı sıvıyla dolu cam hap), **Hücre** (her hücresi %10 olan ışıklı hücre göstergesi) ya da **Klasik** (ince bar). **Renk** sakin rengi seçer (Buz, Seviye, Mor, Sade, Soluk). Limit azaldığında her renk temasında amber, turuncu ve kırmızı devreye girer. Hareketli stiller yaklaşık 20 saniyede bir kısa süre parıldar; sürekli hareket yoktur ve **Animasyon → Kapalı** ile tamamen durur (bildirim yanıp sönmesinin kendi ayarı vardır).
- Bir uygulamanın amblemine tıklayınca o uygulama (Codex ya da Claude Desktop) açılır, öne gelir ya da küçülür.
- **↻** simgesi sıfırlanma değerini gösterir: **Sıfırlanma** seçimine göre kalan süre ya da gün ve saat. Widget'ın üzerine gelince tam metin görünür, örneğin `HAFTA %89 kalan · sıfırlanma 6g 0sa`; Claude verisinin son güncellenme zamanı da burada yer alır.
- **Gösterilen değer** ile **Kalan limit** ve **Dolu (harcanan)** arasında geçiş yapılır. Dolu modunda yüzdenin sağında küçük bir ek olur (`%84 dolu`) ve gösterge boşalmak yerine dolar; rengi yine az limit kaldığında uyarır.
- Widget görev çubuğunda yalnızca içeriğinin ihtiyaç duyduğu kadar yer kaplar ve `config.json` içindeki `width` değerini aşmaz (varsayılan 600, en çok 1200; yan yana düzenin kompakta geçmemesi için büyütebilirsin). **Konum** onu görev çubuğu düğmelerinin soluna ya da sağa, saatin yanına koyar (solu arama kutusunun kapladığı Windows 10'da sağı kullan).
- Yeni bir Codex ya da Claude Desktop bildiriminde o uygulamanın amblemi üç kez ışıldar, sonra uygulamayı açana ya da bildirimi kapatana kadar sakin bir halede kalır ve 20 saniyede bir kısa bir hatırlatma yanıp sönmesi yapar. Ayarlar → **Bildirimler** sekmesinden her uygulama için renk seçilir ya da **Kapalı** yapılır. LimitsHalo ses çalmaz.
- Bildirim alanı menüsünden **Ayarlar**'a, kullanım verisini yenilemeye, başlangıçta çalıştırma seçeneğine ve LimitsHalo'dan çıkışa erişebilirsin.
- Ayarların bilgisayarında yerel olarak tutulur.
- Açık renk görev çubuğunda koyu yazı, çizgi ve göstergeler için Ayarlar → **Görev çubuğu → Açık** seçeneğini, koyu görev çubuğu için **Koyu**'yu kullan. Bu seçim manueldir ve anında kaydedilir.

## Gereksinimler

- Windows 11 (doğrulandı); Windows 10 henüz doğrulanmadı
- Kurulu ve oturum açılmış Codex Desktop ve/veya limit bildiren Claude Code ([Claude Code](#claude-code) bölümüne bak)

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

LimitsHalo, Claude limitlerini mevcutsa `~/.claude/mods/limit/latest.json` (Claude masaüstündeki limit modunun her yanıttan sonra yazdığı dosya) ve `~/.claude/session-board/limits.json` dosyalarından salt okunur olarak alır; en yeni kaynak kullanılır. Claude'u kendisi çalıştırmaz. Bu dosya yoksa veya güncellenmiyorsa aşağıdaki isteğe bağlı bağlantıyı kullanabilirsiniz. Kayıt var ama süresi geçmişse Claude satırında “Güncel veri yok” görünür.

Python 3.10+ ile proje dizininde `python providers/claude.py --enable` çalıştırın. Zaten özel bir durum satırın varsa ona dokunulmaz ve komut durur; köprüyü o durumda elle eklemen gerekir. Claude Code’u yeniden açıp ilk yanıtı aldıktan sonra [durum satırı](https://code.claude.com/docs/en/statusline) limit bildirirse ikinci satır en geç 10 saniyede görünür. Komut bu klasöre bağlıdır. Taşımadan önce `python providers/claude.py --disable` çalıştırın; bu komut kayıtlı Claude verisini de siler. Bir hafta güncellenmeyen Claude verisinde ikinci satır kendiliğinden kalkar.

Yalnızca kullanılan yüzdeler ve yenilenme zamanları `%LOCALAPPDATA%\LimitsHalo\claude-limits.json` dosyasına yazılır. Claude verisi son bildirilen değerdir. Güncelleme zamanı araç ipucunda görünür. Süresi dolan limitler gizlenir. İki satırda aynı zaman aralığı ayarları kullanılır.

## Bilinen sınırlamalar

- Her monitörde yatay Windows görev çubuğu açık olmalı ve seçilen tarafta (sol ya da sağ) yeterli boş alan bulunmalıdır.
- Windows 10 ve çoklu monitör davranışı henüz tam olarak doğrulanmadı.
- LimitsHalo yalnızca Codex ve Claude Code tarafından bildirilen limitleri gösterir; eksik kullanım verisini tahmin etmez.
- Bildirim animasyonu Windows'un yerel bildirim verilerine bağlıdır.

## Lisans

LimitsHalo kaynak kodu [Apache License 2.0](LICENSE) kapsamında lisanslanmıştır. Copyright (c) 2026 Arden Works; bkz. [NOTICE](NOTICE).

Üçüncü taraf bileşenler ve ticari markalar için [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyasına bakın.

LimitsHalo bağımsız bir projedir; OpenAI veya Anthropic ile bağlantılı değildir ve bunlar tarafından desteklenmemektedir.
