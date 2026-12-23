# Analysis population and sensitivity analyses

**Status: DRAFT, second version (22 December 2026; the rule on true stories and the figures brought up to 23 December).** The direction was decided by Sujin Kang on 22 December ("권고
방향 정해서, 진행해주세요": the stricter choices advised on 15 December). It is still a draft: it binds nothing until
the three authors have seen it and it is deposited with a date (section 7). Once deposited it is not changed; a later
change is a deviation, recorded with its date and reason. It is fixed **before any reuse stage runs on the corpus**,
so that no choice below can be made with a result in view. Figures are those of the candidate `1.0rc-2026-12-23`
and are replaced by those of the analysis version when it is named.

## 1. What this page is for

The registered protocol (CHR-2026-0073, `main.tex`) describes one story-level corpus and one analysis. Building the
corpus has shown where it is uncertain: stories typed as features, records that hold more than one piece, issues the
newer assembly rules could not be installed on, magazines whose stories are presented as true. None of these could be
repaired to a measured standard for corpus 1.0. Each is marked in the release instead. This page says which records
the registered analysis runs on, and which re-runs show whether the marked uncertainty bears on the result.

## 2. The corpus version

- **Names.** A snapshot shared before the freeze is `1.0rc-<date>`. **`1.0` is the one version the registered
  analysis runs on.** A release that has been shared is never rewritten; a corrected corpus is a new label.
- **The analysis version is named in the Stage 1 revision.** When the revised protocol goes back to the journal, it
  states the label, the commit and the sha256 values of the manifest, so that the reviewers assess the corpus the
  analysis will use. The release is deposited at the same time (Zenodo, restricted if need be) so that its date can
  be checked from outside.
- **Until then** the corpus may be refined under two rules: no refinement is guided by a reuse result (no reuse
  stage runs on the corpus before acceptance), and a remedy is applied only if it was checked on unread material
  against a bar set beforehand and passed it.
- **After in-principle acceptance** a change to the corpus is a deviation from the registered protocol: it is put to
  the editor before it is used, or it goes into a version 1.1 whose analyses are reported as exploratory.

## 3. The main analysis population (P0)

The records of `stories.jsonl` with **type "story"**, from **magazine issues** (kind "magazine") that are in the
approved list and not set aside.

| question | answer for P0 | where it comes from |
|---|---|---|
| Which items? | magazine issues in the corpus; set-aside items are out whatever their class | `issues.csv`: `status`, `kind` |
| Which records? | type "story"; a serial's instalments are one work | protocol, section 2; the cross-issue pass |
| Books and volumes? | not units of the population; a book is the other side of a reuse match and is reported as such | decision of 21 October 2026 (`docs/decisions.md`) |
| Paratext? | `parallel.jsonl` is not searched for reuse | protocol, section 2 |
| Undated issues? | kept; left out of dated analyses, coverage reported | protocol, section 2 |
| OCR quality? | no record is excluded by it; `ocr_quality` enters as a condition | protocol, sections 2 and 4.1 |
| Reprints? | consolidated under the earliest witness and reported apart | design, section 7 |
| Author? | `author_id` (the printed name with the reviewed merges of misread forms). Pseudonyms and house names are resolved in the author table from the reference works, which follows the freeze | protocol, section 4.1; design, section 6 |
| Records marked `story_likely`, `merge_suspect`? | `story_likely` records are features: **out** of P0. `merge_suspect` story records are stories: **in** P0 | section 4 |
| Issues at earlier rules, issues with an incomplete reading? | **in** P0 | section 4 |
| Magazines of true stories? | **in**: a magazine that tells true cases as stories is narrative prose of the pulp market and belongs to the corpus; news and reportage do not (decision of 23 December 2026, one rule for every title). The titles presented as true are a named group, and S4 runs without them | `docs/true-story-magazines.md` |

P0 is the corpus as the protocol describes it, with nothing removed for convenience. The marks do not change it.

**Uniform processing.** Every issue of P0 has gone through the same stages. The issues read anew in December 2026
(a fault of the first run's imaging) were checked by the model like the rest on 22 December (108 of 108). Where an issue could not be brought to the common state — the issues the continuity guard holds at
earlier rules — it is marked, and S3 tests it.

## 4. Sensitivity analyses, fixed in advance

Each is the registered analysis run again, with the same settings file and seeds, on a population that differs from
P0 in one stated way.

| | population | why | size in the candidate |
|---|---|---|---|
| **S1** | P0 **plus** the records marked `story_likely` | long narrative features, most of them stories the assembly typed as features (read on unread samples: 89 of 100 in the listed issues, 78 of 100 elsewhere — under the bar of nine in ten, so nothing was retyped). They are unevenly spread: their share of story words rises from 2 % in the 1900s–1910s to over 5 % in the 1940s–1950s | 1,319 records, 19.0 million words, 919 issues (4.5 % of story words) |
| **S2** | P0 **without** the story records marked `merge_suspect` | the contents page shows another story beginning inside the record: two works counted as one would inflate reuse between "one" story and others, and blur authorship. The mark's precision has not been measured by a reading | 264 story records, 2.4 million words, 240 issues |
| **S3** | P0 **without** the issues live at earlier rules | the continuity guard refused the installation of rules 2.15 on them; they keep records of rules 2.5–2.14 with the paratext post-process. Tests whether the mixture of rule versions matters | 462 of 5,936 magazine issues |
| **S4** | P0 **without** the titles presented as true | they are in the corpus as narrative prose (decision of 23 December); a reader who would draw the line at truth can see what follows from it. The list is fixed in `docs/true-story-magazines.md` before the version is named | 96 issues once the returns of 23 December are all applied: detective and crime titles 55 (True Detective Mysteries 28), Ghost Stories 17, confession titles 21, men's titles 3. The 88 of them in this candidate: 1,297 story records, 5.7 million story words (1.4 % of the story words) |
| **S5** | P0 **without** the issues whose reading is incomplete | OCR status other than `complete`, and issues with pages lost at the source (`pages_lost_at_source`) | 2 issues (one `recognition_incomplete`, one `low_text_yield`) + 2 with lost pages (1 and 3 pages) |

Not a sensitivity analysis, because the protocol already carries it: OCR quality (a condition of the model), masked
against full-text topic similarity (both reported), the parameter grid of the settings file.

Dropped from the first draft: a sixth analysis without the issues not checked by the model. The check was run
instead, and no issue failed it.

## 5. What is reported

- The main results on P0, as registered.
- For each of S1–S5: the reuse inventory's size, the background distributions and the historical-variation model's
  estimates beside those of P0, in one table, **whatever they show**. No analysis is added, dropped or re-defined
  after its result is seen; one that cannot be run is reported as not run, with the reason.
- A sensitivity analysis is said to **bear on a result** when the estimate's direction changes or its interval no
  longer overlaps that of P0. That wording is fixed here so that it is not chosen afterwards.
- **Anything not fixed on this page or in the protocol is exploratory** and is labelled so wherever it is reported.
- The numbers of this page for the analysis version: records and words of P0 and of each population, by decade.

## 6. What the authors have already seen of the data

The protocol was submitted on 5 October 2026. Two rehearsals of the reuse stages ran on the unfrozen corpus after
that (15–17 and 27–28 October), and their output was read. What was run, what was seen and what it was used for is
set out in `statement-on-reuse-rehearsals` (draft of 22 December), which goes to the journal with the Stage 1
revision. None of S1–S5 was chosen from a reuse figure: each comes from a property of the corpus's construction
that is measured without comparing stories.

## 7. Before this page binds

1. Prof. Tenen and Heejin Kim read it and agree, or change it.
2. It is deposited with a date (OSF or Zenodo, embargoed if need be) together with the statement on the rehearsals.
3. Its content goes into the Stage 1 revision — the population and S1–S5 in the analysis plan or a supplement — and
   the cover letter of the revision says what was added and why.
4. Where it is unclear whether something is a deviation, the editor is asked.

Open at this writing: the eight issues returned on 23 December from the class "not a fiction magazine" to be taken
into a candidate; then the last candidate and the figures of this page.

## 8. Figures of the candidate, by decade

From `tables/by_decade.csv` of `1.0rc-2026-12-23` (magazine issues; story words; share of `story_likely` words if
all were stories; `merge_suspect` story records; issues at earlier rules; stories with `ocr_quality` under 0.90).

| decade | issues | story words | story_likely share | merge-suspect stories | earlier rules | stories under 0.90 |
|---|---|---|---|---|---|---|
| 1890s | 18 | 692,411 | 0.373 | 0 | 3 | 0 |
| 1900s | 91 | 9,100,983 | 0.021 | 3 | 7 | 9 |
| 1910s | 314 | 34,437,429 | 0.021 | 23 | 27 | 24 |
| 1920s | 939 | 82,987,800 | 0.041 | 56 | 102 | 146 |
| 1930s | 1,307 | 90,098,063 | 0.036 | 71 | 117 | 53 |
| 1940s | 1,647 | 103,715,710 | 0.052 | 42 | 119 | 50 |
| 1950s | 1,458 | 75,513,806 | 0.055 | 67 | 82 | 28 |
| undated | 162 | 8,856,419 | 0.077 | 2 | 5 | 7 |

Two things stand out and are the reason S1 and S3 exist: the `story_likely` share is not flat over time (and is 37 %
in the 18 issues of the 1890s, a decade too thin to carry a result on its own), and the issues at earlier rules are
spread over every decade (6–11 % of the issues from the 1900s on).
