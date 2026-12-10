# Kaynaklar

Bu liste bir okuma ve uygulama kaynakçasıdır; sistematik tarama ya da özgünlük kanıtı değildir. "Denetim" sütunu, kaydın 10 Aralık 2026'da bir dış kayıtla karşılaştırılıp karşılaştırılmadığını söyler ([VERIFICATION.md](VERIFICATION.md)). Karşılaştırma yalnızca bibliyografik alanları kapsar: hiçbir çalışmanın tam metni okunmamıştır ve içerik hakkındaki ifadeler doğrulanmamıştır. Yayında kullanmadan önce yazar, başlık, yıl, yer, tanımlayıcı ve konum özgün kayıtla yeniden denetlenir.

## Bu öneriye en yakın araştırmalar

| # | Kaynak | Denetim |
|---|---|---|
| 1 | Halchenko, Y. O.; Visconti di Oleggio Castello, M. *DueCredit: automated collection of citations for software, methods, and data.* GigaScience 5 (suppl_1), 2016. DOI 10.1186/s13742-016-0147-0-l. [Sayfa](https://academic.oup.com/gigascience/article/5/suppl_1/s13742-016-0147-0-l/2965217); [uygulama](https://github.com/duecredit/duecredit) | Doğrulandı (yayıncı sayfası) |
| 2 | *In-code citation practices in open research software libraries* (2021). [Sayfa](https://www.sciencedirect.com/science/article/pii/S1751157721000109) | Doğrulanamadı (403; Crossref 429). v0.1'deki "73 kütüphane" sayısı denetlenmedi |
| 3 | Denney ve ark. *A Verification-Driven Approach to Traceability and Documentation for Auto-Generated Mathematical Software* (2009). [Kayıt](https://eprints.soton.ac.uk/271132/) | Doğrulanamadı (403) |
| 4 | Pimentel, J. F.; Paiva, A.; Lopez, J. P. ve ark. *The conception and evolution of noWorkflow.* Information Systems 145, 102830. DOI 10.1016/j.is.2026.102830. [Proje](https://github.com/gems-uff/noworkflow) | Doğrulandı (Crossref). Sayı tarihi 2027-04; kayıt 2026-11-20'de oluşturulmuş. v0.1 yılı 2026 veriyordu |
| 5 | Levinson, M. A.; Niestroy, J.; Al Manir, S. ve ark. *FAIRSCAPE: a Framework for FAIR and Reproducible Biomedical Analytics.* Neuroinformatics 20(1), 187–202. [DOI 10.1007/s12021-021-09529-4](https://doi.org/10.1007/s12021-021-09529-4). [Proje](https://fairscape.github.io/) | Doğrulandı (Crossref). Çevrimiçi 2021-07, basılı 2022-01 |
| 6 | *Recording provenance of workflow runs with RO-Crate* (2024). [PubMed](https://pubmed.ncbi.nlm.nih.gov/39255315/); [profil](https://www.researchobject.org/workflow-run-crate/) | Doğrulanamadı (çerez ara sayfası) |
| 7 | Smith, A. M.; Katz, D. S.; Niemeyer, K. E.; FORCE11 Software Citation Working Group. *Software citation principles.* PeerJ Computer Science 2:e86, 2016. [DOI 10.7717/peerj-cs.86](https://doi.org/10.7717/peerj-cs.86) | Doğrulandı (Crossref) |
| 8 | Ison ve ark. *EDAM: an ontology of bioinformatics operations, types of data and identifiers, topics and formats.* Bioinformatics 29(10), 2013. DOI 10.1093/bioinformatics/btt113. [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC3654706/); [ontoloji](https://edamontology.org/) | Dolaylı: alanlar 7 numaralı kaydın Crossref kaynakçasından alındı; PMC sayfası okunamadı |
| 9 | Mendes, A. I. S.; Ienasescu, H.; Andersen, C. A. T. ve ark. *bio.tools: an expanded web service for research software in the life sciences.* Nucleic Acids Research 54(W1), W4–W12, 2026. DOI 10.1093/nar/gkag420. [Sayfa](https://academic.oup.com/nar/article/54/W1/W4/8719435) | Doğrulandı (yayıncı sayfası) |

## Standartlar ve mühendislik kaynakları

Aşağıdakilerden sürüm ya da tarih bilgisi verilenler denetlenmiştir; diğerleri bu sürümde açılmamış başvuru adresleridir.

- **Python paketleme.** [PyPA kılavuzu](https://packaging.python.org/en/latest/); [src düzeni](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/); [pyproject.toml yazımı](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) (denetlendi: setuptools `>= 77.0.3`, SPDX `license` alanı).
- **PEP'ler.** [8](https://peps.python.org/pep-0008/), [440](https://peps.python.org/pep-0440/), [484](https://peps.python.org/pep-0484/), [561](https://peps.python.org/pep-0561/), [621](https://peps.python.org/pep-0621/), [639](https://peps.python.org/pep-0639/), [660](https://peps.python.org/pep-0660/).
- **Python sürümleri.** [Geliştirici kılavuzu sürüm sayfası](https://devguide.python.org/versions/) (denetlendi).
- **pip.** [`pip install`](https://pip.pypa.io/en/stable/cli/pip_install/) (denetlendi: v26.3 belgesi `--group` seçeneğini içerir).
- **Bilimsel Python.** [Scientific Python Development Guide](https://learn.scientific-python.org/development/); [pyOpenSci paket kılavuzu](https://www.pyopensci.org/python-package-guide/); [pytest iyi uygulamalar](https://docs.pytest.org/en/stable/explanation/goodpractices.html); [NumPy testing](https://numpy.org/doc/stable/reference/testing.html).
- **NASA-STD-7009.** [Standard for Models and Simulations](https://standards.nasa.gov/standard/nasa/nasa-std-7009) (denetlendi: sürüm B, değişiklik 1, belge tarihi 03/05/2024). Başvuru kaynağıdır; uygunluk iddia edilmez.
- **Köken ve üstveri.** [W3C PROV](https://www.w3.org/TR/prov-overview/); [CFF](https://citation-file-format.github.io/); [CodeMeta](https://codemeta.github.io/); [JSON Schema](https://json-schema.org/); [RFC 8785, JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785) (denetlendi: Haziran 2020, Informational).
- **Bibliyografik hizmetler.** [Crossref REST](https://www.crossref.org/documentation/retrieve-metadata/rest-api/); [DataCite API](https://support.datacite.org/docs/api); [arXiv API](https://info.arxiv.org/help/api/index.html); [Open Library API](https://openlibrary.org/developers/api).
- **Ölçüm ve birimler.** [JCGM yayınları](https://www.bipm.org/en/committees/jc/jcgm/publications) (GUM için aday kaynak; konum doğrulanmalı); [QUDT](https://qudt.org/).
- **Belgeleme.** [Diátaxis](https://diataxis.fr/).
- **Yayın güvenliği.** [Trusted publishing](https://docs.pypi.org/trusted-publishers/); [SLSA](https://slsa.dev/); [SPDX](https://spdx.dev/); [ASV](https://asv.readthedocs.io/).
- **CI eylemleri.** [actions/checkout](https://github.com/actions/checkout/releases/latest) v7.0.1, [actions/setup-python](https://github.com/actions/setup-python/releases/latest) v7.1.0, [actions/upload-artifact](https://github.com/actions/upload-artifact/releases/latest) v7.0.2 (denetlendi).

## Hedef kütüphaneler

v0.1, Astrostuff/Kozmos kaynak mimarisi için dört dosyayı (`src/kozmos/_sources.py`, `tests/test_source_rule.py`, `bibliography/verify.py`, `plan/06_architecture/02_code_standards_and_source_citation.md`) ve Uncertis için `Stats-Lab` deposunu gösteriyordu. Bu depolar bu sürüm hazırlanırken açılmamıştır; bu paket onların güncel kodunun denetimi değildir. Geçişin ilk adımı bu dosyaların güncel hâlini okumaktır ([adoption/01_migration.md](adoption/01_migration.md)).

## Açık literatür görevleri

Araştırma gönderiminden önce şu alanlar sistematik olarak karşılaştırılır: doğrulanmış sayısal hesap, aralık ve afin aritmetik, hedefe yönelik hata kestirimi ve eşlenik çözümleme, gerileme testi seçimi, artımlı güvence, köken yarı halkaları, bilimsel iş akışı tip sistemleri, program dilimleme, matematikten koda biçimsel izlenebilirlik, ispat taşıyan hesaplama, ajanlar için araç keşfi ve anlamsal getirme. Bu kısa listede bulunmaması bir çalışmanın var olmadığını göstermez. Tarama protokolü [research/01_related_work.md](research/01_related_work.md) içindedir.
