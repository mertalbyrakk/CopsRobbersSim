# Polis-Hırsız Simülasyonu

Farklı kişiliklerdeki hırsızlarla polislerin aynı şehirde karşı karşıya geldiği, oyun dengesini test etmek için yapılmış kural tabanlı bir yapay zeka simülasyonu.

![Şehirde birbirini kovalayan hırsızlar ve polisler](docs/media/gameplay.gif)

**İzleme ekranı:** harita, karakter kartları, sıralama ve olay günlüğü.

![İzleme ekranının tamamı](docs/media/overview.png)

| Karakter paneli | Eşya bilgi kutusu |
| --- | --- |
| ![Seçili karakterin değerleri, eşyaları ve son olayları](docs/media/character-panel.png) | ![Eşyanın üstüne gelince açılan bilgi kutusu](docs/media/item-tooltip.png) |

Projenin sorusu şu: **hangi strateji hangisini yener, oyun dengede mi?** Hırsızlar mekan soyar, ganimeti satar ve parayı güvene almak için haritadan çıkmaya çalışır. Üstlerinde taşıdıkları her şeyi yolda polise ya da başka bir hırsıza kaptırabilirler.

## Nasıl çalışıyor

### Kişilikler

Her karakter birkaç saniyede bir bütün seçeneklerine puan verir ve en iyisini yapar. Hırsızların hepsi aynı kurallarla karar verir, polislerin de. Aralarındaki fark yalnızca kişilik değerleridir.

| Taraf | Kişilik | Nasıl davranır |
| --- | --- | --- |
| Hırsız | Güvenli | Riskten kaçar, parasını sık sık güvene alır |
| Hırsız | Agresif | Çok saldırır, öldürdüğünün ganimetini alır |
| Hırsız | Pusucu | Sabırlıdır, gizlenip pusu kurar |
| Hırsız | Evrimleşmiş | Evrimle öğrendi: cesur toplar, güçsüzken erken kaçar |
| Polis | Kovalayan | Hırsızların peşinden koşmayı sever |
| Polis | Çıkış tutan | Çıkışları tutmaya daha yatkındır |
| Polis | Devriye | Kovalama ve çıkış tutma arasında dengelidir |
| Polis | Evrim polisi | Evrimle öğrendi: dağılır, devriye gezer, hedefini bırakmaz |

### Oyunun kuralları

- **Şehir:** 105 nokta ve 142 yoldan oluşan bir ağdır. Karakterler yolunu A\* ile bulur, maç sırasında köprüler kapanabilir.
- **Sınırlı bilgi:** Karakterler yalnızca belli bir uzaklığı görür ve duyar. Rakibin ne taşıdığını bilmezler, davranışından tahmin ederler. Polisler gördüklerini telsizle paylaşır.
- **Anahtarlar:** Soygundan nadiren şehrin öbür ucundaki bir kasanın anahtarı çıkar. Kasadan da banka ya da sanat galerisinin efsanevi anahtarı ("legendary key") çıkabilir.
- **Kombo satış:** Satıştan önce ne kadar çok soygun yapılırsa bonus o kadar büyür, kaybedilecek ganimet de.
- **Çatışma:** Silah menzili, pusu bonusu ve sayı üstünlüğü sonucu etkiler. Kaybedilen can bir sonraki çatışmaya taşınır.
- **Seviyeler ve eşyalar:** Güvene alınan parayla üç seviye silah, zırh ve araba alınır.

### İki taraflı evrim

Genetik algoritma, hırsızların ve polislerin kişilik değerlerini birbirine karşı oynatarak geliştirir. Bulunan en iyi sonuçlar oyunda `Evrimleşmiş` hırsız ve `Evrim polisi` olarak seçilebilir.

## Sonuçlar

**Koşullar:** her polis kadrosu 100 maç oynadı, seed 1-100, maç başına 30 simülasyon dakikası. Karşılarında hep aynı hırsızlar vardı: 3 Güvenli, 3 Agresif, 2 Pusucu. Para sütunları, hırsız başına güvene alınan paranın ortalaması ve %95 güven aralığıdır.

| Polis kadrosu | Güvenli | Agresif | Pusucu | Maç başına tutuklama |
| --- | --- | --- | --- | --- |
| 2 Kovalayan, 2 Çıkış tutan, 1 Devriye | 199 bin $ ± 10 bin | 121 bin $ ± 14 bin | 173 bin $ ± 18 bin | 68 |
| 3 Kovalayan, 2 Çıkış tutan | 189 bin $ ± 10 bin | 121 bin $ ± 11 bin | 174 bin $ ± 20 bin | 69 |
| 5 Kovalayan | 195 bin $ ± 10 bin | 110 bin $ ± 12 bin | 163 bin $ ± 19 bin | 69 |
| **5 Evrim polisi (varsayılan)** | 127 bin $ ± 8 bin | 63 bin $ ± 8 bin | 93 bin $ ± 14 bin | 98 |

- Elle yazılmış polis tiplerinin karışımı, hırsızların kazancını pek değiştirmiyor.
- Evrim polisleri, ilk satırdaki karışık kadroya göre hırsızların toplam kazancını yaklaşık %42 düşürüyor. Ucuz hedeflerin peşinden koşmak yerine dağılmayı, planına bağlı kalmayı ve devriye gezmeyi öğrendiler.
- **Oyun henüz dengede değil:** Agresif kişilik dört polis kadrosuna karşı da son sırada.

Aynı testi yeniden koşturmak için:

```powershell
.venv\Scripts\python.exe main_balance.py --sweep polis --runs 100
```

## Kurulum

Python 3.15 ile, Windows 11'de denendi. Başka sistemlerde denenmedi.

```powershell
git clone https://github.com/mertalbyrakk/CopsRobbersSim.git
cd CopsRobbersSim
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main_watch.py
```

Önce kadro ekranı açılır. Her kişilikten kaç karakter oynayacağını seçip **Başlat**'a bas. Bu ekranı atlamak için kadroyu komutla da verebilirsin:

```powershell
.venv\Scripts\python.exe main_watch.py --thieves Güvenli=2 Agresif=2 Pusucu=2 --police Kovalayan=3 --seed 7
```

Testleri çalıştırmak için:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Kontroller

| Tuş | Ne yapar |
| --- | --- |
| Sol tık | Karakter ya da mekan seç |
| Sürükle | Haritayı kaydır |
| Tekerlek | Yakınlaş / uzaklaş |
| Fareyi eşyanın üstüne getir | Eşyanın bilgi kutusunu aç |
| Boşluk | Duraklat / devam et |
| `+` / `-` | Hızı değiştir (0,25x - 8x) |
| Tab | Kartlarda hırsızlar / polisler |
| R | Görünümü sıfırla |
| L | Mekan isimlerini aç / kapat |
| G | Yol ağını göster / gizle |
| 1, 2, 3 | Tek bir köprüyü aç / kapat |
| B | Bütün köprüleri aç / kapat |
| F1 | Olay: köprü kapanır |
| F2 | Olay: polis vardiya değişimi |
| F3 | Olay: efsanevi anahtar düşer |
| F11 | Tam ekran / pencere |
| Esc | Seçimi kaldır, seçim yoksa çık |

## Çizimsiz mod

Simülasyon pencere açmadan da çalışır. Aynı seed aynı maçı verir.

| Komut | Ne yapar |
| --- | --- |
| `main_headless.py --seconds 600 --seed 42` | Tek maç oynatır, sonucu yazar |
| `main_headless.py --runs 20` | 20 maçın ortalamasını verir |
| `main_balance.py --sweep polis --runs 100` | Kadroları paralel dener; `reports/` içine tablo ve HTML rapor yazar |
| `main_evolve.py --generations 20` | Hırsızları ve polisleri birlikte evrimleştirir |

Komutların başına `.venv\Scripts\python.exe` ekle:

```powershell
.venv\Scripts\python.exe main_headless.py --seconds 600 --seed 42
```

## Proje yapısı

```text
main_watch.py      pencereli izleme modu
main_headless.py   çizimsiz maç
main_balance.py    denge testi
main_evolve.py     iki taraflı evrim
sim/               simülasyon: dünya, yol bulma, yapay zeka, çatışma, ekonomi, olaylar
render/            çizim ve arayüz, kuralları değiştirmez
config/            oyundaki bütün ayarlar (JSON)
data/              şehrin yol ağı
assets/            harita zemini, karakter ve eşya ikonları
tools/             yol ağı denetimi ve HTML rapor
tests/             pytest testleri
docs/tasarim.md    tasarım dokümanı
```

- **Simülasyon çizimden ayrıdır.** İzleme modu da çizimsiz modlar da aynı kodu çalıştırır. `sim/` klasörünün pygame kullanmadığını bir test denetler.
- **Kararı yapay zeka verir, kuralı dünya uygular.** Hırsız ve polis yalnızca ne yapacağını seçer. Hareket, soygun ve çatışma kuralları ortaktır.

Kuralların ve sayıların tamamı: [docs/tasarim.md](docs/tasarim.md)

## İlham

ROB RUN oyunundan ilham alındı. Bu depoda o oyunun hiçbir görseli, logosu ya da dosyası yok; harita, çizimler ve ikonlar özgündür. Proje bağımsızdır, oyunla ya da geliştiricileriyle bağlantısı yoktur.

## Lisans

[MIT](LICENSE) © 2026 Mert Albayrak
