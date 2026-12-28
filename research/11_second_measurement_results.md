# Görülmemiş paketlerde ikinci ölçüm: sonuçlar

28 Aralık 2026. YKN `50c5ae9`; karşılaştırılan eski sürüm ilk ölçümdeki `4071efb`. [Kural](10_second_measurement_protocol.md) paketlerin listesi çekilmeden önce yazıldı. Hiçbir paketin kodu çalıştırılmadı. Durum: `verified in scope`.

## Kısaca

- `ykn docs`, 200 yeni pakette açıklamasında formül olan 1.426 işlevin %7,1'ini karşılaştırabiliyor. İlk ölçümün sürümü aynı işlevlerin %4,7'sini karşılaştırıyordu. Arttı, ama az.
- "Farklı" dediği üç yerin biri gerçekten farklıydı. "Aynı" dediği altmış yerin elli dokuzu gerçekten aynıydı.
- `ykn slips`'in 100 sorusundan 26'sı gerçek bir yanlışa işaret ediyor, 40'ı zararsız bir artığa. Aynı dosyalardan rastgele alınan 50 satırda okur hiçbir yanlış görmedi. `ruff` o 26 yanlışın yalnız ikisinde bir şey söylüyor.
- İnsanların geçmişte bulup düzelttiği 59 gerçek hatanın yalnız birini YKN sorardı. İlk ölçümün paketlerinde aynı kurallar 57 hatanın altısını soruyordu, çünkü o hatalara bakılarak yazılmışlardı.

## Paketler

Aynı elli konuda, yıldız sıralamasının 16–30 arasındaki depolardan kurayla 200 paket. Hepsi toplandı, iki sürüm de hepsini süresinde bitirdi. Toplam 11.817 dosya, 3,4 milyon satır.

## Açıklamadaki formüller

| Yanıt | `4071efb` | `50c5ae9` |
|---|---:|---:|
| aynı, yakın ya da başka birimde | 54 | 75 |
| kısmen | 7 | 23 |
| farklı | 6 | 3 |
| karşılaştırılamadı | 200 | 1.217 |
| kod okunamadı | 1.110 | 79 |
| açıklamada formül görmedi | 49 | 29 |
| **karşılaştırılan pay, 1.426 işlevde** | %4,7 [3,7–5,9] | %7,1 [5,8–8,5] |

1.426, iki sürümden en az birinin formül gördüğü işlevlerin sayısı. Fark 2,4 puan; paketler yeniden örneklenince %95 aralığı 1,6–3,6.

Yeni sürüm işlevlerin neredeyse hepsini en azından kısmen okuyor. Bu, karşılaştırmaya az yarıyor. Karşılaştırılamayan 1.217 işlevin 668'inde formüldeki bir adın kodda karşılığı yok: metin genel bir kuramı, bir diziyi ya da başka bir niceliği anlatıyor. 126'sı sayı döndürmüyor.

Okur, YKN'yi bilmeden, üç "farklı"nın birinde ve altmış "aynı"nın elli dokuzunda YKN ile aynı sonuca vardı. Ayrıldıkları maddeler sonra hesaplandı:

| Paket, işlev | YKN | Okur | Haklı olan |
|---|---|---|---|
| pyGeoPressure, `multivariate_virgin` | farklı | farklı | ikisi de: açıklama `a₁φ` ve `a₂V_sh` terimlerini topluyor, kod çıkarıyor |
| bootloops, `layout` | farklı | aynı | okur: YKN üç sonuçtan yalnız ilkini okuyabilmiş, formülü onunla karşılaştırmış |
| mento, `nominal_moment_doubly_reinforced` | farklı | aynı | okur: formül kodda `c_assumed` adıyla duruyor, YKN sonradan hesaplanan `c` ile karşılaştırmış |
| quant-trading-math, `lagrange_max_product` | aynı | karar verilemez | okur: `x = lam` türetimin bir adımı, kod `lam` diye bir şey hesaplamıyor |

## Kodun kendisiyle çeliştiği yerler

200 pakette 114 soru çıktı, yaklaşık 30 bin satırda bir. 148 pakette hiç soru yok. Kurayla çekilen 100 soru, aynı dosyalardan rastgele 50 satırla karıştırılıp okura verildi. Ona hangi satırın neden seçildiği söylenmedi.

| | Önemi olan yanlış | Zararsız artık | Olması gerektiği gibi |
|---|---:|---:|---:|
| 100 soru, okurun harfleri | 31, %31 [22–41] | 40, %40 [30–50] | 29, %29 [20–39] |
| 50 rastgele satır | 0, %0 [0–7] | 0 | 50 |

Okurun yanlış dediği 31 yerin beşi tek bir işlevde (`gnss_lib_py`, `svs_from_el_az`). Okur orada eksenlerin sırasını yanlış buldu, YKN ise derecenin sinüsünü sormuştu. Sorunun kendisi boştu: `az_deg` adındaki değişken radyana çevrilmiş. Beşi düşülünce YKN'nin sorduğu şeyin gerçekten yanlış olduğu yer 26 kalıyor, %26 [18–36].

Kurallar birbirinden çok farklı çıktı:

| Kural | Soru | Yanlış | Artık | Gerektiği gibi |
|---|---:|---:|---:|---:|
| `same-branch` | 38 | 7 | 31 | 0 |
| `crossed` | 16 | 0 | 0 | 16 |
| `same-twice` | 11 | 5 | 3 | 3 |
| `asked-twice` | 8 | 2 | 6 | 0 |
| `old-loop` | 7 | 5 | 0 | 2 |
| `left-over` | 7 | 1 | 0 | 6 |
| `swapped` | 6 | 6 | 0 | 0 |
| `no-radians` | 5 | 0 (okur başka bir nedenle 5) | 0 | 5 |
| `half-plane`, `two-units` | 2 | 0 | 0 | 2 |

`ruff`, hata arayan kuralları ve `ykn slips` ile aynı şeyi soran kurallarıyla, 26 yanlışın ikisinde (%8 [1–25]) ve 40 artığın on yedisinde o satır hakkında bir şey söylüyor.

### Gerçek görünen yanlışlar

Her biri okurdan sonra kaynağında bir kez daha okundu. Aynı satırın kopyaları tek satırda toplandı: 26 soru, 21 ayrı yanlış.

| Paket, dosya | Yazan | Olması beklenen |
|---|---|---|
| uncertainty-baselines, `wide_resnet_condconv.py:197, 219, 235, 331` | `_get_routing_weights(x, n, normalize_routing, routing_pooling, …)` | işlev önce `routing_pooling` alıyor |
| hydropandas, `update_matroos.py:151` | `get_matroos_obs(location, source, unit, …)` | işlev önce `unit` alıyor |
| PolyglotDB, `corpus/audio.py:496` | `analyze_intensity(self, source, stop_check, call_back, …)` | işlev önce `call_back` alıyor |
| amset, `util.py:271` | `Spin.up if "k" == "up" else Spin.up` | `Spin.up if k == "up" else Spin.down` |
| amset, `core/data.py:316` | iki dalda da `doping < 0` | ikincisinde `doping > 0` |
| geomstats, `discrete_surfaces.py:867` | `a1 > 0 or b1 > 0 or c1 > 0 or b1 > 0` | sonuncusu `d1 > 0` |
| ARC, `species.py:3787` | `element_dict_1` kendisiyle karşılaştırılıyor | ikincisi `element_dict_2` |
| SoFar, `utils3d/torch/nerf.py:165` | `sigmoid_sdf[..., :-1] / sigmoid_sdf[..., :-1]` | payda aynı, pay `[..., 1:]` |
| TensorMol, `SimpleMD.py:616` | `(self.EPot - self.EPot) * 2625.5` | bir başvuru enerjisinden fark |
| ANYstructure, `compartment_window.py:41` | `parent_dimensions[0] - parent_dimensions[0]` | çizim alanının başlangıcından fark |
| MetSim, `disaggregate.py:644` | iki dalda da `daylength` | yorumun dediği gibi bütün gün |
| nmc_met_graphics, `cm_bb.py:293, 669, 1029` | iki dalda da `* 255` | `mpl_rgb` için 0–1 arası |
| graphnet, `lmdb_writer.py:570` | iki dalda da `src` | dosyanın dizini |
| modesolverpy, `mode_solver.py:411` | iki dalda da LaTeX başlık | matplotlib yokken düz metin |
| MetaAudio, `dist_search.py:55` | `x_of_care` ve `y_of_care` ikisi de `x[…]` | ikincisi `y[…]` |
| RadonPy, `core/poly.py:2791` | biten döngünün `mol_c`'si | o anki `mol` |
| torchrl, `unity_mlagents.py:402` | biten döngünün `obs_idx`'i | bu döngünün sırası |
| TEGAN, `readTFevents.py:86` | `summary[tag]`, biten döngüden | `summary[val.tag]` |
| piel, `netlist.py:123` | biten döngünün `module`'ü | `ext_module` |
| piel, `via_stack.py:117` | biten döngünün `layer`'ı | bu geçişin katmanı |
| piel, `separate.py:70` | liste sorusu ikinci kez, ilki `pass` | ilk dal kalkmalı |

Hiçbiri paketlerin sahiplerine bildirilmedi. Bilinip bilinmedikleri aranmadı, kod çalıştırılıp sonuç gösterilmedi.

## Geçmişteki hatalar

Paketlerin geçmişinden 1.329 aday düzeltme çıktı, 517'si bugünkü sürüme geri konabildi. Okur kurayla çekilen 200'ün 59'una gerçek hata dedi: %29,5 [23–36].

| 59 gerçek hatada | sayı | pay, %95 aralık |
|---|---:|---:|
| `ykn docs` yakalıyor | 0 | %0 [0–6] |
| `ykn slips` soruyor | 1 | %2 [0–9] |
| `ruff` başka bir şey söylüyor | 2 | %3 [0–12] |
| işlevin açıklamasında formül var | 3 | %5 [1–14] |
| `ykn read` işlevi okuyor | 5 | %8 [3–19] |
| en azından kısmen okuyor | 48 | %81 [69–90] |

517 düzeltmenin hiçbirinde düzeltmeden sonra yeni bir soru çıkmadı. YKN'nin sorduğu tek hata `crossed` kuralından geldi (esp32-space-observatory, `spigot`).

Bu hataların çoğu, işlevin ne hesaplaması gerektiği bilinmeden görülemez: iki yönlü sürenin ikiye bölünmemesi, bir işaret, bir eksen, milisaniyenin saniye sayılması. Onları görmek için birinin beklenen değeri ya da formülü yazmış olması gerekir.

## Ölçümden sonra düzeltilenler

Aşağıdakiler bu sonuçlara bakılarak değiştirildi. Ölçüm `50c5ae9`'un ayrı bir kopyasıyla yapıldığı için yukarıdaki sayılar bundan etkilenmedi. Değişen sürüm başka paketlerde ölçülmedi.

- `ykn docs`: sonuçların bir bölümü okunamıyorsa formül öteki bölümle karşılaştırılıp "farklı" denmiyor. Formülün verdiği değer kodda başka bir adla duruyorsa yanıt o adı söylüyor.
- `ykn docs`: `0.3·10⁻⁶ m` sabitindeki birim, işlevin `m` argümanı sanılmıyor. Python'un ham olmayan bir metinde boşluğa çevirdiği `\text`, `\times`, `\nu` yeniden okunuyor.
- `crossed` yalnız birbirinin yerine geçmeyen nicelikleri soruyor: ortalama ile standart sapma, enlem ile boylam gibi.
- `left-over`, iki deyimden yalnız aynı değeri iki ada verenleri soruyor.
- `no-radians`, adı derece dese de değeri radyana çevrilmiş değişkeni sormuyor. `same-twice`, sayı olmayanı arayan `x.sum() != x.sum()`'ı ve bir işlevin aynı girdiye aynı yanıtı verip vermediğini deneyen satırı bırakıyor.

Aynı 100 soruya yeniden bakıldığında 26 yanlışın ve 40 artığın hepsi duruyor, gerektiği gibi olan 29'un 26'sı ile `no-radians`'ın beşi gidiyor. Geçmişteki hatalardan sorulan tek örnek de `crossed` ile birlikte gidiyor. Kurallar bu yanıtlara göre ayarlandığı için bu bir ölçüm değildir.

**Ölçümün göstermediği bir boşluk.** Okunamayan bir düz yazı formülü listeye girmiyor, bu yüzden tablodaki sayılarda da görünmüyor. Sonuçlar yazılırken küçük örneklerle denenince `F = m a where a is the acceleration` gibi sıradan bir cümlenin bile karşılaştırılmadığı görüldü. Bu düzeltildi (V-190), ölçülmedi.

## Neyi göstermez

- Bir ajanın ya da insanın YKN ile daha iyi iş çıkarıp çıkarmadığını. O karşılaştırma [izin bekliyor](07_real_errors_protocol.md#değişiklikler).
- Kendi iddiasını, formülünü ve testini yazan bir projede YKN'nin ne kazandırdığını.
- Okurların yanılmadığını. Üçü de YKN'yi yazan ajanla aynı model ailesindendir; ayrılan maddeleri hesaplayan da o ajandır.
- Yanlışların kullanıcıya ulaşıp ulaşmadığını. Bir bölümü örnek ya da çizim kodunda duruyor.

## Yeniden üretim

```shell
cd benchmarks/real_errors
python frame.py --page 2 --without frame.json --draw 200 --seed 20270101 --output second.json
python collect.py second.json WORK --trees
python today.py run WORK --ykn YENI --output today.json --seconds 1800
python today.py run WORK --ykn ESKI --output earlier.json --seconds 1800
python today.py compare earlier.json today.json
python today.py packet WORK today.json --output packet.md --keys keys.json --seed 20270102
python questions.py run WORK --ykn YENI --output questions.json
python questions.py packet WORK questions.json --output packet.md --keys keys.json
python questions.py join questions.json labels.json keys.json
python history.py WORK --output history.json
python packet.py WORK --sample 200 --also history.json --seed 20270104 --output packet.md --keys keys.json
python shares.py history.json labels.json keys.json
```

Bakılan commit'ler, okurların harfleri ve gerekçeleri [`second_20261228.json`](../benchmarks/real_errors/second_20261228.json) içindedir. Okurlara verilen metinlerin SHA-256 özetleri: açıklamalar `7c398c42757fe9f34fc1cca04b73709914196a55bcaccba0992c3a6e6634fc2f`, işaretli satırlar `a6a0a10c0f8891272f740f9f30090d57ef2f62c54af241c6b21271c3e2cfe9c9`, geçmişteki düzeltmeler `00a0585d8a70578b79e2b642a0110593a8dde35d32acbbe205fdd44d051e66aa`.
