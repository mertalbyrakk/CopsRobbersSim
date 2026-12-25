# Polis-Hırsız Kişilik Simülasyonu — Tasarım Dokümanı

21 Aralık 2026 · Mert Albayrak

## Genel bakış

Simülasyon, farklı kişiliklerdeki 8 hırsız ile 5 polisin aynı şehirde birbirine karşı nasıl sonuç aldığını ölçer. Asıl soru şu: hangi strateji neyi yener ve oyun dengede mi?

- **İlham:** ROB RUN. Harita ve kurallar ona benzetilir ama görsel tasarım tamamen özgündür: koyu zemin, holografik turkuaz tonlar, 2D kuşbakışı çizim.
- **İzleme modu (süresiz):** Simülasyon canlı izlenir. Sağda sıralama listesi ve rekorlar (“level 3’e ilk ulaşan” gibi) görünür, eventler elle tetiklenebilir.
- **Denge testi modu (10 dakika):** Çizimsiz ve hızlı. Aynı kadro farklı seedlerle yüzlerce kez oynatılır, sonuçlar güven aralıklı tablo olur.
- **Yaklaşım:** Önce kural tabanlı (fayda tabanlı) kişilikler. Öğrenme (evrim) sonraki aşamada eklenir; evrim kişilik değerlerini ve davranış değerlerini değiştirir (hırsızda plana bağlılık, kaçma eşiği, saldırı için en az kazanma ihtimali, korku tabanı, gücüne güvenme; poliste plana bağlılık, devriye isteği, yığılmama). Polislerden güçlü ve sağlıklı hırsız cebindeki paradan daha az korkar.

Bu dokümandaki bütün sayılar **başlangıç taslağıdır**. Simülasyon çalıştırılarak ayarlanacak ve hepsi config dosyasından değiştirilebilir olacak.

## Oyun akışı

Ganimet üç aşamalı bir yolculuk yapar: soygun, satış noktasında paraya çevirme ve haritadan çıkış. Her aşamada taşınan şey çalınabilir.

```mermaid
flowchart LR
    A[Soygun] --> B[Satış] --> C[Haritadan çıkış] --> D[Para güvende]
    A & B & C -. polise yakalanırsa .-> E[Tutuklanma]
    A & B & C -. rakip hırsıza yenilirse .-> F[Ölüm]
```

Polise yakalanan 15 saniye hapis yatar, rakip hırsıza ölen silahını ve zırhını kaybeder; ikisi de sonra yeniden doğar. Haritadan çıkan, alışveriş yapıp 3–4 saniye sonra rastgele bir yerde sivil olarak döner.

## Harita

Şehir üç adadan oluşur; sol adadan sağ adaya geçmenin iki yolu vardır: üst köprü ya da orta adanın içinden geçen alt otoyol. Haritadan çıkmak için alt otoyolun iki ucundan birine gitmek gerekir.

![Şehir: üç ada, üst köprü, alt otoyol ve iki uçtaki çıkışlar](media/overview.png)

- **Darboğazlar:** Üst köprü ve orta ada. Polisler buraları sürekli tutmaz; sadece kovalamada kaçan hırsızın önünü kesmek için kullanır. Asıl tutulan yerler iki çıkıştır.
- **Orta ada:** Sadece karakol ve sanat galerisi var. Otoyoldan geçen herkes karakolun dibinden geçer, bu yüzden hırsızların üst köprüyü tercih etmesi beklenir.
- **Çıkışlar:** Haritanın iki zıt ucunda. Bu yüzden hırsız bazen şehri boydan boya geçmek zorunda kalır.
- **Sadeleştirme:** ROB RUN’daki 5 villa 3 villa olarak modellenir. Bu şema sadeleştirilmiştir; kesin yerleşim ve yol bağlantıları `data/city_graph.json` dosyasındadır (105 nokta, 142 yol parçası, 3 köprü, 2 çıkış).

**Mekan girişleri**

Mekanlar yolun dışındadır ve yola kısa giriş yollarıyla bağlanır. Çok girişli mekandan kaçmak kolaydır; tek girişli mekan, polis kapıyı tutarsa tuzağa döner.

| Mekan | Giriş | Bağlı olduğu yollar |
| --- | --- | --- |
| Mücevherci | 4 | Kuzey, güney, doğu, batı |
| Satış 3 | 4 | Kuzey, güney, doğu, batı |
| Striptiz kulübü | 3 | Üst yol, sol yol, alt otoyol |
| Burgerci | 3 | Üst, sol, alt |
| Satış 4 | 3 | Üst, sağ, alt |
| Pansiyon | 2 | Doğudaki yol, alt otoyol |
| Eczane | 2 | Doğudaki yol, sol üst çapraz (dörtgen kavşak) |
| Benzinlik | 2 | Sol, sağ |
| Kuyumcu | 2 | Sol, sağ |
| Silahçı | 2 | Sağ, alt |
| Zırhçı | 2 | Alt, sağ |
| Otel | 1 | Dörtgen kavşağın üst ucu |
| Merkez bankası | 1 | Alt |
| Karakol | 1 | Otoyolun yanındaki dikey yol |
| Sanat galerisi | 1 | Alt otoyol |
| Villa 1, 2, 3 | 1 | En yakın yol |
| Satış 1, Satış 2, Kafe, Şarapçı | 1 | En yakın yol |

## Mekan değerleri

Uzun süren soygun daha çok ganimet verir; otel en uzun ve en kazançlı küçük mekandır. Değerler taslaktır, simülasyonla ayarlanacak.

| Mekan | Ada | Soygun süresi (sn) | Ganimet ($) | Rare key düşürme | Kasa süresi (sn) | Kasa parası ($) | Kasada legendary key |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Otel | Sol | 35 | 18.000 | %25 | 20 | 30.000 | %25 |
| Villa 1 | Sol | 25 | 12.000 | %20 | 20 | 22.000 | %20 |
| Villa 2 | Sol | 25 | 12.000 | %20 | 20 | 22.000 | %20 |
| Villa 3 | Sol | 25 | 12.000 | %20 | 20 | 22.000 | %20 |
| Mücevherci | Sol | 20 | 9.000 | %18 | 15 | 16.000 | %15 |
| Kuyumcu | Sağ | 20 | 9.000 | %18 | 15 | 16.000 | %15 |
| Silahçı | Sağ | 15 | 6.000 | %15 | 15 | 11.000 | %10 |
| Zırhçı | Sağ | 15 | 6.000 | %15 | 15 | 11.000 | %10 |
| Striptiz kulübü | Sol | 15 | 5.000 | %12 | 12 | 9.000 | %8 |
| Şarapçı | Sağ | 12 | 4.000 | %12 | 12 | 7.000 | %8 |
| Pansiyon | Sol | 12 | 4.000 | %12 | 12 | 7.000 | %8 |
| Eczane | Sol | 10 | 3.000 | %10 | 10 | 5.500 | %6 |
| Benzinlik | Sağ | 10 | 3.000 | %10 | 10 | 5.500 | %6 |
| Kafe | Sol | 8 | 2.000 | %10 | 10 | 4.000 | %5 |
| Burgerci | Sağ | 8 | 2.000 | %10 | 10 | 4.000 | %5 |
| Merkez bankası | Sağ | 70 | 120.000 | — | — | — | — |
| Sanat galerisi | Orta | 30 | 60.000 | — | — | — | — |

- Küçük mekanların ganimeti eşyadır; satış noktasında paraya çevrilir.
- Kasa, o mekana ait rare key ile açılır ve soygundan sonra ayrıca soyulur. Kombo sayacında ayrı bir soygun sayılmaz.
- Banka ve galeri legendary key ister, kasaları yoktur.

## Anahtar sistemi

Rare key her zaman başka bir mekana aittir, bu yüzden anahtarı bulan hırsız şehri geçmek zorunda kalır ve yolda hedef haline gelir.

1. **Rare key:** Her mekan, soygun bitince tablodaki ihtimalle bir rare key düşürür. Anahtar rastgele seçilen **başka bir** mekanın kasasına aittir (villayı soyan, şehrin öbür ucundaki eczanenin anahtarını bulabilir).
2. **Kasa:** Anahtarın ait olduğu mekana gidilip kasa açılır. Kasa her zaman ekstra para verir, tablodaki ihtimalle de legendary key düşürür.
3. **Legendary key:** Merkez bankasını veya sanat galerisini açar.

**Banka ve galeri kuralları**

- Soygun başladığı anda bütün harita (bütün hırsızlar ve polisler) haberdar olur.
- Alarmı herkes duyar ama bir soyguna toplam **en fazla 1 polis** gider; yaralanıp dönerse yerine yenisi gelmez. Diğer polisler şehirde kalır.
- Hırsız uygun anı bekler: 150 birim içinde polis gördüyse ya da gücü (canıyla orantılı) polislerin ortalama gücünün altındaysa soyguna başlamaz.
- Galeri bankadan hızlı soyulur (30 sn / 70 sn) ama ganimeti daha azdır (60.000 $ / 120.000 $).
- Galeri, orta adada karakolun tam karşısındadır: kısa sürer ama polis zaten kapıdadır. Banka sağ adanın kuzeyinde, üst köprüye yakındır.

**Anahtarı kaybetmek**

- Tutuklanan hırsızın bütün anahtarlarına el konur (oyundan çıkar).
- Öldürülen hırsızın anahtarlarını öldüren alır.
- Hırsızlar, başkasının anahtar taşıyıp taşımadığını göremez; sadece davranışlarından tahmin eder (bkz. Duyular).

## Kombo ve bekleme süreleri

Satmadan önce ne kadar çok soygun biriktirilirse satış o kadar değerli olur, ama taşınan ganimet büyüdükçe ölme riski de artar.

| Satıştan önceki soygun sayısı | Satış bonusu |
| --- | --- |
| 3 | +%10 |
| 6 | +%20 |
| 8 | +%30 |
| 11 | +%50 |

- Kombo, satışa kadar yapılan **soygun sayısını** sayar; aynı mekanı tekrar soymak da sayılır.
- Satış noktaları dört tanedir ve hepsi aynı fiyatı verir.
- Sayaç satışta sıfırlanır.

**Bekleme süreleri**

- Soyulan bir mekan, başka hırsızlar için **20 saniye** sonra yeniden soyulabilir.
- Aynı hırsız aynı mekanı **90 saniye** dolmadan tekrar soyamaz.
- İzlenecek risk: Birbirine yakın 3–4 mekanı sırayla döndürerek tek köşede kombo kasmak. Görülürse “azalan ganimet” veya “ısınan mekan” kuralı eklenecek (config’te kapalı hazır dursun).

## Ekonomi ve güçlenme

Sadece güvene alınan para işe yarar; level de ekipman da bu paradan satın alınır, bu yüzden her harcama yeniden risk almayı gerektirir.

- **Level atlamak bir satın almadır:** 100.000 $ birikince hırsız level 2’yi alabilir, para sıfırlanır. Hemen level mi atlayacağı, yoksa önce ekipman mı alacağı kişiliğine bağlı bir karardır.
- **Level 3 en üst leveldir.** Sonrasında para sadece birikir.
- **Alışveriş haritanın dışında** yapılır: hırsız çıkıştan çıkınca harcar.
- **Ekipman level sınırlıdır:** Hırsız kendi levelinden yüksek ekipman satın alamaz. Ama öldürdüğü birinin üst seviye silahını ve zırhını kullanabilir.
- **Araba kalıcıdır:** Ölünce gitmez. Hızı arabadan gelir.

**Hırsız fiyatları ($, taslak)**

| Level | Level fiyatı | Silah | Zırh | Araba |
| --- | --- | --- | --- | --- |
| 1 | — (başlangıç) | Temel, ücretsiz | Yok | Temel, ücretsiz |
| 2 | 100.000 | 25.000 | 15.000 | 30.000 |
| 3 | 250.000 | 60.000 | 40.000 | 80.000 |

**Polisler**

- Para harcamaz; tutukladığı hırsızın güvene alınmamış ganimetinin yarısı kadar **para** kazanır (10.000 $ ganimet = 5.000 $).
- Level 2: 100.000 $, level 3: 250.000 $ (taslak).
- Level atlayınca silahı, zırhı ve arabası otomatik olarak o levele yükselir.
- Bu kural kartopuna karşı doğal fren: en zengin hırsız polis için en değerli hedeftir.

## Hırsızlar

Her hırsız her şeyi yapabilir; kişilik sadece neyi ne kadar tercih ettiğini belirler. Karar mekanizması fayda tabanlı yapay zekadır (utility AI).

**Karar döngüsü:** Hırsız birkaç saniyede bir bütün seçeneklerine puan verir, en yüksek puanlıyı yapar.

- Mekan soymak (küçük mekan, kasa, banka/galeri)
- Ganimeti satmak ya da kombo için bir soygun daha yapmak
- Çıkışa gidip parayı güvene almak
- Başka bir hırsıza saldırmak
- Köprüde, çıkış yolunda ya da satış noktası çevresinde pusu kurmak
- Polisten kaçmak, soygunu yarıda bırakmak
- Level ya da ekipman almak (haritanın dışında)

Puan = beklenen kazanç, risk (yakındaki polis ve hırsızlar, duyulan sesler), mesafe ve kişilik değerlerinin birleşimi.

**Kişilik değerleri (0–1, taslak)**

| Kişilik | Risk toleransı | Saldırganlık | Sabır | Açgözlülük | Varsayılan kadro |
| --- | --- | --- | --- | --- | --- |
| Güvenli | 0,2 | 0,1 | 0,5 | 0,3 | 3 |
| Agresif | 0,8 | 0,9 | 0,2 | 0,8 | 3 |
| Pusucu | 0,5 | 0,6 | 0,9 | 0,5 | 2 |

- **Güvenli:** Az korunan yerleri soyar, erken satar, ses duyunca kaçar. Banka/galeri duyurusunda şehrin boşalan tarafına gider.
- **Agresif:** Kalabalığa ve büyük hedeflere gider. Yaklaşan sesi fırsat görür, gelen kişiyi öldürüp ganimetini almak ister.
- **Pusucu:** Bekler, çıkış yollarında ve soygun yerlerinin çevresinde dolu olduğunu tahmin ettiği hedefi avlar.
- Karma kişilikler (“biraz agresif, biraz pusucu”) değerlerle tanımlanabilir. Evrim aşamasında bu değerleri evrim ayarlar.

## Polisler

5 polis aynı fayda mantığıyla karar verir ve takım olarak çalışır: güçlü bir hırsızı tek polis durduramaz, ama biri kovalarken diğeri çıkışı tutarsa durdurabilir. Hırsızın parası ancak haritadan çıkınca güvene girdiği için en kesin durdurma noktası çıkışlardır.

**Seçenekler:** Alarma koşmak, hırsız kovalamak, çıkış tutmak, kovalamada köprüde önünü kesmek, devriye gezmek, karakolda beklemek.

**Kişilik değerleri (0–1, taslak)**

| Kişilik | Kovalama isteği | Çıkış tutma isteği | Risk toleransı | Varsayılan kadro | Eski kadro |
| --- | --- | --- | --- | --- | --- |
| Evrim polisi | 0,06 | 0,15 | 1,0 | 5 | – |
| Kovalayan | 0,9 | 0,2 | 0,7 | – | 2 |
| Çıkış tutan | 0,3 | 0,9 | 0,5 | – | 2 |
| Devriye | 0,5 | 0,5 | 0,5 | – | 1 |

Evrim polisi iki taraflı evrimden geldi; ayrıca yığılmamayı, plandan dönmemeyi ve devriye gezmeyi öğrendi.

- **Telsiz:** Polisler alarm ve hırsız konumu bilgisini birbirine iletir. Kovalanan hırsız köprüye yönelirse en yakın polis köprüye gidip önünü keser. Köprüler sadece bu anlık hamle için kullanılır, orada sürekli beklenmez.
- **Çıkış kampı riski:** Çıkışa gelen her hırsız doludur, bu yüzden çıkışta bekleyen polis çok verimli olabilir. Öte yandan iki çıkışı tutan 2 polis şehirdeki devriyeyi ve alarmlara yetişmeyi zayıflatır, güvenli hırsız da bundan faydalanır. Denge testinde “2 Çıkış tutan + 3 Kovalayan” ile “5 Kovalayan” gibi kadrolar karşılaştırılır. Çıkış kampı her şeyi yenerse kural eklenir: çıkışta aynı anda en fazla 1 polis bekleyebilir ya da bekleyen polisin kazancı azalır.
- **Hedef seçimi:** Kazanç ganimetle orantılı olduğu için polisler dolu olduğunu tahmin ettiği hırsızı (bankadan çıkan, aceleyle çıkışa koşan) önceliklendirir.
- **Karakol:** Orta adada, alt otoyolun kuzeyinde. Polisler buradan başlar ve tutuklananlar 15 saniye burada kalır.

## Duyular ve bilgi

Kimse başkasının ne kadar ganimet taşıdığını göremez; bazen 500 $ için ölüme atılınır, bazen legendary key’e konılır.

| Duyu | Mesafe (taslak) | Ne söyler |
| --- | --- | --- |
| Görme | 150 birim | Karşıdakinin polis, hırsız ya da sivil olduğunu |
| Duyma | 300 birim | Birinin yaklaştığını, kim olduğunu değil |

- **Sivil / hırsız durumu:** Herkes ilk soyguna kadar sivildir, sonra hırsız olur. Haritadan çıkıp yeniden doğan sivil olarak başlar.
- **Ses herkes için aynıdır.** Arabası iyi olanın sesi farklı değildir.
- **Çıkarım:** Ganimet görünmez ama davranıştan tahmin edilir. Bankadan, galeriden veya kasadan çıkan birini görmek ya da birinin aceleyle çıkışa koştuğunu görmek, o kişiyi “dolu” diye işaretler.
- **Kişilik farkı:** Agresif ve pusucu bu ipuçlarına çok dikkat eder, güvenli hırsız neredeyse hiç umursamaz.

## Çatışma

Çatışma silahla yapılır, temas gerekmez: iki taraf birbirinin silah menzilindeyken başlar. Anlık bir zar atışı değil, birkaç saniye sürer. Her saniye iki taraf güçlerinin oranı kadar hasar verir, canı biten kaybeder. Güçlü taraf genelde kazanır ama zayıf tarafın her zaman şansı vardır.

```math
P_A = \frac{G_A}{G_A + G_B}
```

G = level gücü + silah + zırh (+ bonuslar). P\_A, A’nın verdiği hasar payıdır: saniyede toplam 25 can hasar dağıtılır (taslak), A’nın verdiği 25 × P\_A olur.

**Güç değerleri (taslak)**

| Level | Level gücü | Silah | Zırh | Tam donanımlı hırsız | Polis | Araba hızı (hırsız / polis) | Silah menzili |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 10 | +0 | +0 | 10 | 14 | 1,00 / 1,05 | 50 |
| 2 | 16 | +6 | +3 | 25 | 22 | 1,15 / 1,20 | 65 |
| 3 | 24 | +12 | +6 | 42 | 32 | 1,30 / 1,30 | 80 |

Örnek: Level 1 polis, tam donanımlı level 2 hırsıza karşı 14 / (14 + 25) = %36 hasar payı alır ve genelde kaybeder. İki level 1 polis birlikte 28 / (28 + 25) = %53 pay alır, yani hafif üstündür.

**Bonuslar ve kurallar**

- **Menzil:** Silah menzili level 1’de 50, level 2’de 65, level 3’te 80 birim (taslak). Görme mesafesi 150 olduğu için karşıdakini önce görürsün, sonra yaklaşıp ateş açmaya ya da kaçmaya karar verirsin. Menzili uzun olan ilk ateşi açar. Haritada duvar modellenmez: düz mesafe menzil içindeyse ateş edilebilir.
- **Pusu:** Fark edilmeden menzile giren ya da menzil içinde fark edilmeden bekleyen tarafın gücü ilk 3 saniye boyunca %50 artar.
- **Sayı üstünlüğü:** Aynı taraftaki güçler toplanır.
- **Can / yorgunluk:** Her karakterin 100 canı var. Kaybeden ölür ya da tutuklanır. Kazanan, çatışmada aldığı hasar kadar eksik canla devam eder ve arka arkaya gelen çatışmada zayıf düşer. Can zamanla dolar.
- **Kaçma:** Menzilden çıkan çatışmadan kurtulur, ama çıkana kadar hasar almaya devam eder. Bu yüzden hızlı araba kaçarken avantaj sağlar.
- **Polis vs hırsız:** Polis kazanırsa hırsız tutuklanır. Hırsız kazanırsa polisten kurtulur.
- **Hırsız vs hırsız:** Kaybeden ölür, ganimeti ve anahtarları el değiştirir.

## Kayıplar

Polise yakalanmak zaman kaybettirir, başka bir hırsıza ölmek ise ekipman kaybettirir; bu yüzden hırsızlar birbirlerinden polisten daha çok korkabilir.

| Durum | Taşınan ganimet / para | Anahtarlar | Silah ve zırh | Araba | Süre |
| --- | --- | --- | --- | --- | --- |
| Tutuklanma | Hepsi gider; yarısı polise para olarak geçer | El konur (oyundan çıkar) | Kalır | Kalır | 15 sn hapis, sonra sivil olarak devam |
| Başka hırsıza ölme | Öldürene geçer | Öldürene geçer | Öldürene geçer, yeniden alınmalı | Kalır | 3–4 sn sonra rastgele yerde doğar |
| Soygunu yarıda bırakma | O ana kadar toplanan kadarı kalır | — | Kalır | Kalır | — |
| Haritadan çıkma | Para güvene alınır | — | Kalır | Kalır | Alışveriş, 3–4 sn sonra rastgele yerde sivil olarak doğar |

- Güvene alınmış para hiçbir durumda kaybedilmez.
- İzlenecek risk: Tutuklanmanın bedeli hafif kalırsa hırsızlar polise karşı fazla cesur olabilir. Gerekirse hapis süresi levelle uzatılır.

## Eventler

Eventler hem elle (izleme modunda bir butonla) hem rastgele aralıklarla tetiklenir; denge testinde ise her maçta aynı zamanda ve aynı yerde çıkar ki kadrolar adil karşılaştırılsın.

Hangi eventlerin olacağına henüz karar verilmedi. Aday fikirler:

- **ATM patladı:** Bir ATM’de çok para birikir, herkes duyar. Agresifler koşar, pusucular çıkış yollarında bekler, polisler yığılır, güvenli hırsız boşalan bölgeleri soyar.
- **Para nakil aracı:** Belli bir rotada ilerleyen hareketli hedef.
- **Vardiya değişimi:** Bir süre polis sayısı azalır.
- **Köprü kapandı:** Üst köprü kısa süre kullanılamaz, bütün trafik alt otoyola yığılır.
- **Legendary key düştü:** Haritada rastgele bir yere legendary key bırakılır, ilk ulaşan alır.

Haritadaki ATM’ler bu eventlerin yeri olarak kullanılabilir.

## Modlar ve denge testi

Kazanan, maç boyunca **toplam güvene aldığı para** ile belirlenir; level ve ekipmana harcanan para da dahildir, yoksa harcayan hırsız maç sonunda fakir görünür.

**İzleme modu (süresiz)**

- Harita, karakterler, rotalar, soygun alarmları.
- Alt kısımda karakter kartları: isim, kişilik, durum (soyuyor, kaçıyor, pusuda, hapiste), level, ekipman, taşıdığı ganimet ve anahtarlar.
- Sağda sıralama listesi ve rekorlar: toplam kazanç, level, öldürme, tutuklanma, “level 3’e ilk ulaşan”.
- Olay günlüğü (örn. “Agresif-2, Güvenli-1’i köprüde pusuya düşürüp legendary key’i aldı”).
- Hızlandırma, duraklatma ve event butonları.

**Denge testi modu (10 dakika simülasyon zamanı)**

- Çizimsiz, gerçek zamandan çok daha hızlı. Bütün süreler (15 sn hapis dahil) simülasyon zamanında işler.
- Bir kadro (örn. 3 Güvenli + 3 Agresif + 2 Pusucu, 2 Kovalayan + 2 Çıkış tutan + 1 Devriye) farklı seedlerle N kez oynatılır. Eventler ve başlangıçlar her kadro için aynı seed setiyle üretilir.
- Ölçütler, %95 güven aralığıyla:
  - Kişilik başına toplam güvene alınan para
  - Ölüm, tutuklanma ve öldürme sayısı
  - Banka ve galeri soygun denemesi ve başarı oranı
  - Ulaşılan level ve ilk level atlama süresi
  - Polis türü başına tutuklama ve kazanılan para
- **Kadro taraması:** Kişilik oranları değiştikçe (örn. 1–6 agresif) hangi kişiliğin kazandığını gösteren tablo ve grafik.
- **“Dengeli” tanımı:** Hiçbir kişilik her kadroda kazanmıyorsa; ideal olan taş-kağıt-makas gibi döngüsel bir ilişki.

## Açık sorular ve sonraki adımlar

Kuralların neredeyse hepsi netleşti; kalan iş, sayıları ve eventleri belirleyip simülasyonu aşama aşama kurmak.

**Açık sorular**

- Hangi eventler olacak, ne sıklıkla çıkacak?
- Level 3 hırsız fiyatı (250.000 $) ve polis level eşikleri uygun mu?
- Üç villanın değerleri aynı mı kalsın, yoksa biri daha büyük ve değerli mi olsun? (Taslakta üçü de aynı.)
- Kasa soygunu kombo sayacında ayrı bir soygun sayılmalı mı? (Taslakta sayılmıyor.)
- Tutuklanan hırsızın karşıladığı bedel yeterli mi, hapis süresi levelle artmalı mı?
- Satış noktası ve çıkış yakınlarında kamp kuran pusucuyu dengelemek için bir kural gerekiyor mu?

**İzlenecek riskler**

- Kartopu etkisi: ilk zenginleşen her şeyi kazanır. Frenler: polisin ganimetle orantılı kazancı ve öldürene geçen ekipman.
- Tek köşede kombo kasmak (Kombo bölümü).
- Kurallardaki bir açığın tek bir kişiliği her zaman kazandırması. Bir sonuç çok tek taraflı çıkarsa önce kurallara bakılacak.

**Sonraki adımlar**

1. Bu dokümandaki sayıları birlikte gözden geçirmek.
2. Claude Code ile aşama aşama kurmak: harita ve hareket → soygun, anahtar ve satış → hırsız yapay zekası → polisler → çatışma ve kayıplar → ekonomi ve level → izleme ekranı → denge testi.
3. İlk denge testinden sonra sayıları ayarlamak.
4. Sonraki aşama: kişilik değerlerini evrimle öğrenen hırsızlar ve polisler (iki taraf birbirine karşı evrimleşir).
