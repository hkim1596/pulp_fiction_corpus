# Statement on the reuse rehearsals run before acceptance

**Status: DRAFT for the three authors (22 December 2026).** Written by the Claude session at Sujin Kang's request
("권고 방향 정해서, 진행해주세요", 22 December), from the project's own records: `docs/corpus-build-log.md` (entries of
15–17 and 28–29 October, 4–5 November), `pilot_export/p52_takeover/rehearsal-analysis-2026-11-02.md`, the
development journal (29 October, 11 November) and `docs/corpus-1.0-and-stage-2-design.md`. It states what happened
and proposes how to declare it. It decides nothing: the authors do, and on what counts as a deviation the editor
does. Points this session could not establish from the records are marked **[to confirm]**.

## 1. Why this statement exists

The study is a Registered Report (CHR-2026-0073, submitted 5 October 2026; no decision yet). Its protocol describes
the reuse analysis as work to be done after acceptance. Between submission and today the reuse stages were run twice
on the whole, unfrozen corpus as engineering rehearsals, and their output was read and used. No registered analysis
was run and no conditioned estimate exists, but **the authors have seen raw output that bears on the study's
question**, and some design choices were made with that output in view. A Registered Report asks that such prior
observation be declared. This is the declaration, in draft.

## 2. What was run

| | first rehearsal ("the dry run") | second rehearsal |
|---|---|---|
| when | 15–17 October 2026 | 27–28 October 2026 (19:31–00:20, with reruns of the last stage on 28 October) |
| corpus state | assembly rules 2.7; 63,041 stories of 6,828 issues, 423.4 million tokens | assembly rules 2.13; 66,122 stories of 6,906 issues, 447.4 million tokens |
| run by | Heejin Kim (exact reuse, 15 October); Sujin Kang after the takeover of 16 October (the near-verbatim stage, the review set, the background) | Sujin Kang |
| stages | verbatim reuse at seeds 6, 7, 8; near-verbatim (16.9 million passages embedded, neighbours, alignment; K = 5, 10, 20); a review set drawn (275 items, 11 strata); the background pair table (36.3 million matched pairs, two samples of about 480,000 unmatched pairs). The two-part model was not run | export; verbatim reuse at seeds 6, 7, 8; planted controls; near-verbatim (17.9 million passages; K = 5, 10, 20); a review set drawn (275 items, 11 strata; not judged); the background (pair table of 41,180,051 rows standing for 2.05 billion cross-issue pairs; two draws of about 493,000 unmatched pairs); **the two-part model's machinery check** on a 100,000-row subsample |
| output kept | on the server, `data/reuse/corpus_dryrun_2.7_2026-10-16/` | on the server, `data/reuse/corpus_dryrun/` |

The corpus run itself began on 4 October 2026, about a day before submission; the protocol describes the collection
in the past tense and the OCR rerun and assembly as method.

The stages had been developed on a pilot set of issues before submission, and the pilot's numbers were reproduced
on the server before the first rehearsal. **[to confirm: what of the pilot the submitted manuscript reports, if
anything; this session found no pilot result in `main.tex`.]**

## 3. What happened to the output

- **29 October.** A review of the project advised moving the rehearsal's output aside unopened and declaring the
  rehearsals in the build log and at Stage 2. That was not done. On the same day the second rehearsal was put on
  the project's website (a page for the corpus rehearsal beside the pilot's; the explorer's reuse figures drawn
  from the rehearsal's files) and a duplicate check was run over its pair table.
- **2 November.** The second rehearsal was read from the website and written up
  (`rehearsal-analysis-2026-11-02.md`, headed as an engineering reading of an unfrozen corpus). A two-page progress
  report went to Prof. Tenen at about that date, naming the run as a rehearsal. **[to confirm: which of the
  figures of section 4 the report carried; whether Prof. Tenen or Heejin Kim opened the site's rehearsal pages.]**
- **4–5 November.** The output was used for three things (section 5).
- **Since then** no reuse stage has been run on the corpus (a standing rule of the project since 29 October). The rehearsal's files are still on the server. **[to confirm: whether the site's
  rehearsal pages are still open, and to whom.]**

## 4. What was seen

All of this is raw output on an unfrozen corpus that still held duplicate scans, other editions, reprints and
paratext inside story records. The figures are given so that the declaration is complete, not because they mean
what they appear to say.

1. **The size and shape of the inventory.** Cross-issue matches by seed length (48.2 million at six words, 10.3
   million at seven, 2.5 million at eight; about 0.54 million of ten tokens or more at every seed; 119,000
   clusters); the distribution by length; the longest match (39,517 tokens, an issue against its own duplicate).
2. **Raw shares of story pairs with any match.** 1.96 % at six words, 0.45 % at seven, 0.10 % at eight; about
   0.008 % at ten tokens or more; near-verbatim about 0.005 %.
3. **The same shares by decade of the later story, unconditioned.** At six words 3.19, 2.92, 3.12, 2.56, 2.09,
   1.97, 1.77 % from the 1890s to the 1950s; at eight words 0.231 falling to 0.086 %; at ten tokens a line that is
   not monotone. **This is the figure nearest to the study's question** (whether recurrence changed over the
   history of pulp fiction). It is not the registered quantity: no condition on topic, distance, authorship or
   venue; early decades with few pairs and a different mix of titles; duplicates and reprints still counted.
4. **By years apart, by quartile of topic similarity, by printed authorship** (pairs with the same printed author
   17.9 % against 2.07 % at six words), and the agreement of the two topic measures (r = 0.75).
5. **Near-verbatim counts** at K = 5, 10, 20 and the share of alignments at high identity.
6. **Coefficients of the two-part model's machinery check** (three responses; topic, log years apart, later year,
   same author, same magazine, same publisher, same genre; the story-effect variance). They come from a 50/50
   case–control subsample with the sampling weights ignored and were recorded as not interpretable. They were seen.
7. **Lists**: the pairs ranked most unusual (dominated by reprints and duplicates), the largest clusters, the
   author pairs and magazine pairs with most shared passages.

## 5. What the output was used for

| use | what was taken from the rehearsal | does it touch the registered analysis? |
|---|---|---|
| **Duplicate scans and editions (decision D-5, 4 November)** | the pair table joined 384 issue pairs by same-text stories; read again by hand: 324 one issue under two identifiers, 25 other editions, 5 fragments, 10 with conflicting dates. One scan per issue kept; the rest set aside with the reason | it changes which items are in the corpus. The criterion is whole-issue identity of text, not any property of reuse between different works |
| **The design of assembly rules 2.14–2.15** | a diagnosis of the rehearsal's matches of ten tokens or more: about a fifth were standing blocks (ownership statements, prose advertisements, a department's standing paragraph), and a further fifth sat at the head or foot of a record — in the sample read, almost all masthead, address and advertising lines given to a story | it changes what text counts as story text. The rules themselves read the page and corpus-wide recurrence of text boxes; they do not read pairs of stories, dates or topics |
| **The method of the reuse stage** | (a) clusters chained across stories when matches were joined by touching spans: the cluster is to be defined by identity of the passage, with an overlap threshold; (b) reprints must be consolidated under the earliest witness before counting (the protocol says so; the code did not yet); (c) a second cap for text recurring within one magazine, or its removal at assembly; (d) the by-line parser guarded, and the author table put on the critical path; (e) the model to be fitted with the sampling weights | (a) is a change of how the protocol's "consolidate" step is carried out, made after seeing output: **it belongs in the Stage 1 revision**. (b)–(e) carry out what the protocol states |
| **Parameter values** | the observation that above ten tokens the three seed lengths find the same inventory to within 1.4 %; the commonplace cap's effect; the candidate values of the settings file (seeds 6/7/8; floor 10 with 15 and 20; cap 50 with 20 and 100; K 5/10/20) | the protocol leaves the seed length "to be determined later" and asks that paraphrase settings be chosen from "a small, prespecified range" on a hand-reviewed set. The ten-token floor is the pilot's own bin boundary and predates the rehearsals; the grids around it were written after them. **The ranges should be stated in the Stage 1 revision, and every value of the grid reported** |

Not taken from the rehearsals: the sensitivity analyses of `docs/analysis-population-and-sensitivity.md` (each rests
on a property of the corpus's construction), the marks `story_likely` and `merge_suspect`, the kind review, the
OCR repairs of December.

## 6. What was not done

The registered analysis was not run. No estimate conditioned on topic, distance, authorship and venue exists. The
review set of the paraphrase stage was drawn and not judged. No result has been written up as a finding, presented
or submitted. The corpus the rehearsals ran on no longer exists in that form (rules 2.15, the duplicates and the
set-asides, the December repairs).

## 7. Proposal — for the authors to decide

1. **Declare it at Stage 1, not only at Stage 2.** A short section in the revised protocol ("Prior observation of
   the data") and a paragraph of the cover letter: that two engineering rehearsals ran on the unfrozen corpus after
   submission, what was seen (section 4, with the decade shares named), and what was used (section 5). The design
   of 4 November planned a note at Stage 2; declaring earlier lets the reviewers weigh it before acceptance, which
   is what the format is for.
2. **Write into the revision what the rehearsals changed**: the cluster definition by passage identity with its
   overlap threshold; the grids of the settings file as the prespecified ranges; the rule of one scan per issue.
3. **Deposit before the registered run**, with dates that can be checked from outside: the frozen corpus 1.0 with
   its manifest; the settings file; the page on the analysis population and sensitivity analyses; this statement;
   the rehearsal's summary files and the write-up of 2 November, so that a reader can compare what was seen with
   what is found.
4. **Keep the rehearsal's output, closed.** Nothing is deleted. The site's rehearsal pages are taken out of view
   (or left visible only with a banner saying what they are) until the registered run; the files stay on the
   server and are not read again for any decision.
5. **No reuse stage on the corpus before acceptance** — the rule in force since 29 October, restated.
6. **At Stage 2**, the deviation note the design already plans: the two rehearsals, their dates, the figures read.
7. **Ask the editor** how the journal wants prior observation declared, when the revision is sent — or before, if
   the authors prefer not to wait for the reviews.

## 8. To confirm before this is used

- The three **[to confirm]** points above.
- That the dates and counts here agree with what each author remembers; the first rehearsal's account rests on the
  build log alone.
- Whether any of the rehearsal's figures went into a talk, an abstract, a grant report or a message outside the
  three authors.
