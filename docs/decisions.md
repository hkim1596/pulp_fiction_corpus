# Decisions that shape the numbers

Dated, in Heejin Kim's words where they were his; the journal in the
Dropbox share carries the full context of each.

- 2026-08-20 — The ten pilot issues are the declared development set of
  the Registered Report: no other Internet Archive data is downloaded
  or analysed before protocol acceptance (approval gate in the
  downloader).
- 2026-08-22 — Corpus text = layout-route OCR plus deterministic rules;
  model-based cleanup dropped from the corpus path (pilot measurement:
  it adds nothing and occasionally harms). The weak point is assembly,
  so human verification on the workbench is the present focus.
- 2026-08-22 — Every human action on an article is an append-only event
  under the annotator's name; the machine output is never edited.
- 2026-08-24 — The shared protocol document is THE document the project
  follows; read-only from this side. The corpus may be its own paper.
- 2026-08-27 — Text-reuse pipeline: compare both story sets (machine-
  assembled and human-verified); seed lengths 6, 7, 8 all; planted
  synthetic reuse for validation, kept separate and marked; results go
  on the site.
- 2026-08-31 — Paraphrase stage: 50-word passages, step 25 (100/50 once
  as sensitivity); BAAI/bge-small-en-v1.5; 10 neighbours (5, 20 as
  sensitivity); word-level local alignment with one-edit tolerance for
  words of five or more letters; keep alignments of 20+ columns at 60%+
  identity until the hand-reviewed set says otherwise.
- 2026-08-31 — Background stage: all pairs at pilot scale plus the
  stratified sampler run as a check; topic similarity = TF-IDF cosine on
  reuse-masked text (embedding cosine as a second column); a full first
  version of the two-part hierarchical model as a proposal for the
  statistical design; pair facts: later date, years apart, topic
  quartile, same author / magazine / publisher / genre / format.
- 2026-08-31 — Site: overview → lists → entity pages → raw records;
  server-drawn SVG charts, no libraries; the development side (workroom)
  and the service side (explorer) separated in the navigation; raw JSON
  views for members and the read-only data door for automated reading.
- 2026-08-31 — Only one story was human-verified at the time of the
  first run, so the second story set is "corrected" (verified or
  modified) until the correction sprint delivers more.
- 2026-09-02 — Feedback of 2 September (site): design for the whole
  corpus, not the pilot ("Can this overview design hold hundreds and
  thousands of stories, authors, magazines? Redesign it."): the explorer
  reads from a database, lists are paged, the overview is sliced by
  decade and genre, and drawings of individual entities are made only
  for slices small enough to read.
- 2026-09-02 — Story dates: "unless we have other evidence to conjecture
  composition dates of stories, default dates are associated with issue
  dates" — every record carries date and date_source ("issue").
- 2026-09-02 — A complete issue is one assembled into records by the
  machine; only complete issues appear on the explorer side; the
  workroom progress board shows every issue at every step of the
  process (download, layout OCR, text stages, assembly, export,
  annotation, verification).
- 2026-09-02 — Feedback entries: admins see and edit all and mark them
  done; each member sees and edits only their own; edits keep history.
  The feedback box is prefilled with the member's name and sending
  keeps the reader on the page.
- 2026-09-02 — Author names are shown in title case; the forms as
  printed live in fine print on the author's page and in the raw record.
- 2026-09-02 — The printed teaser on a story's first page is metadata,
  never story text (teaser role on the workbench; exported by r00).
- 2026-09-02 — Assembly v2: "Archive corrections and start clean. Keep
  comparing human-touched correction and automated correction so
  automation can reach the accuracy of human correction." Methods are
  compared against the human-corrected records: "I want to see which
  method is most accurate. Compare them."
- 2026-09-02 — The main server's new disks (/mnt/sda, /mnt/sdb): decide
  their use after seeing sizes; the site and tunnel go back to the main
  server now, the Studio stays on standby with its ssh path open.
- 2026-09-02 — Assembly: the rules engine (s08) replaces the model
  assembly in the corpus path on the pilot's evidence (docs/assembly-
  v2.md); the human-corrected records stay the yardstick in
  data/assembly_archive; the model-with-rules variant is tried later
  on the main server for pages the rules cannot anchor.
- 2026-09-02 — Storage on the main server: no mirror; project data on
  /mnt/sda (data/pages and data/thumbs moved there, symbolic links
  keep the paths); /mnt/sdb unassigned; Docker left untouched ("Don't
  remove") — other members' containers and images stay.
- 2026-09-02 — The site went back to the main server the same day
  (hand-back through the MacBook; docs/backup-server.md); the Studio
  keeps its tunnel for ssh and returns to the nightly pull.
- 2026-09-03 — The metadata survey of the archive's collection may run
  before protocol acceptance ("Yes, metadata only, now"): one record per
  item through the search API, no page images, no text; the
  downloader's gate is untouched. The site's boards show the whole
  collection, English and not, and the project's progress against the
  working corpus (English or unmarked, fiction magazines).
- 2026-09-03 — Advertisements carry an ad_class rather than new top-level
  types, as Sujin Kang proposed (house_next_issue, house_self,
  house_sibling, trade, classified with n_items) plus house_form for the
  magazine's own ballots and coupons, and an advertiser field; a house
  announcement that quotes a story verbatim is marked contains_excerpt
  / excerpt_of and stays out of the reuse inventory, with the author
  field empty (the announced works are in `announces`).
- 2026-09-03 — Author values are stored as printed and shown in title
  case everywhere; the workbench shows the printed form in fine print.
- 2026-09-03 — The contents page has authority over a story's title and
  author ("Titles and authors on the table of contents should have more
  authority than on each story's own page"); the page's own forms are
  kept as title_as_printed / author_as_printed, and a strong
  disagreement is flagged for a person. The same words in a better
  type case (the page's mixed case against the contents page's
  capitals) are not a disagreement.
- 2026-09-03 — /issues becomes the explorer's list, built for the whole
  corpus; the workroom's table of the ten pilot issues moves to
  /workroom/issues.
- 2026-09-03 — A new run of the rules goes live through
  scripts/switch_assembly.py --refresh, which keeps record ids and the
  annotation logs (an annotated record whose regions changed refuses
  the issue unless --force); the plain switch, which archives the
  logs, is for a change of method, not of version.
- 2026-09-04 — A record a person has verified is never changed by a
  machine run. scripts/switch_assembly.py --refresh carries a verified
  record (a verify event with no unverify after it) into the new file
  as it is and takes its regions away from the candidate; there is no
  flag to override this — to let the machine at it, unverify on the
  site first. Every other annotated record whose regions would change
  is reported, forced or not. Made after the forced refresh of 4
  September changed two verified records (A Loaf of Bifield, The
  Stolen Body) and the last page of The Demolished Man.
- 2026-09-04 — The credit line under a by-line ("Author of 'Men Like
  Gods,' etc.") carries the teaser role on the workbench (Heejin: as he
  marked it on The Stolen Body); it is never reading text nor page
  furniture, the record's teaser field keeps the blurb, and the credit
  text is exported as author_credit.
- 2026-09-04 — Page furniture stays outside the record: running heads,
  page numbers, printer's marks and illustration captions (the machine's
  and the verified records' convention). Sujin, who had been keeping
  captions inside the story record, is told in the guide; her records
  are not changed.
- 2026-09-04 — The roles above a story head follow Sujin's records: a
  second setting of the title is title, the blurb is teaser, a kicker
  or type label is subtitle, a synopsis heading ("The Story Thus Far")
  is heading. Inside a story a display line that is not a chapter head
  has no role (the author's typography stays in the text); section is
  for the headings of departments (The Eyrie's letters, a feature's
  topics). "PART ONE" and "I.—THE MURDER CLUB" are chapter heads.
- 2026-09-04 — The Stolen Body keeps its verified state including the
  two Next Month lines on p. 132 that belong to the announcement of
  Tenants of Broussac; Heejin takes them out on the workbench and
  verifies again ("I will, on the workbench").
- 2026-09-04 (round 3) — The types gain house and lose serial_part, as
  Sujin Kang proposed on 3 September: house is the publisher's own
  matter (next-issue announcements, story excerpts, coupons and
  ballots, subscription appeals, the masthead), told from ad, an
  outside advertiser's copy; the six advertisement classes stay as a
  field derived by rule. A serial instalment is a story with serial
  fields (part_label, part_n, part_total, source, the work's title
  without the marker) — a relation between issues, not a kind of unit;
  the machine links instalments across issues when both are in the
  corpus (Heejin: "combine these two parts into one once both stories
  are processed"). The old dropdown item replays as story with the
  annotator as the serial's source. Text reuse leaves out house and ad
  by type.
- 2026-09-04 (round 3) — The workbench follows Heejin's hierarchy: at
  the top, the contents page, an article (listed on the contents page)
  or a non-article; then the type; then, for a story, Title, Subtitle,
  Author, Body text, Chapter info (chapter no., chapter title, section)
  and Paratext. Paratext is one group with three kinds, as Sujin needs
  them told apart: teaser (editorial text about the story, kept as
  metadata), synopsis (the recap of earlier instalments — the story's
  own earlier text, left out of the reading text and of the reuse
  inventory; the machine marks it, a person corrects it) and note
  (credits, "Illustrated by", a tail line). The credit line's role is
  therefore note from now on (the teaser role of the morning's decision
  is kept on the records people had already marked). Any role button
  replaces the current role in one step; several chosen cards take one
  role at once; the title, subtitle, author and teaser fields hold the
  words of every box with that role, in reading order.
- 2026-09-04 (round 3) — Chapter titles: a display line inside a story
  is a chapter title when it belongs to a series of the same form on
  different pages (Wild West Weekly's "STAMPEDE OF THE Z BAR L."), never
  when several sit together on one page (Bester's "Consternation /
  Alarm / Conviction", a quoted headline). The local language model may
  later judge the leftover cases from the surrounding boxes as an
  optional stage (Heejin: "LLM should read context from the surrounding
  text boxes"); planned, not built.
- 2026-09-04 (round 3) — "Text in picture" is a kind of page furniture:
  words the scan read inside a drawing (an illustration page's garbled
  lines, a text box inside a picture box). The machine marks it; the
  workbench has a button for it.
- 2026-09-04 (round 3) — Departments: config/departments.json lists each
  magazine's standing departments with a type and the usual conductor;
  a record whose title names one gets the department field and that
  type. A letters page must hold signed letters (name, city, state);
  an editor-voiced column with readers quoted inline is a feature
  (Sujin: Headquarters, The Round-up).
- 2026-09-04 (round 3) — Sentence case everywhere on the site (menus,
  buttons, table headers); log-in times on the activity page; the
  articles list shows stories first, the verified and the modified ones
  first among them, with a distinct colour for "modified"; the overview
  charts stories by year and by genre separately; the progress pages
  draw one bar for the whole collection (28,286 items) with the working
  corpus, its fiction magazines, and the issues downloaded, processed
  and fully verified in their own colours.
- 2026-09-04 (evening, "Read the revised protocol. Upgrade our website
  and tool according to the protocol"; Heejin: the Google Doc as it
  stands, no additions) — The protocol was checked step by step against
  the site and the pipeline, and six places where it commits to
  something the tools did not yet do were built (all six chosen by
  Heejin): the paraphrase review set and its calibration (3.2), the
  collection's history of transmission and the datasheet (2), the two
  corpora as two files (2), the extensive cases and the exact-versus-
  paraphrase comparison on the reuse page (3.1, 3.2), every match placed
  among comparable pairs (4.1), and the cases for the genealogies (4.2).
  Working settings written into the tools, to be confirmed or changed:
  the review set's strata (source × score band × cosine band), 15 items
  per stratum, the grid K {5, 10, 20} × six keep rules, the precision
  floor 0.90, the choice rule (highest weighted recall at the floor,
  ties to the smaller pool); whole-story = 80% and high-coverage = 20%
  of the shorter story; a case is any cluster or pair a named member
  marks. Readers do not see the machine's numbers until they have
  judged. The provenance enrichment reads each item's own metadata
  record (metadata only, within the decision of 3 September); uploader
  addresses stay in the data file, the site shows the part before the @.
  The publisher table (config/publishers_magazines.json) is reference
  knowledge to be confirmed against the mastheads.
- 2026-09-05 (night, "Can we have the progress bar looks something like
  the following: https://causal-inference.digihumeng.org/corpus Also can
  we have some general design upgrade. Like similar to the causal
  inference site") — The site takes the design of the centre's
  causal-inference site: one stylesheet on colour tokens with a dark
  scheme, system type, a sitemark row with the era pill, two labelled
  nav rows, folded reading notes, cards, big-number rows, hairline
  tables. The progress graphic is now the year strip: one row per layer
  (in the archive, downloaded, assembled, verified), one cell per year
  of the era 1896–1959, darker for a fuller year, a tooltip on every
  cell; the single collection bar stays under it on the collection and
  progress pages as the whole-collection view. "Downloaded" is defined
  as the archive record or any product of it on this machine (the page
  images stay on the server, the records travel with the repository),
  so the site shows the same count wherever it runs. The era of the
  strip and the pill is 1896–1959, the protocol's; items dated outside
  it and undated items are named in the caption, not drawn. Nothing in
  the data or the tools changed; site v0.15.0.
- 2026-09-06 ("Read the feedback and new annotations. Improve layout
  assembly algorithm and annotation tools. Closely examines what was
  wrong by automatic assembly. Give me updated accuracy in plain
  English") — The annotators' newer conventions become the machine's
  (rules v2.3, docs/assembly-v2.md): the illustration's caption and the
  pull-quote on a start page are teaser, and so is everything else
  between a piece's head and its first body paragraph, including a blurb
  set across the foot of the page; a type label is subtitle; the
  illustrator's signature read as text is a note; a "COMING—" /
  "FEATURED IN THE NEXT ISSUE" block is a house announcement titled by
  the story it announces; a next-month line at the end is a note;
  advertising beside a story is cut by column, one record per headline,
  and a whole page of one advertiser is one record; a piece whose scan
  has leaves out of order is given in printed-page order. The
  corrections audit (s11) against the live logs, not an archive, is the
  measure of a new version, run with --candidate before a refresh;
  after a refresh every verified record must read "identical" in
  compare_effective, and a verified record a person made keeps the
  roles it had. Open conventions for the guide: "a novelet by X" as
  author or teaser; credits and signatures as note or teaser; a foreword
  as body or teaser; the grain of classified advertisements. On the
  workbench the boxes are coloured by role group with their ids in the
  margin; an action that cannot be saved says so; "Records" is
  "Stories" and the story page shows the whole text (site v0.16.0).
- 2026-10-19 (Sujin Kang, who took the project over on 16 October:
  "decisions 1 and 2 as recommended", on project-status-2026-10-19-EN)
  — (1) *The corpus is pulp magazines.* Items the selection admitted
  that are not magazine issues — standalone novels and story
  collections, single stories or serials extracted from a magazine,
  dime-novel and nickel-weekly numbers that passed the kind filter,
  comics, indexes and portfolios, fanzines and items from after the
  period — leave corpus 1.0: set aside in config/corpus_set_aside.json
  with the class "not a magazine issue" (the files stay on disk; the
  site, the export and the reuse stages leave them out; the datasheet
  and the manifest count them under their reasons). The machine builds
  the candidate list with a stated rule and a review table
  (scripts/nonmagazine_candidates.py); the yes or no on each item is a
  person's (scripts/set_aside_nonmagazine.py applies the filled table).
  A sampled issue that leaves has its slot in the verification sample
  redrawn in the same decade-and-genre cell, keeping the slot's order
  and second-reader mark (scripts/draw_verification_sample.py
  --replace); the design of the sample is unchanged. (2) *The sample is
  read at two levels.* Level 1, the contents check, on all 150 issues
  first: for every piece the contents page lists, does a record start
  on the right page with the right title and author (Supplement A's 95
  percent check) — about fifteen minutes an issue, on the site's
  /verify/contents page, saved per entry under the reader's name in
  data/review/contents_check.jsonl, the figure by stratum on the
  Verification page. Level 2, the full box-level verification, goes on
  in the reading order as time allows, with the interim accuracy
  figure (s11 --corpus --sample) reported weekly; a second reader to be
  named. Two reading rules from Sujin's first days on the sample (17–18
  October), for the readers now and for the assembler's next version: a
  book cover is type `other`, not `house`; a "What's Next"
  or next-issue section is a `teaser` box when it stands in front of a
  serial or a story and a `house` record when it fills its own page.
  Site v0.24.0.
- 2026-10-21 (Sujin Kang: "not exclusion but a way to tell a standalone
  book from a magazine … let us sort by kind; not too fine — magazine
  and book, book including the dime novels") — Decision 1 of 19 October
  revised: the items that are not magazine issues are **sorted by
  kind, not thrown out**. Two kinds: `magazine` (an issue of a
  magazine: the protocol's corpus — the counts, the verification
  sample, the backgrounds) and `book` (a standalone book, a story
  collection, a paperback, a dime-novel or nickel-weekly number with
  one novel), recorded in config/corpus_kinds.json; a book stays in
  the data, is assembled as a book (pipeline/s08_book.py: a novel is
  one piece with its chapters, a collection its listed pieces; the
  front matter and the publisher's catalogue apart) and serves as the
  other side of a reuse match (a magazine story reprinted in a book is
  reported as such). What leaves the corpus does so for a reason, not
  a kind, in config/corpus_set_aside.json: an excerpt of a magazine
  (pages cut out of an issue; a duplicate when the issue is in the
  corpus), not English, not a text (an index, a cover gallery), a
  comic, outside the period. The decision per item is made by clicks
  on /review/nonmagazine (site v0.25.0; the rule's class suggests the
  kind), applied by scripts/apply_kinds.py; the sample slots held by
  books or set-aside items are redrawn. Also from Sujin's reading of
  21 October: a cover page is typed `other` for now (whether a `cover`
  type is needed is decided later).
- 2026-10-21 (Sujin Kang's level-1 contents checks, 31 issues, in the
  notes of the checks) — **the kinds of pieces**, as the readers and the
  assembler use them from now on: `story` is fiction of any length
  including a serial part ("featured novelet" is a story); `poem` is
  verse, songs, ballads; `feature` is non-fiction (an article, a "true
  story", fact, hints, a quiz, pictures, an unsigned filler); `letters`
  is the readers' and the editor's departments — the letters column,
  the editor's notes or page, a readers' questions department — kept
  apart from features ("let's classify editor's notes as letters to
  keep them distinct from feature"); `house` is the publisher's own
  matter (a club notice, the next issue). Rules 2.9 read the kinds from
  the contents sections and the departments list that way; the kind of
  a piece is changed by a click on the contents-check page (site
  v0.26.0), saved with the check. An issue whose contents the machine
  did not read is answered on the same page: no contents page (level 2
  only) or a page not read (its pieces count as missed).
- 2026-10-26 (Sujin Kang, answering the five questions of 25 October
  after completing level 1 on 150 issues) — (1) the pieces the parser
  missed are counted on the check page from the list of records no
  entry claimed (site v0.27.0); (2) **letters/department** is the
  kind of every recurring department of a magazine — the readers',
  the editor's, a conducted column — and **feature** a one-off
  non-fiction piece; (3) a "true story" is a **story** even when the
  section says true; (4) the Weird Tales Club is letters/department;
  (5) a **bound volume** of several issues is kind `volume`: kept in
  the data, assembled as a magazine, not counted as an issue, not in
  the sample. D-2, D-3, D-4, D-6 and R-8 as recommended
  (decisions-reuse-D3-D4-D6-2026-10-18.md; R-8: tiers S7-S8 coded, S9
  deferred and reported). Rules 2.10 and site v0.27.0 carry (1)-(5).
- 2026-10-26 (Sujin Kang, from the level-1 checks of the redrawn slots:
  "handle the cover too; the files that have no cover and begin with the
  text need looking at") — the **cover** is a record of its own: type
  `other`, department `cover` (the masthead, the cover lines, the
  price, joined under the magazine's name; rules 2.12), never house.
  A survey of what every issue's first scan is (cover / contents on the
  cover, as The Black Cat printed it / running text, the cover and the
  front matter missing / blank / other) is run over the corpus
  (scripts/cover_survey.py) and its result goes into the manifest as
  `first_scan`; whether the files that begin with running text stay in
  the corpus is decided on the survey (recommendation: they stay, flagged
  incomplete; they count for nothing at level 1). **The cover is never
  read as a contents page** (Sujin, 18:40: "the cover highlights
  particular pieces and is unfit for extracting the contents; a file
  without a contents page goes by the rules as far as possible"): the
  contents search skips a first scan that looks like a cover, unless a
  reader names that scan on the check page; an issue without a contents
  page is assembled from its pages alone.
- 2026-10-29 (Sujin) — The corpus window is 1890–1955 (main.tex §2). Nine fiction-magazine items dated 1891–1895 that
  had been set aside on 26 October are magazine issues of the corpus (Argosy 1891 ×4, 1892, 1894 ×2; The Black Cat vol. 1
  no. 1, 1895; Pearson's Library 1895). Ally Sloper's Half Holiday 1895 is set aside as a comic paper. The National Police
  Gazette 1891–92 and early_pulp_fantasy_1893 wait for Sujin's own click. The site's era strip and sitemark read 1890–1955.
  The sample is frozen and is not redrawn; none of the nine is in it.
- 2026-11-11 (Sujin) — Two items leave the corpus, found when the trial of rules 2.14 step 2f was read record by
  record: the Deep Red Horror Handbook, kept as a book on 21 October, is outside the period (a film handbook of the late
  1980s; the five Deep Red issues were set aside for that reason on 21 October); Ken, May 1938, the one issue of a
  news magazine in the selection, is set aside as "not a fiction magazine" (a new reason; the corpus is fiction
  magazines). Both stay on disk. Neither is in the verification sample. Three items set aside as excerpts on 26
  October (Earth's Last Citadel 1943, The Human Pets of Mars 1936, Yellow Men of Mars) had kept their line as books
  in config/corpus_kinds.json; the lines are removed: 634 books and volumes are listed, none of them set aside. The
  remaining 413 issues of step 2f wait for the audit of the paratext records (scripts/paratext_audit.py).
- 2026-12-02 (Sujin) — The kind review of the corpus (/review/corpus, 30 November–2 December; every title with a low
  share of story words decided) is applied: 176 items are set aside — 138 as not fiction magazines (hobby, health,
  humour, general, women's, society and men's magazines, film studies; The Tatler 29, Mechanix Illustrated 6, Punch 6,
  Air Trails 9), 17 comics, 12 as **true-story magazines** (a class of its own, see below), 5 outside the period, 3 not texts, 1 excerpt. They stay on disk and in the approved list; four of them hold slots of the
  verification sample, which is frozen: the slots stay and are reported as set aside. The Novel Magazine, volume 2, is
  a bound volume. **The nine issues of 1891–1895 decided back into the corpus on 29 October are taken off the set-aside
  list now**: on 29 October only the documents were changed. Science and Invention (5 issues) stays in the corpus with
  the assembly mark. No item is set aside for a fault of the assembly: the listed issues that stay go to the diagnosis
  (design, section 3.6).
- 2026-12-02 (Sujin) — **True-story magazines.** A magazine whose stories are true by its own published statement is
  not part of the fiction corpus and is set aside under a reason of its own, "true-story magazine", so that these stay
  together and can be studied for reuse on their own; how they are used is decided after the corpus has been shared
  with Prof. Tenen. "Verified as true" means the magazine's own announced standard. A magazine presented as true and
  fiction by its nature stays in the corpus (Ghost Stories). Classed now, each on a statement found in its own pages:
  True Detective (1954), Master Detective (3), Complete Detective Cases (4), Uncensored Detective Magazine, Amazing
  Detective Cases, Women in Crime, Startling Detective — 12 issues. True Detective Mysteries (28 issues, 1925–1930, the
  years in which it mixed fiction and fact) stays in the corpus and is to be checked, with the other titles listed in
  docs/true-story-magazines.md.
- 2026-12-15 (Sujin) — **The four items never processed** (Comic Book RAR masters the imaging could not unpack on
  17 October; looked at on 15 December). Three are taken into the corpus: Astounding of November 1934 (a 7z archive
  under the name .cbr, intact, 164 pages), Other Worlds no. 20 (one page file of 165 damaged) and Spaceway, British
  edition, of February 1954 (cut off at the archive: 3 of 132 pages lost). The pages that cannot be had are blank
  pages in their place, declared in config/damaged_masters.json and reported per issue (`pages_lost_at_source`).
  Astounding of March 1934 is **set aside as an incomplete scan**: its master is cut off at the archive itself and
  pages 86–159 of 160 are lost. This is damage of the source, not a fault of the pipeline (the rule that no issue is
  set aside for a fault of the pipeline or the assembly stands). The other scan of that issue on the archive lies
  outside the Pulp Magazine Collection and is not taken in its place.
- 2026-12-15 (Sujin) — **Four small items that are not issues are set aside** (they were the four magazine "issues"
  of a few page images among those without a story record): two picture galleries as not texts (four Galaxy covers
  of the 1950s; Famous Fantastic Mysteries pulp magazine art, 38 images), four pages cut out of Amazing Stories of
  November 1951 as an excerpt of a magazine, and a four-page facsimile (1963) of the fanzine The Burroughs Bulletin
  no. 1 (July 1947) as outside the period (the reason that names reprints and fanzines). They stay on disk and in
  the approved list.
- 2026-12-22 (Sujin) — **The model's check is run on the issues read anew in December** (paste P52dj; 108 of 108
  checked), so that every issue of the corpus has been through the same stages; and the direction for the freeze is
  the stricter one advised on 15 December ("권고 방향 정해서, 진행해주세요"): the analysis version `1.0` is named in the
  Stage 1 revision with its label, commit and sha256 values and deposited then; snapshots shared before are
  `1.0rc-<date>`; after in-principle acceptance a change to the corpus is put to the editor or goes into a version
  1.1 reported as exploratory; the page on the analysis population and the statement on the rehearsals go to the
  co-authors and into the Stage 1 revision (docs/analysis-population-and-sensitivity.md,
  docs/statement-on-reuse-rehearsals.md — drafts until the three authors have agreed).
- 2026-12-23 (Sujin) — **Magazines of true stories are in the corpus.** "실화, 각색이지 뉴스는 아니므로 제외하지 않도록
  합니다": a magazine that tells true cases as stories is not set aside; news and reportage are not in the corpus.
  This replaces the rule of 2 December. The five detective titles read on 22 December stay (True Detective
  Mysteries 28, Startling Detective Adventures 4, Inside Detective, Best True Fact Detective, Sensational Crime
  Confessions), although their own pages present them as true. **The twelve issues set aside on 2 December as
  true-story magazines return to the corpus**, so that one rule holds for every title (Complete Detective Cases 4,
  Master Detective 3, True Detective, Amazing Detective Cases, Startling Detective, Uncensored Detective Magazine,
  Women in Crime). Inside Detective of April 1939, nine page images, is set aside as an excerpt of a magazine. The
  titles presented as true form a named group, 88 issues, and the registered analysis is run once without them
  (S4). Open: seven issues of detective titles set aside as "not a fiction magazine" by the kind review are to be
  looked at under the same rule (docs/true-story-magazines.md).
- 2026-12-23 (Sujin), later the same day — **The rule applied to the class "not a fiction magazine".** The seven
  issues of detective titles set aside there in the kind review return to the corpus: Front Page Detective 3,
  American Detective, True Crime Detective, True Police Cases, and Real Detective of November 1932 "for now"
  ("탐정 잡지는 복귀를 하고, Real Detective 1932 도 일단 복귀"; that issue also carries comment and news columns, which
  are features). True Mystic Confessions (1937), a confession magazine found when all 139 items of the class were
  read by the narrative measure, returns with them. The group presented as true is 96 issues. Nothing else of the
  class is touched (docs/true-story-magazines.md).
- 2026-12-23 (Sujin), afternoon — **Issues in the corpus twice.** Five pairs of magazine issues in the candidate
  1.0rc-2026-12-23b are the same issue scanned twice (the issues' whole texts compared: 0.985–0.999 of the runs of
  six words shared): Two Western Books (undated / summer 1949), Tops in Science Fiction, British edition (two scans
  of 1954), Avon Western Novel Monthly (undated / 1950), Avon Fantasy Reader no. 12 (undated / 1950), Science
  Stories no. 1 (undated / October 1953). One scan of each is set aside as a duplicate scan, by the keep order of
  4 November. Because the duplicates of October were found from pairs of story records and could see neither an
  issue without a story record nor text read later, **the whole corpus is checked once more before the freeze, issue
  against issue** (scripts/issue_duplicates.py). What issues share short of being the same issue is counted and not
  looked at before acceptance.
- 2026-12-23 (Sujin), afternoon — **The paratext post-process is applied to the 49 issues corrected by people that
  are live at earlier rules**, as it was to the other issues held at earlier rules in November. Read as a plan
  first: 83 pieces in 33 issues, 217 boxes, 10,481 words would leave their pieces; in records typed story 179 boxes,
  6,199 words, 64 records — 0.17 % of those issues' story words. Of a seeded sample of thirty boxes, 27 were
  advertisements, coupons or house matter and 3 story text taken by the masthead cue. Boxes and records a
  correction names are left as they are; the copies of November's kind are kept and `--restore` undoes an issue.
- 2026-12-23 (Sujin), afternoon — **Human verification of the corpus: Sujin Kang leads; the readers are graduate
  students hired for the work.** The design (measurement — the held-out contents check, the control set of
  hand-transcribed pages, a reading of story records — kept apart from correction — the marked classes judged in
  full, the undated issues' dates, the author table) is a draft in the shared folder
  (human-verification-design-DRAFT-2026-12-23.md). Open: how many readers and hours; whether the corrections are
  made before the analysis version is named; the order of measuring and correcting.
- 2026-12-23 (Sujin), late afternoon — **175 issues set aside as scans of issues the corpus holds already.** The
  check of the whole corpus (scripts/issue_duplicates.py, 5,944 magazine issues compared as wholes) found far more
  than the five pairs: 146 duplicate scans and 19 British or Canadian editions decided by the rule, and ten read
  and decided by hand (five duplicate scans dated or named two ways, three foreign editions that hold a part of an
  issue, two single stories cut out of an issue) — 175 issues, about 2.4 % of the story words; of the 165 decided by
  the rule 100 are science fiction and 113 of the 1940s and 1950s. Four reprints of a novel or a selection in another publication are left in:
  reprints are the registered study's matter. **The keep order of 4 November stands**; in 15 pairs it keeps an
  undated scan (more stories or pages) and sets a dated one aside, and in some of them the two identifiers name
  different issues: the dates of those 15 are to be read from the cover, with the undated issues. One issue set
  aside (Avon Fantasy Reader no. 2, 1947, held at rules 2.6) carries two corrections of 9 October (a role, a
  verification); the scan kept is at rules 2.15 with seven stories against four.
- 2026-12-23, corrections to the entries of the afternoon. (1) The figures given for the post-process on the 49
  corrected issues were read from boxes looked up wrongly: what leaves records typed story is 7,754 words (0.22 %
  of those issues' story words) in 138 new records, not 6,199 words in 179 boxes; and a seeded sample of thirty of
  the new records, read after the corrected script was applied on a private copy, is thirty advertisements,
  coupons, copyright and acknowledgement lines and house matter — none is story text (the "3 of 30" came from the
  wrong look-up). (2) Why the duplicates were missed in October is not established: nearly all of the 175 were read
  before the dry runs and most have story records, so "no story record" and "read later" explain a few of them
  only. To be found out before the reuse stages are relied on (scripts/duplicate_items.py and the pair table it
  read).
- 2026-12-23 (Sujin), evening — **Cover dates read from the issue.** The thirteen kept scans of the duplicate
  pairs whose duplicate carried the better date take that date: for eleven the first pages print it (the archive
  item's own name says another issue in seven of them), for the two Avon readers no date is printed and the year
  comes from the other scans of the same issue. The approved list is not changed: config/cover_dates_read.json is
  laid over it by the release, with `cover_date_source` and `cover_date_archive`. (The question put to her spoke of
  fifteen issues; they are fifteen pairs and thirteen issues.)
- 2026-12-23 (Sujin), evening — **One more author merge:** "bando binder" (2 records) into "eando binder" (113), a
  misreading of the by-line; added to config/author_table.json.
- 2026-12-23 (Sujin), evening — **Five magazine issues recorded as books are given the kind magazine**: True
  Romances of July 1936, and Wild West Weekly of November 1929, November 1934, February 1937 and March 1940 — the
  pulp magazine of Street & Smith, classed by rule on 21 October with the nickel weekly of the same name (the 43
  numbers of 1904–1925 stay books). They had been assembled in the book mode; they are assembled again as
  magazines from the reading they have, the model's decisions made on the book-mode assembly set aside, and checked
  by the model again. Found when the list of the titles presented as true was checked against the corpus: True
  Romances of July 1936 was counted in the group of 96 by its name while its records were in books.jsonl (in the
  candidate 1.0rc-2026-12-23c the group was 95 magazine issues, 1,325 story records, 5,844,503 story words; the
  figures 96, 1,344 and 5.9 million given earlier that day included it).
- 2026-12-27 (project lead) — **Inspection is kept apart from corpus modification.** On the inspection pages (site
  v0.33.0, `docs/inspection-queue.md`) saving a reading never modifies the corpus. Readings and proposed corrections
  are kept in logs of their own, drafts apart from completed readings, every version kept, each reader's readings
  under the reader's own account. A proposed correction remains a proposal until the project lead approves it
  explicitly; approved corrections are applied in a separate step. Correction work is kept separate from independent
  quality evaluation: "The inspection queue is a purposive collection of cases for review and correction. Independent
  evaluation samples will be designed separately, with prior inspection and correction histories documented."
