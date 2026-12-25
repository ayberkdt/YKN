# ADR-0021: Kapsamlı güvence kararı ve deney tasarımı beyanı

Durum: Kabul edildi (2026-12-25; 2026-12-21'de önerildi ve uygulandı) · Tarih: 2026-12-21 · Karar sahibi: depo sahibi

## Bağlam

Depo sahibi 20 Aralık 2026'da dışarıdan hazırlanmış bir yol haritası paketi verdi ("YKN Scientific Assurance Roadmap v1.0") ve "WP00'dan başlayarak kontrollü biçimde uygula" dedi. Paketin iş paketleri SA-WP00–SA-WP10 diye anılır; yerel çalışma alanının WP00–WP15 numaralarıyla karışmasın diye. Paket ve 76004f8'deki kod karşılaştırması [taban incelemesinde](../research/06_assurance_baseline_2026-12.md).

SA-WP00, paketin "karşı örnek düzeltmeleri"dir. 76004f8 üzerinde yazılan bir betikle yeniden üretilen açıklar:

| Kod | Karşı örnek | 76004f8'deki sonuç |
|---|---|---|
| A01 | Kapsamı hedefin bir kısmını tutan tek bir geçen kayıt | Güvence profilinde `code_verification` = `met` (kayıt `out_of_scope` iken) |
| A02 | Hedefi birlikte tam örten iki kayıt ([0, 0.5] ve [0.5, 0.9] üstüne [0, 0.9]) | Senaryo kapsamasında örtülmemiş |
| A04 | Aynı NEES örneğinin 100 kopyası | `verified` (toplam 200, aralık [162.7, 241.1]) |
| A05 | Bağımsızlık ya da ilişki beyanı olmayan V&V 20 karşılaştırması | `verified` |
| A06 | Tek bir duyarlıkta "duyarlık taraması" | `verified` |

Profil, kaydın kapsamına bakmıyordu: bir kayıt boyutu "doldurunca" hedefin tamamı doldu sayılıyordu. NEES, V&V 20 ve duyarlık çalışmaları, sayıların gösteremediği bir varsayıma (bağımsız örnekler, bağımsız hatalar, birden çok duyarlık) dayanıyordu ve varsayım hiçbir yerde yazılmıyordu.

## Kaynaklar ve okunma derecesi

Yerel kopyalar ve özetler [`sources/manifest.json`](../sources/manifest.json) dosyasında; `python tools/sources.py verify` 28/28 eşleşiyor.

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| JCGM 100:2008 (GUM) | Bölüm 5.2.1–5.2.5, denklem 13–16 (basılı s. 21–23) | İlişkili girdilerde birleşik belirsizlik: `u_c² = Σ Σ c_i c_j u(x_i) u(x_j) r(x_i, x_j)` |
| Dowding, SAND2016-5342C | Slayt 9 | V&V 20'nin `u_val` biçimi hataların bağımsızlığı koşuluyla verilir; bağımlı durum için standardın ayrı bir yöntemi vardır |
| Coleman, "An Overview of ASME V&V 20" | Slayt 13–14, 19, 22 | `E = δ_model + (δ_input + δ_num − δ_D)`; `u_input` biçimi S ve D ortak değişken taşımadığında geçerlidir; ilişkili sistematik hatalar ayrı bir durumdur |
| Chen ve diğerleri, arXiv:1807.08855 | Bölüm II-B, s. 2–3, denklem 18–21 | NEES ortalaması `N` bağımsız Monte Carlo koşusu üzerinden, her zaman adımında alınır |

ASME V&V 20'nin kendi ilişkili hata formülü okunmadı (`pending`). YKN'nin uyguladığı biçim GUM denklem 16'dır; duyarlık katsayıları Coleman'ın slayt 14'teki `E` ayrışımından gelir: `δ_num` ve `δ_input` için +1, `δ_D` için −1.

## Karar

1. **Kapsam birleşiminin tam hesabı** (`ykn.evidence.regions`, yeni saf modül). Hedef kapsam, kayıtların sınır noktalarında parçalara bölünür: her sayısal boyut noktalar ve açık aralıklar, sürüm boyutu sürüm aralıkları, küme boyutu değerler olur. Her hücre için bir kaydın onu örtüp örtmediği `true`, `false` ya da `unknown` olarak bulunur. Birleşim yalnızca her hücre `true` iken tam örter. Sınırlar:
   - Hücre sayısı en çok 65 536, iş en çok 2 000 000 kayıt–hücre denetimi; aşılırsa karar `unknown` ve gerekçe yazılır.
   - Hedefin açık bıraktığı bir boyutu kısıtlayan kayıt en çok `unknown` verir.
   - Birim farkı ve kaydın söylemediği boyut `unknown`dur; tahmin yapılmaz.
   - Örtülmeyen ve bilinmeyen bölgeler en çok 16 tane raporlanır; tek boyutlu sayısal hedefte bitişik parçalar tek aralıkta birleşir.

2. **Kapsamlı güvence profili** (`scoped_assurance`, politika `scoped-assurance/1`). ADR-0020'nin sekiz boyutu korunur; her boyut hedef kapsam üzerinde karar alır. Durumlar ağırdan hafife: `failing`, `disputed`, `unknown`, `partial`, `open`, `full`. Kural kayıt defteri:

   | Kural | Anlamı |
   |---|---|
   | SA001 | `failing`: sayılan, güncel, kapsamı hedefle kesişen ya da kesişebilecek başarısız bir kayıt |
   | SA002 | `disputed`: geçen bir kayıt açık itiraz altında |
   | SA003 | `full`: sayılan, güncel, itirazsız ve çalışması doğrulanmış geçen kayıtların birleşimi hedefi tam örter |
   | SA004 | `partial`: bazı hücreler örtülü, diğerleri örtülmemiş ya da bilinmiyor |
   | SA005 | `unknown`: hiçbir hücrenin örtüldüğü bilinmiyor ama bir kayıt bazılarını örtebilir |
   | SA006 | `open`: hiçbir hücre örtülmüyor |
   | SA007 | Biçimsel güvence: yalnızca bağımsız incelenmiş kayıt karar verir; ötekiler `rigor: claimed` |
   | SA008 | Güncel geçerleme: güncel kayıtlar üzerindeki fiziksel geçerleme kararı |
   | SA101 | Not: başka bir çalışma koşulunda başarısız kayıt (kapsamı hedefle kesişmiyor) |
   | SA102 | Not: geçen ama çalışma hükmü `conditional` olan kayıt (`SE4016`) |
   | SA103 | Not: bayat geçen kayıtlar yeniden koşunca geçerli olur |
   | SA104 | Not: birleşim hücre sınırında karara bağlanamadı |
   | SA105 | Not: sürümü konunun sürümüyle karşılaştırılamayan geçen kayıt; boyutu hiçbir zaman `full` ya da güncel yapmaz |

   Bir kayıt ancak denetim onun sürümünü konunun sürümüyle karşılaştırabildiyse günceldir (`revision_known`); iki taraftan biri bilinmiyorsa kayıt yalnızca açık bir boyutu `unknown` yapar. Başarısızlık ve itiraz ise sürüm bilinmese de sayılır. Her boyut ayrıca `freshness` (`current`, `stale`, `unknown`, `none`), karara giren kayıtları (`basis`), örtülmeyen bölgeleri ve bir sonraki adımı verir. Biçimsel güvencede `rigor` `none`, `claimed` ya da `reviewed` olur; `checked` (YKN'nin yeniden denetlediği ispat) ayrılmıştır, henüz yoktur. Aynı kayıt iki kez verilirse bir kayıttır. Sonuç kanonik JSON'un SHA-256 özetini (`digest`) taşır: kayıtların sırası özeti değiştirmez.

3. **v1 korunur.** `assurance_profile` (v1) ve V&V merdiveni değişmedi; mevcut özetler ve çıktılar aynıdır. `verification coverage` JSON çıktısı `assurance_scoped` alanını ekler ve her boyutta v1 etiketini (`v1`) gösterir. v1 ile v2 arasındaki eşleme:

   | v1 | v2 |
   |---|---|
   | `met` | Kayıtlar hedefi tam örtüyorsa `full`; aksi hâlde `partial` ya da `unknown` (A01) |
   | `failing` | Başarısız kayıt hedefle kesişiyorsa `failing`; kesişmiyorsa öteki kayıtlara göre karar ve SA101 notu |
   | `stale` | Güncel geçerlemede `open`, `freshness: stale` |
   | `claimed` | Biçimsel güvencede `rigor: claimed` (SA007) |
   | `open` | `open` ya da `unknown` |

4. **Sürüm kapısı isteğe bağlı.** `ykn verification assertable --require BOYUT` (yinelenebilir) bir boyutun `full` ve güncel olmasını ister; `--at` verildiyse kapı o noktaya daraltılmış hedefle yeniden hesaplanır. Koşul sağlanmazsa hüküm `not_established` olur ve gerekçe "required assurance: ..." diye yazılır. Bilinmeyen boyut adı hatadır. Bayrak verilmezse davranış değişmez.

5. **Deney tasarımı beyanı ve `conditional` hükmü.** Çalışma, sayıların gösteremediği bir varsayıma dayanıyorsa ve test bunu beyan etmediyse hüküm `verified` yerine `conditional` olur; varsayım `values["unsupported_assumptions"]` altında yazılır.
   - `validation` ve `validation_set`: ya `independence: "declared"` (Dowding slayt 9'un koşulu açıkça beyan edilir) ya da `correlations` (`u_num,u_input`, `u_num,u_measured`, `u_input,u_measured`, her biri [−1, 1]) verilir; ikisi birlikte verilemez. İlişki matrisi pozitif yarı tanımlı olmalı (`1 + 2abc − a² − b² − c² ≥ −1e-12`), değilse `invalid`. İlişkiler verildiyse `u_val` GUM denklem 16 ile, `(1, 1, −1)` katsayılarıyla hesaplanır. `observe_validation` bu iki alanı alır. Güvenilirlik düzeyi ile hata dağılımı da aynı kurala bağlandı ([ADR-0038](ADR-0038-confidence-level.md)).
   - `nees`: `independence` `independent_runs` ya da `time_series` olabilir, başka değer `invalid`. `independent_runs` her örnekte bir `run` kimliği ister, yoksa `invalid`. Birebir yinelenen örnekler, beyansız örnekler, tek koşunun zaman dizisi ve aynı koşuyu paylaşan örnekler `conditional` olur (Chen denklem 20 ortalamayı bağımsız koşular üzerinden alır).
   - `precision`: tek duyarlıktaki sonuç tarama değildir, `invalid` (A06).

6. **`SE4016`.** Geçen ama çalışma hükmü `conditional` olan kayıt: `development`'ta uyarı ve kayıt desteğe sayılır; `release`'te hata ve kayıt sayılmaz. Merdiven `conditional` çalışmayı `verified` saymaz; profilde ilgili boyut açık kalır ve SA102 notu düşülür.

## Reddedilen seçenekler

- **v1 profilini yerinde değiştirmek:** mevcut özetleri ve çıktıları sessizce değiştirirdi; v2 yanına kondu.
- **İddia şemasına yeni alan eklemek:** şema 1.0 `additionalProperties: false`; şema değişikliği ayrı bir karar ister. Kapı bunun yerine komut satırında isteğe bağlı.
- **Beyansız çalışmayı `not_verified` yapmak:** sayılar yanlış değil, yalnızca varsayım beyan edilmemiş; `not_verified` hatalı sonuçla bunu ayırt etmezdi.
- **Birleşimi örnekleyerek denetlemek:** bir noktalık boşluğu kaçırabilir (A02 tersi); parça hesabı tam ve deterministiktir.

## Kapsam dışı ve açık kalanlar (`pending`)

- ASME V&V 20'nin kendi ilişkili hata formülü (standart okunmadı).
- Etkin örnek boyutunun (ESS) kestirimi; zaman dizisi NEES'i yalnızca `conditional` olarak işaretlenir.
- Metamorfik çalışmada tasarım alanları (kaynak ve izleyen koşunun bağımsızlığı).
- Eşiklerin sahibin onayladığı bir gereksinim sürümüne bağlanması.
- Rust çekirdeğine eşdeğerlik: `native/` kapsam denetimini taşıyor ama güvence profili yok; birleşim oraya taşınmadı.
- Paketin SA-WP01–SA-WP10'u: her biri ayrı bir karar ve sahibin kabulüyle.

## Geri alma

`scoped_assurance`, `regions` ve `--require` ekleme niteliğindedir; silinmeleri v1 davranışına döner. `conditional` hükmü ve `SE4016` geri alınırsa beyansız çalışmalar yeniden `verified` olur; bu yüzden geri alma, A04–A05 karşı örneklerini yeniden açar.

## Sonuçlar

- Yeni bağımlılık yoktur; `regions.py` yalnızca standart kütüphaneyi kullanır.
- Beyan istenmesi bir davranış değişikliğidir: var olan beyansız `validation`, `validation_set` ve `nees` çalışmaları `conditional` olur ve `release` altında sayılmaz. Mevcut yedi birim testi, sayıları ve toleransları değişmeden, beyan alanıyla güncellendi.
- Yeni durumları, kural kayıt defterini ve politika adını depo sahibi 25 Aralık 2026'da kabul etti.
- Kanıt: `tests/unit/test_regions.py` (18), `tests/unit/test_scoped_assurance.py` (18), `tests/unit/test_study_design.py` (12), `tests/integration/test_verification_studies.py::test_a_validation_silent_on_independence_is_conditional`, `tests/integration/test_verification_coverage.py` içinde metin çıktısı ve `--require` testleri. Deney tasarımı testlerinin ilk 11'inin 11'i 76004f8'de düşüyor; bölge ve profil testleri orada API olmadığı için toplanamıyor, karşılıkları taban betiğinin çıktısında (A01, A02).

## İkinci okuma (21 Aralık 2026)

Değişikliği yazan oturum, kodu ayrı bir ajana okuttu. Ajan aynı model ailesindendir; bu yüzden bağımsız inceleme sayılmaz (SSS-AGT-004), ikinci okuma olarak kaydedilir. Üç bulgunun üçü de ana oturumda yeniden üretildi ve düzeltildi:

| Bulgu | Yeniden üretim | Düzeltme |
|---|---|---|
| Sürümü karşılaştırılamayan kayıt (`applicability: unknown`, `audit.py`'de sürüm `None`) boyutu `full` ve `current` yapıyordu; `--require` kapısı `established_here` veriyordu | `full`, `SA003`, `current` | Denetim satırı `revision_known` taşır. Bu alan `True` değilse kayıt güncel sayılmaz: boyut en çok `unknown` olur, `freshness: unknown` ve SA105 notu yazılır. Alanı olmayan satır da aynı işlem görür |
| Boyutsuz hedefte (`{}`) bir boyutu kısıtlayan kayıt hedefi tam örtüyordu | `union_coverage({}, [{"b": {"set": ["x"]}}])` = `true` | Belirsiz kaydın kapağı hücrenin bütününe uygulanır; sonuç `unknown`, `scope.contains` ile aynı |
| NEES'te yineleme metinle karşılaştırılıyordu: `1`, `1.0`, `"1.00"` farklı sayılıyordu, `1` ve `"1"` iki koşuydu | 100 kopya, ayrı `run` adlarıyla `verified` (toplam 200) | Örnekler sayı değeriyle, koşu adları metin olarak karşılaştırılır; artık `conditional` |

Düzeltme sırasında bir yan etki görüldü: itirazlı bir kayıt sürümü bilinmediği için `unknown` görünmeye başladı. İtiraz da başarısızlık gibi doğrulukla ilgilidir; sürüm bilinmese de `disputed` gösterilir. Her biri için gerileme testi `test_regions.py`, `test_scoped_assurance.py` ve `test_study_design.py` sonundaki "second reading" testleridir.
