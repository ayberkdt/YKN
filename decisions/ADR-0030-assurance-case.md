# ADR-0030: Kayıtlı şüpheler ve güvence vakası

Durum: Önerildi (2026-12-22) · Tarih: 2026-12-22 · Karar sahibi: depo sahibi

## Bağlam

Denetim raporu bir iddianın hangi kayıtlarla desteklendiğini satır satır verir. İki şey eksikti.

Birincisi, kayda ait olmayan itirazın yeri yoktu. Bir kayıt `disputed` işaretlenebiliyordu; "bütün sınama noktaları eğitim ızgarasının üstünde olabilir" gibi, bütün testler geçerken iddianın neden yine de yanlış olabileceğini söyleyen bir şüphe ise yalnızca konuşmalarda kalıyor, iddia `supported` görünmeyi sürdürüyordu.

İkincisi, rapor bir gerekçe gibi okunmuyordu. Tez jürisi ya da hakem şu sırayla sorar: ne iddia ediliyor, nerede geçerli, neye dayanıyor, neyi varsayıyor, karşısında ne var. Bu sıra rapor alanlarına dağılmıştı.

## Kaynaklar ve okunma derecesi

Ayrıntı: [literatür notu](../research/04_literature_2026-12.md), "Yedinci tur".

| Kaynak | Okunan yer | Ne için |
|---|---|---|
| Bloomfield ve Rushby, Assurance 2.0, arXiv:2004.10474 | Şüphe (defeater) ve karşı vaka bölümleri; metin çıkarma aracının aktarımından | Şüphelerin bir tehlike günlüğü gibi kaydedilip çözülmesi; doğrulama yanlılığına karşı karşı kanıt aramak |
| Bloomfield ve Rushby, Assessing Confidence with Assurance 2.0, arXiv:2205.04522 | Bölüm 1.3, 1.4, 2.1 ve 2.1.1; aktarım | Çözülmemiş şüphe varken üst iddianın doğru sayılmaması; kalan riskin ayrıca belirtilmesi |
| gsn2x belgeleri ve kodu (GitHub, 9effad8) | `doc/src/checks.md`, `doc/src/yaml_syntax.md`, `doc/src/ext_dialectic.md`, `doc/src/adv_formatting.md`, `src/gsn/validation.rs`, `src/gsn/check.rs`; `src/dirgraphsvg` altında `nodes.rs`, `util/markdown.rs`, `util/wrap_words.rs`; özgün metin. Aynı işlemeden derlenen 4.3.2 sürümü çalıştırıldı | GSN öğeleri, aralarında izin verilen bağlar, karşı hedef, metnin çizime nasıl geçtiği |
| GSN Community Standard, sürüm 1 (2011) | Bölüm 1.2.4, 1.2.5, 1.3 ve 1.4; aktarım | Öğelerin tanımı ve izin verilen bağların listesi |
| Hawkins ve Kelly, A Software Safety Argument Pattern Catalogue | Ek A.1, s. 29; sayfanın kendisi | Hedeflerin alt iddialara bölünüp en sonda kanıta bağlanması |
| Astah System Safety el kitabı | "Model Elements in GSN" sayfası; sayfanın kendisi | Aynı bağ listesinin bir aracın belgesindeki karşılığı |
| GSN Community Standard, sürüm 3 | açılmadı (yayımcı otomatik erişimi kapatmış) | – |

## Karar

1. **Şüphe belgesi.** `[tool.ykn] doubts` ile gösterilen `ykn-doubts/1` dosyaları şüpheleri bir iddiaya ya da bileşime bağlar. Her şüphenin kimliği, metni, sahibi ve durumu vardır:

    | `status` | Gereken | Etki |
    |---|---|---|
    | `open` | – | İddia `supported` olamaz, `review_required` olur (`SE4022`) |
    | `answered` | `answer`, `answered_by`, `evidence`: yanıtlayan kayıtlar | Adı geçen bütün kayıtlar sayıldığı sürece kapanır. Biri bayatlar ya da geri çekilirse şüphe yeniden açılır (`reopened`) |
    | `accepted` | `answer`, `answered_by` | İddia desteklenebilir; şüphe `release` notlarında ve vakada kalan risk olarak durur |

    Bir kaydın şüpheyi gerçekten yanıtlayıp yanıtlamadığı `answered_by` alanındaki kişinin hükmüdür; denetim yalnızca kaydın hâlâ sayıldığına bakar.

    Şüphe yalnızca bazı durumlarla ilgiliyse bunu iddia kapsamının biçimiyle `scope` alanında söyler (23 Aralık 2026'da eklendi). İddia bütün hedefi hakkında olduğu için yine `supported` olmaz. Şüphenin dışında kalan bir noktada ise gösterilene güvenilebilir: `ykn verification assertable --at` o noktada `established_here` diyebilir. Hedefi şüpheli bölgenin dışına daraltmak şüpheyi iddiadan ayırır; şüphe kayıtta ve notlarda kalır. Bileşim hakkındaki şüphe kapsamına bakılmadan bütünü tutar.

2. **Kapsamsız açık şüphe her yerde geçerlidir.** Böyle bir şüphesi olan iddia, sınanmış bir noktada bile `established_here` olmaz. Aynı kural eksik olduğu bilinen günlük için de uygulanır ([ADR-0028](ADR-0028-log-checkpoints.md)). Okunamayan bir şüphe dosyası açık şüphe içeriyor olabilir; bu durumda hiçbir iddia `supported` olmaz.

3. **Güvence vakası.** `ykn verification case [--about ID] [--output DOSYA]` denetim raporundan GSN öğeleriyle bir gerekçe üretir: hedef (iddia ya da bileşim), strateji (gereksinim ya da varsay–güvence toplamı), stratejinin altında her kanıt türü için bir alt hedef, çözüm (o türden sayılan geçen kayıtlar), bağlam (kapsam, sürüm, hiçbir kaydın göstermediği güvence boyutları), varsayım (yöntem koşulları, oracle ile paylaşılan bağımlılık, eşitsizliğin iddiayı doğru aktardığı) ve karşı hedef (kalan kayıt, `conditional` hüküm, ortak neden, eksik günlük, şüphe).

    Bağlar okunan kaynakların en darına uyar. Standardın birinci sürümünde bir strateji yalnızca hedefle desteklenir, kanıta bağlanan her zaman bir hedeftir (bölüm 1.2.5). gsn2x stratejiden doğrudan çözüme bağı da kabul eder. 23 Aralık 2026'ya kadar vaka bu ikinci yapıyı kullanıyordu; kanıt türü başına alt hedef o gün eklendi. Eksik kanıt da artık bir iddia cümlesiyle, geliştirilmemiş alt hedef olarak yazılır: "bu iddia hedefinin tamamında `code_test` ile gösterilmiştir". Neyin eksik olduğunu açık noktalar listesi söyler ve her açık nokta ilgili iddianın kimliğini taşır.

    Hedefin yalnızca bir parçasını tutan geçen kayıtlar da vakadadır (24 Aralık 2026'da eklendi). Türlerinin alt hedefi "hedefinin bazı parçalarında gösterilmiştir" der, altındaki her çözüm tuttuğu durumu yazar. Geliştirilmemiş alt hedef bu durumda bütün hedefi değil eksik kalan durumları ya da aralıkları adlandırır; en çok üçü yazılır. Kayıtlar hedefi aralarında tamamlıyorsa cümle "bütün hedefinde, parça parça" olur.

4. **Vaka görünümdür.** Yeni hüküm vermez ve kanıt eklemez. Başında açık kalan noktalar, ardından bir kişinin bilerek açık bıraktığı şüpheler ve denetimin bakmadıkları gelir. Desteklenmeyen her iddianın vakasında en az bir açık nokta bulunur. Tek bir güven puanı üretilmez.

5. **Biçimler.** Bütün projenin vakası 2.000 satırı aşıyorsa ekrana basılmaz; öğe ve açık nokta sayısı ile `--about` ve `--output` seçenekleri yazılır. Çıktı biçimleri Markdown, JSON (`ykn-assurance-case/1`) ve gsn2x'in okuduğu öğe haritası (`.gsn.yaml`; içerik JSON'dur, JSON aynı zamanda YAML 1.2'dir).

6. **Çizimdeki metin iddianın metnidir** (23 Aralık 2026'da eklendi). gsn2x öğe metnini gevşek Markdown olarak okur ve kaçış tanımaz. Boşluktan ya da noktalama işaretinden sonra gelen `*` ve `_` vurgu sayılıp silinir: `4.0 * q * 10.0` çizimde `4.0 q 10.0` olur. Markdown bağlantısı olarak yazılmış bir adres görünmez. ASCII dışı bir karakterden sonra gelen `*`, `_` ya da adres programı çökertir (`σ_x`). `.gsn.yaml` bu yerlerde `*` için `∗` (U+2217), `_` için `ˍ` (U+02CD), adresten önce bir boşluk yazar. Komut kaç metnin böyle yazıldığını söyler; metnin aslı `.md` ve `.json` biçimlerindedir.

7. **Aracın okuyamayacağı dosya söylenir** (23 Aralık 2026'da eklendi). gsn2x 4.3.2 bir dosyada en çok 250.000 YAML düğümü okur. Daha büyük bir vakada komut düğüm sayısını ve `--about` seçeneğini yazar; dosya yine üretilir.

## Reddedilen seçenekler

- **Yalnızca aracın gerçekten bozacağı metni değiştirmek:** bunun için aracın ayrıştırıcısını YKN'de yinelemek gerekirdi. Kural vurgu açabilecek her işareti değiştirir; bu yüzden tek çarpımlı bir formülde de `∗` görünür.
- **Vakayı elle yazdırmak:** elle yazılan gerekçe koddan ve kanıttan kopar. Buradaki her öğe her seferinde rapordan türetilir; elle yazılan tek şey şüphelerdir.
- **Olasılıksal güven hesabı:** girdileri uzman kanaati olurdu ve kapsamları farklı kayıtları tek sayıda toplardı.
- **Şüpheyi `disputed` olayı olarak yazmak:** o olay bir kayda aittir. Şüphe çoğu zaman kayıtların hiçbirinin bakmadığı bir şeyle ilgilidir.
- **Ajanın şüphe kapatması:** şüphe açmak herkese açıktır; `answered` ve `accepted` bir kişinin adımıdır ([ajan kuralları](../agents/skills/ykn/SKILL.md)). Denetim kimliği doğrulayamaz, değişiklik Git geçmişinde görünür.

## Kapsam dışı ve açık kalanlar (`pending`)

- gsn2x'in yalnızca 4.3.2 sürümü denendi (V-152). CI'da araç kurulu değildir; aracı çalıştıran testler orada atlanır. Araçsız koşan testler belgelenmiş kuralları (V01–V06, V10, V12, C01–C04, C08, C13, C14) ve metin kurallarını yeniden yazılmış biçimleriyle sınar; bağlarda gsn2x'in listesini değil standardın daha dar listesini uygular.
- Yerleşim aracındır. Birkaç hedefin paylaştığı bir bağlama giden çizgiler başka kutuların üstünden geçebilir; 64 haneli özet, bulunduğu kutuyu genişletir.
- Karşı hedef ve karşı çözüm standardın üçüncü sürümündeki bir genişletmedir. Bu sürüm açılmadığı için kuralları yalnızca gsn2x belgelerinden bilinir.
- GSN'in modüler ve kalıp genişletmeleri kullanılmaz.
- Vakanın bir jüri ya da hakemle denenmesi.

## Geri alma

`doubts` anahtarı kullanılmadığında denetim sonucu değişmez. Vaka `ykn.reporting.case` modülündedir ve başka hiçbir şey ona dayanmaz.

## Sonuçlar

- Yeni bağımlılık yoktur. İddia ve bileşim satırlarına `doubts`, iddia satırlarına `held` eklendi. Politika tablosu 18 satırdır.
- Kanıt: `tests/unit/test_doubts.py`; `tests/integration/test_case_command.py`: şüphe durumlarının denetimdeki etkisi, 60 rastgele günlükte vakanın GSN kurallarına uyması, desteklenmeyen iddianın en az bir açık noktası olması, sayılan her kaydın vakada tam bir kez yer alması ve metinlerin çizime değişmeden geçmesi. Araçla deneme V-152'dedir.
- Bu işin testi, gereksinimi `all_of` ya da `any_of` olan iddiaların denetimi çökerttiğini ortaya çıkardı; düzeltme ayrı bir işlemededir (`1a21856`).
