# ADR-0048: Komut satırı, konu başına bir modül

Durum: Önerildi (2026-12-26; uygulandı) · Tarih: 2026-12-26 · Karar sahibi: depo sahibi

## Bağlam

`src/ykn/cli.py` 4.722 satıra ulaşmıştı: 22 komutun ayrıştırıcısı, yanıtı ve yazımı tek dosyadaydı. İki sonucu vardı. Bir komutu değiştiren kişi bütün dosyayı okumak zorundaydı. Hangi komut istenirse istensin bütün komutların kodu yükleniyordu; `ykn --version` bile 0,23 saniye sürüyordu. Ajanlar ve düzenleyiciler `ykn`'yi sık ve kısa çağırdığı için bu süre her çağrıya ekleniyor.

Sırada yeni komutlar ve komut satırından başka kapılar var (ajanlar ve düzenleyiciler için). Onların da aynı yanıtı vermesi için yanıtı kuran kodun ayrıştırıcıdan ayrılması gerekiyordu.

## Karar

1. **Yeni katman: `ykn.commands`.** Her konu bir modüldür (`notes`, `evidence`, `verification`, `theories` …). Modül, taşıdığı her komut için `add_<komut>` işlevini verir; işlev komutun ayrıştırıcısını ekler ve yanıtlayan işlevi bağlar.

2. **Hangi modülün hangi komutu taşıdığı tek tabloda yazar:** `ykn.commands.HOLDS`. Sırası `ykn --help` çıktısının sırasıdır.

3. **Yalnızca istenen komutun modülü yüklenir.** `ykn.cli.build_parser("graph")` yalnızca `graph` ayrıştırıcısını kurar; adsız çağrı hepsini kurar. Bilinmeyen ya da eksik komutta da hepsi kurulur, çünkü ileti bütün komutları adlandırır.

4. **Yanıt veren işlev yazmaz ve programı bitirmez.** Bir `Reply` döndürür ya da `CommandError` atar. Yazımı, çıkış kodunu, `--json` zarfını ve görünmeyen karakterlerin kaçışını `ykn.commands.shell` yapar. Aynı işlevi başka bir kapı da çağırabilir.

5. **Dışarıya verilen hiçbir şey değişmez:** komut adları, seçenekler, yardım metinleri, çıkış kodları, JSON alanları, `ykn.cli:main` ve `ykn.cli` modülünün verdiği adlar.

6. Katman tablosuna `commands` eklenir; `cli` yalnızca onu görür. Katman testi, adı sonradan seçilen modülü ancak katmanı açıkça yazılmışsa (`f"ykn.commands.{…}"`) kabul eder.

## Reddedilen seçenekler

- **Dosyayı bölmeden, içe aktarmaları işlevlerin içine taşımak.** Süreyi düşürürdü; okunması gereken dosya aynı kalırdı.
- **Eklenti kaydı (`entry points`).** Başka paketlerin komut eklemesi istenmedi; kurulum üstverisini okumak da zaman alır.
- **Typer ya da Click.** Bağımlılık getirirdi ([ADR-0001](ADR-0001-name-and-license.md)) ve yardım metinlerini değiştirirdi.

## Geri alma

`git revert` yeter: dosya biçimi, kayıt ya da komut değişmedi.

## Kabul testi

- `tests/architecture/test_layers.py`: `commands` katmanının ve seçilen modül adının kuralları.
- Eski ve yeni sürümün 65 yardım metni ve 18 yanıtı (metin, JSON, hata ve çıkış kodu) karşılaştırıldı; zaman damgaları dışında fark yok (V-169).
- Bütün test takımı.
