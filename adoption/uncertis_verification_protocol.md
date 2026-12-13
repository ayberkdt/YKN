# Uncertis üzerinde doğrulama kapsamı ve test yeterliliği: ölçüm protokolü (F7)

Durum: sonuçlar görülmeden yazıldı ve sonuçlardan önce ayrı bir commit olarak kaydedildi (13 Aralık 2026). Sonuçlar `adoption/uncertis_verification_results.md` dosyasına yazılacak; bu dosya o andan sonra değiştirilmez.

## Soru

`ykn verification` komutları gerçek bir bilimsel kod tabanında, `evidence audit`'in vermediği hangi bilgiyi veriyor ve hangi bilgiyi veremiyor?

Bu bir araç ölçümüdür. Uncertis'in doğruluğu hakkında bir hüküm değildir.

## Nesne

- **Kopya.** `.venv/uncertis`, 8b4b45c pilotunun hazırladığı Uncertis kopyası. Kopya git deposu olmadığı için sürüm olarak ölçümden önce ve sonra alınan `src/` ağacının SHA-256 özeti kullanılır.
- **İddialar.** `.science/uncertis-pilot/claims/` altındaki 10 iddia dosyası. Kapsam ölçümüne bunların hepsi girer.
- **Yöntemler.** Bu iddiaların yöntemlerinin tamamı (7 yöntem), `method_id` sırasıyla. Mutasyon ölçümüne bunların hepsi girer; sonuçlara göre ayıklama yapılmaz.

## Ölçümler

1. **`ykn verification coverage --json`** ve **`gaps --json`.** İddia başına kaydedilenler:
   - senaryo sayısı;
   - durum sayıları (`covered`, `uncovered`, `unknown`, `failed`) ve `requirement_unmet`;
   - boşluk türleri;
   - `evidence audit` desteği.
2. **`ykn verification adequacy --json`.** Her yöntem için ayrı koşulur.
   - **Mutant seçimi:** `--max-mutants 10`. Kaynak sırasındaki ilk 10 mutant alınır, bütün operatörler açıktır.
   - **Zaman aşımı:** `--timeout 600`.
   - **Test komutu:** `python -m pytest -q -x -p no:cacheprovider` ve ardından yöntemin fonksiyon adını (sembolün son parçasını) metninde içeren `tests/*.py` dosyaları. Ad hiçbir dosyada geçmiyorsa bütün `tests` dizini verilir. Kural ölçümden önce yazıldı; dosya listesi koşunun JSON çıktısında kaydedilir.
   - **Kaydedilenler:** durum (`complete`, `partial`, `not_exercised`, `baseline_failed`), `killed`/`survived`/`timeout` sayıları, hayatta kalan mutantların listesi ve süre.
3. **Bütünlük.** Ölçümden önce ve sonra `src/` özeti alınır. Özetler aynı olmalıdır; aksi hâlde araç kopyayı değiştirmiştir.

## Önceden yazılan karar kuralları

- **Araç kabulü** (araç hakkında): `src/` özeti değişmezse ve her yöntemin koşusu dört durumdan biriyle biterse, yani çökme olmazsa, komutlar bu projede "çalıştı" sayılır. Özet değişirse bu bir hata kaydıdır ve sonuç dosyasına yazılır.
- **Bilgi** (araç hakkında): `coverage`, `evidence audit`'in `supported` dediği bir iddiada en az bir `uncovered`, `unknown` ya da `requirement_unmet` senaryo gösteriyorsa, audit'in tek başına söylemediği bir şey göstermiş sayılır. Hiçbirinde göstermiyorsa bu da olduğu gibi yazılır.
- **Hayatta kalan mutantlar.** Bir mutantın hayatta kalması test boşluğu demek değildir: mutant eşdeğer olabilir. Bunların gerçek boşluk mu, eşdeğer mutant mı olduğuna ölçümü yapan ajan karar vermez (SSS-AGT-004). Her biri "sahibin incelemesini bekliyor" diye listelenir.
- **Raporlanmayanlar.** Tek bir yeterlilik yüzdesi ya da puan yoktur. Yöntemler sıralanmaz.

## Sınırlar

- Ölçümü aracı yazan ajan yapıyor. Bu yüzden ölçüm bağımsız değildir ve ADR-0012 eşikleri uygulanmaz.
- Test komutu dosya seçimi kaba bir kuraldır. Fonksiyon adını içermeyen ama fonksiyonu dolaylı yoldan sınayan dosyalar dışarıda kalabilir. Bu durumda hayatta kalan mutant sayısı gerçek değerin üstünde çıkar.
- Ölçülen yalnızca ilk 10 mutanttır. Geri kalan mutantlar için hiçbir şey söylenmez.
