# Devam notu (yeni sohbet için)

Polis-hırsız kişilik simülasyonu üzerinde çalışıyoruz. Kurallar `docs/tasarim.md`'de, yol ağı `data/city_graph.json`'da. Önce bu dosyayı, sonra tasarım dokümanını oku. Ardından `git status` ve `.venv\Scripts\python -m pytest -q` ile mevcut durumu kontrol et; son durumda 123 test geçiyordu. Her aşamada ne yaptığını Türkçe ve kısaca açıkla, bir aşama bitince onayımı bekle.

## Ortam
- Windows, Python 3.15, pygame-ce 2.5.8 (kodda `import pygame`), venv: `.venv`, bağımlılıklar `requirements.txt`'de.
- Ekranım 1920x1200, Windows ölçeklendirmesi %125. İzleme modu DPI farkında açılıyor ve pencereyi büyütüyor; F11 tam ekran.

## Mimari kuralları
- `sim/` simülasyon çekirdeği pygame import ETMEZ (bunu bir test kontrol ediyor). Çizimsiz ve deterministik çalışır: aynı seed = aynı maç. Sabit adım: `World.tick(dt)`.
- `render/` sadece World'ü okur ve çizer.
- Bütün sayılar `config/*.json`'da: `sim`, `render`, `venues`, `rules`, `personalities`, `ai_thief`, `ai_police`, `combat`, `economy`, `events`, `balance` (denge testi taramaları).
- Karar verme kontrolcülerde (`on_idle`, `on_tick`, `on_arrive`), kurallar dünyada. Kontrolcüler: `sim/ai_thief.py` (fayda tabanlı), `sim/ai_police.py`; test için `sim/controllers.py`.

## Dosyalar
- `sim/`: `graph` (+`graph_check`), `pathfinding` (A*, `DistanceCache`), `agent`, `world`, `rules`, `robbery`, `inventory`, `senses`, `combat`, `economy`, `events`, `personality`, `fmt`, `balance` (paralel koşu, kadrolar), `balance_stats` (güven aralıkları)
- `render/`: `camera`, `map_view`, `agents_view` (ikonlar), `hud` (üst bar, yan panel, kart şeridi), `panel` (karakter paneli ve bilgi kutuları), `labels`, `ui`
- `main_watch.py` (izleme modu), `main_headless.py` (çizimsiz tek maç; `--runs N --seconds S` ile varsayılan kadronun ortalamaları), `main_balance.py` (denge testi: tablo, CSV, HTML rapor)
- `tools/balance_html.py`: rapor sayfası. `reports/` git'e girmez.
- `tools/validate_graph.py`: graf dosyası onarıldı, orijinali `data/city_graph.orig.json`
- `tests/`: `conftest.py` testlerde rastgele test ekipmanını kapatıyor
- Görseller: `assets/map_bg.png`, `assets/icons/` (karakterler), `assets/items/` (silah, zırh, araba 1-3)

## Biten aşamalar
1. **Harita ve hareket:** A*, kenar çizgileri boyunca hareket, köprü kapatma.
2. **Soygun, anahtar ve satış:** Rare/legendary key, kasa, kombo, bekleme süreleri (başkası için 20 sn, aynı hırsız için 90 sn), çıkış.
3. **Hırsız yapay zekası:** Fayda tabanlı (Güvenli/Agresif/Pusucu); görme 150, duyma 300; polisten kaçış.
4. **Polis yapay zekası ve çatışma:** Telsiz; kovalama, çıkış tutma, alarm, köprüde önünü kesme. Çatışmada saniyede 25 hasar güç oranına göre paylaşılır, menzil kuralı geçerli. Tutuklanınca ganimetin yarısı polise geçer, 15 sn hapis.
5. **Hırsız ↔ hırsız:** Saldırı, pusu (gizlenme: 45 birim içinden görülür, ilk 3 sn %50 güç bonusu), ölüm (ganimet, anahtar, silah ve zırh öldürene geçer). Kayıp riski tecrübeden öğreniliyor.
6. **Ekonomi:** Çıkışta kişiliğe göre level/ekipman alışverişi, kendi levelinden yüksek ekipman alınamaz. Polis toplam kazançla level atlar (100k / 250k).
7. **İzleme ekranı:** Butonlar, kart şeridi, yan panel (karakter, sıralama, polisler, rekorlar, eventler, günlük). Üç event var: köprü kapandı, vardiya değişimi, legendary key düştü. Rastgele eventler seed'li ve varsayılan olarak kapalı.
8. **Denge testi:** Kadrolar aynı seed'lerle paralel oynatılır (eventler açık). Tek 30 dakikalık koşudan 10, 20 ve 30. dakika ölçümü alınır. Güven aralığında örnek birimi maçtır, karakter değil. Event takvimi maçın gidişatından bağımsızdır.

**Sonradan eklenenler:**
- Karakter ikonları ve halka renginde rota.
- Eşya ikonları; boş slot soluk görünür.
- 1920x1200 düzeni.
- Hız rastgeleliği kaldırıldı: hız sadece araba seviyesi ve tarafa bağlı (`sim.json` → `movement.car_speed`; 1,00 = 80 birim/sn).
- Canlı karakter paneli: son 5 olay ve eşya bilgi kutuları.

## Benim onayladığım ya da senin seçtiğin varsayımlar (hepsi config'te)
- Kasa ve banka/galeri ganimeti nakit olarak gelir, küçük mekanların ganimeti eşyadır.
- Kasa için önce o mekanı soymak gerekmez.
- Banka/galeri soygunu komboya sayılır, kasa sayılmaz.
- Satış 2 sn sürer.
- Çıkışta satılmamış eşya ve anahtarlar hırsızda kalır.
- Polis yenilirse 10 sn karakolda kalır.
- Karakterler karşı tarafın gücünü ve canını görebilir, ganimeti göremez.
- Öldüren hırsız "hırsız olarak bilinir" hale gelir.
- Banka/galeri soygununa toplam en fazla 1 polis gider; hırsız yakında polis yokken ve yeterince güçlüyken başlar.
- Test ekipmanı (`sim.json` → `test_equipment.random`) kapalı.

## Denge bulguları (banka/galeri ayarından önceki ilk koşu: 8 kadro x 100 maç x 30 dk, seed 1-100)
- **Banka/galeri fiilen imkansız:** Bankada 398 denemede 0, galeride 2.809 denemede 1 başarı. 28 maçlık ayrı bir incelemede 121 denemenin 112'si "polis göründü" diye, 9'u saldırı yüzünden bırakıldı; ortanca dayanma galeride 5 sn (gereken 40), bankada 7 sn (gereken 70).
- **Agresif her kadroda ve her sürede son.** 1-6 Agresif taramasında da değişmiyor. Varsayılan kadroda 30. dakikada Güvenli'den 74.000 $ (± 13.000) geride; en çok ölen ve tutuklanan o.
- **Güvenli ile Pusucu 30. dakikada çoğu kadroda ayırt edilemiyor.** Taş-kağıt-makas ilişkisi yok.
- **Level:** Varsayılan kadroda level 2'ye ulaşanlar 10. dakikada %1-6; 30. dakikada Güvenli %83, Pusucu %52, Agresif %35.
- **Polis kadrosu hırsız gelirini ölçülebilir şekilde değiştirmiyor** (varsayılan, 3 Kovalayan + 2 Çıkış tutan, 5 Kovalayan). "Çıkış tutan en verimli polis" gözlemi doğrulanmadı: Kovalayan'dan farkı 0,9 ± 1,1 tutuklama.
- Agresif sayısı arttıkça herkes daha az kazanıyor, polis daha çok tutukluyor.
- ATM ve para nakil aracı eventleri yapılmadı; haritada ATM konumu ve rota verisi yok.

## Banka/galeri denemeleri (varsayılan kadro, 30 dk)
Neden soyulamıyordu: hırsız yakında polis varken başlıyor, level 1'ken (güç 10'a karşı 14) tek polise bile kaybediyor ve yaralanan polisin yerine hemen yenisi geliyor. Kaçma eşiği ve soygun süresi tek başına etkisiz.

**Kalıcı olan: 1 polis + bekle + güçlen, galeri 30 sn** (Mert onayladı). Ayarlar (null = kural yok):
- `ai_police.json` → `alarm.max_responders`: bir soyguna toplam en fazla kaç polis gider (en etkili ayar).
- `ai_thief.json` → `legendary.clear_dist` ("bekle"): bu kadar yakında polis varken başlamaz.
- `ai_thief.json` → `legendary.min_strength` ("güçlen"): kendi gücü / polis ortalaması bundan azsa başlamaz.
- `ai_thief.json` → `abort.legendary_threshold`: büyük soygunda ayrı kaçma eşiği (etkisi görülmedi).

Doğrulama (seed 101-200, galeri 30 sn, banka 70 sn; bekle = 150, güçlen = 1,0), başarılı/deneme:

| Ayar | Banka | Galeri |
|---|---|---|
| eski hali (galeri 40 sn) | 0/63 | 0/358 |
| 1 polis | 6/21 (%29) | 6/384 (%2) |
| 1 polis + bekle | 10/51 (%20) | 12/240 (%5) |
| 1 polis + güçlen | 7/10 (%70) | 18/175 (%10) |
| **1 polis + bekle + güçlen (şimdiki)** | 12/18 (%67) | 16/117 (%14) |
| 2 polis + bekle + güçlen | 3/20 (%15) | 2/114 (%2) |

Kişiliklerin sıralaması hiçbirinde değişmedi. Tekrar: `main_balance.py --sweep banka --first-seed 101`. Yeni deneme eklemek için `config/balance.json` → `variants`.

## Agresif incelemesi (banka ayarından sonra, varsayılan kadro, 30 dk)
Neden geride: saldırı kârlı (56 maçta 1.539 öldürme, 211 ölüm) ve en çok ganimeti o topluyor (kişi başına 364 bin $), ama 263 bin $'ını ölüm ve tutuklanmayla kaybediyor. Maç başına 2,7 satış yapıyor, Güvenli 9. Risk toleransı 0,8 olunca cepteki parayı güvendeki kadar değerli sayıyor.

Yeni ayar `ai_thief.json` → `value.fear_floor` **kapalı** (0,0). Doğrulama (seed 101-200), kişi başına güvene alınan (bin $):

| Taban | Güvenli | Agresif | Pusucu |
|---|---|---|---|
| 0 (şimdiki) | 182 ± 8 | 104 ± 11 | 175 ± 21 |
| 0,15 | 174 ± 10 | 174 ± 14 | 137 ± 18 |
| 0,2 | 172 ± 9 | 188 ± 13 | 140 ± 16 |
| 0,25 | 172 ± 8 | 183 ± 12 | 135 ± 16 |

Taban 0,2 ile 1-6 Agresif taraması (seed 201-260): tek başınayken Agresif açık ara kazanıyor (301'e 210), 2-6 kişiyken Güvenli ile başa baş. Pusucu geriye düşüyor. Daha az saldırtmak (kazanma eşiği %55, saldırı mesafesi 200) Agresif'e yaramadı.

## Sıradaki: sayıları birlikte ayarlamak
- Karar bekleyen: test süresi 30 dakikaya mı çıksın, fiyatlar/ganimet mi değişsin? (Ölçüm, 10 dakikada ekonominin neredeyse hiç devreye girmediğini gösteriyor.)
- Galeri başarısı hâlâ düşük (%14): karakolun dibinde, iyileşmeye dönen polisler de ateş ediyor.
- Karar bekleyen: `fear_floor` 0,2 kalıcı olsun mu? Olursa sıradaki sorun Pusucu.
- Her değişiklikten sonra `main_balance.py` ile aynı seed'lerde karşılaştırmak; ardından evrim aşaması.

## Çalıştırma
```
.venv\Scripts\python main_watch.py --warmup 300 [--select Pusucu-1]
.venv\Scripts\python main_headless.py --runs 30 [--seconds 1800]
.venv\Scripts\python main_balance.py [--sweep agresif guvenli pusucu polis | hepsi] [--runs 100] [--no-events]
.venv\Scripts\python -m pytest -q
```
