# Devam notu (yeni sohbet için)

Polis-hırsız kişilik simülasyonu üzerinde çalışıyoruz. Kurallar `docs/tasarim.md`'de, yol ağı `data/city_graph.json`'da. Önce bu dosyayı, sonra tasarım dokümanını oku. Ardından `git status` ve `.venv\Scripts\python -m pytest -q` ile mevcut durumu kontrol et; son durumda 141 test geçiyordu. Her aşamada ne yaptığını Türkçe ve kısaca açıkla, bir aşama bitince onayımı bekle.

## Ortam
- Windows, Python 3.15, pygame-ce 2.5.8 (kodda `import pygame`), venv: `.venv`, bağımlılıklar `requirements.txt`'de.
- Ekranım 1920x1200, Windows ölçeklendirmesi %125. İzleme modu DPI farkında açılıyor ve pencereyi büyütüyor; F11 tam ekran.

## Mimari kuralları
- `sim/` simülasyon çekirdeği pygame import ETMEZ (bunu bir test kontrol ediyor). Çizimsiz ve deterministik çalışır: aynı seed = aynı maç. Sabit adım: `World.tick(dt)`.
- `render/` sadece World'ü okur ve çizer.
- Bütün sayılar `config/*.json`'da: `sim`, `render`, `venues`, `rules`, `personalities`, `ai_thief`, `ai_police`, `combat`, `economy`, `events`, `balance` (denge testi taramaları), `evolve` (evrim).
- Karar verme kontrolcülerde (`on_idle`, `on_tick`, `on_arrive`), kurallar dünyada. Kontrolcüler: `sim/ai_thief.py` (fayda tabanlı), `sim/ai_police.py`; test için `sim/controllers.py`.

## Dosyalar
- `sim/`: `graph` (+`graph_check`), `pathfinding` (A*, `DistanceCache`), `agent`, `world`, `rules`, `robbery`, `inventory`, `senses`, `combat`, `economy`, `events`, `personality`, `fmt`, `balance` (paralel koşu, kadrolar), `balance_stats` (güven aralıkları), `evolve` (iki taraflı evrim)
- `render/`: `camera`, `map_view`, `agents_view` (ikonlar), `hud` (üst bar, yan panel, kart şeridi), `panel` (karakter paneli ve bilgi kutuları), `labels`, `ui`, `setup` (maç öncesi kadro ekranı)
- `main_watch.py` (izleme modu), `main_headless.py` (çizimsiz tek maç; `--runs N --seconds S` ile varsayılan kadronun ortalamaları), `main_balance.py` (denge testi: tablo, CSV, HTML rapor)
- `main_evolve.py`: hırsız ve polis evrimi (`--fixed-police`: sadece hırsız); `reports/evrim_*/evrim.json` yazar, oyunun ayarlarını değiştirmez.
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
- Kadro ekranı: `main_watch.py` açılınca her kişilikten kaç kişi oynayacağı seçilir (en fazla 8 hırsız, 5 polis: `render.json` → `setup`). Üst bardaki "Kadro" butonu geri döner; süren maça dönülebilir. Buradan başlatılan her maçın seed'i rastgeledir ve pencere başlığında yazar (`--seed` verilirse o kullanılır). `--thieves`, `--police`, `--warmup`, `--select` verilirse ekran atlanır.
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

## Hırsız evrimi (ilk koşu: 40 birey, 20 nesil, nesil başına 140 maç, polisler sabit; 14 dk)
- 8 değer öğreniliyor: 4 kişilik + `commitment` (plana bağlılık), `flee_threshold`, `min_win`, `fear_floor`. Bir kişiliğin satırında davranış değeri yoksa `ai_thief.json`'daki ortak değer geçerli.
- Koşudan önce bir hata düzeltildi: hırsızlar çatışma kuralının hemen iptal ettiği uzaklıktan saldırıyordu (maçta ~41 kez). Yukarıdaki eski ölçümler bu düzeltmeden önce alındı; kişiliklerin kazancı belirgin değişmedi.
- Kazanan, `personalities.json`'da `Evrimleşmiş` olarak duruyor; varsayılan kadroda yok.

Hiç görülmemiş 100 maç (seed 5001-5100, 30 dk), kişi başına:

| Kadro | Hırsız | Güvene alınan (bin $) | Fikir değiştirme | Yarıda kalan | Satış |
|---|---|---|---|---|---|
| 2/2/2 + 2 Evrimleşmiş | Evrimleşmiş | 338 ± 15 | 39 | 16 | 18,7 |
| | Güvenli | 172 ± 11 | 67 | 22 | 8,5 |
| | Pusucu | 129 ± 15 | 59 | 17 | 3,8 |
| | Agresif | 85 ± 12 | 54 | 25 | 1,9 |
| 8 Evrimleşmiş | Evrimleşmiş | 247 ± 5 | 41 | 21 | 15,1 |

Kesin ders: yüksek `fear_floor` (ilk beş finalistte 0,87-1,00). `commitment` ve `flee_threshold` finalistler arasında çok farklı. Kazanç 9. nesilden sonra artmadı. Tek tohumla koşuldu.

## Güce göre korku (`ai_thief.json` → `value.power_trust` = 3, kalıcı)
Mert izlerken fark etti: level 3 silahlı hırsız 15 bin $ ile çıkışa kaçıyordu. Ölçüm: polislerden 1,5-2 kat güçlü Evrimleşmiş, taşırken dakikada 1,05 yerine 0,18 kez kaybediyor ama korkusu aynıydı. Artık dolu cep korkusu, kayıp riski ve kaçma isteği (güç oranı)^3'e bölünüyor; can da güce giriyor. Satışa giderken cep: zayıfken 14 bin $ (değişmedi), 1,5-2 katta 17 → 28 bin $, 2 kattan fazlada 19 → 49 bin $. Aynı 80 maçta dört kişilik de daha çok kazandı (+19 ile +35 bin $). Bu değişiklikten önceki denge tabloları eski ayarla ölçüldü.

## İki taraflı evrim (20 nesil x 140 maç, seed 1, 11 dk)
Polis bireyi bütün takımdır (5 polis aynı değerler), puanı takımın tutuklama geliridir. Kazanan takım `personalities.json`'da `Evrim polisi`; **varsayılan polis kadrosu 5 Evrim polisi** (Mert onayladı).

Görülmemiş 70'er maç (seed 8001-8070, 30 dk), eldeki polis kadrosu → 5 Evrim polisi:

| Hırsızlar | Tutuklama | Polis geliri (bin $) | Hırsızların toplamı (bin $) |
|---|---|---|---|
| 2/2/2 + 2 Evrimleşmiş | 58 → 80 | 337 → 448 | 1.641 → 1.168 |
| 8 yeni evrimleşmiş | 49 → 62 | 212 → 265 | 2.358 → 2.152 |

- Ne öğrendiler: yığılmamak (`crowd_penalty` 3,0, üst sınırda), plandan dönmemek (`commitment` 1,97), ucuz hedefi kovalamak yerine devriye gezmek. 120 birim içinde başka polis olma oranı %62 → %43; devriye süresi %0 → %15. Bedeli: daha çok yeniliyorlar (maçta 7 → 22).
- Varsayılan hırsız kadrosuyla (3/3/2) eski → yeni varsayılan polis, 80 maç (seed 9201-9280): Güvenli 192 → 126, Agresif 110 → 64, Pusucu 181 → 106 bin $; level 2'ye ulaşan Güvenli %85 → %56; banka denemesi 53 → 9. Bu nottaki daha eski tablolar eski polis kadrosuyla ölçüldü.
- Bu koşunun hırsızı önceki `Evrimleşmiş`ten ölçülebilir şekilde iyi değil (+14 ± 30 ve +29 ± 34 bin $) ve biraz daha çok fikir değiştiriyor; o yüzden eklenmedi. Genleri `reports/evrim_2/evrim.json`'da. Evrim `power_trust`'ı 3 civarında bıraktı.

## Sıradaki: sayıları birlikte ayarlamak
- Öğrenmiş polislere karşı varsayılan hırsızlar (3/3/2) hâlâ öğrenmemiş. Karar bekleyen: `Evrimleşmiş` hırsız da varsayılan kadroya girsin mi?
- Banka/galeri yine çok az denenen iş oldu (hırsızlar güçlenemiyor); aşağıdaki galeri maddesiyle birlikte bakılmalı.
- Karar bekleyen: test süresi 30 dakikaya mı çıksın, fiyatlar/ganimet mi değişsin? (Ölçüm, 10 dakikada ekonominin neredeyse hiç devreye girmediğini gösteriyor.)
- Galeri başarısı hâlâ düşük (%14): karakolun dibinde, iyileşmeye dönen polisler de ateş ediyor.
- `fear_floor` eldeki üç kişilikte hâlâ 0; evrim yüksek değeri doğruladı.
- Her değişiklikten sonra `main_balance.py` ile aynı seed'lerde karşılaştırmak.

## Çalıştırma
```
.venv\Scripts\python main_watch.py --warmup 300 [--select Pusucu-1]
.venv\Scripts\python main_watch.py --thieves Evrimleşmiş=2 Güvenli=2 Agresif=2 Pusucu=2 --police "Evrim polisi=5"
.venv\Scripts\python main_evolve.py [--generations 20] [--seed 1]
.venv\Scripts\python main_headless.py --runs 30 [--seconds 1800]
.venv\Scripts\python main_balance.py [--sweep agresif guvenli pusucu polis | hepsi] [--runs 100] [--no-events]
.venv\Scripts\python -m pytest -q
```
