# ADR-0017: İzde dağıtım sürümleri

Durum: Önerildi (2026-12-14); uygulanmadı, aşağıdaki mimari soru depo sahibinin kararını bekliyor · Tarih: 2026-12-14 · Karar sahibi: depo sahibi

## Bağlam

`trace diff`, bir çıktı farkını değişikliğe ancak iki koşunun koşulları aynıysa yükler (`src/ykn/tracing/compare.py`, `conditions`). İzin `environment` alanında Python sürümü, uygulama, platform ve makine vardır (`src/ykn/tracing/session.py`, `_environment`). Kütüphane sürümleri yoktur. İki koşu arasında NumPy güncellendiğinde ortam `same` görünür ve çıktıdaki fark değişikliğe yüklenir.

noWorkflow her ize yorumlayıcı, işletim sistemi ve kütüphane sürümlerini yazar ([literatür notu](../research/04_literature_2026-12.md), [açıldı]). YKN'de bu bilgi eksik.

`environment` bütün sözlük olarak karşılaştırılır. Sürümler oraya konsaydı değişen paketin kendi sürümü de karşılaştırmaya girerdi. Sürümünü commit'ten türeten paketlerde (örneğin setuptools_scm) bu sürüm her önce/sonra çiftinde farklıdır. Sonuçta her çıktı `undetermined` olurdu.

## Karar

1. **Ayrı alan.** Koşu belgesine isteğe bağlı bir `packages` alanı eklenir: `{"versions": {dağıtım: sürüm}, "excluded": [dağıtım], "complete": bool}`. `environment` değişmez.
2. **Ne kaydedilir.** Koşu bittiğinde `sys.modules` içindeki üst düzey modüller `importlib.metadata.packages_distributions()` ile dağıtımlara eşlenir ve sürümleri yazılır. Bu yalnızca içe aktarılmış koddur; makinedeki bütün kurulu paketler yazılmaz.
3. **Değişen kod dışarıda.** Oturumun kataloğundaki yöntemlerin üst düzey modüllerini ve `observe_code` öneklerini sağlayan dağıtımlar `excluded` listesine adıyla girer, sürümleri yazılmaz. Katalogsuz bir oturumda dışlanan yoktur. O durumda kullanıcının kendi paketinin sürüm farkı `packages different` olarak görünür ve adıyla raporlanır.
4. **Karşılaştırma.** `context` kuralıyla aynı: alan iki koşunun yalnız birinde varsa `unknown`. Herhangi birinde `complete` yanlışsa `unknown`. Sürümler ya da dışlanan dağıtımlar farklıysa `different`. Aksi hâlde `same`. Alan iki koşuda da yoksa koşul hiç eklenmez; eski izler eskisi gibi karşılaştırılır. Farklı sürümler `package_changes` altında `ad: önce -> sonra` biçiminde listelenir.
5. **Sınır.** En çok 1024 dağıtım yazılır. Sınır aşılırsa ya da üstveri okunamazsa `complete` yanlıştır.
6. **Şema.** `schemas/trace_run.schema.json` ve `src/ykn/tracing/events.py` alanı isteğe bağlı olarak tanır. `schema_version` 1.0 kalır. Bu değişiklikten önceki YKN sürümleri bilinmeyen alanı reddeder, yani yeni izleri okuyamaz.

## Uygulama engeli: katman kuralı

`tests/architecture/test_layers.py` içindeki `FORBIDDEN_MODULES`, `tracing` katmanında `importlib` kullanımını yasaklar (`test_layer_has_no_path_to_code_execution_or_the_network`). Bu yasak `importlib.metadata`yı da kapsar. Oysa `importlib.metadata` kod çalıştırmaz, yalnız kurulu dağıtımların üstveri dosyalarını okur. Yine de kural bilinçli ve kaba tutulmuş, bu yüzden değiştirmek sahibin kararıdır. İki yol var:

- (a) Dar istisna: `tracing` katmanında yalnız `importlib.metadata`ya izin verilir; `import_module` ve öteki `importlib` yolları yasak kalır. Kayıt otomatik olur.
- (b) Enjeksiyon: `ScientificSession(packages=...)` bir okuyucu işlev alır. Okuyucu `ykn.adapters` içinde durur, pytest eklentisi ve CLI onu verir. Kural değişmez; ama oturumu kendisi kuran kullanıcı okuyucuyu vermezse alan yazılmaz.

Öneri (a): kural kodu çalıştırmayı ve ağı engellemek için var. Üstveri okumak ikisini de yapmaz.

## Sonuçlar

- Bir bağımlılık güncellemesi artık "değişikliğin etkisi" gibi görünmez. Fark `packages different` olarak raporlanır ve çıktılar `undetermined` kalır.
- İz dosyası içe aktarılan dağıtımların adını ve sürümünü taşır. `platform` ve `machine` gibi bu da ortam bilgisidir. İz paylaşılmadan önce bunun bilinmesi gerekir.
- Test çalıştırıcısı gibi bilimsel olmayan bir dağıtımın sürüm farkı da koşulları ayırır. Bu temkinli bir yanılgıdır: sonuç `changed` değil `undetermined` olur.

## Reddedilen seçenekler

- Sürümleri `environment` içine koymak: yukarıdaki setuptools_scm sorunu.
- Kurulu bütün dağıtımları yazmak (`pip freeze` gibi): koşuyla ilgisi olmayan yazılımı listeler, iz büyür, karşılaştırma gürültülenir.
- Yalnız bilimsel kütüphanelerin bir listesini yazmak: listeyi kimin tutacağı ve neyin "bilimsel" sayılacağı belirsiz; içe aktarılan her şey koşuyu etkileyebilir.

## Kabul testi (uygulandığında)

- `tests/unit/test_trace_packages.py`: kayıt, dışlama, sınır, şema denetimi ve dört karşılaştırma sonucu (`same`, `different`, `unknown`, alan yok).
- `tests/integration/test_rerun_confirm.py` değişmeden geçer: alanın olmadığı eski izler eskisi gibi karşılaştırılır.
