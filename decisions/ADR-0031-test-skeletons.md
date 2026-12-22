# ADR-0031: Kanıt boşluğundan test iskeleti

Durum: Önerildi (2026-12-22) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

4. maddenin son iki cümlesi, 7. maddedeki `no_single_record` ve `one_record` ile aşağıdaki ilk açık madde [ADR-0032](ADR-0032-joined-support.md) ile değişti: kayıtlar artık hedefin parçaları üzerinden birlikte destekler.

## Bağlam

`ykn verification plan` bir iddianın hangi kanıtının eksik olduğunu söyler. Testi yazmak, işareti ve kapsamı doğru doldurmak yazara kalıyordu. Planın kendisinde de üç açık vardı; ilk ikisinde yazar planı eksiksiz uygulayıp desteksiz kalıyordu.

| Kod | Durum | b19c44a'daki sonuç |
|---|---|---|
| C01 | Hedef `x` için 1, 2, 3 ve `n` için 2, 5. Planın istediği iki kayıt üretildi, ikisi de geçti | İddia `unsupported`; `gaps` 0 boşluk sayıyor, `plan` bir üst düzeye çıkmayı öneriyor |
| C02 | Hedef `x` için 1, 2, 3. `parametrize` ile yazılmış üç test geçti | Aynı |
| C03 | Hedef `x` için [0, 9], gereksinim `code_test` | `plan` bu aralık üzerinde `code_test` istiyor; böyle bir kayıt yazılamaz (SSS-PRV-006) |

C01 ve C02'nin nedeni aynıdır. Denetim bir iddiayı, hedefin tamamını tutan tek bir kayıtla destekler ve kayıtları birleştirmez ([ADR-0015](ADR-0015-verification-coverage.md)). Plan bu koşulu söylemiyordu, kendi adımları da onu sağlamıyordu.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Hypothesis ghostwriter (GitHub, 4003edf) | `extra/ghostwriter.py` modül belgesi, `fuzz`, `magic` ve `nothing()` kuralı; özgün metin | Bir fonksiyonun imzasından test kaynağı üretmek; bilinmeyen girdiyi tahmin etmeyip kullanıcıya bırakmak |
| Kanewala ve Bieman, arXiv:1804.01954 | Önceki turda, kısmen | Bilimsel yazılımda kâhin (oracle) sorunu: doğru değeri kodun kendisi veremez |

Ghostwriter'ın `fuzz` testi yalnızca geçerli girdinin beklenmeyen bir istisna vermediğini sınar. Böyle bir test bir iddiaya bağlanırsa, iddianın hiç bakılmamış özelliği için geçen bir kayıt üretir. YKN bu yüzden üretilen testi çalışır hâlde bırakmaz.

## Karar

1. **Komut.** `ykn verification compile [--claim ID] [--output DOSYA]` planın adımlarını bir pytest modülüne çevirir. Projenin beyan ettikleri yazılır: uygulamanın içe aktarımı, açık kalan kapsamıyla `ykn_claim` işareti, listelenen değerler, `observe` çağrıları, girdi ve çıktıların anlamı ile birimi. Yalnızca bir kişinin bilebileceği yerler `...` kalır: oracle, beklenen değer, tolerans, çalışmanın sayıları. `--output` var olan bir dosyanın üstüne yazmaz.

2. **Doldurulmamış iskelet kanıt değildir, başarısızlık da değildir.** Gövde `pytest.skip` ile başlar. pytest eklentisi, işaretinde `...` kalan testi atlar ve onun için kayıt yazmaz.

3. **Özellik tahmin edilmez, beklenen değer koddan alınmaz.** Kodun bugün verdiği sonucu bekleyen test her zaman geçer ve hiçbir şey göstermez.

4. **Bir test bütün durumları koşar.** `code_test`, `benchmark` ve `independent_numerical_test` iskeletinde listelenen değerler tek testin içindeki döngüdedir; kaydı hedefin tamamını tutar. Bir test tek çalışma (`study`) bildirdiği için yakınsama, sertifika ve geçerleme iskeletleri durum başına koşar. Birden çok durum varsa dosya bunu yazar: iddia ancak her durum ayrı bir iddia olduğunda desteklenir.

5. **Aralık.** Sınanan değerler aralığı kapsamaz. `code_test` isteyen bir aralık için karşı örnek arayan bir `falsify` iskeleti ([ADR-0024](ADR-0024-falsification.md)) ve ne yapılabileceğini söyleyen bir yorum yazılır. Aralık üzerindeki `certified_numeric_bound` için iskelet `enclosure` çalışmasıdır, çünkü sertifika yalnızca kendi sayıları için geçerlidir ([ADR-0025](ADR-0025-rechecked-certificates.md)).

6. **Yeni test istemeyen adımlar yorumdur.** Önce başarısız kaydın testi, sonra bayat kayıtları yenileyecek komut, durumunu bildirmeyen testler, insan incelemesi isteyen türler ve açık şüpheler ([ADR-0030](ADR-0030-assurance-case.md)) gelir. Komutlar pytest düğüm adlarıyla yazılır; bunun için denetim raporundaki kanıt satırları `test` alanını taşır.

7. **Planın düzeltilmesi.**
   - Her senaryosu kapsanmış ama hiçbir tek kaydı hedefin tamamını tutmayan iddia `gaps` çıktısında `no_single_record`, `plan` çıktısında `one_record` adımı alır (C02).
   - Aynı kanıtı isteyen senaryolar, değerlerin bütün kombinasyonlarıysa tek adımda birleşir (C01). Aralığa genişletme yoktur.
   - Bir aralık isteyen adım, onu hiçbir zaman kapsayamayacak türleri `points_only` alanında yazar (C03).

8. **Projenin metni metin kalır.** Önerme, boyut adı ve birim yalnızca yorumlarda ve tırnak içinde geçer. Yazdırılamayan karakterler kaçış dizisiyle yazılır. Bir boyutun adı içe aktarılan bir adı gizleyemez.

## Reddedilen seçenekler

- **Kodu çalıştırıp çıktısını beklenen değer yapmak:** testi kodun kendisine bağlar (madde 3). Üretici projeyi içe aktarmaz.
- **İskeleti başarısız ya da `xfail` yapmak:** bu kayıtlar iddiaya karşı sayılır.
- **Kayıtları denetimde birleştirmek:** C01 ve C02'yi kökünden çözerdi, ama kabul edilmiş ADR-0015'in kuralını değiştirir ve bugün `unsupported` olan iddiaları `supported` yapar. Karar sahibindir (aşağıda).
- **Var olan testi düzenlemek:** kişinin yazdığı dosyayı değiştirmek komutun işi değildir; var olan testler yorumda adlarıyla anılır.

## Kapsam dışı ve açık kalanlar (`pending`)

- **Çok durumlu iddianın çalışmayla desteklenmesi.** Üç dış merkezlik için birer mertebe çalışması yapan yazar bugün tek bir iddiada destek alamaz; tek çalışma koşup kapsama üç değeri yazan ise alır. İki yol da 22 Aralık'ta çalıştırıldı ve sonuç b19c44a ile aynıydı: üç ayrı çalışma `unsupported`, tek çalışma `supported`. Kural dürüst yazarı değil, fazla beyan edeni ödüllendiriyor. Çözümü senaryo başına birleşimdir ([ADR-0021](ADR-0021-scoped-assurance.md)'de güvence profili bunu yapıyor) ve ayrı bir karar ister.
- **`independent_numerical_test` kaydında aralık.** `code_test` ve `benchmark` kaydı aralık yazamaz, bu tür yazabilir; mevcut bir test bunu bilerek korur. SSS-PRV-006'nın "sınanmış noktalar aralığı kapsamaz" kuralıyla ilişkisi karara bağlanmalıdır.
- Dizi veren yöntemlerde norm seçimi iskelette yoktur; kişi yazar.
- Bir iskeletin gerçek bir projede doldurulması denenmedi.

## Geri alma

`ykn.evidence.skeletons` ve komut silinince başka bir şey değişmez. İşaretteki `...` kuralı kaldırılırsa böyle bir işaret yeniden kurulum hatası olur. Planın yeni adımı ve alanı yalnızca eklenen bilgidir; birleştirme kuralı `coverage._merge` içindedir.

## Sonuçlar

- Yeni bağımlılık yoktur; tanı kodu eklenmedi.
- Davranış değişikliği: iki boyutlu bir hedef için `plan` artık iki yerine tek adım verir. Bunu bekleyen `tests/integration/test_verification_coverage.py` sınaması güncellendi: eski beklenti, izlendiğinde iddiayı desteksiz bırakan plandı.
- Kanıt: `tests/integration/test_compile_command.py`. Altı türün her biri için iskelet üretilir, atlandığı görülür, bir kişinin yazacağı değerlerle doldurulur ve iddia `supported` olur; yanlış uygulamada aynı iskelet iddiayı `contradicted` yapar. 300 rastgele iddia kümesinde üretilen modül ayrıştırılır, bütün adları bağlıdır ve ikinci üretim aynı metni verir.
