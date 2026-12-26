# İlk adımlar

YKN bir hesabın sonucu hakkında neyin gösterildiğini tutar: ne söylendi, hangi girdiler için gösterildi, test hangi kodda koştu. Bu belge ilk iddiayı baştan sona kurar. Aşağıdaki komutları ve çıktıları bir test yeniden üretir (`tests/integration/test_first_steps.py`); `...` olan satırda çıktı kısaltılmıştır.

## Kur

```sh
python -m pip install pytest "git+https://github.com/ayberkdt/YKN"
```

Python 3.11 ya da üstü ve Git gerekir. Paket henüz PyPI'da yok. Hep aynı sürümü kurmak için adresin sonuna `@` ve commit kimliğini ekle.

## Hazır örneğe bak

```sh
git clone https://github.com/ayberkdt/YKN
cd YKN/examples/orbits
```

`orbits` bir uydunun nerede olduğunu ve neyi gördüğünü hesaplayan küçük bir paket. Üç işlevi hakkında birer iddia var. `ykn test` iddiaların testlerini koşar ve sonucu söyler:

<!-- follow: example -->
```console
$ ykn test
....s                                                                    [100%]
4 passed, 1 skipped in 0.03s

Shown (2)
...
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Shown in both cases, a = 1 or 4, mu = 1.  [orbits.kepler.period#main]

Not shown yet (1)
  at t = 0 the body is closest: a (1 - e) from the Earth, within 1e-6 (relative)
    Not shown yet.  [orbits.kepler.position#main]
    next: write what is still ... in tests/test_position_claim.py

ykn graph    draws what rests on what
```

Her iddia kendi cümlesiyle ve gösterildiği durumlarla yazılır. Gösterilmemiş olanın yanında yapılacak ilk iş durur. Burada testte beklenen değer eksik: yerinde `...` var ve test o yüzden atlanıyor.

Eksik değer elle bulunur. `t = 0` anında uydu Dünya'ya en yakın noktadadır; uzaklığı `a (1 - e) = 0.5`, öbür koordinatı 0'dır. `tests/test_position_claim.py` içinde `...` yerine bunu yaz:

```diff
--- tests/test_position_claim.py
-    (0, 1, 0.5): ...,
+    (0, 1, 0.5): (0.5, 0),
```

```console
$ ykn test
.....                                                                    [100%]
5 passed in 0.03s

Shown (3)
...
  at t = 0 the body is closest: a (1 - e) from the Earth, within 1e-6 (relative)
    Shown for a = 1, e = 0.5, mu = MU_EARTH, t = 0.  [orbits.kepler.position#main]

ykn graph    draws what rests on what
```

## Kendi projende başla

Ayar dosyası yazman gerekmez. Projenin kökünde `ykn start` yaz: sayısal iş yapan işlevleri, üzerine en çok işlev dayanandan başlayarak sıralar ve birini seçmeni ister. Aşağıda `orbits` paketinin iddiasız hali var; kendi projende kendi işlevlerini görürsün.

<!-- follow: bare -->
```console
$ ykn start
These functions compute something and take few inputs. Each is a good first claim:
  1. orbits.kepler.period(a, mu=MU_EARTH)
     src/orbits/kepler.py:8, 5 others rest on it
     Orbital period of an ellipse with semi-major axis a.
...

Which one? A number or a name> 1

orbits.kepler.period(a, mu=MU_EARTH)   src/orbits/kepler.py:8
  Orbital period of an ellipse with semi-major axis a.

What should be true of its result? One sentence, as you would write it in a paper.
> T = 2 pi sqrt(a^3 / mu)

For which inputs will you show it? Values separated by commas, such as 0, 0.5, 1.
Every combination is one case, and each needs a result to compare with.
a> 1, 4

These keep their defaults: mu=MU_EARTH
Enter goes on; mu=1, 2 would give values to mu.
> mu=1

How close does the result have to come, relative to the expected one?
[1e-6]> 

wrote claims/orbits.kepler.period.method.json   the claim
wrote tests/test_period_claim.py   its test, 2 cases
wrote roots, static-dependencies, sidecars in [tool.ykn] of pyproject.toml
wrote .science/, .ykn/ in .gitignore

next:
  1. write the expected values in tests/test_period_claim.py, where it says ...
  2. ykn test
```

Sorulan üç şey var:

1. **Sonuç hakkında ne doğru olmalı?** Bir cümle. Formül, sınır ya da bilinen bir özellik olabilir.
2. **Hangi girdiler için göstereceksin?** Test yalnızca koştuğu değerleri gösterir, bu yüzden değer istenir. Söylediğin şey bir formülse [aralık da verebilirsin](#bütün-bir-aralık-için-göster).
3. **Ne kadar yakın olmalı?** Beklenen değere göre bağıl fark.

Kodun değişmez. İddia ve test ayrı dosyalara yazılır; var olan bir dosyanın üzerine yazılmaz. Önce bakmak istersen `--dry-run` ekle. Soruları yanıtlamak yerine seçenek de verebilirsin: `ykn start period --says "T = 2 pi sqrt(a^3 / mu)" --for a=1,4 --for mu=1`.

### Beklenen değeri yaz

Test dosyasında her durumun yanında `...` durur. Değeri **kodun kendisinden alma**: koda kendi çıktısını sormak hiçbir şey göstermez. Elle hesap, kitaptaki bir tablo, başka bir program, bir ölçüm ya da sonucu bilinen bir özel durum olur. Nereden geldiğini yanına yaz.

Burada elle hesap yeter: `a = 1`, `mu = 1` için periyot 2π'dir. `a = 4` olunca `a^3 = 64` ve karekökü 8'dir; periyot 16π olur.

```diff
--- tests/test_period_claim.py
-    (1, 1): ...,
-    (4, 1): ...,
+    # by hand: 2 pi at a = 1, and 8 times that at a = 4, where the root of a^3 is 8
+    (1, 1): 6.283185307,
+    (4, 1): 50.26548246,
```

```console
$ ykn test
..                                                                       [100%]
2 passed in 0.03s

Shown (1)
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Shown in both cases, a = 1 or 4, mu = 1.  [orbits.kepler.period#main]

ykn graph    draws what rests on what
```

### Neden iki değer?

`a = 1` tek başına yetmezdi: 1'in karesi de küpü de 1'dir. Formülü bilerek boz ve bak:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**3 / mu)
+    return 2 * math.pi * math.sqrt(a**2 / mu)
```

```console
$ ykn test
...
Something speaks against it (1)
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Contradicted: it fails in a case it speaks of.  [orbits.kepler.period#main]
    next: it fails in tests/test_period_claim.py for a = 4, mu = 1: find out whether the
          code, the expected value or the claim is wrong

ykn graph    draws what rests on what
```

`a = 1` yine geçti; `a = 4` için kod 25,13 verdi, beklenen 50,27 idi. Değerleri seçerken yanlış yazılmış bir formülün aynı sonucu veremeyeceği sayıları al; 0 ve 1 çoğu zaman yetmez.

Formülü geri düzeltince iddia yeniden gösterilir:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**2 / mu)
+    return 2 * math.pi * math.sqrt(a**3 / mu)
```

```console
$ ykn test
..                                                                       [100%]
2 passed in 0.03s

Shown (1)
...
```

Kod ya da bir test değişince eski sonuç artık sayılmaz; iddia, testi yeniden koşana kadar "henüz gösterilmedi" olur. Başarısız bir koşu da silinmez: aynı test geçene ya da biri gerekçesiyle geri çekene kadar iddianın karşısında durur.

### Bütün bir aralık için göster

İki değer iki yörüngeyi gösterir. Periyot hakkında söylediğin şey bir formül olduğu için YKN işlevi çalıştırmak yerine kaynağını da okuyabilir. O zaman değer yerine iki noktayla ayrılmış bir aralık verirsin:

```console
$ ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164 --within 1e-14 --name every_orbit
wrote claims/orbits.kepler.period.every_orbit.claim.json   the claim
wrote tests/test_period_every_orbit_claim.py   its test, which reads the source for the whole range
wrote claims in [tool.ykn] of pyproject.toml

next:
  1. say in tests/test_period_every_orbit_claim.py which paper or book the formula is from
  2. ykn test
$ ykn test
...                                                                      [100%]
3 passed in 0.03s

Shown (2)
...
  T = 2*pi*sqrt(a^3/mu), within 1e-14 (relative)
    Shown for a from 6500 to 42164, mu = 398600.4418.  [orbits.kepler.period#every_orbit]
...
```

Doldurulacak `...` kalmaz. Kaynağın bu formülü hesapladığı kesin cebirle türetildi, kayan noktalı sayıların yuvarlama hatası da iki uç arasındaki her `a` için sınırlandı. Kod başka bir şey hesaplıyorsa `ykn start` dosya yazmaz, ayrıldıkları bir yörüngeyi sayılarıyla gösterir.

Formülde çarpma işareti yazılır (`2*pi`), üs için `^` ya da `**` kullanılır. Formülü koddan değil, bir kitaptan ya da makaleden al. Yinelemeli bir çözücü gibi formülü olmayan işlevlerde değer listesi tek yoldur.

## Neyin neye dayandığını gör

```sh
ykn graph --output graph.html
```

Sayfayı tarayıcıda aç. Solda sonuç, sağında dayandıkları durur; bir ada gelince yalnızca onunla ilgili olanlar kalır. Sayfanın altında her işlev, hakkındaki iddia ve sıradaki en yararlı işlevler yazar. `ykn graph` hiç iddia yokken de çalışır ve hiçbir ayar istemez. Aynı bilgi uçbirimde:

<!-- follow: example -->
```console
$ ykn test
...
$ ykn graph
orbits: 8 functions compute something, or rest on one that does: 2 shown, 1 not shown yet, 5 without a claim.

What rests on what (below each of the functions, what it rests on):
  coverage                 no claim, no test
    altitude               no claim, no test
      position             not shown yet
        eccentric_anomaly  shown
        mean_motion        no claim
          period           shown
    horizon                no claim, no test
  speed                    no claim, no test
    position               as above
...
```

Büyük projede bir modülün içine bakmak için `--about MODÜL` ekle.

## Depoya ve CI'a ekle

Git'e giren dosyalar: `claims/`, `tests/`, `pyproject.toml`, `.gitignore`. `.science/` girmez; oradaki kayıtlar yeniden koşunca oluşur.

GitHub Actions işinde projenin kendi kurulumundan sonra iki satır yeter:

```yaml
- run: python -m pip install pytest "git+https://github.com/ayberkdt/YKN"
- run: ykn test
```

`ykn test` bir test kaldığında ya da bir iddianın karşısında kayıt olduğunda 1 ile çıkar ve iş kırmızı olur. Henüz gösterilmemiş iddia işi durdurmaz; onun da durdurmasını istersen `ykn test --strict` yaz. Kayıtların CI'da imzalanıp saklanması [ayrı bir şablondadır](../templates/04_evidence_ci.md).

## Takılınca

| Görünen | Yapılacak |
|---|---|
| `write what is still ... in ...` | O dosyadaki `...` yerlerine beklenen değerleri yaz |
| `the code or its test has changed since it was shown` | `ykn test` komutunu bütün testlerle yeniden koş |
| `it fails in ...` | Kod mu, beklenen değer mi, iddia mı yanlış, onu bul; testi geçirmek için toleransı büyütme |
| `a test passed and does not count` | Yanında yazan eksiği tamamla ve testi yeniden koş |
| `no public function ...` | Adı `ykn start` listesinden seç ya da `src/paket/dosya.py:islev` biçiminde yaz |
| `no test is marked with a claim` | `ykn start` ile bir iddia kur |
| Beklenen değer 0 | Testteki `abs=0` yerine kabul edeceğin mutlak farkı yaz; bağıl fark 0 için işe yaramaz |
| Girdi bir işlev ya da dizi | Adını yaz (`f`); test, o adın neyi gösterdiğini yazacağın bir tablo açar |

`ykn doctor` ayarların ve kayıtların yerinde olup olmadığına bakar.

## Birkaç söz

| Terim | Araçta | Anlamı |
|---|---|---|
| İddia | claim | Bir sonuç hakkında, hangi durumlar için geçerli olduğu belli bir cümle |
| Durum | case | Girdilerin birer değeri |
| Kanıt | evidence | Tek bir denetimin, koştuğu kodla birlikte kaydedilmiş sonucu |
| Gösterildi | shown, `supported` | İddianın istediği kanıt bugünkü kod için var |
| Henüz gösterilmedi | not shown yet, `unsupported` | Bir şey eksik; yanlış olduğu anlamına gelmez |

"Gösterildi" *doğru* demek değildir. Yazdığın durumlarda, senin verdiğin beklenen değerle uyuştuğu demektir. Beklenen değer yanlışsa ya da kodla aynı hatayı taşıyorsa bunu YKN göremez.

## Buradan sonra

- Tek değerlerle yetinmeyen kanıtlar (yakınsama mertebesi, hata sınırı, kapsama oranı, sertifika): [kanıt modeli](../provenance/04_evidence.md)
- Bir iddianın dayanakları ve karşısındaki şüpheler, okunacak bir sayfa olarak: `ykn verification case --claim AD --output case.html`
- Var olan büyük bir kütüphaneye geçiş: [geçiş adımları](01_migration.md)
- Bir hatanın adım adım yakalandığı ikinci örnek: [demo](../examples/demo/README.md)
