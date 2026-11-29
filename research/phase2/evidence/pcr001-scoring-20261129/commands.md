# Scoring source qualification commands — 29 November 2026

No random seed applies. Python 3.14.4 was used for HTTP metadata requests and
SHA-256/MD5; system Swift/PDFKit extracted two small legend PDFs. No packages
were installed and no expression, response or raw-sequencing endpoint was read.

The exact request URLs, method/payload where POST was used, observed UTC times,
versions and response hashes are in `sources.json`. Requests used Python's
`urllib.request.Request`/`urlopen`; response bytes were hashed before JSON
parsing. Figshare `files[].computed_md5` is a provider assertion, except for the
two legend PDFs and subsequent source figures PDF whose MD5s were independently matched. S4 and S5
workbook checksums were **not** independently recomputed in this run.

Read-only request sequence:

1. GET versioned Figshare S5/S4 metadata and PMC paper URL. The direct PMC
   response failed content validation (browser challenge), although HTTP 200;
   the web reader separately supplied the article text.
2. GET aggregate GDC project metadata with `size=0`; then narrow to
   `Gene Expression Quantification`, again `size=0`, with facets
   `analysis.workflow_type,access,cases.samples.sample_type`. GET GDC status.
3. POST public Figshare article search:
   `{"resource_doi":"10.1158/2159-8290.CD-18-0349","page_size":100}`.
4. GET v1 metadata for articles `22533067`, `22533064`, `22533061`.
5. GET only legend file IDs `39996313` and `39996307`. The full figures PDF
   and both data workbooks were not fetched at this stage.
6. Read primary-source method/documentation URLs and execute the web search
   strings recorded in `sources.json`. GitHub `fetch_file` read the pinned
   `adeschen/SignatureHeatmap` README; no package code was run.
7. One subsequent bounded attempt fetched source figures file `39996310`
   outside Git, matched MD5 `e1cef1bb26a979398ea5e8d15b44afd4`, and scanned
   PDFKit page text for the anchored label regex
   `(?im)^\s*(?:Figure|Fig\.?)\s*S\s*8\b`. The PDF had 13 pages, with zero
   matching labels. No page was isolated, rendered or inspected; the attempt
   stopped. This source PDF contains patient-response plots, but none was
   viewed and no response magnitudes were extracted into analysis.

Actual local legend extraction command (output retained in the temporary
source working directory, not treated as a new authoritative source):

```sh
CLANG_MODULE_CACHE_PATH=/tmp/pcr001-swift-module-cache /usr/bin/swift -e 'import Foundation; import PDFKit; for name in ["22533067", "22533061"] { let doc = PDFDocument(url: URL(fileURLWithPath: "/tmp/pcr001-scoring-sources-20261129/legends-\(name).pdf"))!; print("SOURCE \(name) PAGES \(doc.pageCount)"); for i in 0..<doc.pageCount { print("PAGE \(i+1)"); print(doc.page(at:i)?.string ?? "") } }' > /tmp/pcr001-scoring-sources-20261129/legends.txt
```

The bounded S8 label scan used:

```sh
CLANG_MODULE_CACHE_PATH=/tmp/pcr001-swift-module-cache /usr/bin/swift -e 'import Foundation; import PDFKit; let root="/tmp/pcr001-scoring-sources-20261129/"; let doc=PDFDocument(url:URL(fileURLWithPath:root+"supplemental-figures-22533064.pdf"))!; let rx=try! NSRegularExpression(pattern:"(?im)^\\s*(?:Figure|Fig\\.?)\\s*S\\s*8\\b"); var hits:[Int]=[]; for i in 0..<doc.pageCount { let s=doc.page(at:i)?.string ?? ""; if rx.firstMatch(in:s,range:NSRange(s.startIndex...,in:s)) != nil { hits.append(i) } }; print("PAGE_COUNT \(doc.pageCount); S8_LABEL_MATCH_INDICES_ZERO_BASED \(hits)"); if hits.count == 1 { let p=doc.page(at:hits[0])!; try! (p.string ?? "").write(toFile:root+"s8-page.txt",atomically:true,encoding:.utf8); let out=PDFDocument(); out.insert(p,at:0); out.write(to:URL(fileURLWithPath:root+"s8-page.pdf")); print("ISOLATED_S8_PAGE \(hits[0]+1)") }'
```

Validation: `python3` parsed `sources.json` and both committed GDC JSON
responses, and recomputed their SHA-256; `git diff --check` passed. This checks
receipt integrity, not scientific reproduction.
