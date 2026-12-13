# ADR-0001: Paket adı ve lisans

Durum: Kabul edildi (lisans 2026-12-10, ad 2026-12-13) · Tarih: 2026-12-10 · Karar sahibi: depo sahibi

## Karar

Depo sahibi 10 Aralık 2026'da lisansı **BSD-3-Clause** olarak seçti; [LICENSE](../LICENSE) dosyası eklendi ve telif satırı GitHub kullanıcı adını taşır. Belgeler için ayrı bir lisans seçilmedi; deponun tamamı aynı lisans altındadır. Paket adı kararı açıktır. Deponun ve ürünün adı 11 Aralık 2026'da YKN olmuştur; paket adı bu kararla birlikte [ADR-0007](ADR-0007-product-scope.md) içinde yeniden ele alınır.

## Bağlam

v0.1, içe aktarma adını geçici olarak `scievidence` seçmiş ve PyPI uygunluğunun denetlenmediğini yazmıştı. Lisans seçilmemişti. İkisi de P0'ın ilk PR'ını engeller: `pyproject.toml` ad ve lisans ister.

## Bulgular

10 Aralık 2026'da `pypi.org/pypi/scievidence/json` ve `pypi.org/pypi/sci-evidence/json` adresleri 404 döndürdü; bu iki adla kayıtlı proje yoktur (V-10). PyPI ad karşılaştırmasında `-`, `_` ve `.` ayraçları ile büyük-küçük harf eşdeğerdir; `sci-evidence` denetimi `sci_evidence` biçimini de kapsar. 404 yanıtı adın alınabileceğini garanti etmez: PyPI benzer adları ve yasaklı adları kayıt sırasında reddedebilir. Marka ve alan adı çakışması denetlenmemiştir.

## Seçenekler

1. `scievidence` adını korumak ve ilk yüklemeden önce TestPyPI'da denemek.
2. Başka bir ad seçmek. Bu paketteki bütün örnekler tek bir aramayla değiştirilebilir; kimlik dilbilgisi ada bağlı değildir.
3. Adı P1 sonuna ertelemek ve o zamana kadar yalnızca yerel kurulum yapmak.

Lisans için yaygın seçenekler BSD-3-Clause, MIT ve Apache-2.0'dır. Apache-2.0 açık patent lisansı içerir; BSD ve MIT daha kısadır ve bilimsel Python ekosisteminde yaygındır. Standart belgeleri (SSS) için kod lisansından ayrı bir belge lisansı (örneğin CC BY 4.0) seçilebilir.

## Öneri

Ad için 1. seçenek. Lisans önerilmez: seçim sahibin hukuki ve kurumsal tercihine bağlıdır ve hiçbir ajan bunu onun yerine yapmaz.

## Sonuçlar

Ad kararı verilene kadar PyPI'a yükleme yapılmaz. Lisans kararıyla `LICENSE` ve `CITATION.cff` eklenmiştir. [Şablondaki](../templates/01_bootstrap.md) `license` satırı yorum olarak kalır, çünkü şablon başka depolara kopyalanır ve her depo kendi lisansını seçer; bu depodan türeyen SDK'da satır `BSD-3-Clause` ile doldurulur.

## Kabul testi

`python -m build` çıktısındaki `METADATA` dosyası seçilen `License-Expression` değerini içerir; `LICENSE` dosyası wheel'in `dist-info/licenses/` dizinindedir.

## Kabul (13 Aralık 2026)

Depo sahibi bu kararı 13 Aralık 2026'da kabul etti. Lisans BSD-3-Clause olarak kalır. Ad için yukarıdaki `scievidence` önerisi uygulanmadı: ürünün ve deponun adı YKN, içe aktarma ve dağıtım adı `ykn`dir ([ADR-0007](ADR-0007-product-scope.md), `pyproject.toml`). 13 Aralık 2026'da `pypi.org/pypi/ykn/json`, `pypi.org/simple/ykn/` ve `pypi.org/pypi/ykn-workspace/json` 404 döndürdü; bu adlarla kayıtlı proje yoktur. Yukarıdaki gibi 404 adın alınabileceğini garanti etmez (benzer ad ve yasaklı ad denetimi kayıtta yapılır); marka çakışması denetlenmedi.
