# SSS: belgeleme, yönetişim ve tekrar üretilebilirlik

### SSS-DOC-001: Belgeler dört türe ayrılır

- SHOULD: Kullanıcı belgeleri Diátaxis ayrımını izler. Öğretici ilk başarılı hesabı adım adım yaptırır. Nasıl yapılır belgesi tek bir görevi çözer. Başvuru belgesi API'yi, parametreleri, birimleri, hataları ve kaynak konumunu listeler. Açıklama belgesi yöntemin neden seçildiğini, alternatiflerini ve geçerlilik sınırını anlatır.
- SHOULD: Belgelerdeki örnekler CI'da çalıştırılır.

Aynı içerik dört türde yinelenmez. Başvuru belgesi yöntem üstverisinden üretilebilir; bilimsel açıklama ise insan incelemesi ister.

### SSS-DOC-002: Public simgenin docstring'i sözleşmeyi taşır

- MUST: Public işlev ve sınıf NumPy biçiminde docstring taşır: `Parameters`, `Returns`, `Raises`, `Notes` (denklem ve varsayımlar), `References`, `Examples`.
- MUST: Docstring ile yöntem sözleşmesi çelişmez. Biçim, birim ve hata davranışı ikisinde de aynıdır; ikisi aynı kaynaktan üretilemiyorsa tutarlılığı bir test denetler.
- SHOULD: Kritik matematik yapan iç yardımcı, kendi sözleşmesine ya da üst yöntemin sözleşmesine bağlanır.

CLI'nın JSON şemaları ve hata kodları başvuru belgesinde yayımlanır.

### SSS-DOC-003: Mimari karar ADR ile kaydedilir

- MUST: Yeni bağımlılık, katman kuralı değişikliği, şema kırılması, public API kırılması ve SHOULD kuralından sapma bir ADR ile kaydedilir. ADR bağlamı, kararı, alternatifleri ("hiçbir şey yapmama" dahil), sonuçları, kabul testini ve geri dönüş yolunu içerir.
- MUST: ADR numarası değişmez; karar geçmişi düzenlenmez, yeni ADR eskisinin yerine geçer.

Küçük düzeltme ADR gerektirmez. ADR'nin kabul edilmesi matematiksel doğruluk kanıtı değildir. Bu paketin önerilen kararları [decisions/](../decisions/README.md) altındadır; şablon [templates/02_records.md](../templates/02_records.md) içindedir.

### SSS-DOC-004: Yeni bilimsel yöntem RFC ile önerilir

- SHOULD: Yeni yöntem koddan önce bir RFC ile önerilir: problem ve kullanım amacı, türetim, önceki çalışmalar ve kesin kaynak konumu, varsayımlar, sayısal riskler, bağımsız doğrulama planı, kapsam dışı durumlar, API ve kanıt gereksinimleri.
- SHOULD: Özgünlük iddiası varsa ilgili çalışma karşılaştırması ayrı bir bölümde yazılır.

### SSS-DOC-005: Veri kümesinin bildirimi vardır

- MUST: Depoya ya da deneye giren her veri kümesi için bildirim yazılır: kaynak URL ya da kalıcı kimlik, sürüm, özet, lisans, indirme tarihi, ham ya da işlenmiş olduğu, uygulanan dönüşüm, birim ve zaman çerçevesi, bölme kimlikleri, eksik veri politikası.
- MUST: Ham veri değiştirilmez; türetilmiş veri belirlenimci bir tarifle yeniden üretilir.
- MUST: Lisansı açıklanamayan veri depoya ve yayın çıktısına girmez.

Büyük veri ayrı depolanır; depoda yalnızca küçük, lisanslı ya da sentetik test verisi bulunur.

### SSS-DOC-006: Deney ortamı kaydedilir

- MUST: Raporlanan her sayısal sonuç için ortam kaydı tutulur: Python ve platform, bağımlılık kilidi, derleyici ve BLAS, donanım, iş parçacığı sayısı, üreteç ve tohum, git commit'i, komut, yapılandırma, çıktı özetleri.
- MUST: Küçük çekirdek testler ağsız yeniden koşabilir.

### SSS-DOC-007: Makale tablo ve şekilleri tek komutla üretilir

- SHOULD: Makaledeki her tablo ve şekil, sürümlenmiş yapılandırma ve bildirimle tek komuttan üretilir; çıktı özeti ve DOI ile arşivlenir.
- SHOULD: Başarısız koşular, olumsuz sonuçlar ve belirsizlik aralıkları arşive dahildir.
- SHOULD: Kütüphane çekirdeği notebook'a bağımlı değildir; notebook temiz yürütme durumuyla saklanır.

Makale metnindeki iddialar ile kanıtları bir iddia kaydında (`claims.json`) eşlenir; kayıt inceleme gerektirir ([research/03_paper.md](../research/03_paper.md)).

## Roller, atıf ve lisans

README'deki her yetenek iddiası bir kanıt kaydına dayanır; kanıtı olmayan özellik "planlanan" olarak yazılır. Katkıda bulunan ve inceleyen rolleri, çıkar çatışması ve yazarlık ölçütü `CONTRIBUTING.md` içinde belirtilir. `CITATION.cff` yazılımın nasıl atıflanacağını söyler; yöntemlerin dayandığı literatür ayrı kaynakça dosyalarındadır. `LICENSE` ve üçüncü taraf bildirimleri sahibin kararıdır; hiçbir araç ya da ajan lisansı kendiliğinden seçmez ([ADR-0001](../decisions/ADR-0001-name-and-license.md)).

Kaynaklar: [Diátaxis](https://diataxis.fr/), [CITATION File Format](https://citation-file-format.github.io/), [Scientific Python Development Guide](https://learn.scientific-python.org/development/).
