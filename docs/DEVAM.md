# Devam notu (yeni sohbet için)

Polis-hırsız kişilik simülasyonu üzerinde çalışıyoruz. Kurallar `docs/tasarim.md`'de, yol ağı `data/city_graph.json`'da. Önce bu dosyayı, sonra tasarım dokümanını oku. Ardından `git status` ve `.venv\Scripts\python -m pytest -q` ile mevcut durumu kontrol et; son durumda 116 test geçiyordu. Her aşamada ne yaptığını Türkçe ve kısaca açıkla, bir aşama bitince onayımı bekle.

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
- Test ekipmanı (`sim.json` → `test_equipment.random`) kapalı.

## Denge bulguları (ilk koşu: 8 kadro x 100 maç x 30 dk, seed 1-100)
- **Banka/galeri fiilen imkansız:** Bankada 398 denemede 0, galeride 2.809 denemede 1 başarı. 28 maçlık ayrı bir incelemede 121 denemenin 112'si "polis göründü" diye, 9'u saldırı yüzünden bırakıldı; ortanca dayanma galeride 5 sn (gereken 40), bankada 7 sn (gereken 70).
- **Agresif her kadroda ve her sürede son.** 1-6 Agresif taramasında da değişmiyor. Varsayılan kadroda 30. dakikada Güvenli'den 74.000 $ (± 13.000) geride; en çok ölen ve tutuklanan o.
- **Güvenli ile Pusucu 30. dakikada çoğu kadroda ayırt edilemiyor.** Taş-kağıt-makas ilişkisi yok.
- **Level:** Varsayılan kadroda level 2'ye ulaşanlar 10. dakikada %1-6; 30. dakikada Güvenli %83, Pusucu %52, Agresif %35.
- **Polis kadrosu hırsız gelirini ölçülebilir şekilde değiştirmiyor** (varsayılan, 3 Kovalayan + 2 Çıkış tutan, 5 Kovalayan). "Çıkış tutan en verimli polis" gözlemi doğrulanmadı: Kovalayan'dan farkı 0,9 ± 1,1 tutuklama.
- Agresif sayısı arttıkça herkes daha az kazanıyor, polis daha çok tutukluyor.
- ATM ve para nakil aracı eventleri yapılmadı; haritada ATM konumu ve rota verisi yok.

## Sıradaki: sayıları birlikte ayarlamak
- Karar bekleyen: test süresi 30 dakikaya mı çıksın, fiyatlar/ganimet mi değişsin? (Ölçüm, 10 dakikada ekonominin neredeyse hiç devreye girmediğini gösteriyor.)
- Karar bekleyen: banka/galeri nasıl mümkün hale gelsin (polis alarmı, soygun süresi ya da hırsızın kaçma eşiği)?
- Agresif'in neden geride kaldığını incelemek.
- Her değişiklikten sonra `main_balance.py` ile aynı seed'lerde karşılaştırmak; ardından evrim aşaması.

## Çalıştırma
```
.venv\Scripts\python main_watch.py --warmup 300 [--select Pusucu-1]
.venv\Scripts\python main_headless.py --runs 30 [--seconds 1800]
.venv\Scripts\python main_balance.py [--sweep agresif guvenli pusucu polis | hepsi] [--runs 100] [--no-events]
.venv\Scripts\python -m pytest -q
```
