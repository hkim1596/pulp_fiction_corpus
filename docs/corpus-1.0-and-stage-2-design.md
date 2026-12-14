# Corpus 1.0 and the road to Stage 2 — the consolidated design (4 November 2026)

Written in Sujin Kang's session on 4 November 2026; the record of every design decision taken since the takeover review of 29 October, with what is done, what is designed and what is still open. Sources: main.tex (the registered protocol), docs/corpus-build-log.md to 4 November, the rehearsal analysis of 2 November, the duplicate plan and the story-text diagnosis of 4 November (pilot_export/story_text_diagnosis.md), the work plan of 2 November. Decisions of 4 November (Sujin Kang): §3.4 (ii) — the guard stays and the paratext rules reach the 381 guarded items as a post-process; V2 at 70 pages; the co-authors' snapshot to be settled at the meeting; HK the second reader.

## 1. Where the corpus stands (4 November)

| | Count | Note |
|---|---|---|
| Selected (approved 4 October) | 7,440 | untouched |
| Set aside, with a reason each (config/corpus_set_aside.json) | 706 | not a scan 87, bound volume 6, no images 3, incomplete 2, restricted 1, excerpt of a magazine 103, outside the period 119, comic 43, not a text 9, **duplicate scan of an issue in the corpus 310, another edition of an issue in the corpus 23** (D-5, 4 November) |
| Books (config/corpus_kinds.json) | 633 | match partners only |
| Bound volumes | 5 | |
| **Magazine issues — the corpus** | **≈ 6,090** | the explorer's first tile after patch 0033 |
| Rules | 2.13 on 6,956 of 7,337 assembled items; 381 keep an earlier version (hand corrections the guard protects) | one version before the freeze: §3 |
| Verification | contents check 2,025 of 2,072 = 97.7 % on the 150-issue development sample; level 2 288 records | held-out sample after the freeze |

## 2. Decisions taken and applied

**D-5 duplicates (4 November).** The 384 issue pairs the rehearsal joined by same-text stories were re-read with the two items' kinds, magazine names and dates: 324 are the same issue under two identifiers (the magazine's name spelt two ways, the date given two ways), 25 are British, Canadian or Australian editions, 5 fragments, 10 pairs with two dates (decided from the scans), 5 reprints (left to the reuse stage), 15 involve books. One scan per issue is kept — the one in the frozen verification sample, then the one with records a person verified or modified, more stories, more pages, a full date, a cover; editions are set aside under the original. Nothing was deleted; each set-aside entry names the issue it stands for (`duplicate_of`). scripts/resolve_duplicates.py, patches 0032–0033.

**The explorer counts the corpus of the protocol** (patch 0033): magazine issues in the first tile, books apart; the schema version is in the database signature.

**The People page** (patches 0030–0037): the three co-principal investigators in the order Tenen, Kim, Kang, from config/people.json; public before the passcode.

## 3. Assembly rules 2.14 — design (v2.1, after the diagnosis of 4 November)

### 3.1 What the diagnosis found
469,379 cross-issue matches of ten tokens or more between items still in the corpus, sorted by where they sit in the two stories (scripts/diagnose_story_text.py):

| class | matches | stories | what it is |
|---|---|---|---|
| block | 100,726 | 4,491 | the same excerpt (20+ tokens) in 5+ stories of 2+ issues: 4,558 standing blocks — the postal statement of ownership (178 blocks, 259 stories), advertisements in prose (703 blocks, 1,950 stories), departments' standing text (Adventure's Camp-Fire 2,281 occurrences; Startling Stories' Hall of Fame notice 522), the rest variants of these |
| foot | 58,439 | 14,425 | a short match at the foot of a record; the random sample is advertisements, mastheads, publishers' addresses, department lists |
| head | 30,993 | 11,152 | the same at the head: coupons, subscription lines, "Entered as second-class matter" |
| middle | 276,702 | 29,857 | 10–19 tokens: stock phrases; longer: advertisements inside records and genuine reuse |
| synopsis | 1,244 | 620 | only 167 of 50 tokens or more are recaps; the rest are "This story began in…" notices |
| whole | 1,275 | 1,501 | reprints (the reuse stage's consolidation) |

So the matter in story records that is not story is, overwhelmingly, **advertising, masthead and standing department text in boxes that the assembly gave to a story** — about a third of the story records are touched. Synopses and by-lines are small matters.

### 3.2 The rules
Order of application: R-B, R-C (typographic and regex evidence, per issue) → R-A (recurrence evidence, corpus-wide) → R-D (by-lines).

**R-A, the recurring-box rule (the main rule; revised 5 November from the reading of the evidence).** Evidence: for every layout box of every record, the share of its 8-word shingles that also occur in boxes of **two or more other issues**, computed corpus-wide by the array engine of r02_verbatim_corpus (hash, sort, count; 443 M shingles, 198 seconds on the server, 4 November) and written to `data/corpus/p52-2026-10-16/box_recurrence.json` — and, issue by issue, to `box_recurrence/<issue>.json`, which the assembly reads — for boxes of 15 tokens or more with share ≥ 0.6, with each box's reach and up to eight partner records (issue, record, type, author, work title). The set-aside items are left out of the count (the run of 4 November counted them; it is redone before the upgrade). The file is assembly evidence (like config/toc_page_overrides.json), not an analysis: no pairs, dates or topics are computed.

What the reading found (scripts/box_recurrence_read.py, 5 November, 58,781 story records of the magazine issues): 9,986 records carry a recurring box, 6,311 of them by less than a tenth of their words; the boxes are advertisements, house notices and departments' standing matter. Nine in ten recurring boxes sit **inside** the record's box sequence, not at its head or tail (a story continued at the back of the issue runs through advertisement pages), so the position test of the first design would have left the rule inert (785 of 7,499 records). The records that recur by half or more (2,378) are **reprints** — the British editions of Astounding, the Avon readers, Famous Fantastic Mysteries, Fantastic Novels top the magazine table — i.e. the study's object; a partner of the same work title is a reprint or a serial's recap; a partner that is a story by the same author is, as often as not, a regular author's story carrying the same advertisement (Fox B. Holden's stories in IF, each with the same advertisement), so the same author alone is no protection. Boxes shared only with other stories and carrying no selling cue are quotations (Kipling's "over the hills and far away" in three stories) — commonplaces in the sense of §3.1 of the protocol, not paratext.

Rule (s08_assemble_rules.recurring_boxes, after the second look over the records and before the texts are built): in a story record, for each plain text box (no role) with an evidence entry of 15+ tokens, share ≥ 0.6, reach ≥ 2 other issues —
1. a partner **of the same work title** → the box stays (a reprint, a serial's recap); the record is flagged;
2. every partner **a story by the same author** → stays (the author's own recurring text); flagged;
3. a box found in **fewer than 6 other issues** is weak evidence, and three tests apply before it is split: (a) when **three or more** of the record's weakly recurring boxes share a partner issue, that issue reprints the story, and every box shared with it stays (flag `reprinted, by the recurrence evidence, in …`; `reprint?`) — a story reprinted in issue X recurs with X box after box, an advertisement's partners are scattered; (b) **narrative prose** (R-B's test: the third person past outweighs the second person, no strong selling cue) stays, flagged `reprint?`; (c) a box with **no selling cue** stays, flagged `weakly recurring`. Only a weakly recurring box with a selling cue is split. The first two regressions (5 November, 90 issues) showed why: reprinted stories ("Pygmalion's Spectacles" in Fantastic Story 1955, "In Amundsen's Tent" in Weird Tales 1928) lost their pages — the text is found in two other issues whose assembly had given it to a feature or an advertisement record, so the same-work test did not see it, and the grammar test alone let the dialogue and the diary pages through. Prose found in six or more other issues is standing matter whatever its grammar (the Psychiana advertisement, narrative in the first person, is found in 46);
4. no partner, or every partner a story, and the box carries **no selling cue** (a strong cue, or two advertising words with a selling phrase) → stays, flagged `commonplace?`; with a selling cue it is the advertisement every story absorbed → split;
5. otherwise → **split out** into its own record (`paratext: recurring box` — or `ownership statement` / `masthead` when the one-cue regex matches, so that the legal matter R-B's two-cue test missed is house_masthead — with `split_from` and `recurrence: {n_issues, share, partners}`), consecutive boxes on a page into one record; the record's type and class follow its content (classify_ad). **The box's position in the record is no test.**
Record guard, unchanged: when the boxes to split are **half or more** of the record's words, or **fewer than 200 words** would remain, nothing is split and the record is flagged `mostly recurring` for review (a reprint, or paratext read as a story). The reading puts the rule's reach at about 7,500 records and 1.9 M words; the thresholds (three issues, share 0.6, 15 tokens, 200 words) move the count little (sensitivity table in pilot_export/box-recurrence-read-2026-11-05/report.md) and stay as proposed.

**R-B, masthead, coupon and price regex (per issue, no corpus pass).** A box matching two or more cues — Statement of (the) Ownership; Entered as second-class matter; Sworn to and subscribed; Before me, a Notary Public; Subscription … single copies; All rights reserved / Names of all characters … fictitious; NAME ___ ADDRESS ___; Enclosed find … cents; Send no money; Dept. [A-Z0-9]; "…, Inc., <number> <street>, New York" — or one cue in a box that is not inside the prose flow — is split out as in R-A. Target: the 259 stories carrying an ownership statement → 0.

**R-C, serial notices and recaps.** "This story began in the All-Story Weekly for …" and its kin → role note. For instalments linked by work_id, a run of 40 tokens or more in the later instalment's first 600 tokens that matches the earlier instalment's text → role synopsis (text evidence added to 2.13's heading rule). Target: the 167 recaps → 0.

**R-D, the by-line guard (conservative).** Rejected as authors, kept in `author_as_printed`: editorial signatures (the Editor, THE EDITORS, THE READERS, Editor and Readers — the record is flagged for type review), advertising and price strings (THE $4.00 YEAR, Mail 30c, page, I). **House pseudonyms are kept** (An Old Scout, A Trainer): they are by-lines, and the author table resolves them.

### 3.3 Residuals, stated in advance
Advertising OCR'd into the same box as story text cannot be split by R-A; short advertising lines under 15 tokens remain (they fall under the commonplace cap or stay as 10–14-token matches); the recurrence evidence depends on the layout boxes, which are not redone.

### 3.4 One version over the corpus — two ways (a decision for the PI)
(i) **Force the 2.14 upgrade on every item** and replay the hand corrections; corrections that cannot be replayed are listed and redone by hand. Every item carries rules 2.14.
(ii) **Keep the guard**: the 381 items whose assembly it protects keep their 2.13 assembly, and the paratext splits of R-A/R-B are applied to them as a post-process (a record's identity does not change, so the hand corrections stay). Their rules field reads "2.13 + 2.14 paratext"; the datasheet says so.
Recommendation: (ii) — the corrections are the product of level-2 verification and are costly to lose; the paratext rules reach every item either way.

### 3.5 Steps
2a regex, notices, by-lines in s08 (+ docs/rules-2.14-design.md, this section in English) — done 4 November · 2b scripts/box_recurrence.py, its run, and the reading (scripts/box_recurrence_read.py) — done 4–5 November · 2c R-A in s08 — written 5 November (patch 0046) · 2d the evidence recounted without the set-aside items, then the regression on the 10 pilot issues and the 30 double-read issues (every changed record read), 50 random issues' new splits read — three regressions, read clean on 5 November (patches 0047, 0048) · 2e snapshot (patch 0049, P52bq — done 5 November: 6,301 installed, 429 refused) · 2f scripts/paratext_postprocess.py over the refused issues (patch 0050) · the report (tar of data/assembly_v2, data/annotations, data/assembly_archive, config), the upgrade over the corpus, the cross-issue pass, the report. About 7 working days and 9 machine hours.

### 3.6 Before the freeze: which items are fiction magazines, and stories read as features (30 November 2026)

Found on 30 November from the explorer's records (pilot_export/kind-review-2026-11-30/): of 6,727 active items, 431 have under 35 % of their words in story records — 378 of them of kind "magazine", in 195 titles; 115 magazine issues have no story record at all. Two causes are mixed, and they are kept apart from here on.

**(a) The item is not a fiction magazine.** Hobby, health and general magazines, humour sheets, true-crime and film magazines, studies, fanzines. A decision about kind, made by Sujin Kang title by title on the site (/review/fiction, v0.30.0), from the table scripts/kind_review_table.py writes; the clicks go to the log of the non-magazine review and scripts/apply_kinds.py applies them (reason "not a fiction magazine", or comic, outside the period, not a text). Nothing changes by a click.

**(b) The item is a fiction magazine and the assembly read its stories as features** (Astounding Stories of Super Science, 1930: story share 0.00, features 0.86; Science Stories, five issues: 0.06 and 0.83; 20 issues of Argosy, 15 of Startling Stories, 14 of Amazing Stories under 0.35). These stories would be missing from the registered analysis. The cause is not yet known. The procedure, in this order, with nothing skipped:

1. *Measure.* The table gives, per issue, the words of long features (800+) whose text reads as narrative prose (said-verbs, the third person, the past tense per hundred words over three samples of the text). This is a screen, not a classifier: a true-crime narrative and a memoir read as narrative too.
2. *Mark.* On /review/fiction an issue of class (b) is marked ASSEMBLY. It is never set aside for this reason. The marked issues, and the issues the screen flags inside titles that were not listed, are the population.
3. *Read.* A seeded sample of the flagged features is read against the text and, where the text does not settle it, the scan: story, true story, article, department. This gives the screen's precision and tells which kinds of piece it confuses. The sample is the development sample; a second one is drawn and kept unread for step 6.
4. *Find the cause, issue by issue*, from the analysis the assembly saved: no contents page found; a contents page found whose entries were typed feature (no author named, a section word read as non-fiction, a novel-length piece without a by-line); an issue held at rules 2.5–2.13 by the continuity guard; a scan that is a fragment or a supplement. The causes are counted before any remedy is chosen.
5. *Choose the remedy per cause, the least invasive first:* (i) a reader's word on the contents page (the existing override), for single issues; (ii) a retyping of records, feature → story, that moves no text and no box and changes no identity — applied as a recorded post-process with a backup per issue, like the paratext post-process, only where the contents page or the by-line gives positive evidence of a story, never on the narrative screen alone; (iii) a change of the assembly rules (2.16) only if a cause is general and (i)–(ii) do not reach it — with the regression, the held-out comparison and the guard trial that 2.15 had; (iv) left as it is and stated in the datasheet, when the evidence does not decide.
6. *Check.* The remedy is run in memory on the development sample and on the unread sample; every changed record of the unread sample is read; the rate of features wrongly retyped is reported with its interval. Applied only after that reading, by Sujin Kang's decision.
7. *Record.* The datasheet states how many records were retyped, by which evidence, and the estimated error; the records carry a flag naming the step.

**Amended the same evening (site v0.31.0, /review/corpus).** After Sujin's first pass on /review/fiction (154 issues decided) three things were changed. (i) *The kind and the assembly mark are two answers.* One button row could not say "a fiction magazine, and badly assembled": 24 of the 28 issues clicked FICTION MAGAZINE have a story share under 0.35 (single-novel publications whose novel is one feature — Sunday Novel, Star Weekly Novel, Bestseller Mystery, The Shadow). The mark is now its own click (data/review/assembly_flags.jsonl); the earlier ASSEMBLY clicks read as mark on, kind fiction magazine. **The population of (b) is every listed issue that stays in the corpus**, marked or not. (ii) *The narrative screen of step 1 was wrong by its line.* At 12 per hundred words it missed what it was made to find (the six stories of Astounding Stories of Super Science, January 1930, read 6.0–11.1; a whole novel 6.7–6.9). The line is now taken from the corpus — the score under which a tenth of the story records of 800 words or more fall — and the reading uses up to eight windows of the text. It stays a screen. (iii) *The two reviews are one page with four steps* — kind; assembly (the reading sample A of 200 long features, seed 20261130, read as story / true story / article / department; sample B of 200 kept unread, its text not in the table); to apply (what is decided and not yet in the corpus; families of titles not decided alike); applied. Steps 3 and 4 of this section are done on that page.

The freeze waits for (a) to be applied and for (b) to reach at least step 4 (the causes counted), so that what the corpus lacks is stated with numbers even if a remedy comes in 1.1.

**Closed for 1.0 on 14 December 2026.** (a) was applied on 2 December (176 items set aside, nine returned). (b): sample A read (106 of 200 stories), the causes counted, one remedy put to the check of step 6 — a narrative feature of 5,000 words or more is a story — and **not applied**: 89 of 100 (listed issues) and 78 of 100 (the rest of the corpus) of what it would retype are stories, under the bar of nine in ten set before the reading. Outcome (iv) of step 5 with a mark: the records are marked `story_likely` in the release and stated in the datasheet with these figures; the registered analysis runs on type "story", the marked records serve a sensitivity analysis. A remedy from positive evidence (the contents page, the by-line) and the splitting of merged records are work for 1.1. Note for every figure of this section: the table reads the rules' records; the release counts over the live records (build log, 14 December).

## 4. Evidence files and their standing
| file | made by | used by | analysis? |
|---|---|---|---|
| config/corpus_set_aside.json | D-5 and earlier decisions | every stage | no |
| data/corpus/…/duplicates_plan.json | resolve_duplicates.py from the rehearsal's pair table | the apply | no (the pair table is read for duplicate detection only) |
| data/reuse/corpus_dryrun/story_text_diagnosis.json | diagnose_story_text.py from the rehearsal's matches | the design of 2.14 | no (it sets no parameter of the registered analysis) |
| data/corpus/…/box_recurrence.json and box_recurrence/<issue>.json | box_recurrence.py, corpus-wide shingle counts over boxes (set-aside items left out) | assembly 2.14 (R-A) | no (no pairs, dates or topics) |
| pilot_export/box-recurrence-read-2026-11-05/ | box_recurrence_read.py over the evidence and the candidates | the design of R-A | no (it sets the rule's guards, not a parameter of the registered analysis) |
All four are deposited with corpus 1.0 so that the Stage 2 Methods can say what the assembly read.

## 5. Verification sets (from the plan of 2 November)
V1 held-out contents check, 150 issues drawn after the freeze from the corpus minus the 150 development issues, stratified by decade and format, SK reads all, HK 30 (κ) · V2 hand-transcribed control set, 70 pages = 7 decades × 2 scan sources × 5, transcribed by SK and HK and cross-checked, CER/WER by decade and source · V3 the remaining level-2 records of the 30 double-read issues · V4 the near-verbatim review set of the registered run, 300 items in 12 strata, two readers blind · V5 200 verbatim clusters classified by two readers · V6 300 printed author strings checked against the author table · V7 the duplicate decisions (done, 10 by hand).

## 6. The author table (A5)
Columns: author_as_printed, author_norm (case, punctuation, initials, titles stripped), writer_id (ISFDB / FictionMags), pseudonym_of, house_name flag, confidence, source. Order: normalisation and OCR-variant merging first (the shared corpus gets author_norm), then the reference-work resolution; house names unresolved stay author-unknown, as main.tex 4.1 provides. V6 checks 300.

## 7. The reuse stage: what is added before the registered run
Reprints consolidated under the earliest witness and reported apart (3.1) · clusters defined on the identity of the passage with an overlap threshold (the rehearsal's chaining) · the lemma-based and passage-level tiers of 3.2 · masked and full topic similarity, the OCR-quality score per story, sampling weights in the two-part model (4.1) · a settings file (seeds 6/7/8; floor 10 with 15, 20; commonplace cap 50 with 20, 100; cluster overlap; K 5/10/20; the alignment keep rule; review-set and background sample sizes) deposited with the build record before the run.

## 8. The freeze and the release
Order: 2.14 → author_norm and the quality score → the release export (stories.jsonl, issues.csv, manifest.json) → manifest and datasheet (counts by decade, magazine, kind and set-aside class; the four evidence files; known limits: coverless files, issues without a contents page, OCR error rates) → **corpus 1.0** → Zenodo (restricted at first if needed) with the code tag and the settings file. A dated snapshot for the co-authors is the same export, labelled `1.0rc-<date>` and replaced by 1.0.

**Amended 14 December 2026 (scripts/release_corpus.py, patch 0064).** The release is data/release/<label>/: stories.jsonl, parallel.jsonl, books.jsonl, issues.csv, authors.csv, author_variants.csv, tables/, manifest.json, DATASHEET.md (generated from the manifest). Order from here: (1) the candidate `1.0rc-<date>` is written and its figures read — the marks by decade and genre above all: a limit that sits in one decade or genre bears on the main result and is looked at before the freeze; (2) one page, "analysis population and sensitivity analyses", dated before any registered run: the main analysis on type "story"; the same with the `story_likely` records added; without the `merge_suspect` records; without the issues at earlier rules; without the titles presented as true; (3) `1.0` is written by the same script, the commit tagged `corpus-1.0`, the manifest's sha256 values recorded in the build log; (4) the co-authors are told and the corpus is shared with Prof. Tenen. The author table (section 6), the held-out contents check V1 and the control set V2 follow the freeze: they measure 1.0, they do not change it.

## 9. After acceptance
The registered run from the settings file on corpus 1.0; V4 and V5; the model with weights and the sensitivity grid; the case studies; the Stage 2 manuscript with the deviation note (the two rehearsals, their dates, the figures that were read).

## 10. Decisions of 4 November
1. §3.4 (ii): the guard stays; the paratext rules reach the 381 guarded items as a post-process.
2. V2 at 70 pages.
3. Whether the co-authors receive a `1.0rc` snapshot before the freeze or wait for 1.0: to be settled at the meeting.
4. HK is the second reader for V1 and V4.

## 10a. Decisions of 5 November (R-A, from the reading)
1. The position of a recurring box in the record is no test; the head/tail condition of the first design is dropped.
2. Protection by partners: the same work title; every partner a story by the same author; stories only without a selling cue (`commonplace?`). The same author alone does not protect a box.
3. The record guard stays: half or more recurring, or fewer than 200 words remaining → flagged, not split.
4. The recurrence is recounted without the set-aside items before the regression and the upgrade; the count of 4 November is kept as the first reading's evidence. (Done 5 November 15:19: 6,740 issues, 619,159 recurring boxes, of them 216,672 in story records — the count with the set-aside items had 458,333: the duplicate scans had doubled the evidence.)
5. From the first regression (5 November, 90 issues): narrative prose is split only when found in six or more other issues (patch 0047); the one-cue ownership and masthead regex names the family of a split recurring box.
6. From the second regression: below six other issues the evidence is weak — a reprint is recognised record by record (three or more boxes sharing a partner issue), and a weakly recurring box is split only with a selling cue (patch 0048).

## 11. Timeline from 4 November (working days)
2.14 (7) → author_norm (2) ‖ quality score (1) → release export (1) → manifest, datasheet, freeze (3) → Zenodo (0.5): **about 3 weeks** to corpus 1.0. Then V1 (7 + 1.5) ‖ V2 (5 + 5, can start now) ‖ author table (9) ‖ 3.2 tiers (8) ‖ reuse-stage additions (10) → settings file and analysis plan (3) → manuscript preparation (6): about 6–7 weeks more. Phase B after acceptance: about 9 weeks.
