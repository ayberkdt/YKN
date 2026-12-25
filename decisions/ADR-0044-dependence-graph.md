# ADR-0044: Neyin neye dayandığının çizgesi

Durum: Kabul edildi (2026-12-25; 2026-12-24'te önerildi ve uygulandı) · Tarih: 2026-12-24 · Karar sahibi: depo sahibi

## Bağlam

Depo sahibi bağımlılık ağacını insanın okuyacağı biçimde istedi. [ADR-0030](ADR-0030-assurance-case.md) tek bir iddianın dayanaklarını sayfaya döküyor. Projenin bütünü için iki şey vardı: `ykn scan` sayıları ve `ykn verification graph` iddia–kanıt düğümlerini JSON ya da DOT olarak veriyordu. İkisi de "bu sonuç hangi işlevlere dayanıyor, hangileri gösterildi, nereden başlamalı" sorusuna bakışta yanıt vermiyordu.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "On birinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Gansner, Koutsofios, North ve Vo, "A Technique for Drawing Directed Graphs", IEEE TSE 19(3), 1993 | Bölüm 1–4; okuma aracının aktarımından | Yönlü çizginin dört geçişi: sütun, sıra, yükseklik, eğri |
| Purchase, "Which Aesthetic Has the Greatest Effect on Human Understanding?", GD'97 | Deney ve sonuç; aktarım | Okuyan için en önemli özelliğin az kesişme olması |
| Eades ve Lin, Australasian J. Combinatorics 12, 1995 | Eades, Lin ve Smyth'in (1993) sezgiselini anlatan bölüm; aktarım | Döngüdeki geri okların seçimi |

Purchase'ın ölçümü tek bir çizge (16 düğüm, 28 kenar), on çizim ve 55 öğrenciyledir; başka boyutlar için kanıt değildir.

## Karar

1. **`ykn graph [DİZİN]` ayar istemez.** İşlevler ve çağrılar kaynaktan okunur, proje kodu çalıştırılmaz. İddia varsa denetim koşar ve her işlevin durumu çizgeye girer. Seçeneksiz komut metin basar; `--output` ile `.html` sayfa ya da yalnızca resim olarak `.svg` yazılır. Dosya istenmeden yazılmaz.

2. **Düğüm, hakkında iddia kurulabilen şeydir:** public işlev ya da metot. Özel yardımcı, sınıf ve modül değeri çizilmez; onlar üzerinden ulaşılan işlev, çağıranın doğrudan dayanağı sayılır.

3. **Hesaplamayan ve hesaplayan hiçbir şeye dayanmayan işlev dışarıda kalır.** "Hesaplar", gövdesinde en az üç aritmetik işlem ya da matematik kitaplığı kullanımı olmasıdır (`ykn scan` ile aynı ölçüt). Kaç işlevin dışarıda kaldığı yazılır. Hakkında iddia olan işlev hiçbir zaman dışarıda kalmaz.

4. **Tahmin, kesin olandan ayrı çizilir.** Kaynağın belirlediği çağrı düz çizgidir. Türü bilinmeyen bir nesnenin metodu ancak projede o adı taşıyan tek bir metot varsa izlenir ve noktalı çizilir. `update`, `flatten`, `close` gibi yerleşik türlerde, dizilerde ya da dosyalarda da bulunan adlar hiç izlenmez. Kesin bir çizgi, yalnızca bir adın önerdiği yol yüzünden atlanmaz.

5. **Soldan sağa okunur:** solda sonuç, sağında dayandıkları. Başka çizgilerden çıkan çizgi atlanır; işlevlerin listesi doğrudan çağrıların hepsini adlandırır. Birbirini çağıran işlevlerde geri dönen çizgi ok taşır. Modüller çoğu zaman birbirini karşılıklı çağırır; aralarında yalnızca çok çağrının gittiği yön çizilir, ters yöndeki çizgilerin sayısı yazılır.

6. **Bir resimde en çok 70 düğüm.** Daha büyük projede modül kendi işlevlerinin yerine geçer, sığmazsa paket. `--about AD` bir işlevin ya da modülün çevresini çizer; odaktaki işlevler ayrı kalır, uzaktakiler modüllerinde toplanır. Sayfa 1.000 işleve kadar hepsini listeler; daha büyük projede yalnızca resimde olanları ve ilgi bekleyenleri: karşısında test olanı, karar bekleyeni, henüz gösterilmeyeni ve başlamak için önerileni.

7. **Yerleşim Python'dadır, belirlenimcidir ve bağımlılık istemez** (`ykn.reporting.layout`). Aynı çizge aynı resmi verir. Kesişme, ortanca sıralama ve komşu değiştirme ile azaltılır: arama bir kez soldan, bir kez sağdan izlenen sıradan başlar, aynı yere düşen düğümlerin sırasını dönüşümlü değiştirir ve en az kesişeni tutar. Sonuçta yan yana iki düğümü değiştirmek hiçbir kesişmeyi azaltmaz; bu, en az kesişme demek değildir. Yükseklikler sıra ve aralık korunarak en küçük karelerle bulunur (havuzlama yöntemi).

8. **Durum yalnızca renkle anlatılmaz.** Her durumun kendi işareti vardır: tik, kesikli halka, çarpı, üçgen, nokta, halka. Son ikisi iddiası olmayan işlevi bir testin ona ulaşıp ulaşmadığına göre ayırır. Bir bölümü gösterilmiş modül yarısı dolu daire alır. İzlenecek çizgi zeminiyle en az 3:1, yazı en az 4,5:1 karşıtlıktadır.

9. **Durum yayılmaz.** Gösterilmiş bir işlevin dayanağı gösterilmemişse işlev yine gösterilmiştir: testi onu uçtan uca sınamıştır. Resim, dayanağın durumunu yanında gösterir; yargıyı okuyana bırakır.

10. **Sayfa betik çalıştırmaz, dışarıdan bir şey yüklemez** ve projenin bütün metnini kaçışlar (T13, T17). Bir ada gelince ya da klavyeyle odaklanınca dayandıkları ve ona dayananlar öne çıkar; bunu CSS yapar.

## Reddedilen seçenekler

- **Graphviz'e bağlanmak.** Yerleşimi daha iyidir, ama kurulması gereken bir programdır; [ADR-0001](ADR-0001-name-and-license.md)'in bağımlılıksız paketi bozulurdu.
- **Mermaid ya da d3.** Resmi tarayıcıda bir betik çizer; sayfa dışarıdan kod yüklemek zorunda kalırdı ve GitHub dışında görünmezdi.
- **Kuvvet yönelimli yerleşim.** Yön taşımaz: neyin neye dayandığı okunamaz.
- **Bütün çağrıları çizmek.** `fluids` kitaplığında 799 işlev ve 833 doğrudan çağrı var; okunmuyor.
- **Türü bilinmeyen her metodu adıyla eşlemek.** `uncertainties` kitaplığında `dict.update` ve `x.flatten()` gibi çağrılar projenin aynı adlı metotlarına bağlanıyordu.
- **Dayanağı gösterilmemiş işlevi "gösterilmedi" saymak.** Uçtan uca testi olan sonucu düşürürdü ve [ADR-0032](ADR-0032-joined-support.md)'nin destek kuralıyla çelişirdi.

## Kapsam dışı ve açık kalanlar (`pending`)

- "Bir test ona ulaşıyor" durağan bir çağrı yoludur; testin sonucu denetlediğini göstermez. Sayfa bunu yazar.
- Parametreyle geçirilen işlev, geri çağrı ve devingen dağıtım görülmez. Çizge bu yüzden eksik olabilir, ama uydurma çizgi taşımaz.
- Bileşimler ([ADR-0029](ADR-0029-composition.md)) çizgede yoktur; `ykn verification case` onları gösterir.
- Okurla deneme yapılmadı. Firefox ve Safari'de bakılmadı.

## Geri alma

`ykn.catalog.dependence`, `ykn.reporting.graph`, `ykn.reporting.graph_page` ve `ykn.reporting.layout` yalnızca bu komut içindir.

## Sonuçlar

- Yeni bağımlılık ve yeni katman yoktur.
- Süre: 28 işlevli `sgp4` için 0,6 saniye, 799 işlevli `fluids` için 4 saniye. 6.617 işlevi ve 9.248 iddiası olan Uncertis'te denetimle birlikte 2 dakika 45 saniye ve 2,2 GB bellek (birer ölçüm, 2 çekirdekli makine, önbellek kapalı).
- Kanıt: `tests/unit/test_layout.py` (rastgele çizgelerde örtüşme, sıra, kesişme sayısı ve en küçük kareler), `tests/unit/test_dependence.py`, `tests/unit/test_graph.py`, `tests/integration/test_graph_command.py`; V-161.
