# The inspection queue

Site v0.33.0, 27 December 2026. Pages: `/review/inspect` (the queue), `/review/inspect/<n>` (an item),
`/review/inspect/resume` and `/review/inspect/next` (where the reader was; the first unread item),
`/review/inspect/summary` (what the readings say). Code: `webapp/inspect_pages.py`,
`scripts/build_inspection_queue.py`, `scripts/check_inspection.py`; tests: `tests/test_inspection_pages.py`,
`tests/test_inspection_queue.py`.

## What it is for

The issues and records most likely to be wrong are read on the project's site in one fixed order, with the scan,
the contents page and the extracted text side by side. Each reader reads independently, under the reader's own
account; a lead can adjudicate.

The inspection queue is a purposive collection of cases for review and correction. Independent evaluation samples
will be designed separately, with prior inspection and correction histories documented. (The project lead's
wording, 27 December 2026.) The inspection history of an issue or a record is in the logs below: every reading and
every proposed correction is a dated line under the reader's account.

**It does not correct the corpus.** A reading is a judgment kept in a log of its own. What a reading proposes is a
proposal until the lead approves it and a separate step applies it.

## The queue

`scripts/build_inspection_queue.py --release data/release/<label>` writes it from a release candidate. It reads the
candidate's `issues.csv`, `manifest.json`, `stories.jsonl` and `parallel.jsonl` and the contents readings; it writes
only under `data/review/inspection/`. `--plan` prints the counts and writes nothing; `--per-category` and `--early`
(the decades of block C) change the two numbers the rules leave open; a queue that has readings is not replaced by a
different one unless `--force` is given (the readings stay, under their issue and record identifiers).

| block | what | rule |
|---|---|---|
| A | every magazine issue without a story record | `story_records` is 0 in `issues.csv`; the features marked `story_likely` in them are named as the records to look at first; the Argosy issues of June and September 1897 come first |
| B | selected cases, a fixed number per kind (8 unless `--per-category` says otherwise), the clearest first, one per magazine title | see below |
| C | early magazines without a contents reading | magazine issues of the 1890s and 1900s whose `contents_reading` is not True, by cover date |

The kinds of block B, each chosen from the candidate's own marks or with the project's own tools:

| kind | the cases | ranked by |
|---|---|---|
| missing | issues whose contents page lists a story (placing confidence 0.8 or more) at whose scan no record begins under its title, no story record begins within a page, and that no record is marked as holding | the number of such entries |
| merged | records marked `merge_suspect` | the number of story entries the contents page places inside them, then length |
| fragmented | issues with records of type story under fifty words | the number of such records |
| misclassified | features marked `story_likely` that no person has read | length |
| advertisement | story records with paragraphs (eight words or more) that pass the assembly rules' selling test (`pipeline/s08_assemble_rules.sells`) | the number of such paragraphs |
| serial | story records with a serial part number and no link to the part before or after | titles with most issues in the corpus first |
| ocr | issues whose OCR status is not complete or that lost pages at the source; story records of 300 words or more with a share of dictionary words under 0.90 | the lowest share first |

An issue or a record is in the queue once. A case that lies in an issue already queued as a whole is named inside
that issue's item and is not an item of its own. The builder checks its counts against the candidate (the number of
issues without a story record against the manifest; the `story_likely` records in them against `issues.csv`; the
lines and bytes it read against the manifest) and writes nothing when one differs. A record or a contents reading
whose fields cannot be read as expected is left out and named in the report; it does not stop the build.

Files, all under `data/review/inspection/`:

| file | what |
|---|---|
| `queue.json` | the items in reading order: number, block, kind, issue, record, why it is there, the records named in it; the release it was built from; the rules; the counts and checks |
| `queue-report.md` | the same counts and checks in prose, with the list of items |
| `issues/<issue>.json` | for every issue the queue touches: its records without their text (type, title, scans, regions, the release's marks) and the place of each record's line in the release files |
| `readings.jsonl`, `drafts.jsonl`, `positions.json` | the completed readings, the drafts, the readers' places (below) |
| `assignments.json` | optional: `{"<account>": {"items": [1, 2, …], "mode": "inspection"}}` gives a reader a share of the queue (see Readers) |

## What a reader sees

- **The scan** of any page of the issue: step with the arrows or the arrow keys, type a scan number, jump to the
  record's first or last page or to the contents page, enlarge. The text follows the scan as the pages are turned
  (a box turns that off); a scan whose image is not on the server is said to be so and its regions are still
  drawn. The regions of the record being read are drawn in blue, those of other records in grey dashes; a click on a region names it and the record that holds it. Under
  the scan: the records with text on that page, each with a link to read it.
- **The records of the issue**, in reading order, with type, title, author, length and marks; the ones named for
  the item are marked.
- **The contents page** as the assembly read it, entry by entry, with the record that begins at each entry's place;
  or, where none was read, the first scans to look through.
- **The record in the candidate**: its fields, where title and author come from, its status and who changed or
  verified it, the rules that assembled it, its marks (`story_likely`, `merge_suspect` with the entries inside,
  the share of dictionary words, the serial part and its links), an earlier reading of it on the corpus review, the
  assembly's notes.
- **The text**, twice: region by region as it was read (each paragraph named by scan and letter; a click shows it
  on the scan), and as released in the candidate (read from the release file itself, by the place recorded in the
  issue file; when the release file is not on the server, the live record's text, and the page says so).
- **What is already known of the issue**: an earlier contents check, an assembly mark, a kind decision.

## What a reader records

For a record: what it is (a whole story or instalment, a piece of a story, more than one piece, narrative presented
as true, an article or feature, a department, a poem, paratext, cannot tell); whether its start and its end are
right; what is wrong with it; how the text reads; proposed corrections (below); how sure the reader is; a note.

For an issue: whether the item is the issue it is recorded as; what its contents page is and at which scan; how
many stories the reader finds and how many have no record of their own; what is wrong in the issue; the issue as a
whole (usable, usable after small corrections, to be assembled or read again, should leave the corpus, cannot
tell); proposed corrections; how sure the reader is; a note.

**Proposed corrections** are entries the reader adds, as many as are needed, on a record or on an issue. Each says
what is proposed — a work on these pages (as it should be recorded), a split, a join, a work that has no record of
its own, advertising or other paratext to take out, a serial connection, a change of classification, a correction
of title or author, pages to be read again, other — and may give the title and the author as printed, the
classification, **page ranges** (any number: a work that continues elsewhere has one per run of pages; each end is
a scan and, where needed, a region on it, which can be taken from the scan shown or picked by clicking a region),
the other record or issue concerned, the serial part, how sure the reader is, and a note. Every field may be left
open: a scan the reader cannot tell is left empty or typed as a doubt ("386?") and is kept as typed. An entry with
nothing in it is not kept. **Every entry is a proposal.** Nothing on the site applies one; the summary and the
export give each the state `proposed` and no other.

An item that is a whole issue has both forms, each saved by itself: saving one never touches what is in the other.
The record's form comes first while records named for the item wait to be read, the issue's form once none waits;
"mark as read, go on" follows the same order and then moves to the next item that is not read. When the issue is
marked as read while records named for it are not, the page asks first and names them; the reader may say "all the
same", and the reading then records over which records it was said (`override_unread`).

These are a reader's judgments. Nothing is computed from them on the site but counts of readings.

## Saving

- **Drafts.** A moment after the reader stops typing, the page saves the form as a draft and says so above the form
  ("Draft saved 18:31:07"). The reader can also press "Save draft now". A draft is the reader's own working copy:
  nobody else sees it, a lead included, and it is in no summary and no export.
- **Completed readings.** "Mark as read" completes a reading. A later change to it is a draft again until the
  reader marks the form as read once more, which makes a **new version**; every version stays in the log and is
  shown, whole, under the form ("History").
- **A draft never touches a completed reading.** While a draft is open on a reading that was marked as read, the
  completed version stands — it is the one in the summary, the export and the counts — and the item stays read. The
  form shows the draft and says so; "Discard" closes the draft and shows the completed version again. The draft's
  lines stay in the log.
- **Nothing is cut.** Titles, notes and proposals are stored whole. One saving may be 2,000,000 bytes long; a
  longer one is refused whole and the form says so, with the text left in the form. A value that is not one of the
  page's own choices is refused in the same way; none is dropped silently.
- **When the server cannot be reached**, the form says "NOT SAVED on the server", keeps what was typed in the
  browser, and tries again by itself. If the page is closed before that succeeds, the text is put back into the
  form the next time the item is opened in that browser, and saved as a draft; if the reading was saved from
  another computer in the meantime, the server's version is shown and the text typed here is offered beside it.
- **The reader's place** — item, record and scan — is kept as the reader moves. The queue page offers RESUME (that
  place) and NEXT UNREAD (the first item not marked as read); an item opened without a record or scan in its
  address opens where the reader last was in it.
- **Progress** is counted at two levels and shown on the queue and on every item: the items (whole issues and
  single records) marked as read, and the records named for reading (those named inside the issue items, and the
  single records). Only completed readings count.

## The logs

All under `data/review/inspection/`; the first two are never changed after a line is written.

`readings.jsonl` — one line each time a reader marks an issue or a record as read:

```
{"id": "…", "ts": "2026-12-27T18:40:02", "user": "<account>", "role": "reading" | "adjudication", "status": "done",
 "mode": "inspection", "queue": "inspection-2026-12-27", "release": "1.0rc-2026-12-23d", "item": 12,
 "item_id": "record:<record id>", "target": "issue:<issue id>" | "record:<record id>", "unit": "issue" | "record",
 "issue": "<issue id>", "record": "<record id>" | null, "text_sha1": "<the record's checksum in the candidate>",
 "version": 2, "revises": "<id of the reader's version before>" | null, "based_on": "<the version the page had shown>",
 "from_draft": "<id of the draft it was made from>" | null, "p": <the scan shown>, "override_unread": [ … ],
 "j": {"is": …, "start": …, "end": …, "problems": [ … ], "ocr": …, "nothing_to_correct": false, "confidence": …,
       "proposals": [{"kind": "work", "title": "…", "author": "…", "type": "story",
                      "ranges": [{"from": 2, "from_region": "2A", "to": 62, "to_region": "62D"}, {"from": 96, "from_region": "", "to": 98, "to_region": ""}],
                      "related": "", "part": "", "of": "", "certainty": "probable", "note": "…"}, … ],
       "note": "…"}}
```

A reader's last line for an issue or record is the version that stands; the earlier ones stay.

`drafts.jsonl` — one line each time a draft is saved with a change (`"state": "open"`, with the form's content in
`j`, `"auto"` true when the page saved it by itself, `"base"` the completed version it started from), and one line
when a draft is closed: `"submitted"` (with the id of the reading made from it), `"discarded"`, or `"reverted"`
(typed back to the completed version). The last line for a reader and target says whether a draft is open.

`positions.json` — each reader's place (item, issue, record, scan, time). The reader's own entry is replaced as the
reader moves; it is not a judgment and has no history.

**Saving writes these files and nothing else.** The tests compare every other file of the project before and after
(`tests/test_inspection_pages.py`: `test_only_the_three_logs_are_written` and the tests beside it), and
`scripts/check_inspection.py` repeats the comparison on the server, on the candidate, the configuration, the
corrections by people, the exports, the other review logs and the issues it looks at, after saving into a temporary
copy.

An item counts as read for a reader when the reader's reading of the item itself — the issue for an issue item, the
record for a record item — is marked as read.

## Readers, and the independent verification to come

What is served now is the lead's inspection: everything known of an item is shown, and what is saved is judgments
and proposed corrections.

- Every reading is kept under the reader's account. A reader sees their own readings and drafts and nobody else's.
- An account named in the queue's `leads` (`--lead <account>` when the queue is built), or an administrator of the
  site, sees every reader's completed readings of an item, folded, and the readers' progress; and can save an
  **adjudication** — a reading with role `adjudication`, kept beside the readers' and beside the lead's own.
- `assignments.json` — `{"<account>": {"items": [1, 2, …], "mode": "inspection"}}` — gives a reader a share of the
  queue; an item given to two readers is read twice, independently. A reading of an item outside the share is not
  taken.
- `/review/inspect/summary` lists the completed readings that stand and, one line each, the corrections proposed,
  and for a lead the records two readers read differently; `/review/inspect/export.json` gives a lead the same as a
  file.

Designed for, and not served yet — **independent verification by further readers**: a share per reader
(`assignments.json`), the earlier judgments hidden from the reader (the lead's and other readers' readings, which
are hidden from every reader already, and also the reasons an item is in the queue, the machine's marks and the
earlier readings of the corpus review), and the lead's adjudication of two independent readings. The hook is the
assignment's `"mode": "blind"`, which every reading line records (`"mode"`). Until that mode is built the site
**fails closed**: an account set to `blind` is shown no item at all and its savings are refused, so that nothing
is shown by accident to a reader who should not see it. Its readings will go to the same logs, apart from the
lead's inspection by account, role and mode; correction work and an independent evaluation of quality are kept
apart in that way. Independent evaluation samples will be designed separately, with prior inspection and
correction histories documented: for any issue or record these logs say who read it, when, in which role and mode,
and what was proposed for it, and what was corrected in the corpus is in the corpus's own correction logs.

## From readings to corrections

Not built, and not to be run without the lead's approval: (1) the readings are exported; (2) the proposed
corrections are put in one list, with the reading behind each (the summary page and the export do this already);
(3) the lead approves, changes or drops each; (4) the approved ones are applied by the project's existing means for
corrections, which keep every change as a dated event under a person's name, and a new release candidate is
written. Until then the corpus is what it was.

## The check on the server

`python3 scripts/check_inspection.py --user <lead>` makes the pages in its own process as the site makes them (no
login, no request to the running site), saves a draft, a completed reading, a second version with proposed
corrections, the question before an issue is marked as read, and a reader's place into a temporary copy of the
queue, and compares the corpus's files before and after. It prints three lines beginning `SELF-CHECK ok`, or one
beginning `SELF-CHECK FAILED`.
