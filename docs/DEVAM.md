# Devam notu (yeni sohbet için)

Polis-hırsız kişilik simülasyonu üzerinde çalışıyoruz. Kurallar `docs/tasarim.md`'de, yol ağı `data/city_graph.json`'da. Önce bu dosyayı, sonra tasarım dokümanını oku. Ardından `git status` ve `.venv\Scripts\python -m pytest -q` ile mevcut durumu kontrol et; son durumda 104 test geçiyordu. Her aşamada ne yaptığını Türkçe ve kısaca açıkla, bir aşama bitince onayımı bekle.

## Ortam
- Windows, Python 3.15, pygame-ce 2.5.8 (kodda `import pygame`), venv: `.venv`, bağımlılıklar `requirements.txt`'de.
- Ekranım 1920x1200, Windows ölçeklendirmesi %125. İzleme modu DPI farkında açılıyor ve pencereyi büyütüyor; F11 tam ekran.

## Mimari kuralları
- `sim/` simülasyon çekirdeği pygame import ETMEZ (bunu bir test kontrol ediyor). Çizimsiz ve deterministik çalışır: aynı seed = aynı maç. Sabit adım: `World.tick(dt)`.
- `render/` sadece World'ü okur ve çizer.
- Bütün sayılar `config/*.json`'da: `sim`, `render`, `venues`, `rules`, `personalities`, `ai_thief`, `ai_police`, `combat`, `economy`, `events`.
- Karar verme kontrolcülerde (`on_idle`, `on_tick`, `on_arrive`), kurallar dünyada. Kontrolcüler: `sim/ai_thief.py` (fayda tabanlı), `sim/ai_police.py`; test için `sim/controllers.py`.

## Dosyalar
- `sim/`: `graph` (+`graph_check`), `pathfinding` (A*, `DistanceCache`), `agent`, `world`, `rules`, `robbery`, `inventory`, `senses`, `combat`, `economy`, `events`, `personality`, `fmt`
- `render/`: `camera`, `map_view`, `agents_view` (ikonlar), `hud` (üst bar, yan panel, kart şeridi), `panel` (karakter paneli ve bilgi kutuları), `labels`, `ui`
- `main_watch.py` (izleme modu), `main_headless.py` (çizimsiz; `--runs N --seconds S` ile kişilik ortalamaları ve %95 güven aralığı)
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

## Açık bulgular (denge)
- 30 maçta hiç banka/galeri soygunu olmadı.
- 10 dakikalık maçlarda neredeyse kimse level 2'ye ulaşamıyor; ekonominin etkisi ancak 30 dakikada görünüyor.
- Şiddet ekonomiyi bastırıyor: yarıda kalan soygunlar tamamlananlardan fazla, çıkış sayısı az.
- 10 dakikada Güvenli kazanıyor, 30 dakikada Güvenli ile Pusucu başa baş, Agresif her iki sürede de son. Taş-kağıt-makas ilişkisi henüz yok.
- Çıkış tutan polisler en verimli polisler.
- ATM ve para nakil aracı eventleri yapılmadı; haritada ATM konumu ve rota verisi yok.

## Sıradaki: 8. aşama, denge testi
- Çizimsiz, paralel koşu (multiprocessing). Aynı kadro N seed ile oynatılır; eventler ve başlangıçlar her kadroda aynı seed setiyle üretilir.
- Ölçütler %95 güven aralığıyla:
  - Kişilik başına güvene alınan para.
  - Ölüm, tutuklanma ve öldürme sayısı.
  - Banka/galeri soygun denemesi ve başarı oranı.
  - Ulaşılan level ve ilk level atlama süresi.
  - Polis türü başına tutuklama ve kazanç.
- Kadro taraması (ör. 1-6 Agresif) için tablo ve grafik.
- Sonra sayıları birlikte ayarlayacağız; ardından evrim aşaması gelecek.
- Karar vermem gereken açık soru: 10 dakikalık test süresi uzatılsın mı, yoksa fiyatlar/ganimet mi değişsin?

## Çalıştırma
```
.venv\Scripts\python main_watch.py --warmup 300 [--select Pusucu-1]
.venv\Scripts\python main_headless.py --runs 30 [--seconds 1800]
.venv\Scripts\python -m pytest -q
```
