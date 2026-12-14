---
id: 2026-12-14-kappler-volumes-6-7
date: '2026-12-14'
researchers:
- Trevor Goldsmith
- Claude (AI assistant)
tools:
- kind: ai-assistant
  name: Claude (AI assistant)
  detail: One session listed Oklahoma State University Library's digital Kappler through its CONTENTdm API, downloaded the page images of Volumes VI and VII and the 1975 supplement on a temporary GitHub job (Trevor approved it on Dec. 14, 2026), bound each in OSU's page order with img2pdf, stored the PDFs and wrote three records. The temporary workflow was removed after it ran.
- kind: archive
  name: Oklahoma State University Library, digital Kappler
  detail: CONTENTdm API (dmQuery, dmGetItemInfo, dmGetCompoundObjectInfo) and IIIF page images (/iiif/2/kapplers:<page>/full/2550,/0/default.jpg) at dc.library.okstate.edu, one page a second as its robots.txt asks. The same collection answers from the cloud at cdm17279.contentdm.oclc.org.
purpose: 'Trevor approved acquiring every gap in the corpus gap audit on Dec. 13, 2026 (research/analyses/2026-12-13-corpus-gaps.md). Gap rank 5 is Kappler: the site held Volume II, the Serial Set thread is storing Volumes I to V from GovInfo, and this session took Volumes VI and VII, which are not on GovInfo or the Internet Archive.'
queries:
- Which Kappler volumes OSU's digital collection holds, and in what form
sources_added:
- kappler-indian-affairs-laws-and-treaties-vol-6
- kappler-indian-affairs-laws-and-treaties-vol-7
- kappler-supplement-federal-regulations-1975
limits: 'The records are Unverified. OSU dates Volumes VI and VII 1971 (the end of the period they cover); the scanned title page prints no year. The PDFs are image-only until the OCR pass reads them. Volume VI is 1.18 GB, Volume VII 496 MB and the supplement 187 MB, because the page images are color JPEGs.'
---

# Kappler Volumes VI and VII

OSU's digital Kappler holds eight compound objects: Volumes I to VII and the 1975 supplement of compiled federal regulations. Each is a set of page images (JPEG 2000 scans at 600 dpi), not a PDF, so the job read each page's IIIF image at 2,550 pixels wide and bound them in OSU's order.

| Record | OSU item | Pages | Covers |
|---|---|---|---|
| `kappler-indian-affairs-laws-and-treaties-vol-6` | 29334 | 1,225 | Part I, laws relating to Indian affairs, Feb. 10, 1939 to Jan. 13, 1971 (pages 1-1221) |
| `kappler-indian-affairs-laws-and-treaties-vol-7` | 15839 | 484 | Parts II to V (proclamations, United States Code provisions, executive and departmental orders, tables of statutes affected) and the index to both volumes (pages 1223-1708) |
| `kappler-supplement-federal-regulations-1975` | 22347 | 164 | Federal regulations relating to Indians, 1975 |

The files are in the bucket under `kappler/`. OSU marks the collection No Copyright - United States and asks that copies acknowledge Oklahoma State University Library and its address, which the records do.
