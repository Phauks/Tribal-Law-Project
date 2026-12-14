# Better OCR, and what it costs to process everything

Thread "Improve OCR and lower processing cost," Dec. 13, 2026. Trevor asked: "we need to improve our OCR before we run through everything. i worry about the total cost of processing this, can we not make it run through a cloudflare worker for processing?" and then "what about a cloudflare container?"

## Short answer

The OCR costs nothing today and should keep costing nothing. The repository is public, and "use of the standard GitHub-hosted runners is free and unlimited on public repositories" ([GitHub-hosted runners reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). The same work on a Cloudflare Container would cost about $65 for the pages we need now and about $270 for every scanned page we hold. A plain Worker cannot run it at all. The only step that costs money is the planned summary pass, and the cheapest good option for it is Claude Haiku 5.5 through the Batch API, about $94 for every Serial Set document read whole, plus about $21 for an Opus check of 2%.

The OCR itself is now better. A newer engine, PaddleOCR's PP-OCRv6 small models, replaces the old RapidOCR models in our vote. On the 28 benchmark pages where our reader really failed, misread words fell from 15.0% to 8.6%, the reader found 17% more well-read words, sideways pages went from 23.2% to 2.2%, and each page takes about half the CPU time it did (14.1 seconds a core, from 30.9).

## Where our OCR still failed

The Dec. 4–5, 2026 pass logged 46,563 page readings in `research/ocr/`. Of the pages with 60 or more words, 11,742 still had more than 5% of words misread and 8,054 more than 10%; 5,855 of those are Serial Set pages. A benchmark of 50 of the 10% pages, drawn at random by collection, is in `research/ocr/benchmark/2026-12-13-pages.csv`, each page labeled with its kind from a look at the page.

Only 28 of the 50 are real failures. Thirteen are tables whose dotted leaders tesseract reads as gibberish, sometimes as real words ("RAMP ORUS = csc ta ee Vocals eat Sun" for "Railroads . . . . ."). Four are set sideways, or have sideways columns, which tesseract reads as nonsense. Thirteen are faint, speckled or low-resolution typewriter or print pages (constitutions, Indian Claims Commission decisions, 1970s–1990s hearings scanned at 150 dpi). One is a handwritten Russian letter.

The other 22 are pages the measure cannot judge: Choctaw and Mvskoke laws, lists of Native names, Spanish land grant papers, Federal Register directories of names and email addresses, and a map. They read well already; `word_check.py` counts every Native word, name and address as misread. So the 8,054 figure overstates the real damage by about four tenths.

## What was tried

Every change was scored with `scripts/review/word_check.py` on the same pages. Single-engine runs are on the 28 failing pages.

| Reading | Misread | Well-read words | Seconds a page (one core) |
|---|---|---|---|
| Publisher's text layer | 19.3% | 3,711 | n/a |
| Our earlier vote (Dec. 4) | 15.0% | 4,206 | 30.9 |
| Tesseract, fast models (Ubuntu's), show-through removed | 18.8% | 3,942 | 2.0 |
| Tesseract, best models, show-through removed | 18.6% | 3,535 | 7.1 |
| Tesseract, best models, Sauvola binarization | 15.8% | 3,577 | 7.3 |
| Tesseract, best models, page rotation detected first | 18.6% | 3,374 | 8.2 |
| PaddleOCR PP-OCRv5 mobile | 19.5% | 3,325 | 12.9 |
| PaddleOCR PP-OCRv6 small | 12.0% | 3,999 | 10.8 |
| PaddleOCR PP-OCRv6 medium (16 pages only) | 7.5% (small: 8.6% on the same 16) | about the same | 130 to 142 (small: 6, timed alone on the same pages) |
| **New vote: tesseract + PP-OCRv6 small + text layer** | **8.6%** | **4,913** | **14.1** |

Tesseract's best models and its binarization options moved little and cost three times the time. Tesseract's own page-rotation check missed the sideways pages, because a page with a level header and sideways columns looks level to it. PP-OCRv6 small was the clear winner: it reads speckled and faint typewriter pages tesseract garbles, it reads table labels without the leader gibberish, and its text-line finder sees when lines run up the page. The medium model was about a point better on the pages it finished but more than twenty times slower on a CPU, so it was stopped. A second timing on Dec. 14, one page at a time with nothing else running, confirmed the gap: medium took 142 and 129 seconds on two pages that small read in 5.8 and 6.0 seconds (text finding 12 times slower, line reading about 25 times). The first timings ran four readers at once on four cores, which roughly doubled every engine's time, so the per-page seconds in this table overstate a lone reader's by about that much; the comparisons between engines hold.

Surya and other transformer readers were not run: they need a GPU to run at a useful speed, and GitHub's free runners have none.

## The new reader (`scripts/law/ocr_vote.py`)

PaddleOCR PP-OCRv6 small, through RapidOCR 3.10.1 on ONNX Runtime with one thread, replaces RapidOCR 1.2.3 as the second engine. Its models ship inside the package, so the GitHub job needs nothing more than the new `pip install` line.

Its lines are put in reading order: columns are found from gutters no line crosses, a heading or table row that spans the columns ends a stretch, and cells side by side at one height are joined on one line, so table rows keep their label with their amount.

When most of a page's text sits in lines taller than they are wide, the page is turned a quarter each way, and the way PaddleOCR reads better wins; every engine then reads the turned page. A 1987 Federal Register page went from 39 well-read words and 60% misread to 629 words and 0.2%.

PaddleOCR's reading becomes the base of the vote when it scores better than tesseract's, counting well-read words less twice the misread ones in any case (`word_check.misread_any_case`). The lowercase measure alone cannot see tesseract's capitalized leader gibberish. Otherwise tesseract's reading stays the base, and the vote mends it from the others as before. Native-language pages are still left unvoted.

By kind, on the benchmark (misread, from the earlier vote to the new one): tables 14.0% to 10.3%; sideways pages 23.2% to 2.2%; faint, speckled or low-resolution pages 14.2% to 9.9%; pages the measure cannot judge 21.9% to 21.7%; the handwritten Russian page unchanged at 45.7%. Three table pages (Serial Set claims and disbursement tables) still read worse with tesseract's leader words than PaddleOCR's text, because PaddleOCR finds fewer lowercase words on them and the measure cannot tell the gibberish from words.

To rerun the benchmark after any change: `python3 scripts/review/ocr_benchmark.py`.

## A vision model for the worst pages

Workers AI has no OCR model as such; its image-to-text models are LLaVA 1.5 and Moondream 3.1, and Llama 3.2 11B Vision, Llama 4 Scout, Mistral Small 3.1 and Inkling 2 Small accept images ([Workers AI models](https://developers.cloudflare.com/workers-ai/models/)). Its `toMarkdown` returns a PDF's text layer and describes images; it does not OCR a scanned PDF ([how it works](https://developers.cloudflare.com/workers-ai/features/markdown-conversion/how-it-works/)).

Four pages were read with Llama 4 Scout and Mistral Small 3.1 on Dec. 13, inside the free daily allowance (about 110 neurons a page, so about $0.0012 a page beyond it). Both read fluently, and both invented words: on a Tule River constitution page, Llama 4 Scout titled the bylaws "Tuolumne Indian Tribe" and Mistral "Trinity River Indian Tribe," and Llama changed "at least 30 percent" to "at least one-third." Taken as the text, that would put false words into a nation's constitution.

As an extra reading in the vote it is safe and useful. The vote only replaces a misread word with a close word another reading has in the same place, so on that page the model's reading mended 26 words (misread 18.3% to 11.5%), and "Tuolumne" did not get in. That is the only way a vision model should touch the text.

## What processing everything costs

Pages: the 1,806 Serial Set documents coming from the University of Oklahoma, at the Serial Set's average of 84.4 pages a document (470,515 pages in 5,572 documents, `research/serial-set/documents.csv`), are about 152,000 pages, and their scans may have no text layer, so every page is read. The 11,742 pages still over 5% are re-read. That is about 165,000 pages now. Re-reading every Serial Set page, the OU pages and the 45,000 pages read earlier would be about 670,000. At 14.1 seconds a core a page:

| Where the OCR runs | 165,000 pages | 670,000 pages | Notes |
|---|---|---|---|
| GitHub runners (our job `ocr-scans.yml`) | $0 | $0 | Free and unlimited on public repositories; 4 CPUs and 16 GB a runner ([reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)); 20 jobs at once on the Free plan ([limits](https://docs.github.com/en/actions/reference/limits)), about 20,000 pages an hour, so about 8 or 33 hours. Each job may run 6 hours. |
| Cloudflare Container, standard-4 (4 vCPU, 12 GiB, 20 GB) | about $65 | about $265 | $0.00002 a vCPU-second of active CPU, $0.0000025 a GiB-second and $0.00000007 a GB-second provisioned, past 375 vCPU-minutes, 25 GiB-hours and 200 GB-hours a month included in Workers Paid ([Containers pricing](https://developers.cloudflare.com/containers/pricing/), [instance types](https://developers.cloudflare.com/containers/platform/limits/)). About $0.0004 a page. Each container also bills a Durable Object. Needs a container image, a Worker and Workers write permission, which the connector lacks. |
| Plain Worker | not possible | not possible | 128 MB memory an isolate and no native programs ([limits](https://developers.cloudflare.com/workers/platform/limits/)); one 300 dpi page image and the models alone exceed it. Its CPU price, $0.02 a million milliseconds ([pricing](https://developers.cloudflare.com/workers/platform/pricing/)), is the same $0.00002 a second as a Container's. |
| Workers AI vision model as the reader | about $200 | about $800 | About 110 neurons a page at $0.011 a thousand neurons, past 10,000 free a day ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)). It invents words, so it is not a reader. |

A vision model as an extra vote on the pages still poor after the new OCR is cheap either way. Workers AI's free 10,000 neurons a day cover about 90 pages a day. Claude Haiku 5.5 through the Batch API would cost about $0.0003 a page, about $1.50 for 5,000 pages, reckoned from the image token rule (a 1,236 by 1,600 page is ⌈1,236/28⌉ × ⌈1,600/28⌉ = 2,610 tokens, [vision](https://platform.claude.com/docs/en/build-with-claude/vision)) at $0.05 a million input tokens and $0.25 output ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)); it was not tried here, as there is no Anthropic key.

Summaries of every Serial Set document (7,378 documents with the OU ones, about 622,000 pages at about 800 tokens a page, measured on 25 served texts; 689 documents are longer than 100,000 tokens), with 800 tokens of instructions and 600 tokens of output a document. Every document is read whole: Trevor ruled on Dec. 14, 2026, "we are not cutting documents to review them . . . we are not cutting at 90k tokens, full stop."

| Model | Every document, read whole |
|---|---|
| Claude Haiku 5.5, Batch API ($0.05 / $0.25 a million tokens; $0.25 / $1.25 for prompts over 100,000) | $94 |
| Claude Haiku 5.5, standard | $189 |
| Gemma 4 26B on Workers AI ($0.10 / $0.30) | $52 |
| Llama 4 Scout on Workers AI ($0.27 / $0.85) | $140 |
| Inkling 2 Small on Workers AI ($0.30 / $1.00) | $156 |
| gpt-oss-120b on Workers AI ($0.35 / $0.75) | $180 |
| Opus 5.5 check of 2% (147 documents), Batch API ($2 / $10) | $21 |

Haiku 5.5 and Opus 5.5 read 1 million tokens at once ([Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview), [models overview](https://platform.claude.com/docs/en/models/overview)). Only 24 documents are longer (the longest about 1.3 million tokens); each is read in consecutive parts and the parts' notes summarized together, so no page is skipped. The Workers AI models read far less at once, so most long documents would go through them in many parts, and Gemma 4's lower price would come with that extra step.

Workers AI prices are from its [pricing page](https://developers.cloudflare.com/workers-ai/platform/pricing/); Claude prices from [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing). The Workers AI free allowance (about $0.11 of neurons a day) does not matter at this size. These are reckonings from page counts, not measured runs.

## Recommendation

Keep the OCR on GitHub runners with the new reader: it is free, it is already built, and 165,000 pages take about 8 hours on 20 free runners at once. Move it to a Cloudflare Container only if the repository ever goes private: GitHub would then bill $0.006 a minute for a 2-core runner ([runner pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing)), about $115 for the 165,000 pages, and a Container at about $65 would be cheaper. Do not use a vision model as the reader; if Trevor wants the last poor pages better, let one vote on them only, and label those texts "Unverified." Run the summaries with Haiku 5.5 through the Batch API, every document read whole, after a 50-document pilot, with the key in Cloudflare; no model runs without Trevor's go-ahead.

Handwritten pages (the Russian-American Company letters and the like) are not worth machine reading at all; a person should transcribe them, or they should stay scan-only.
