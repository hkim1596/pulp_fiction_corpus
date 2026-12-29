# The corpus build log

A dated record of how the corpus was built — every run, every count, every version, every decision — kept so
that the database can be published (Zenodo) and described in a data paper for the Journal of Open Humanities Data
(openhumanitiesdata.metajnl.com: 1,000–1,500 words; sections Overview — repository location, context; Method —
steps, sampling strategy, quality control, constraints; Dataset description — object name, format names and
versions, creation dates, dataset creators, language, license, repository name, publication date; Reuse
potential). Heejin, 4 October 2026: "Just keep log of everything, so we can publish our database."

Where the machine-written record is (all on the server under `data/corpus/` unless said otherwise):

| file | what it holds |
|---|---|
| `data/survey/items.jsonl`, `enrich.jsonl` | every item of the archive's collection (28,411 on 4 October 2026) with the derived fields; the per-item metadata record (page count, OCR engine, detected language) |
| `data/survey/selection.jsonl`, `selection_counts.json`, `duplicates.json` | every item's decision and reason under the selection rule; the counts per clause; the duplicate groups |
| `config/corpus_issues.json` (archived as `pilot_export/p50_corpus_issues.json` in the Dropbox folder) | the issue list: id, archive identifier, magazine, cover date, year, genre, undated flag, page count in the record, alternates |
| `config/corpus_approval.json` (git) | the approval: who, when, the list's SHA-256 fingerprint, the counts, the settings |
| `config/corpus_settings.json` (git) | every setting the stages used, versioned |
| `run_info.jsonl` | one record per start of the orchestrator: host, git commit, Python, the versions of surya-ocr, spaCy, the model, Pillow, torch; the settings; the approval |
| `events.jsonl` | the chronological log: every stage finished or failed for every issue (with sizes, pages, seconds, errors), every deletion and why, every run start |
| `state/<id>.json` | the same facts per issue: for the download the archive's file names, sizes and md5s, the archive's upload and change dates and OCR engine; for the imaging the page count, the master's pixel size, the nominal dpi; for the reading the pages and seconds; for the lemmas the token count; for the assembly the record counts |
| `fetch_manifest.jsonl` | every file fetched from the archive (role, name, bytes, md5) and every issue event of the downloader |
| `data/timings.jsonl` | one line per stage per issue: seconds and pages (the site's /timing page reads it) |
| `data/raw/<id>/meta.json` | the archive's full item record as fetched (files, md5s, dates, uploader's metadata) |
| `progress.json` | the running counts (rewritten every minute) |
| `run.log` | the console output of the orchestrator (tee) |

Code: github.com/hkim1596/pulp_fiction_corpus (public); the build runs from the commit recorded in `run_info.jsonl`.

## Entries

### 2026-10-04 — the selection rule and its counts (sandbox, survey of 4 October, no enrich records)

Source: the Internet Archive collection `pulpmagazinearchive`, surveyed with `pipeline/s00_survey.py --run`
(the collection's item list through the archive's search API; derived fields: language class, kind, genre,
year, magazine name). Items: 28,411.

The rule (`pipeline/s00b_select.py`, clauses in order; an item is set aside at the first clause it fails):
1. language: marked English, or no language record — 22,448 (set aside 5,963);
   1b. the archive's text detected as not English (from the enrich record; none in the sandbox) — 0;
2. dated: a cover year from the date field, else the year field, else the title — 21,249 dated; 1,199 undated
   are KEPT and flagged (out of the dated analyses);
3. window 1890–1955 — 11,513 (set aside 9,736);
4. kind: fiction magazine — 8,538 (set aside: comic magazine 337, dime novel 2,387, general-interest magazine
   277 [subcollections libertymagazine, colliersmagazine, mccallsmagazine, mccluresmagazine], non-fiction
   magazine 1,173);
5. duplicates: one record per issue — 7,467 issues; 1,071 items are duplicate scans, kept as "alternates" of
   the item with more pages (then the better archive text, then the earlier upload) and never downloaded.
   Two items of one magazine are one issue when both carry a volume and number and they agree; or both carry a
   whole number (#24) and it and the year agree; or the cover month agrees and is a real month (year-only records
   never merge) and, where either carries a day, both do and agree; a month alone merges only magazines that are
   not more than monthly (fewer than 15 distinct issues in every year). The cover month is read from the title
   first, then from the archive's date field; a date field of January 1st counts as "year only" (258 of the
   window's 01-01 dates stood under a title naming another month or season; 4,885 of 6,200 dated items carry
   day 01). Undated among the 7,467: 604. Magazines (one key for spellings that differ only in "The" or
   punctuation): 1,605. Page counts known for 2,701 issues (median 133); estimated pages 980,000.

Known limits of the rule, recorded: the British and the American edition of a magazine with the same whole
numbers merge under one magazine key (Zane Grey's Western Magazine, British Edition); an undated item is never
merged; `format` (pulp or digest) is "unknown" for every issue because it cannot be read from the archive's
records — the imaging step records the master's pixel size and nominal dpi for a later pass. The meeting deck of
23 September 2026 counted 7,897 issues and 914 duplicates under the first rule (same magazine and cover month).

Decided 4 October: the 604 undated items stay in the list (the protocol keeps them out of the dated analyses
only) but are placed last in the download order; many are fan magazines of unknown date (collection
pulp_misc_horror, uploads of 2017), to be judged later.

### 2026-10-04 — the downloader and the imaging (sandbox tests)

`pipeline/s01c_fetch.py`: four items at once (the archive's guidance for bots), per item the metadata record,
`_djvu.txt`, `_djvu.xml`, `scandata.xml` and the `_jp2.zip` master (a PDF only when the item has no JP2 archive);
resumable (HTTP Range); size and md5 checked against the item record; 429/503 honoured with Retry-After; six
retries with growing waits; 1 s between files, 2 s between items per worker; User-Agent
"pulp_fiction_corpus/1.0 (text-reuse study, KNU Digital Humanities Engineering Center; contact
hkim1596@knu.ac.kr)". Masters kept zipped. Working images: JPEG, 2,200 px high (never upscaled), quality 90;
thumbnails 300 px, quality 80. Measured: one item of 32 leaves, 16.6 MB, 21 s with the pauses; the transfer alone
15 MB/s on a 37 MB file; imaging 0.36 s a page for 1,744 px masters, 1.2 s a page for 3,269 px masters.

`pipeline/s04b_lemma.py`: spaCy 3.8.16, en_core_web_sm 3.8.0 (pinned and checked at start), parser and NER off;
output per issue: text, lemma, part of speech, character offset for every token of the cleaned pages. 44,700
tokens in 4 s. The rule lemmatizer is consistent, not always right ("riding" → "rid"); both sides of every
comparison get the same treatment.

`pipeline/run_corpus.py`: download → image → read (Surya 0.22, one worker per GPU) → clean (s04 rules) →
lemma → assemble (s08 rules v2.3) → cross-issue links per magazine; the JP2 master deleted once its issue is
assembled; working images of the oldest assembled issues deleted when free space falls under 400 GB. A
two-issue trial of download and imaging through the orchestrator ran in 36 s; a restart found nothing to do.

### 2026-10-04 — the green light

Heejin: "I got the green light to go. Don't worry about the protocol anymore. Just keep log of everything, so
we can publish our database and write in https://openhumanitiesdata.metajnl.com". The run starts with
`pilot_export/p50_pastes.txt` (Dropbox). Every paste's output is appended here, with the date.

### 2026-10-04 (evening, KST) — the code on the server; the machine; the selection on the server

PASTE 1 (Mac): commit 2724719 "p50: the corpus stages …" pushed to github.com/hkim1596/pulp_fiction_corpus and
pulled on the server; the site restarted as v0.16.2.

PASTE 2 (server): 64 cores; 503 GB of memory (469 available); disks: root 1.8 TB with 445 GB free, /mnt/sda
3.6 TB with 2.7 TB free (the project's data), /mnt/sdb 3.6 TB with 3.3 TB free but not writable by our
account (so the masters stay on /mnt/sda). GPUs: four NVIDIA RTX PRO 6000 Blackwell Max-Q (97,887 MiB each);
memory in use: GPU 0 90,137 MiB, GPU 1 89,423 MiB, GPU 2 575 MiB, GPU 3 89,061 MiB — GPU 2 free for the
reading. Installed: spaCy 3.8.16, en_core_web_sm 3.8.0 (self-test ok: pipes tok2vec, tagger, attribute_ruler,
lemmatizer), internetarchive; Pillow 10.4.0 with JPEG 2000; pdftoppm present. Survey of the day: 28,410 items
(19,486 marked English, 2,961 unmarked, 5,963 other languages; 14,499 fiction magazines of all years with
822,692 page images in their records, 2,430 magazine names); enrich: 28,286 records from September kept, 164
fetched. Selection (17:18 KST): 28,410 → 22,447 English or unmarked (123 more set aside because the archive's
own text was detected as not English) → 21,214 dated + 1,110 undated kept → 11,501 in 1890–1955 → 8,511
fiction magazines (comic 263, dime novel 2,387, general-interest 277, non-fiction 1,173 set aside) → 7,440
issues; 1,071 duplicate scans as alternates; 589 undated; 1,582 magazines. md5 of the list:
10bc79121c3405d6b1257d405d8e0f6a. The differences from the sandbox (7,467) come from the enrich records
(detected language, page counts) and one item fewer in the collection.

Settings for the run (p50b, p50c): 12 imaging and 12 lemma processes; the reading server a vLLM container
started with surya's own command (VLLM_GPU_TYPE h100: 104 sequences, 16,384 batched tokens, 85% of the card's
memory) on port 8020 on GPU 0 — the other project gave up GPU 0 later the same evening, and Heejin decided
"Use only GPU 0. No GPU 2."; a second server on GPU 3 (port 8022) only if he frees it. The CHECK of 17:55 KST:
GPU 0 1,651 MiB used (a small process of the stylometry project), GPU 1 89,423 MiB (vllm-qwen3-14b, port 8004),
GPU 2 575 MiB, GPU 3 89,061 MiB at 100% (vllm-9b-gpu3, port 8006). Expected at the pilot's speed of 0.92 s a
page on one card (1,286 pages in 1,183 s on 20 August 2026, 24 GB batch settings): about 980,000 pages → ten
days on one card; the larger batch settings should shorten that. The download (about 0.7 TB) takes about a
day; imaging keeps pace. A reading worker whose server stops answering waits and marks nothing failed.

### 2026-10-04, 17:56 KST — the list approved

PASTE 3 (Mac): config/corpus_issues.json and selection_counts.json copied from the server;
`s00b_select.py --approve "Heejin Kim"` wrote config/corpus_approval.json: 7,440 issues, fingerprint
a8a60adbbe26…; commit af5562a pushed and pulled on the server. The approved list is archived as
pilot_export/p50_corpus_issues.json (Dropbox) with p50_selection_counts.json.

### 2026-10-04, 18:02–18:05 KST — the first twenty issues downloaded and imaged (PASTE 4)

Commit fe29714 (p50c: the reading on GPU 0 only) on the server. `s01c_fetch.py --run --limit 20`: twenty
issues downloaded (0 failed) and imaged in about two minutes end to end, four downloads at a time at 15–60 s
per issue (28–86 MB each; the archive's datanodes differ in speed), the imaging in parallel at 0.4–0.6 s a page
per process (68 pages in 27–57 s, 148 pages in 78 s, 158 pages in 67 s). Masters on disk: 1.3 GB for the
twenty — about 65 MB per issue, 0.7 MB per page, which puts the whole corpus's masters near 0.5 TB. The state
record of the first issue (10 Short Novels Magazine v01 n01 [1938-10], archive item
10-short-novels-magazine-v-01-n-01-1938-10, uploaded 2021-10-07, archive OCR tesseract 5.0.0-beta-20210815)
holds the four files' names, sizes and md5s, 148 leaves, master 1920 × 2980 px, scandata ppi 600 → a nominal
3.2 × 4.97 in, which is not the magazine's size: the dpi values in the archive's records are unreliable (another
issue claims 20 × 27.6 in), as expected; the format question (pulp or digest) will need a measurement of the
page images against the printed text size, later. /mnt/sda: 751 GB used, 2.7 TB free.

### 2026-10-04, 18:11–18:21 KST — the reading server on GPU 0; the first issue read (PASTE 4b)

The first try stopped itself: GPU 0 held 11,057 MiB (1,628 MiB of the stylometry process and 9,406 MiB of
another python process, PID 448434), over the paste's 10 GB limit. The paste was changed to allow a neighbour of
up to 20 GB and to give the server what is free less a 6 GB margin: a share of 0.83 of the card. The pilot's
stale server record (port 56169, container gone) was removed. surya-ocr on the server is 0.22.1; its vLLM image
vllm/vllm-openai:v0.20.1 was not on the machine and was pulled (the pilot's run of August used an earlier
image); the server (container surya-vllm-8020, model datalab-to/surya-ocr-2, 104 sequences, 16,384 batched
tokens, max model length 18,000) answered after 230 s including the pull; GPU 0 then at 94,282 MiB.

The first issue of the list, '47 — The Magazine of the Year, March 1947 (158 pages, archive item
47themagazineoftheyearv01n01194703bones): 158 pages read in 164.9 s — 1.04 s a page, the pilot's speed
(0.92) despite the larger batches, with the client process itself busy for 118.6 s of CPU (image loading and
encoding, result parsing): the client, not the card, looks like the limit, so the run starts with two reading
workers on the one server. Page 3 reads cleanly ("A Statement of Intention … IN THE first issue of a new
magazine it is customary to proclaim one's special identity. '47 is the only national magazine owned and
controlled by people who write, paint, and photograph professionally…"). Working images measured: 100 MB for
100 pages, 123 MB for 148, 59 MB for 68 — about 0.9 MB a page at 2,200 px and JPEG quality 90, twice the
estimate; the corpus's working images will come to about 0.9 TB, the masters about 0.5–0.7 TB: a peak near
1.5 TB on the 2.7 TB free, and the reaper's floor of 400 GB stands.

### 2026-10-04, 18:38 KST — the run started (PASTE 5)

`run_corpus.py --run` in tmux session `corpus` with PULP_SURYA_SERVERS naming the GPU 0 server twice (two reading
workers on one server), code fe29714, 7,440 issues. The first two minutes of the pane: downloads of 10-Story
Detective issues (114–116 leaves, 69–88 MB) at 16–53 s each, four at a time; one HTTP 500 from the archive on a
JP2 zip, answered by the downloader with a 30 s wait and a retry, as designed. The console goes to
data/corpus/run.log; the per-minute counts to data/corpus/progress.json; every stage event to events.jsonl.

### 2026-10-04, 18:50 KST — the first STATUS; the run stopped by itself at about 18:52

STATUS at 18:50:20 (twelve minutes in): downloaded 81, imaged 76, read 9, cleaned 9, lemmatized 9,
assembled 9, masters removed 9; pages imaged 8,617, read 782; rates since the start: downloads 304 an hour
(24 hours left), imaging 279 an hour, reading 44.8 an hour with two workers on the one server — against the 26
an hour one worker would give, so the second worker nearly doubles the rate; 166 hours (seven days) of reading
left at that rate; GPU 0 at 86% utilisation (so a third worker would gain little); free space 2,919 GB; no
issue given up. The nine assembled issues had their masters deleted as designed.

Then the pane showed the last download line at 18:52:20 followed by CORPUS-DONE: the orchestrator process had
ended without a word — no "nothing left to do", no traceback in the pane — with 7,355 issues still in the
download queue, 65 in the reading queue, and progress.json last written at 18:50:20 (the main loop had not
ticked for two minutes before the end). The reading server stayed up. Cause under investigation (PASTE 7b reads
the console log, the pane's scrollback, the kernel log and the last events, then restarts the run; nothing is
done twice). Change made at once (p50d): the orchestrator now writes its own log (data/corpus/orchestrator.log)
and a crash note (run_crash.log; run_faults.log for a crash of the interpreter itself) that do not depend on the
console pipe, and logs its own end.

### 2026-10-04, 20:05 KST — the cause of the stop; the restart (PASTE 7a, 7b)

The console log held the traceback the pane had scrolled past: `run_corpus.py` line 445, `log("run", f"reading
failed {iid}: {err[:300]}")`, TypeError on None — a reading result had arrived for an issue the resume scan had
already queued for post-processing (the worker marks the state file before it reports), the code fell into the
failure branch with no error text, and the orchestrator died at 18:51:10. Fixed (p50e): a result for an
already-queued issue is simply skipped. Also in the log: two issues whose imaging failed with "broken data
stream when reading image file" (a_fighting_man_of_mars_1931, a_town_is_drowning_1955) — a JP2 leaf Pillow
cannot decode; from p50e such a leaf becomes a blank page recorded in the state (bad_leaves) and
`s01c_fetch.py --repair` re-renders it from the archive's PDF (the PDF holds the leaves marked
addToAccessFormats in scandata.xml, in order). Python on the server is 3.10.12; no memory pressure (45 GB of
503 used); no kernel kill. Restarted at 20:05 with the p50d code (crash notes to a file) — the race could
recur until p50e is on the server (PASTE 7c, 7d). Progress at the restart: downloaded 89, imaged 83, read 12,
assembled 12.

### 2026-10-04, evening — the box-linking stage designed and built (s12_llm_link)

Heejin: a language model is to decide, box by box after the layout detection, what continues what; the local
model first, the Claude API (Fable or Opus) when it is unsure, a person when it is still unsure; GPU 2 for the
local lane; a trial first. Built in the sandbox with a self-test (prompt, answer parsing, record building,
comparison with the rules): docs/corpus-run.md, "The box-linking stage". Model ids and prices from
platform.claude.com on 4 October 2026: claude-opus-5-5 $4/$20, claude-fable-5-1 $10/$50, claude-sonnet-5-5
$2/$10 per million tokens. PASTE 8a reads the lab's own lane configuration (image, model, mounts) so the GPU 2
lane uses a model already on the machine.

### 2026-10-04, 20:30 KST — the fix on the server (p50e, commit dd8c5bb); a STOP that was not noticed

PASTE 7c put p50e on the server. PASTE 7d touched the STOP file and waited 25 minutes: the orchestrator (p50d
code) did not end. The cause is in the same main loop: progress() ran seven `du -sb` calls a minute over the
growing data tree, each allowed 600 s; on this disk they took minutes (the 0.0 directory sizes in the first
STATUS were their timeouts), so the loop stalled between ticks and the STOP file went unread. Fixed (p50f):
the sizes are measured by a background thread every half hour at the lowest disk priority (`nice`, `ionice`),
never in the loop. PASTE 7g ends the stuck process (tmux session, then the orchestrator and its reading
subprocesses by name) and restarts on p50f; an issue mid-reading is read again from the start.

The Anthropic API key: saved since 20 August 2026 in the Dropbox folder, secrets/pulp_env.txt (a mirror of the
server's ~/shared/khj/.pulp_env; the key begins sk-ant-a…), with PULP_CLAUDE_MODEL=claude-h… (Haiku, the pilot's
choice for s05). The box-linking stage reads ANTHROPIC_API_KEY from the same file; its model is set in
config/corpus_settings.json (llm_link.escalate.model), not by PULP_CLAUDE_MODEL.

### 2026-10-04, 21:03 KST — the restart on p50f; the reading had not moved for an hour

PASTE 7f (commit 260c781) and 7g: the stuck orchestrator ended by name, two failure marks cleared, the run
restarted at 21:03 on p50f; the first status ticks every minute again (downloaded 96, imaged 95, read 12,
assembled 12 at 21:04). Seen in the log: between the restart of 20:06 and the end at 21:03 no issue was read
(read stayed at 12, pages read at 982) although the two reading workers were alive and waiting for their
subprocesses — the reading server or the surya client had stalled; the subprocesses were ended with the
orchestrator. PASTE 7h checks whether the reading moves now (read events by time, the subprocesses' age, the
server's throughput lines and errors, GPU 0); PASTE 7i restarts the reading server if not — the workers put
their issue back and wait for the server, so the orchestrator itself is not touched.

### 2026-10-04, 21:22 KST — the reading check (PASTE 7h): the server idle, no reading subprocess, downloads held by refused files

The reading server was healthy and idle (its last requests at 20:09, a burst answered at 2,903 tokens a second,
then "Running: 0 reqs"); no s02 subprocess existed at 21:22, nineteen minutes after the restart; no
"reading_server_down" event; GPU 0 at 94 GB with the vLLM engine (83 GB), the stylometry process (1.6 GB) and the
other python process (9.4 GB). So between 20:06 and 21:03 the two s02 clients sent one batch of requests, got
their answers, and then hung; after 21:03 the workers started no reading at all — the stacks of the threads
(PASTE 7k) will say where they wait. Meanwhile the downloads: three of the four download workers were sitting in
long waits (up to 1,200 s, try 6) on files the archive answers with HTTP 500 every time (a scandata.xml, a
djvu.xml, a jp2.zip), so "downloaded" stood at 96 for forty minutes. Changes (p50g): the archive's text files get
three tries and are then recorded as missing (the issue goes on with its master); waits are capped at 300 s; a
request limit of 32 per reading worker (two workers, 64 requests, under the server's 104 sequences — the
default, 96 each, is the suspect for the hang); `kill -USR1 <pid>` writes every thread's stack to
run_faults.log.

### 2026-10-04, 21:56 KST — the reading moved again after a restart; the stuck state recorded (PASTE 7k)

Before the restart the 21:03 process had 123 issues in its reading queue, ten threads alive, no thread error in
the console log, no reading finished — the two reading workers sat idle with a healthy server; why is not yet
known. The restart at 21:56 (still p50f: the p50g files had not reached the clone, the device link being down)
read three issues in four minutes (21:56, 21:58, 22:00; 200 requests to the server in four minutes; two s02
processes alive). The paste then sent USR1 to the new process, which on the p50f code has no handler and ends
the process — my mistake: the paste should have checked the code version first. The run therefore needs PASTE
7l after PASTE 7j. p50g adds, besides the download policy and the 32-request limit: a reading that takes longer
than settings.reading.issue_timeout_s (3,600 s) is killed with its surya child (its own process group) and put
back; a stall watch in the main loop — no reading finished for 20 minutes while readings wait and the server
answers — writes every thread's stack to run_faults.log and an event "reading_stalled", so the next stuck
state explains itself.

### 2026-10-04, 22:05 KST — the run on p50g (commit a18d083); the lab's lanes read (PASTE 8a)

PASTE 7j and 7l: p50g on the server, the run restarted at 22:05 with two reading workers at 32 requests each;
a reading finished at 22:05 and two s02 processes were three minutes old at the check. PASTE 8a: the lab's two
lanes are vllm/vllm-openai:latest serving Qwen3-14B (GPU 1, port 8004, from /home/tailab/shared/models/qwen3-14b,
32,768 context, thinking parser on) and qwen3.5-9b (GPU 3, port 8006); the Hugging Face cache holds smaller
models only (Qwen2.5-7B-Instruct, gpt-oss-20b, Llama-2-7b, BERT variants, surya-ocr-2); GPU 2 held 4,583 MiB
(the stylometry job's share grows there too); the Anthropic key is in the server's environment file. Decision:
the box-linking lane on GPU 2 serves the lab's own copy of Qwen3-14B (container pulp-llm-8023, port 8023, 80% of
the card, 64 sequences, thinking off per request, JSON answers enforced); qwen3.5-9b stays available for a
comparison through the PULP_LLM_MODEL/PULP_LLM_BASE_URL overrides.

### 2026-10-04, 22:45 KST — the lane on GPU 2 up (PASTE 8c); the first prompt seen; the ssh session dropped (8d)

pulp-llm-8023 (vllm/vllm-openai:latest, Qwen3-14B, 80% of GPU 2, 64 sequences) was up after 120 s; GPU 2 at
81,344 MiB. The first test question — does "and the wolves came down" continue "The night was cold and the
moon rose red over the hills," — was answered {"continues": false, "confidence": 0.3}, wrong: a one-shot
JSON answer with thinking off and no context is a weak test, but it is a warning that the local tier may be
unsure often (a high escalation share) or wrong with confidence; the trial measures both against the rules,
and p50i adds a thinking switch (llm_link.local.thinking; PULP_LLM_THINKING=1) and --redo/--tag so the same
issues can be run again with thinking on, or with qwen3.5-9b, and the reports compared. The dry run of page 5
of '47 showed the prompt as intended (17 boxes, labels, positions, the rules' proposals — including a rules
weakness: the story "F. D. R." is said to begin mid-sentence on page 5, "and materials used, and all sorts of
details about the construction"). The ssh session then broke ("Can't assign requested address"), so the
single-issue run and the trial did not start; PASTE 8f runs the trial in tmux where a dropped session cannot
end it.

### 2026-10-04, 23:40 KST — the trial's first issue (PASTE 8f); three faults in the stage, fixed in p50j

The trial (tmux llmtrial, --trial 100 --tag qwen14b_nothink, one issue at a time) started at 23:27 on p50i. Its
first issue ('47, 1,562 boxes) agreed with the rules engine on 81.4% of the boxes (0.8143). The two large
disagreement classes were the ones that matter for assembly: 132 boxes the rules joined to the previous piece
that the model called the start of a new one (rules=previous / model=new), and 78 the other way round
(rules=new / model=previous); the rest were furniture, advertisement and caption labels. Which side is right in
each class is not known from this run and is the next thing to look at (PASTE 8h prints samples of both classes
with the box text). Three faults showed in the same output. (1) Every escalation to the Claude API failed: the
request carried temperature 0, and claude-opus-5-5 answers "temperature is deprecated for this model" (HTTP
400); 23 pages of the first issue were affected, so the API tier had not been tested at all. (2) Some local
answers were unusable: the model pretty-printed the JSON over many lines and the 1,500-token answer limit cut
it off, so the parser saw an incomplete answer and the page went up a tier for the wrong reason. (3) The lane
was almost idle: six requests in flight, 254 output tokens a second, 4.5% of the key-value cache in use — the
stage asked one page at a time within an issue, because each page's prompt was built from the previous page's
answer (the open piece). p50j fixes the three: no temperature is sent to the API (max_tokens 2,500); the system
prompt asks for compact one-line JSON and the local answer limit is 4,000 tokens; and the pages of an issue are
asked in parallel (48 at a time) with the open piece taken from the rules engine's view of the previous page
rather than from the model's own previous answer — the pages become independent, the question to the model is
the same, and the chains are still built page by page afterwards. At most six API calls are in flight at a
time; the API spend file now also counts input and output tokens. The trial is restarted on p50j (same tag,
--redo); the first run's outputs are overwritten, its log lines stay in data/corpus/llm_link_trial.log.

### 2026-10-05, 00:00–09:20 KST — p50j deployed (f5d6133); the first trial stopped after five issues; a second ssh drop; pastes no longer wait

PASTE 8g committed p50j as f5d6133 and the server pulled it. PASTE 8h then stopped the first trial, which had
finished five issues in about half an hour, six issues at a time: '47 (agreement 0.8143, above) and four others,
of which the last three printed — 10 Story Book 1922-02 (68 pages, 1,280 boxes, agreement with the rules 0.698,
22 pages flagged, 1,831 s), 1921-11 (1,304 boxes, 0.815, 27 flagged, 1,874 s) and 1922-03 (1,355 boxes, 0.721,
31 flagged, 1,903 s). No page reached the API (every call failed on the temperature parameter), so every page
the local tier was unsure of, or whose answer it could not parse, was flagged: 22 to 31 of 68 pages (32–46%).
That is the most the API tier would have had to take on these issues with the p50i prompt. 8h then printed
"s12 selftest ok" and LANE-OK, and the ssh session broke again ("Read from remote host 155.230.137.46: Can't
assign requested address"), this time during the paste's five-minute wait. The two commands that start the
trial in tmux come straight after LANE-OK and take a fraction of a second, so the trial almost certainly
started at about 00:00. The error is raised on the Mac when its own network address goes away (a Wi-Fi or VPN
reconnection), not by the server. Both drops (4 Oct 22:45, during a run in the foreground; 5 Oct 00:00, during
a `sleep 300`) came while a paste was waiting for minutes. From now on a server paste returns within about a
minute: long work starts in tmux and the paste ends; the check is a separate paste that can be run any number
of times. PASTE 8i is that check for the trial: it starts the trial only if no trial process is running, the
tmux pane does not show TRIAL-DONE and no trial report newer than the deployed s12 exists; it finds the process
with an anchored `pgrep -f "^python3 pipeline/s12_llm_link.py --trial"`, because the tmux shell's own command
line contains the same text and stays alive in its `sleep 86400`; and it prints the trial's numbers over every
issue finished since the tmux session was created, with the corpus run's progress. The handbook's paste section
records the rule.

### 2026-10-05, 09:20 KST — the first box-linking trial's results (PASTE 8i); what they show

The trial on p50j (tag qwen14b_nothink) ran from 00:10 to 04:07: 100 issues (the first hundred assembled: 10
Story Book, 10 Story Detective, 10 Story Western, '47, Action Stories, A. Merritt's Fantasy and others), 12,099
pages, 229,867 boxes, 14,213 s — 1.17 s a page with one issue at a time and 48 pages in flight. Local answers:
11,629, 47.2 s each, 827 output tokens each. 2,827 of them (24%) could not be read: the model broke the list
partway and wrote a box as a quoted string with escaped quotes (`{"boxes":[{"k":1,…},"k\":2,\"joins\":…`);
under the lane's plain JSON mode a string inside the list is valid JSON, so the server let it through. Of the
8,802 readable answers, 7,124 pages had every box at confidence 0.85 or more, 1,634 had a box between 0.5 and
0.85, 44 a box under 0.5. So 4,505 pages (37%) wanted the API: 2,827 unreadable and 1,678 unsure. The API
answered 322 of them (Opus 5.5 with the page image: 10.2 s, 4,337 tokens in and 1,097 out, $0.0393 a page; 5
answers unreadable), $12.65 in all, and from 00:36 refused every call: "Your credit balance is too low to access
the Anthropic API" (4,183 calls). Flagged pages: 3,261 (27%). The 2,719 pages no model answered were given
"previous" for every box, i.e. chained into whatever piece was open — a fault: from p50k they keep the rules'
decisions and are flagged.

Agreement with the rules, box by box: 83.6% (by issue from 0.389, 310 All-Story Weekly covers, to 0.945; median
0.839; by magazine from 0.784, 10 Story Book, to 0.880, 5 Western Novels). The figure mixes two questions and the
comparison had a fault. (a) A box was compared with the box just before it, so after a running head or an
advertisement the rules were counted as beginning a piece even where their records continue it. (b) The rules'
"advert" names a kind of box, the model's "previous" a link: 17,500 boxes that the rules call advertising and the
model chained to the box before them (mostly the later boxes of one advertisement) counted as disagreements; the
largest pairs were rules=advert/model=previous 17,500, rules=new/model=previous 7,378, rules=furniture/model=
previous 5,582, rules=previous/model=new 2,360, rules=advert/model=new 1,813. The model's hints had fault (a)
too: the first box of every page, and the box after a running head, were described to it as beginning a piece;
it mostly overrode them (the "F. D. R." case of 4 October, "begins mid-sentence on page 5", was this fault, not
the rules). The samples of the two boundary classes (16, with their texts) favour the model: continuations in
mid-sentence that the rules are said to split ("were foregathered from the best families of France and Spain…",
"road grew to a river…", "people. Someone remarked that…" — some of these are fault (a)), and new titles the
rules ran on ("The Dirty Guy A Story of the Track BY EDWIN HEIMBACH", "A BARNYARD TRAGEDY", a verse filler after
a rule in 10 Story Book); a few are unclear (a by-line first on its page; genre labels such as "• Baseball"; an
anecdote heading inside a department of '47). One more fault, in the record builder: a "previous" box after an
advertisement went into the open story, while the model, following the prompt's words ("continues the piece of
the box before it"), sometimes used "previous" for the second box of an advertisement, so advertising text could
enter a story record.

Projection: the trial's own escalation share (2.7%, the pages the API answered) gives about $1,000 for the
corpus's 980,000 pages; with every unsure page answered — 14–18% once all answers are readable — about
$5,400–6,900 on Opus 5.5, half on Sonnet 5.5. The local tier at 1.17 s a page would need about 13 days on GPU 2,
longer than the reading. The API credit is Heejin's to add (the Claude Console's billing page); the stage runs
without it, flagging instead.

The corpus run at 09:19: 1,921 issues downloaded, 1,914 imaged, 352 read, cleaned and assembled (351
lemmatized), 349 masters removed; no failures, no stall-watch events, no crash notes; 2,529 GB free on /mnt/sda.
Rates since 22:05: 158.5 downloads an hour (about 35 hours left), 30 readings an hour — 58,306 pages, 1.45 pages
a second, GPU 0 at 71% at the check. Before p50g it read 1.9 pages a second at 86–89%: the 32-request limit set
in p50g costs about a quarter of the speed.

### 2026-10-05, 10:00 KST — p50k: the faults of the first trial corrected; the accuracy run on the pilot issues

s12: the local answer is held to a JSON schema (a list of box objects with fixed fields and allowed values; the
server lets the model write nothing else), with plain JSON, then nothing, as fallbacks if the lane refuses it;
the answer limit grows with the page (about 60 tokens a box, 4,000 to 12,000); a cut-off answer is asked again
with twice the room, an unreadable one once more at temperature 0.3; how each answer ended is kept. The rules'
decisions are computed once per issue in reading order across the issue (a piece runs on across furniture and
advertising) and serve three uses: the hints, the comparison, and the answer for a page no model answered. The
open piece shown for a page is looked for up to four pages back, past pages of advertising. The prompt now says
that "previous" continues the editorial piece that is open, also across advertising, that every box of an
advertisement is "advert", and that "new" is never used for advertising; the builder takes "new" with kind
"ad" as the start of an advertisement. The comparison asks two questions apart: the kind of every box
(editorial, advertising, furniture) and, where both call a box editorial, whether a piece begins there. The API
is not asked again in a run after a refusal retrying cannot cure (no credit, a refused key, an unknown model);
budgets are per run ($50) and in total ($100 across all runs, $12.65 spent); those pages are flagged, each flag
with its reason. Trials write to their own folders (data/assembly_v2/llm_trial_<tag>), resumable, with a line
per issue in summary.jsonl; --same-as runs a trial on an earlier trial's issues; --pilot runs the ten pilot
issues into data/assembly_v2/llm. Two issues at a time keep the lane busy. s09: the llm variant is scored with
the others; --issues-dir/--variant/--out score a trial's corpus issues on the contents pages and the structural
checks (issues nobody corrected skip loading the site). The reading: 48 requests per worker (96 in all, under
the server's 104 sequences), read again by the orchestrator for each issue.

The paste (PASTE 8k) moves the first trial's outputs to data/assembly_v2/llm_trial_qwen14b_nothink; prints a
calibration from its 317 pages answered by both tiers (how often Opus agrees with the local model at each level
of the local model's confidence) and a diagnosis of its unreadable answers; and starts tmux `llmjob`: s12 over
the pilot issues, s09 on the pilot issues (rules and llm against the human-verified records and the contents
pages: the first accuracy figure for the box links against people's corrections), the second trial on the same
100 issues (tag qwen14b_schema), and s09 over those issues for the rules and both trials.

### 2026-10-05, 10:05 KST — the calibration (PASTE 8k); Heejin: no API; p50l; the site's live corpus board (v0.17.0)

PASTE 8j committed p50k (92b116f); the server pulled it. PASTE 8k moved the first trial's outputs to
data/assembly_v2/llm_trial_qwen14b_nothink and read them again. The 2,827 unreadable answers: 78 showed a box written
as a quoted string within their first 600 characters (the raw answer was kept only that far), 3 had been cut off at
the 4,000-token limit; the rest broke later in the list or left boxes out (they were 925 output tokens long at the
median, about the length of a readable answer, and their pages had 21.5 boxes on average against 19.2). The
calibration, on the 209 pages both the local model and the API (Opus 5.5, with the page image) answered: the two
gave the same answer on 95.1% of the 1,804 boxes the local model was at least 0.95 sure of (98.8% of the 1,471
begins-or-continues decisions among them), 70.9% at 0.85–0.95 (671 boxes; 85.7%), 44.0% at 0.70–0.85 (448; 57.3%),
61.4% at 0.50–0.70 (44), 84.0% below 0.50 (25). Where they differed: local new / API previous 193, local previous /
API advert 116 (mostly the second and later boxes of an advertisement, which the old prompt let the local model call
"previous"), local previous / API new 56, local new / API advert 41, local new / API caption 33, local previous /
API furniture 31, local previous / API caption 27. Read together: on the boxes it was very sure of, the local model
and Opus agreed almost always; below 0.95 they parted often. The API changed about 560 box decisions on those 209
pages (one in five), about 0.25% of the trial's boxes; whether its changes were corrections is not known without
people's corrections (the pilot run now in progress measures the local model against them). The pilot run on p50k
started at 09:49 (tmux llmjob; the API was refused again on its first call, as the credit is spent, so it measures
the first reading alone).

Heejin, 10:00: "Using api costs too much. Was there any gain by using it? Let the local model do the job as much as
possible and if unavoidable let it flag them for a person." — and "The website download count hasn't changed I
think. No live update on the website??"

p50l: the API path is off (settings.llm_link.escalate.enabled false; the code is kept). The doubtful boxes get a
second reading by the same local model with thinking on, asked about those boxes only, told what the first reading
said, with Qwen's sampling for its thinking mode (temperature 0.6, top_p 0.95, top_k 20). Thresholds from the
calibration: a box under 0.95 in the first reading is doubtful; it is settled when the two readings agree or the
second is at least 0.85 sure; a page is flagged only when an unsettled box's decision moves a piece (previous, new,
advert), each flag carrying both readings and the box's text; a page no reading could read keeps the rules'
decisions and is flagged. The first reading gives a reason only when it is less than 0.95 sure (shorter answers).
The local model can be asked on several lanes in turn (local.extra_lanes; empty: the lab's own Qwen3-14B lane on
GPU 1 was idle at both checks this morning, but it is the lab's and needs Heejin's leave). Pilot runs take a tag
(data/assembly_v2/llm_pilot_<tag>) so that runs can be compared on the human-verified records.

The website (v0.17.0): every count on it came from the explorer database, which is built from the pilot list, so the
corpus run never showed. webapp/corpus_run_pages.py reads data/corpus/progress.json (rewritten by the run every
minute) and data/corpus/events.jsonl (incrementally) at request time; /run (Workroom, "Corpus run") shows the
totals, rates, hours left, failures, a year strip of the selection against what has been downloaded, read and
assembled, the latest events and the box-linking runs, and reloads itself every minute; the same board heads the
Progress page; the explorer's downloaded and assembled counts (year strip, collection bar) add the corpus run's
issues.

The corpus run at 09:50: 2,030 downloaded and imaged, 370 read and assembled, 368 masters removed, no failures, no
stall-watch events, 2,499 GB free; 160.8 downloads and 30.2 readings an hour since 22:05; the readings then running
still carried the 32-request limit (they had started before the pull), the next ones carry 48. One download was
waiting out the archive's errors (Blue Book 1939-07, try 6 of 7).

### 2026-10-05, 10:45 KST — the first pilot score (PASTE 8n, 8o): why the model's records lost; p50m; GPU 1 not to be used

PASTE 8m committed p50l and site v0.17.0 (b02bcfa). PASTE 8n: the site answered at v0.17.0, the readings carried 48
requests each, the p50k job was stopped after its pilot had been scored, and the p50l pilot started at 10:10. The p50k
pilot (the first reading alone; the API refused at once, the credit being spent): 10 issues, 1,434 pages, not one
unreadable answer (the JSON schema works), 7 pages with a box under 0.85; agreement with the rules 99.5% on the kind of
box and 99.75% on piece starts. Its score (s09) against the 74 human-verified records and the 108 pieces of the
contents pages:

    variant  pieces found title author clean cover xstart over | verified exact Jaccard | records chap noauth
    rules       108   108   108  88/88   106  0.95      2    0 |       74    65    0.99 |     588    0      4
    llm         108   104   100  87/87    95  0.75     16    0 |       74    36    0.84 |     264    7     20

The model agreed with the rules on 99.75% of the piece starts, so the loss came from how its records were built, not
from its judgment: a link from one box to the box before it cannot say that a story resumes after a filler, an
advertisement or a jump ("Continued on page 98"), so every resumption became a record of its own — stories cut short
(coverage 0.75), the fragments counted as chapter splits and as records without an author; and the hints had told the
model that such boxes "begin" a piece. The pilot issues are also where the rules are at their best: the rules engine
was written against them; the corpus issues will tell more.

p50m: the model's decisions are applied to the rules' records instead of replacing them. Where the model agrees, the
rules' record is kept as the rules made it, resumptions and all; where it disagrees, the record changes at that box:
it splits (the model begins a piece where the rules continue one), it joins the piece before it (the model continues
where the rules begin a record), or a box moves out as advertising or furniture, or into the open piece. Each change is
listed in the record with the model's confidence (llm.changes; llm.kept marks the records left as the rules made
them). The rules' decisions mark a piece's beginning only at its record's first box; a later box after another piece
is hinted as "continues the story … (resumed after another piece)". The prompt says that a story resumes after
advertising, a filler or a jump, and that a chapter heading inside a story continues it. A box takes the title role
only when it carries the title. --rebuild <variant> remakes a run's records and comparison from its stored decisions,
without asking the model, so the p50k and p50l pilots can be scored again with the new builder at once. The lane is
restarted with room for 128 requests (at 10:11 it ran 64 with 31 waiting, 862 tokens a second, 38% of its request
memory in use).

Heejin, 10:40: "Don't use GPU 1." — settings.llm_link.local.extra_lanes stays empty.

The corpus run at 10:10: 2,085 downloaded, 2,078 imaged, 381 read, cleaned, lemmatized and assembled, 379 masters
removed, no failures, no stall-watch events, 2,482 GB free.

PASTE 8p (once the p50l pilot is scored): the p50l pilot's numbers and score; that job stopped; tmux llmjob: the lane
restarted with 128; --rebuild of the p50k and p50l pilots and their score (the new builder alone, on the old
decisions); the p50m pilot and its score; the p50m trial on the same 100 issues and its score.

### 2026-10-05, 11:10 KST — the whole corpus on the website, live; the box linking follows the corpus run (p50n, site v0.18.0)

PASTE 8p committed p50m (a4b1071). PASTE 8q: the p50l pilot (two local readings, old builder) asked 6 of its 1,434 pages
again at the 0.95 threshold (0.42%); of the 14 doubtful boxes the two readings agreed on 9 and the second was at least
0.85 sure of 5, none stayed open, no page was flagged; 148.7 s an issue, the second readings 580 s in all. Its score:
40 of 74 verified records exactly right (overlap 0.83), 103 of 108 contents pieces found, 93 clean, 16 chapter splits —
the old builder's loss again. The p50m job rebuilt the p50k and p50l pilot runs on the rules' records (10:29),
restarted our lane with room for 128 requests (up at 10:30) and began the p50m pilot. The first reading is almost never
unsure (under 0.5% of pages below 0.95), so its confidence hardly separates its right answers from its wrong ones; what
marks a record for people is mostly a disagreement — a change the model makes to the rules' records — and an open
decision, not the confidence.

Heejin, 10:33: "Why the website still shows 585 stories assembled only for pilot. What I expect is whole corpus
now run on the same way. Show them by authors, Magazines, issues, and stories. And Workbench shows how they are
assembled automatically, and show confidence scores and flags when automation is not so sure. Human annotator will fix
some of them and the algorithm can improve accordingly. Let's the website shows everything we are doing here. It must
lively update eveything."

Why the site showed the pilot alone: its workbench and explorer read an issue's records from data/articles/<id> (the
live assembly, on which people's corrections are replayed), and the explorer's database was built from the pilot list
and the pilot's export; the corpus run's records stayed in data/assembly_v2/rules/<id>, which the site never read.

p50n and site v0.18.0:
- pipeline/s13_publish.py puts every assembled corpus issue on the site: data/articles/<id>/articles.json from the
  model-checked records (s12) when the issue has them, else the rules'; every record carries how it was assembled
  ("rules (not yet checked by the model)", "rules, checked by the model", "… (changed)"), the model's lowest confidence
  on its boxes, its flags (the rules' notes, each change the model made, each decision it left open) and needs_look (a
  change, an open decision, or a confidence under settings.publish.look_below, 0.9). An issue someone has corrected is
  not written again (the corrections are replayed on the records they were made on).
- pipeline/r00_export_stories.py --corpus exports the corpus issues one file each (data/export/corpus/<id>.jsonl),
  again only when an issue's live records or its corrections changed.
- The explorer database now holds every selected corpus issue (its stages from the run's state file, its archive record
  once downloaded) and every exported corpus record, with three more columns (confidence, assembly, needs_look);
  authors, magazines, issues and stories therefore cover the corpus as far as it is assembled.
- scripts/site_refresh.py (tmux siterefresh) runs publish, export and rebuild every settings.site.refresh_minutes (5);
  the database is built beside the old one and moved into place; the site never builds at request time (the file
  data/explorer.static); data/corpus/site_refresh.json holds the last cycle's numbers, shown on /run.
- The workbench list (/articles) reads the database, paged, with columns for the assembly, the confidence and the flags
  (⚑ = needs a look) and a filter "needs a look"; the issue and record pages of the workbench show the same, and every
  flag in full. Corpus issues open on the workbench like the pilot's (issue_by_id reads the corpus list too).
- /log shows this build log; /run adds the issues checked by the model and those on the site, the last refresh, and the
  accuracy tables (s09); the Progress page's per-issue table lists the issues begun (at most 300), not all 7,440.
- s12 --follow checks every assembled corpus issue in the list's order, two at a time, and waits for more; it keeps its
  bookkeeping out of the run's state files (an issue is done when its compare.json exists; the fact goes to
  events.jsonl; failures to data/corpus/llm_follow_failures.jsonl), because two writers on one state file could lose a
  mark. New records the model makes are numbered <issue>_a9001 on, which the site's record lookup recognises.

The corrections loop: a person's corrections on the workbench are kept per issue (data/annotations/<id>.jsonl) and
replayed on the records; the issue is held from republication; the refresh exports it within minutes, so the explorer
shows the corrected records; s09 scores every way of assembling against the records people verify; s11 lists what
people changed, box by box, for the next change to the rules (s08) or to the model's prompt and hints (s12).

Five more points found while testing:
- The ten pilot issues are in the corpus list too, under the archive item's own name (wt_1925_11 is
  weird_tales_1925_11_5192511sas; all ten match by archive identifier). The explorer shows each of them once, with the
  pilot's checked records; the corpus run's own records of them stay on disk and on the workbench, where they can be
  scored against the pilot's verified records (a measure of the corpus pipeline on the same pages).
- The corpus list keeps some issues the archive holds under two or three names when the magazine's name differs between
  the records (Galaxy, March 1952: three items, one as "Galaxy Magazine (March"); the explorer shows every archive item,
  so such an issue's stories can appear twice until a later duplicate check by text removes them. Not changed now.
- The magazines list holds all 1,604 selected magazines; it is now sorted by stories (the ones with assembled records
  first) and says how many have records so far. A corpus issue's page explains itself as a corpus issue (the pilot's
  timing table does not apply). s12 --issue, like --follow, leaves the run's state files alone.
- The public front page spoke of "a development set of 10 issues" (Heejin, earlier: "Forget about development set."); it
  now says that the whole corpus is being built, with the number of selected issues from the run's progress file, and
  its counters (issues, records, stories, words) include the corpus records.
- The follower must not turn a stop of the lane into flags: while the lane on GPU 2 does not answer it waits (it looks
  again every five minutes), and an issue on which the lane failed on many pages (3 or more, and at least a tenth) is not
  written at all and is asked again later; otherwise every such page would fall back to the rules' decisions and be
  flagged for a person. An issue that fails for another reason twice is left for a person
  (data/corpus/llm_follow_failures.jsonl).

The 100-issue p50m trial is dropped: the follower checks every assembled corpus issue the same way, so its numbers come
from the whole corpus, and the lane is not shared between two jobs. The folder data/assembly_v2/llm held the p50k pilot
run (the pilot runs before p50l had no name of their own); it becomes llm_pilot_p50k, so that data/assembly_v2/llm holds
the corpus alone and the numbers on /run are the corpus's.

PASTE 8s commits p50n. PASTE 8t (server): the p50m pilot's state; the old job stopped (the p50m pilot resumes: issues
already done are not asked again, the one or two in progress start again); llm moved to llm_pilot_p50k; tmux llmjob:
the p50m pilot finished, all pilot runs scored side by side (data/assembly_v2/eval_pilot_all.txt), then s12 --follow
over the corpus; tmux siterefresh started (its first cycle publishes the rules' records of every assembled issue at
once); the site restarted on v0.18.0. PASTE 8u: the refresh's numbers, the follower's pace against the reading's, the
pilot score.

(Next entries: the first refresh cycles; the follower's pace; the p50m pilot score.)

### 2026-10-05, 11:50 KST — the p50m pilot score; Heejin: the rules' records, with the model's view as flags (p50o, site v0.18.1)

PASTE 8s committed p50n (88431b3). PASTE 8t (11:36): the job of 10:29 had finished the p50m pilot at 10:45, scored it,
and begun the 100-issue p50m trial, which 8t stopped (its folder llm_trial_qwen14b_p50m stays, unfinished);
data/assembly_v2/llm became llm_pilot_p50k; the pilot runs were scored side by side; the follower (s12 --follow) began
at 11:36; tmux siterefresh began at 11:36; the site restarted on v0.18.0. PASTE 8u (11:37): the first refresh cycle was
still running (it had published the rules' records of 432 issues; the explorer database was still the old one). By 11:39
the public front page showed 443 issues read, 17,162 records, 4,121 stories and 35,849,273 words of story text —
and 22 records verified: the explorer still read the pilot's export of 31 August, made before the 74 verifications of 8
September (fixed in p50o). The corpus run at 11:37: 2,409 issues downloaded, 433 read and assembled, 167.7 downloads
and 30.9 readings an hour, 2,431 GB free, nothing given up.

The pilot score (data/assembly_v2/eval_pilot_all.txt; every model run rebuilt with the p50m builder: the model's
decisions applied to the rules' records):

    run              exact of 74   overlap   clean of 108   cover   chapter splits   records   stories without author
    rules                 65         0.99         106        0.95          2            588              4
    llm_pilot_p50k        48         0.96          99        0.80         16            643             16
    llm_pilot_p50l        51         0.95          99        0.91         16            613             12
    llm_pilot_p50m        50         0.97         103        0.88          5            617             11

(live — the assembly people corrected — 62 exact; rules_on_model as rules.) The p50m prompt and hints (a piece begins
only at its record's first box; a resumption after another piece is named as such) cut the chapter splits from 16 to 5,
but the model's changes still lose against the rules alone: 15 fewer verified records exactly right, 29 more records,
7 more stories without an author. The pilot is the rules' home ground (they were written on these issues), so this does
not say what the model does on corpus issues; it says the model's changes cannot be taken as they come.

The question put to Heejin at 11:40, with these numbers: which version should the website show as each corpus record —
"Rules + model flags (Recommended): Show the rules' records. Where the model disagrees, mark the record 'needs a look'
and say what the model would change. A person decides; those decisions later tell us whether the model or the rules is
right more often on corpus issues." or "Model's changes (as now)". Heejin: "Rules + model flags (Recommended)".

p50o and site v0.18.1:
- s13 publishes in the mode settings.publish.prefer = rules_flagged: the rules' records, each compared with the model's
  reading of its boxes. A record the model would keep as it is: "rules, checked by the model: agrees". A record the
  model would change: "rules, checked by the model: disagrees (see the flags)", the record unchanged, and in its flags
  what the model would do, in plain words and with the workbench's names of the boxes ("the model would split this
  record: a new piece begins at 12F (sure 0.98)"; "… move box 14C out of this record as advertising …"; "… join this
  record to “The Red Moon” at box 15A …"). The confidence is the model's lowest on the record's boxes. A record needs a
  look when the model disagrees, left a decision on it open, or was under 0.9 sure of one of its boxes. What the model
  said stays with the record (model_check: agrees, its own change notes, open decisions), for the comparison with
  people's decisions. The modes llm (the model's records, v0.18.0) and rules (the rules' alone) remain. A small note,
  data/articles/<id>/published.json, says how each live file was made; the files v0.18.0 made from the model's records
  are made again in the new mode in the first cycle.
- r00 --pilot-live, run by the refresh: the pilot's file for the explorer (data/pilot_stories.jsonl) is written again
  when a pilot issue's records or corrections change, so the explorer counts the pilot's verified records as they are
  (the reuse stages' inputs, data/export/stories.jsonl and paratext.jsonl, are left to a reuse run).
- The explorer counts the records the model disagrees with and the records people verified; /run shows them with the
  last refresh. The workbench's wording says that a record the model disagrees with keeps the rules' form.
- The follower (s12 --follow) is not changed and keeps running.

PASTE 8v (Mac) commits p50o; 8w (server) restarts the refresh and the site; 8x shows the refresh's numbers and, on the
pilot, which kinds of the model's changes broke records the rules had right (the first list for improving the model).

(Next entries: the refresh's numbers; the model's pace against the reading's; the kinds of change that broke records.)

### 2026-10-05, 11:58 KST — p50o live; the model's first numbers on corpus issues; what broke the pilot's records

PASTE 8v committed p50o (fa02c5a). PASTE 8w restarted the refresh and the site (v0.18.1); the follower kept running.
PASTE 8x (11:55):

- The refresh made every live file again in the new mode in one cycle of 47 s: 445 issues, 18 of them checked by the
  model, 427 not yet. The explorer: 17,803 records, 4,291 stories, 1,568 authors, 1,581 magazines; 685 records checked
  by the model, which disagrees with 182 (27%); 185 records need a look; 74 verified (the pilot's verifications, now
  counted; the front page had said 22). A database build takes 2.2 s; an ordinary cycle 2.8 s.
- The follower (from 11:36): 20 issues by 11:55, 110 s an issue, two at a time (about 65 issues an hour against the
  reading's 31): it is working through the 445 issues assembled before it started and should reach the reading in
  about half a day. 1,777 pages: none unreadable, 20 asked again (1.1%), 3 flagged for an open decision (0.17%).
- On the corpus so far the model would change 172 of the 757 rules' records it checked (23%): a box added to a record
  61 times, a record split 58, a box moved out as page furniture 37, out as advertising 35, a box moved to the piece
  before 15, a record joined to the one before 13 (a record can have several).
- The pilot's lesson (llm_pilot_p50m against the rules, on the 74 verified records): the model's changes broke 16
  records the rules had right — a box added 7 times (as a caption, a notice or a continuation), a split 4, a box out
  as furniture 4, a join 1, a change on a neighbouring record 3 — and put 1 right (a box added). The broken examples
  include the serial "The Demolished Man" split at 134:16 (0.95; 531 boxes lost to the new piece), "The Return of the
  Undead" split at 138:16 (0.98), and boxes added as captions or notices at 0.99. The model's confidence on these wrong
  changes is 0.95 to 0.99: its confidence does not tell its right changes from its wrong ones.
- Four records that need a look, picked at random, show both sides: the model would join a by-line the rules had made a
  record of its own ("By Mary England") to its story, and would take apart a "feature" the rules made of what reads
  like a pipe advertisement — both look right at first sight; it would split "Hot Dogies for the Lone Star" at box 6C,
  where the rules had followed the story's "continued from page 6" notices — a case for a person; and one record ("By
  Edouarde": a by-line taken as a title) needs a look only because the model was 0.8 sure of one of its boxes.
- The corpus run at 11:55: 2,447 downloaded, 445 read and assembled, 166.8 downloads and 31.1 readings an hour, 2,426 GB
  free, nothing given up.

What it means: at about one record in four, "needs a look" is too long a list for people to go through for the whole
corpus (about 75,000 records at this rate). On the pilot nearly all the model's disagreements were wrong; on corpus
issues, which the rules were not written on, some are clearly right. Which kinds of disagreement can be trusted is a
question for a small human check of the corpus disagreements, by kind (put to Heejin).

### 2026-10-05, 12:10 KST — Heejin: a quick review page for the model's disagreements (p50p, site v0.19.0)

The question put to Heejin at 11:57, with the numbers above: "On corpus issues the model disagrees with about 1 record
in 4. That is about 75,000 'needs a look' records for the whole corpus, too many to check. … To learn which kinds of
disagreement to trust, how should people check them?" — a quick review page, the workbench as it is, or waiting for
more issues. Heejin (11:58): "Quick review page (Recommended)": one disagreement at a time on the scan, with three
buttons — rules right, model right, neither; about 150 random cases spread over the kinds of change; then, for each
kind, the model's change is applied, ignored, or kept as a flag.

p50p and site v0.19.0:
- /review/model (Workroom, "Model check"; webapp/model_review_pages.py). A case is one change the model would make to
  one of the rules' records (a join, seen from both records, is one case). The page shows the issue and the record,
  what the model would change in plain words, the scan of the page with the box of the question in red, the record as
  the rules made it in blue (the other record of a join or a move in purple, other records and page furniture in grey
  dashes), and the text of the box and of the boxes before and after it. A person chooses THE RULES ARE RIGHT, THE
  MODEL IS RIGHT, NEITHER (with a note on the right fix) or CAN'T TELL (keys 1 to 4). Each judgment is one line of
  data/review/model_check.jsonl (time, reader, case, issue, record, kind, box, the change, the model's confidence,
  verdict, note); a named account is needed, as for corrections.
- The next case: the kind of change judged least so far (settings.review.per_kind_target, 25 each), in it the magazine
  judged least so far, a case nobody has judged yet, at random. The kinds: a split, a join, a box added, a box moved
  out as advertising, out as page furniture, to the piece before, a new piece begun inside a record, a record taken
  apart. The counts by kind (rules right, model right, neither, can't tell, and the model's share of the decided ones)
  are on the page and on /run.
- s13 lists each issue's cases in its note (data/articles/<id>/published.json, version 2; every issue is made again
  once to add them) and the refresh gathers them into data/review/model_disagreements.jsonl, the page's pool, whenever
  something was published. The boxes are named as on the workbench (12D: page 12, fourth box in reading order).
- What the counts will decide, kind by kind, once each kind has about 25 (Heejin's decision then): apply the model's
  change (it is right most of the time), ignore it (it is wrong most of the time; the record no longer needs a look for
  it), or keep it as a flag. Applying only some kinds needs s12's record builder to take a list of kinds; that is built
  when the counts call for it.

The cases come from the issues the model has checked so far, which follow the corpus list's order (magazines in
alphabetical order, then dates), so the first cases come from a few magazines; the choice of the magazine judged least
spreads them as the model goes on. PASTE 8y (Mac) commits p50p; 8z (server) restarts the refresh and the site; 9a is
the check, now with the review's counts.

### 2026-10-05, 12:15 KST — p50p live: 1,363 cases waiting for the model check review

PASTE 8y committed p50p (1b15139); 8z restarted the refresh and the site (v0.19.0) at 12:12. The refresh made all 457
issues again with their cases (47.7 s) and gathered 1,363 cases for /review/model from the 32 issues the model had
checked, which belong to 8 magazines (the first in the list's alphabetical order). By kind: a box moved out of a record
as advertising 565, a box added to a record 297, a box moved to the piece before 252, a box moved out as page furniture
117, a split 92, a join 20, a record taken apart 18, a new piece begun inside a record 2. That is about 43 cases an
issue, two in five of them "a box out as advertising", so the verdict on that kind matters most. The explorer: 18,553
records, 4,412 stories; the model had checked 1,476 records and disagreed with 341 (23%); 350 need a look; 74 verified.

The model's pace: 32 issues from 11:36 to 12:13 (about 52 an hour; 128 s an issue, two at a time) against 31 issues
read an hour, so it should clear the 425 issues waiting in about a day and then keep pace with the reading. Its 3,233
pages: 42 asked again (1.3%), 7 boxes left open, 4 pages flagged. At 12:13 the reading's GPU (0) showed 0% for a moment;
the run had read 12 issues since 11:55, so this was a gap between issues, not a stall. The corpus run at 12:12: 2,477
downloaded, 457 read and assembled, 165.5 downloads and 31.3 readings an hour, 2,422 GB free, nothing given up.

Next: people with a named account judge about 25 cases of each kind on /review/model; PASTE 9a shows the counts; then
Heejin decides, kind by kind, whether the model's change is applied, ignored, or kept as a flag.

### 2026-10-06, 10:15 KST — Sujin's 206 judgments; Heejin's choices, kind by kind (p50q, site v0.20.0); the reading stopped

PASTE 9a (10:01). The site: 1,102 issues assembled; 49,172 records, 10,685 stories; the model had checked 33,672
records (774 issues, 112,484 pages: 782 asked again, 758 boxes left open, 77 pages flagged; 202 s an issue) and
disagreed with 7,584 (22.5%); 7,658 needed a look; 74 verified. The review's pool: 19,170 cases from 763 issues of 90
magazines — a box added 5,654, a box out as advertising 4,149, a box moved to the piece before 3,947, a split 2,006, a
box out as page furniture 1,611, a join 990, a record taken apart 733, a new piece inside a record 80.

Sujin's judgments on /review/model (one reader; about 25 of each kind):

    kind of change                         rules right   model right   neither   can't tell   model right of the decided
    box moved out as advertising                 1            15           9          1             60%
    join                                         5            15           2          4             68%
    split                                        5            15           3          2             65%
    box added to a record                        6            11           4          5             52%
    box moved out as page furniture             11            10           4          1             40%
    record taken apart                           8             4           3         10             27%
    new piece begun inside a record             17             6           3          0             23%
    box moved to the piece before                9             5           8          4             23%

Her notes: a box the model calls advertising is advertising, but so are boxes around it ("121M is advertising, yes, but
not only that box, right column is lists of ads"; "the box before · 37U · Is also part of ad"); a contents list is not
advertising; a box the model takes for the start of a new piece is often a continuation from another page ("149p is not
a begin, but continuation from other piece").

The questions put to Heejin at 10:05, with these numbers, and his answers (10:06), all as recommended:
- A box moved out of a story as advertising — "Apply automatically (Recommended)": the box leaves the story and goes to
  an advertisement record; the record no longer needs a look for it.
- Joins and splits — "Apply, keep flagged (Recommended)": the site shows the model's version, and the record stays on
  the needs-a-look list so a person can undo it.
- A box added to a record, a box moved out as page furniture — "Keep as a flag (Recommended)".
- A new piece begun inside a record, a box moved to the piece before, a record taken apart — "Stop flagging them
  (Recommended)": these no longer make a record need a look; what the model said stays saved with the record.

p50q and site v0.20.0:
- config/corpus_settings.json, publish.kinds: out_ad apply; join, split apply_flag; box_in, out_furniture flag; out_new,
  out_continues, apart ignore (with the verdicts in the comment). A change there reaches every issue at the next refresh.
- s12 build_records takes the set of kinds to apply (decision_kind names the change a decision makes: out_furniture,
  out_ad, new_ad — a box of no record made advertising —, split, out_new, join, out_continues, box_in, orphan); a
  decision of another kind leaves the box as the rules have it. s12 records_with(iid, kinds) makes an issue's records so
  from the stored decisions (no model is asked). The follower is not changed: data/assembly_v2/llm keeps the model's
  full view.
- s13 publishes the rules' records with the applied kinds made (records_with), and marks every record: "rules, checked by
  the model: agrees"; "rules, with the model's changes applied" (each change in the flags, in the past tense: "applied:
  the model moved box 37U out of this record as advertising (sure 0.98)"); "rules, checked by the model: disagrees (see
  the flags)" for the flagged kinds; "… disagreement set aside" for the ignored kinds; "made by the model (from the rules'
  records)" for the advertising records and the split-off parts it made. needs_look: a flagged kind, an applied-and-flagged
  kind (a join, a split), an open decision, or a box under 0.9. model_check keeps what the model said: applied, pending,
  set aside. A box the model would add to a record is told apart by where it comes from: from no record (box_in) or from
  an advertisement (the same decision as the advertisement's own "box moved to the piece before", and set aside with it);
  in the review's pool the two notes of that decision are one case. The note published.json is version 3 and carries the
  policy; every issue is made again in the first refresh.
- The review page shows, beside the counts, what the site now does with each kind; the Corpus run page counts the records
  the model's changes were applied to; the workbench labels say "applied", "set aside" or "model".

The reading stopped (10:01): no issue assembled in the last hour; GPU 0 held 1.6 GB at 0% (the reading server holds about
85 GB). The model (GPU 2) and the site kept going. PASTE 9c (sent at once) shows why and starts the reading server again
if GPU 0 is free, this time with Docker's own restart (--restart unless-stopped, without --rm), so that a stop no longer
halts the run; nothing is removed. The download went on (6,650 of 7,440 issues, 181 an hour; the rest in about four
and a half hours), and its files — the archive masters, kept until an issue is assembled, and the page images — took 786
GB since yesterday noon: 1,635 GB free at 10:01, about 1,490 GB when the download ends. At 31 issues read an hour the
reading needs about eight and a half more days.

### 2026-10-06, 11:25 KST — the reading server started again; p50q live

PASTE 9c (about 11:17): the last issue read was at 06:53 (argosy_all_story_weekly_1924_11_ly19241101), so about four and
a half hours of reading were lost (some 140 issues). The run itself was alive (its 25 processes); no reading worker was
running, because the run waits for the server before it starts one; no reading container was there, and Docker kept no
record of its end (the container was started with --rm and removed itself when it stopped), so the cause is not known.
On the cards: a process of another project (/home/tailab/shared/khj/interpretable_deep_learning_stylometry, pid 554847)
holds a small share of all four, GPU 0 included (1.6 GB there); if it took more of GPU 0 for a while, the reading server
(which takes 85% of the card) would have run out of memory and stopped. The lab's lanes on GPUs 1 and 3 and ours on GPU 2
were as before; 459 GB of memory free. The reading server was started again at about 11:17, now with Docker's own restart
(--restart unless-stopped, without --rm), so a stop restarts it by itself and its log is kept. The download went on (one
item refused by the archive with HTTP 500, retried by the run).

PASTE 9d committed p50q (7e816f2); 9e restarted the refresh and the site (v0.20.0) at about 11:21, and within a minute the
refresh had made 354 checked issues again kind by kind. PASTE 9a shows the reading's return and the new counts.

### 2026-10-06, 11:35 KST — p50q's first counts; a split was flagged twice (p50r: one flag per change)

PASTE 9f committed the entry above (9667400). PASTE 9a (about 11:25):
- The reading is back: GPU 0 holds 87 GB at 77% (the reading server); one issue assembled in the last hour. The run:
  6,979 of 7,440 issues downloaded, 1,107 assembled, 29.3 read an hour since the start, 1,591 GB free.
- The refresh's first cycle on p50q published 1,102 issues again, 820 of them checked by the model. The site: 54,624
  records, 13,686 stories; 41,717 records checked by the model; on 13,581 of them the model differs from the rules (a
  change applied, flagged or set aside); 10,713 need a look; 74 verified.
- The review's pool: 17,684 cases — a box moved to the piece before 4,839, a box out as advertising 4,448, a box added
  2,402, a split 2,170, a box out as page furniture 1,779, a join 1,174, a record taken apart 788, a new piece inside a
  record 84. The pool is smaller than at 10:01 (19,170) with more issues in it, mostly because a box the model would add
  to a record from an advertisement now counts as the advertisement's own "box moved to the piece before": one case for
  one decision (box added 5,654 → 2,402; box moved to the piece before 3,947 → 4,839).

What did not go as planned: the share of checked records that need a look went up, from 7,658 of 33,672 (22.7%) at
10:01 to 10,713 of 41,717 (25.7%), when setting three kinds of change aside should have brought it down. One cause, in
s13: when the model splits a record, the site makes the part from the split box on into a new record ("made by the
model"), and s13 put both parts on the needs-a-look list for the same split — the first part, which carries the change
("applied: the model split this record …"), and the new part. With some 2,170 splits applied (the pool's count), that is
up to about 2,000 records too many on the list (fewer where the new part needs a look for a reason of its own).

p50r (pipeline/s13_publish.py; the site's code is unchanged, v0.20.0): a change is flagged once, on the record it came
from (a split: the first part; a join: the record the other was joined to); a part the model made needs a look only for
a change of its own of a flagged kind, a decision the model left open on one of its boxes, or a box it was under 0.9
sure of. published.json is version 4, so the first refresh after the update makes every issue again. The selftest: the
split's new part no longer needs a look; three records of the made-up issue do (were four). The settings' note on
apply_flag says the same. PASTE 9g commits it, 9h restarts the refresh (the site and the model's follower keep
running), and 9i is the check from now on: 9a's counts and, for the records that need a look, why — an applied split or
join, a box the model would add or move out as page furniture, a decision left open, a box under 0.9 — and, for the
records on the list only because of a box under 0.9, how sure the model was, to show what a lower threshold would take
off the list.

### 2026-10-06, 12:00 KST — p50r deployed; the first count of why records need a look; most of the list is the model's cuts

PASTE 9g committed p50r (e513cba) and the server took it. PASTE 9h (about 11:51): the selftest passed, the refresh was
started again, and within 45 seconds 448 of the 1,113 published issues had been made again with one flag per change.
PASTE 9i ran a minute later, before that first cycle had ended (536 of 1,113), so its counts are still those of p50q
(the cycle of 11:46):
- The site: 55,171 records, 13,868 stories; 42,569 records checked by the model; on 13,893 the model differs from the
  rules; on 10,374 its changes were applied (or the record was made by it); 10,958 need a look; 74 verified. The
  review's pool: 18,117 cases from 825 issues of 90 magazines. The model had checked 837 issues (123,604 pages; 202 s an
  issue); in the last hour 14 issues were assembled and 36 checked by the model.
- The run: 7,107 issues downloaded, 1,120 read and assembled, 29.2 an hour since the start; 1,577.5 GB free. GPU 0 held
  87 GB at 71% (the reading), GPU 2 was at 100% (the model); GPUs 1 and 3 (the lab's) idle.

Why the 10,958 records needed a look (a record can have more than one reason; in brackets, the records with that
reason alone):

    an applied split (kept on the list)                    5,496   (4,629)
    an applied join (kept on the list)                     1,150     (366)
    a box the model would add                              2,028   (1,442)
    a box the model would move out as page furniture       1,075     (762)
    a decision the model left open                           147       (2)
    a box the model was under 0.9 sure of                    419     (153: 124 at 0.8-0.9, 18 at 0.7-0.8, 10 at 0.5-0.7, 1 under 0.5)
    more than one reason                                             (1,357)
    no reason in the flags                                           (2,247)

By how the record was made: made by the model 5,523; rules with the model's changes applied 3,230; rules, the model
disagrees 2,113; rules, the model agrees 82; disagreement set aside 10.

What it shows:
1. The 2,247 records with no reason in their flags are parts the model made, on the list only because they were made:
   the double flag that p50r removes. After the first cycle on p50r the list should be about 8,700.
2. The 0.9 threshold hardly matters: 153 records are on the list for that alone, and 0.8 would take off 124 of them.
3. Most of the list is the model's cuts: 5,496 records carry an applied split, 4,629 for no other reason, while the
   review's pool has 2,210 split cases. The difference is in how a record cut more than once is kept. When the model
   cuts a rules record, the part after the cut is a new record (s12 build_records), and a further cut lands in that new
   part and is noted there; the review's cases are taken from the rules' records only (s13 cases_of). So the review
   shows only the first cut in each record. Sujin's split verdicts (model right on 15 of the 23 she could decide) are
   about first cuts; the later cuts, about 3,300 of the 5,500, have not been looked at by anyone. The count of last
   pieces (the 2,247 of point 1) is close to the count of records cut (about 2,200), which fits.
4. PASTE 9j counts the cuts on the server: pieces per record cut, the rules' type of the records cut, first and later
   cuts compared (a title from the model, a chapter or number heading at the cut, the length of the new piece, the
   model's confidence), and twelve later cuts at random with the words on either side, so that the next choice — how
   the later cuts are reviewed and flagged — rests on what they are.

### 2026-10-06, 12:30 KST — p50r live: 8,998 records need a look; what the model's cuts are

PASTE 9i (12:24), after the first cycle on p50r: all 1,132 published issues made again with one flag per change. The
site: 56,096 records, 14,249 stories; 43,824 records checked by the model; on 14,311 the model differs from the rules;
on 10,669 its changes were applied (or the record was made by it); 8,998 need a look (20.5% of the checked records;
25.7% under p50q at 11:25); 74 verified. Why (in brackets, the records with that reason alone): an applied split 5,647
(4,757); an applied join 1,225 (409); a box the model would add 2,084 (1,474); a box it would move out as page
furniture 1,126 (788); a decision left open 154 (2); a box under 0.9 sure 432 (158: 127 at 0.8-0.9, 19 at 0.7-0.8, 11 at
0.5-0.7, 1 under 0.5); more than one reason 1,410; no record left without a reason. By how the record was made: made by
the model 3,375; rules with the model's changes applied 3,349; rules, the model disagrees 2,177; rules, the model
agrees 86; disagreement set aside 11. The review's pool: 18,600 cases from 843 issues of 90 magazines. The model had
checked 853 issues; in the last hour 30 issues were assembled (the reading at its usual pace again) and 32 checked by
the model. The run: 7,197 issues downloaded, 1,136 assembled, 1,569 GB free.

PASTE 9j (12:25), the model's cuts in the 853 checked issues: 5,660 cuts in 2,425 of the rules' records. Pieces per
record cut: 2 pieces 1,488; 3 pieces 373; 4 pieces 167; 5 to 9 pieces 302; 10 or more 95. The records cut, by the
rules' type: cut once — story 1,070, feature 315, contents page (toc) 65, poem 21; cut more than once — story 715,
feature 178, contents page 35.

    the model's cuts                       first cuts (in a rules record)   later cuts (in a piece the model cut off)
    cuts                                              2,425                            3,235
    the new piece has a title from the model         2,392                            3,138
    it begins with a chapter, part or number            68                               48
    words in the new piece, median                      471                               33
    new pieces under 150 words                          847                            2,087
    the model sure 0.95 or more / 0.9-0.95 / <0.9   2,337 / 26 / 62                  3,088 / 32 / 115

Twelve later cuts at random: in seven the new piece carries the same title as the record it was cut from — "By W.
Alexander" (a by-line taken as a title; 12 pieces), "Lord Johnnie" (a record the rules typed as a story; the text at
this cut is a Dollar Book Club advertisement; 19 pieces), "The Pursuit of Antar" (12 pieces, the cut between an empty title piece and the story's first
paragraph), "A Long Evening", "By David M. Speaker", "Adventures Buffalo Bill", "Antarctica—AND Our Future" — and five
new pieces have no text of their own (only a title or a by-line). Four look like real new pieces inside a record the
rules had made too long: "The Dirty Guy" (10 Story Book, 1921), "The Drought" (Adventure, 1922, in a record titled with
the masthead), "Mastermind" (Amazing Stories, 1949), "The Closing Months of 1959" (Amazing Stories, 1939); one is a
next-issue notice ("Beyond Courage").

What it shows: the first cuts are mostly cuts between pieces of normal length; the later cuts are mostly the model
cutting one piece into fragments — the same title given again and again, a title or by-line made a piece of its own —
and the model is as sure of them as of the first cuts, so its confidence does not tell them apart. The review page has
not shown them (it takes its cases from the rules' records). PASTE 9k counts how many cuts give the new piece the same
title as the piece it is cut from (or no text of its own, or fall in a contents page) and how many records would leave
the list if such cuts were not made, with samples of what would remain; the choice of a rule for the cuts is put to
Heejin after it.

### 2026-10-06, 15:15 KST — PASTE 9k; Heejin: three kinds of split set aside, the further splits reviewed (p50s, site v0.21.0)

PASTE 9k, on the 963 issues the model had checked by then:

    the model's splits                                  first (in a rules record)   later (in a part it split off)
    splits                                                       2,638                        3,487
    the new part repeats the title of the part before            848                         1,394
    the new part has no text of its own                          570                         1,197
    either of the two                                           1,190                        1,959
    in a contents page                                            100                           232
    the rest: splits / words in the new part, median     1,448 / 997                   1,528 / 300

Of the 6,108 records that carried a split, 5,110 needed a look for splits alone; 2,067 of them would leave the list if
the splits repeating a title were not made, 2,761 if those leaving a part without text were not made either, and 298
if contents pages were not split. The samples: the five first splits repeating the title were all wrong — a teaser
("Sheathe Your Claws, Hellcat!", "Old Marshals Never Die"), a subtitle ("Undersea Prey"), the title and by-line cut
off from the story ("The Educated Harpoon", 2,448 words; "For the Flag", 21,319 words). The parts without text were a
title in two boxes ("The HOODED" | "Liner"), a heading ("A Forgotten Hero of the Air War", "Odes"), a teaser line ("Kay
Mercedes was beautiful but deadly"). The splits in contents pages cut the entries apart ("The Non-Gravitational
Vortex", "The Bulldog Breed", "The 500th Shot", "Our Cover", a "Contents" continued). Of ten later splits that would
remain, three looked right ("All Trains Stop", a filler; "Calvert of Allobar", 24,109 words, cut from "Vigilante
Justice"; "Future Sky Fighter"), five wrong (an advertisement inside a Buffalo Bill story taken for a new story, which
then carried the rest of the story; an article on Steinmetz cut from its by-line; a contents entry; a page of book
advertisements cut book by book; the letters of a "Discussions" column cut letter by letter) and two unclear.

The two questions put to Heejin and his answers, both as recommended:
- Should the site stop making the splits the samples show to be almost always wrong? — "Set aside all three
  (Recommended)": no split where the new part repeats the title of the part before it, where it has no text of its own,
  or inside a contents page unless the part cut off is a long text (over 300 words); the boxes stay in the record, what
  the model said is kept, not flagged.
- The splits that remain inside parts the model had split off (about 1,400 expected): — "Review them, keep flagged
  (Recommended)": they stay made and flagged; the review page shows them as their own kind, with a sample of the splits
  set aside, so that both can be judged; then Heejin decides as for the other kinds.

p50s does this:
- s12 tidy_cuts, after the decisions are applied (settings llm_link.cut_rules): a split is set aside and its part goes
  back where the new part repeats the title of the part it was cut from or of an earlier part of the same record (it goes
  back to that part, so a story resumed after an advertisement is one record again); where the split leaves a part with
  no text of its own on either side — the new part (it goes back to the part before), or the part before (a heading cut
  off from its text, which goes back to the heading: the samples show this side as often, e.g. "The Educated Harpoon",
  and it is the same rule seen from the other side of the split); and in a contents page where the part cut off has no
  more than 300 words. The parts are taken last made first, so that a part's own later parts are settled first. The
  record keeps a note, "cut at <box> set aside: <why> (<confidence>)"; a rules' record whose splits were all set aside is
  the rules' record again, with the rules' own text.
- s12 is_title_box: a box that merely begins with the words the model gave as the new part's title, but is much longer
  than a title, is body text, not a title box (before, such a paragraph was kept out of the record's text, and its part
  would have counted as having no text).
- s12 decision_kind: a split in a part the model had split off is of the kind split_later.
- s13: two more kinds in settings publish.kinds — split_later (apply_flag, as Heejin chose) and cut_set_aside (ignore:
  not flagged, kept in the record's model_check). A record with set-aside splits only is "rules, checked by the model:
  disagreement set aside"; a further split is flagged as "applied: the model split this part again …". The review's
  cases for both kinds come from the published records (later_cases), so that the parts the model made are named as the
  site names them; publish_all goes on past an issue that fails (it is logged and counted); published.json version 5,
  so every issue is made again at the next refresh.
- The review page: the two kinds ("split again", "split set aside"), with their own words under the scan (blue: the
  part split off before, purple: the part split off again; or the record with the split set aside); site v0.21.0.
- Tested in the sandbox: the s12 and s13 selftests (a title repeated twice, a by-line made a part, a contents page cut
  at its entries with a long story kept, a real second story kept and its further split of kind split_later, a heading
  cut from its text, the rules' title and by-line cut from the story); and the fixture end to end (the follower with a
  fake lane, s13, the review pool, the review page for both new kinds, the site refresh).

The model's stored records must be made again with the rules: PASTE 9m stops the follower after the issues in hand,
rebuilds the model's records of every checked issue from its stored decisions (no model is asked), starts the follower
and the refresh again (the refresh makes every issue again) and restarts the site; it runs in tmux p50s (log
data/corpus/p50s_deploy.log). PASTE 9l commits p50s; 9n is the check afterwards.

### 2026-10-07, 21:25 KST — Astra project access verified (Codex)

At Heejin's request, activated the prepared dedicated SSH key, a repository deploy key with write permission,
and the named active website administrator astra. Existing keys and accounts were preserved. Verified file
read/write access, a database write transaction rolled back without changes, repository SSH authentication and
write permission, and website login and admin-page access. No corpus data or application code changed, no services
restarted, and the pending p50s changes were not deployed. This entry remains a local addition pending the next
reviewed code deployment; credentials and detailed access records remain outside the repository.

### 2026-10-07, 21:48 KST — Read-only examination found source identity and publication defects (Codex)

The approved list has 7,440 archive identifiers but only 7,417 internal IDs (21 colliding IDs across 44 entries).
The December 1923 Argosy group contains three distinct issues under one ID; its model article and page-decision
files are malformed. Publication repeatedly fails on that cache, leaving the website database at 6 October
17:04:28 KST while OCR and assembly continue. At 21:42 KST there were 7,212 downloaded and 2,499 assembled unique
state IDs. Raw progress counters reuse the same state for duplicate entries. There are 205 failed downloads
with no queued retry; the survey confirms 80 collection records in the approved selection. The examination
made no production changes. Preserve affected data and correct source identity before rebuilding those records
or relying on a simple restart. Full findings and a bounded repair proposal are in the Dropbox project report
project-examination-2026-10-07.md, with a machine-readable snapshot and read-only collector under pilot_export/.

### 2026-10-07–08 — Automatic story continuity, rules 2.6 (Codex)

Heejin requested critical continuity fixes and fully automatic layout/OCR assembly, prioritizing whole stories.
Rules 2.6 now uses geometric reading order, stronger printed continuation and identity evidence, protection against
false headings and model cuts, exact source-page completion, and atomic publication/retry recovery. All 7,440
approved archive entries have unique IDs; the 44 affected collision entries' original artifacts were archived and
rehashed. CPU subprocess isolation also prevents inherited OCR pipes from hanging completed jobs.

The full 2.6 pass installed 2,536 of 2,572 selected assemblies. The next bounded pass completed at 04:41:53 KST
on 8 October: 879 of 902 installed and 23 retained unchanged under metadata guards. Those holds include real
continuity and title/ownership defects; their prior output is not certified correct. A strict live reading-order
check exposed six preexisting Hupmobile catalogue boxes interrupting one recovered sentence. The final general
catalogue-separation rule preserves those boxes in a separate ad after positive page and continuation evidence.
A reconciled 33-case replay changed only that issue; every other ownership group remained unchanged.

Final source fa7235a deployed at 05:08:27 KST; the one-issue correction completed at 05:09:57 with no failures.
Fresh consumers restarted at 05:11:02. Linux and local checks pass 231 unit tests, 21 continuity regressions and
five self-checks. The 42-story development benchmark retains 13,700 additional annotated body words, improving
96.026% to 99.944% recall and reducing false splits from five to zero; this is not a held-out corpus-wide estimate.
Live checks against the 05:11:15 database confirmed all 66 recovered narrative boxes in consecutive reading order,
with the six catalogue boxes (145 words), adjacent ads and the next-month note excluded from reading text. Four
earlier repairs also pass; 42 forms carry current assembly digests and invalid/stale submissions return 409.

All eight annotation logs and eight live assemblies remain byte-identical; all 23 held receipts are unchanged;
no meaningful cross-issue relationships were lost. Final provenance checks validate 160 OCR manifests / 22,596
pages; database integrity and all 47 deployed source hashes pass. The website snapshot has 111,117 records and
2,703 assembled issues; processing continued to 2,706 by the audit, with all stop/upgrade markers clear.
Only the minimal annotation-safety overlay was applied to the app; preexisting p50s app/settings changes remain
separate. See docs/continuity-improvements-2026-10-07.md and pilot_export/continuity-2026-10-07/ for evidence,
benchmark caveats and known remaining defects. Fully automatic execution does not guarantee 100% accuracy.

### 2026-10-14, 23:25 KST — the corpus run finished on 12 October; the code that built it committed; the server in line with git

The run (started 4 October, 22:05 KST; code p50g at the start, rules 2.6 from 8 October) ended by itself at 13:58 on
12 October ("nothing left to do"): 7,306 of the 7,440 approved issues downloaded, imaged, read, cleaned, lemmatized
and assembled; 974,720 pages read; the archive masters deleted for 7,304 after assembly. 134 issues failed to
download and were not retried (all marked failed between 05:11 and 09:46 on 8 October): 120 archive items have
neither a JP2 zip nor a PDF, 13 answered HTTP 500, one HTTP 401. The model's check (s12, GPU 2) finished at 17:44 on
12 October with every assembled issue linked. The website at 22:54 on 14 October: 7,273 issues current and 33 held
(corrected by a person, or under source conflict); 322,644 records, 67,087 stories, 18,180 authors, 1,584 magazines;
321,865 records checked by the model, 54,920 disagreements, 19,078 changes applied, 57,926 records needing a look;
125 verified; the newest annotation 9 October 20:14; the model-check review still at Sujin's 206 judgments of 5
October. Disk: 1,996 GB free on the data disk, 378 GB on the root disk.

The record between 8 and 14 October is the journal's (development-journal.md in the Dropbox folder; this log had no
entry). The Stage 1 protocol was submitted by Prof. Tenen (manuscript ID CHR-2026-0073, from his email, shown to
Claude on 7 October; the date of submission is not in the email).

Git (14 October, Heejin, PASTE 9q–9s): until today nothing after e513cba (p50r, 6 October) was committed; the
corpus was built with code that existed only as working copies on the Mac and the server. Two commits were made from
the Mac clone: 9f5fb62, p50s exactly as delivered on 6 October (its pipeline part had gone live inside Codex's
release, its site part had not); 040e598, Codex's rules 2.6 and source-ID repair of 7–8 October with its 25 tests,
the migration and continuity scripts and its notes — the code that built the corpus (45 of the 47 files in the
server's release manifest, data/corpus/releases/continuity-2026-10-07/manifest.json, are byte-identical to it; the
two others are webapp/app.py, the server having run the annotation guard on the v0.20.0 app, and Codex's notes).
The server was then brought in line with git by a checked reset (pilot_export/commit-2026-10-14/server_git_sync.sh:
every pipeline file and the approval file were already identical; the files overwritten — p50s's site part, the
settings file, the docs, .gitignore — are kept in data/corpus/releases/git-sync-2026-10-14/before/); the website
restarted on v0.21.0 (the review page's two new kinds, "split again" and "split set aside", are live). Three stray
logs at the repository's root on the server (s06_final.log, s06_final2.log, thumbs.log) are untracked and left alone.

Open, in order of weight: the 134 missing issues (retry the 13 HTTP 500 cases; inspect the 120 and the one 401 item;
state the result in this log and in the data paper's coverage note); the accuracy of the assembly on corpus issues
(the ~400-record human sample not started; no model-check judgments since 5 October; Codex's 99.9% recall is on its
42-story development set, not a held-out sample); the 57,926 records needing a look; the 33 held issues; Prof.
Jae-Yon Lee's offer of computing power (ADHO; a decision for Heejin, now less pressing since the run is finished).

### 2026-10-15, 08:40 KST — three decisions of 14 October turned into code (p50t, p50u); the work on the server prepared

Heejin's three choices on the evening of 14 October, each put to him with a recommended option: on the 134 issues the
run could not download, "Fetch the real scans, set the rest aside"; on the accuracy of the assembly, "150 issues,
stratified, two readers"; on the text-reuse analysis, which had run only on the pilot's stories, "Build and dry-run now,
label it as such". The code (commits of 15 October, p50t and p50u) is as follows; the results come in the next entry,
after the server has run PASTE 9w (pilot_export/p50_pastes.txt).

The missing issues. The 134 were classified from the archive's item records on 14 October (the queries ran from the
Mac): 13 answered HTTP 500 and hold real scans (a Comic Book RAR and a text PDF each: retried); one is a lending book
(HTTP 401, "I Cheated Russia's White Death": set aside); 120 have neither a JP2 zip nor a PDF — 21 are Comic Book ZIP
or RAR scans (about 11.5 GB: fetched); 7 are loose page images (two of them bound volumes of 906 and 1,621 images,
ArgosyAll-StoryWeekly and Astounding_Stories_of_Super_Science_1931, set aside; two Love Story items of 350 images each,
phantom_detective_4104_orig with 116, and two items of 92 and 138 images that looked like illustration sets on 14
October — the script's rule decides these by the file names: 20 or more images whose names carry page numbers in
sequence are a scan and are fetched, images named by title are illustrations and are set aside); 83 hold
a cover or illustrations only (set aside: not a scan); 3 are zips of unknown content (one "Generic Raw Book Zip" and
captain_hazzard_3805, fetched; New_Detective…rtf.r, text, set aside); 2 are DjVu only (Punch 1920: set aside); 2 have
no images (Amazing_Stories_Annual, Amazing_Stories_Checklist.mht: set aside); 2 had no metadata when asked (queried
again by the script). The downloader (pipeline/s01c_fetch.py) now takes a Comic Book ZIP or RAR, a raw zip of page
images, or loose page images (20 or more, numbered in sequence) when an item has no JP2 zip and no PDF, in that order
of preference, and
images them with the same thumbnails and page files as before; a selftest covers the file choice and the imaging of
the new kinds. scripts/missing_issues.py does the classification from the run's events and the archive's records and
writes config/corpus_set_aside.json (the issue, its archive identifier, the class, the reason; "decided_by": Heejin,
14 October); corpus_lib.set_aside() keeps every stage off those issues, the run page and --status count them, and
--retry-failed --issues clears the failure marks of the named issues only. The approved list and its fingerprint are
untouched: the set-aside issues stay in the list and are reported as such in the datasheet.

The verification sample (plan section 6.1). scripts/draw_verification_sample.py draws 150 assembled, non-set-aside
issues stratified by decade of the cover date and genre in the plan's eight classes (science fiction, detective,
western, adventure, weird, general, romance, other; the archive's rarer filings fall in "other", the filing as given is
kept on every issue; the format, pulp or digest, is "unknown" for every item in the archive's metadata and so cannot
be a stratum): at least two issues from every non-empty cell, the rest in proportion to the cells' sizes, chosen with
seed 20261014; the reading order mixes the genres; every fifth issue of that order is read by a second reader too,
for a figure of reader agreement. On the approved list this gives 58 cells and 30 second-reader issues; the sample is
written to config/verification_sample.json and committed (it is part of the study's record). The website's
Verification page (/verify/sample, v0.22.0) lists the issues in reading order with what is done on each (records
verified of the records the machine made, by whom), a checklist for the readers (every piece on the contents page has
a record starting on the right page with the right title and author; every record holds its own boxes and nothing
else; the roles are right; serial parts carry their part; mark VERIFIED when right or fixed; OCR misreadings inside a
box are not this sample's concern), progress by decade and genre, and the assembly's accuracy by stratum once
pipeline/s11_corrections_audit.py --sample has run (a record is "exact" when the person left it as the machine made
it, "same boxes" when only a role or a field was corrected; the strata are weighted by their share of the corpus).

Text reuse at corpus scale (docs/reuse-at-scale-plan-2026-10-14.md). The three stages have run only on the pilot's
stories; the corpus has about 67,000 stories and half a billion words. The plan: an engineering dry run of the stages
rebuilt for the corpus, on the corpus as it stands, with everything written under data/reuse/corpus_dryrun/ and every
page that shows it carrying the line "engineering dry run of 14 October 2026 onward; not the study's numbers" — the
Registered Report rule and plan section 3.3 keep the study's numbers for the frozen corpus, version 1.0, after the
protocol's acceptance (manuscript CHR-2026-0073), when the same code runs again. The exact-reuse stage is rebuilt first
(pipeline/r02_verbatim_corpus.py): the method is the pilot's step for step (k = 6, 7, 8; the commonplace cap at 50
stories; extension; de-duplication; same-issue matches set apart; the pilot's own cluster, pair and share functions),
the engine is arrays — token ids in one array, 64-bit shingle hashes sorted in numpy, shingles grouped by their actual
tokens, seeds reduced to runs on their diagonals and extended in vectorized batches, the candidate seeds bucketed on
disk by story pair when there are more than 50 million. Its selftest runs both engines on fabricated corpora (planted
passages shared by two to six stories, repeats inside a story, same-issue pairs with shared regions, commonplace
shingles, a weak hash with many collisions, the on-disk bucket path) and requires identical matches, clusters, pair
statistics and story shares; --pilot-check does the same on the pilot's stories on the server. Two limits of size,
recorded in the stats: every match is counted and kept as arrays (the journal's estimate of 22 September is 200
million story pairs with a six-word match at the pilot's rates), but the files with text and the clusters hold the
matches of ten tokens or more (the pilot's own length bins start a new bin at ten); cluster members carry 300
characters of text instead of 1,500. The next stages (r04 near-verbatim with GPU embeddings and an approximate index;
r05 the background on a stratified pair sample; the site's pages for the corpus set) follow in that order.

Prepared for the server (PASTE 9w, in tmux p50t): the classification run with the archive's records, the set-aside
file written, the failure marks of the fetchable issues cleared and the corpus run started again (the reading server
on GPU 0 is up; the follower on GPU 2 links the issues as they are assembled); the verification sample drawn; the site
restarted on v0.22.0; the pilot check of the new engine, then the snapshot of the story set and the passes at k = 6,
7, 8. Open after that: whether a RAR tool exists on the server (bsdtar, 7z or unrar; without one the Comic Book RAR
items fail at the imaging step and stay set aside — a sudo install is Heejin's call); the reader guide for Sujin and
the start of the reading; the floor for the cluster files (ten tokens) and the pages for the corpus set, to be put to
Heejin with the first numbers.

### 2026-10-15, 10:45 KST — p50t and p50u ran on the server: the missing issues classified, the sample drawn, exact reuse over the whole corpus in nine minutes

Heejin ran PASTE 9u–9x between 09:45 and 09:55 KST (commits 16e6bf0, 31bd57e, a894cbd; the server fast-forwarded, no
tracked file differing; the r02 selftest passed on the server; numpy 2.2.6, Python 3.10.12). The work script (tmux
p50t, data/corpus/p50t-2026-10-15/work.log) ran from 09:49:01 to 10:09:46.

The missing issues. The script classified the 134 from the archive's item records (fetched once, 0.4 s apart, cached in
data/corpus/p50t-2026-10-15/archive_metadata.json): 94 set aside (89 not a scan, 3 without images, 1 bound volume, 1
restricted), 40 to fetch or retry (25 comic-book archives, 2 zips, 13 passing failures); the failure marks of the 40
were cleared and the run started again at 09:52 (by 10:13 it had downloaded 35 and imaged 25 of them). A look at the
records behind the classes showed three things the first rules got wrong, and the rules were refined the same morning
(p50v, PASTE 9y–9aa): (1) five items hold several issues each — Astounding Stories 1932 (eight monthly comic-book
archives and 1,169 page images), Astounding 1933 (two archives, "January and March 1933"), Astounding Science Fiction
1940–1942 (18 archives), Fantastic Adventures 1948–1950 (30 archives), and the 1931 volume already set aside (1,621
images) — fetching one archive of each would have put one month's issue under a year's record; two or more comic-book
archives with different names, 600 or more page images, or a title with a year range or two months now mean "several
issues in one item", set aside; (2) the two Love Story items of 15 May 1926 (the same upload twice) are flip-book
exports whose 100 pages sit beside 100 thumbnails and 60 icons, numbered 1–148 with 48 pages missing (6–9, 56–99): the
page rule now takes the largest group of numbered files in one folder (the downloader's own rule, so what is fetched is
what was classified), and a sequence with a fifth to a half of its numbers missing is an incomplete scan, set aside;
(3) two illustration sets (Walter M. Baumhofer, 138 images; Peter Driben, 92) whose file names carry years are not
scans (numbers that are all years do not count as page numbers). With the refined rules on the cached records: 99 set
aside (87 not a scan, 6 several issues in one item, 2 incomplete scans, 3 without images, 1 restricted), 35 to fetch
or retry (20 single-issue comic-book archives — 11 ZIP, 9 RAR, 1.5 GB — 2 zips, 13 passing failures). The server has
no RAR tool (bsdtar, 7z, unrar all absent): PASTE 9z puts the free unrar in ~/bin without sudo; until it is there the
nine RAR scans fail at the imaging step. The reading of the fetched issues waits: the reading server on GPU 0 is down
and the card is held by another project's job until about 16 October, 10:00 (Heejin, 15 October: "GPU 0 is used by
another project. The work will end in 24 hours. Let's start using it after that."); PASTE 7i starts the server again
then, and the run's workers go on by themselves.

The verification sample: 150 issues drawn from the 7,306 assembled (seed 20261014), 58 cells, 30 read by a second
reader; by decade 1890s 14, 1900s 12, 1910s 14, 1920s 22, 1930s 24, 1940s 23, 1950s 25, undated 16; by genre science
fiction 27, other 22, adventure 19, detective 19, western 19, general 18, weird 15, romance 11. The site is v0.22.0
(/verify/sample is a workroom page, so it asks for the login). The population is the assembled issues of 15 October;
the few issues fetched afterwards are not in it, and that is recorded in the sample file.

Exact reuse over the whole corpus (the dry run; data/reuse/corpus_dryrun/). The pilot check on the server's pilot
stories (78 stories, 625,352 tokens) gave the pilot's own numbers at k = 6, 7, 8 (423, 36 and 3 cross-issue matches;
211, 30 and 3 clusters). The snapshot: 63,041 stories (type story, 50 tokens or more) of 6,828 issues from the 7,306
export files, 423,431,756 tokens, 668,471 distinct, 2.3 GB of text, 38 s in 32 processes. The passes: k = 6 in 529 s
(the engine 294 s): 89.5 million shared shingle positions, 36.6 million shingle groups, 104 million seeds on 43.9
million diagonal runs; 43,714,611 cross-issue matches and 137,731 same-issue; 11,942 commonplace shingles skipped
(in more than 50 stories); 38,343,399 story pairs with a match; 62,138 of the 63,041 stories with some match — the
six-word stock phrases reach almost every story; by length 43,132,531 matches of 6–9 tokens, 288,859 of 10–19, 142,923
of 20–49, 66,852 of 50–99, 64,420 of 100–499 and 19,026 of 500 or more; the longest 39,517 tokens; 103,143 clusters
over the 582,080 matches of ten tokens or more (9,243 with three or more witnesses). k = 7 in 226 s: 9,369,996
cross-issue matches, 3,375 commonplace, 8,352,330 pairs; k = 8 in 209 s: 2,324,357 matches, 2,084 commonplace,
1,748,638 pairs; the matches of ten tokens or more are nearly the same set at every k (585,428 and 589,307 written).
Region families: every story its own (no two records of one issue share a region key in the corpus assembly), so
the same-issue matches are repeats, not shared-region duplicates.

What the numbers say, for the record and not as findings: (a) the 19,026 matches of 500 tokens or more and the
longest of 39,517 are whole stories present twice or more — reprint magazines and British editions, but also the
archive's duplicate items of one issue under several names (the journal's open item "a duplicate check by text for
issues the archive holds under several names"): the pair table (machine_k6_pairs.npz: 38 million pairs with their
cover) now gives that check its data — pairs with cover near 1.0 on both sides and the same magazine and date are
duplicate items, to be resolved before any analysis counts them as reuse; (b) the commonplace cap at 50 stories
removed 11,942 shingles at k = 6 and left 43 million short matches: the journal's estimate of 22 September (200
million pairs with a six-word match at the pilot's rates) was high because the cap bites harder in a corpus of 63,000
stories; (c) the ten-token floor for the text files and the clusters holds 1.3 percent of the k = 6 matches and every
match of 20 tokens or more. Open for Heejin: that floor (ten tokens, the pilot's own bin boundary) for the cluster
files and the pages; the duplicate-item check before the study's run.

### 2026-10-16 to 17 — the project taken over by Sujin Kang; p50w and rules 2.7 installed; the near-verbatim stage over the corpus (p52)

Heejin Kim handed the project to Sujin Kang on 16 October; her decisions since then (TAKEOVER-TODO-2026-10-16.md in
the folder). Every command was run by Sujin from pilot_export/p52_takeover/p52_pastes.txt.

The server rebooted on 15 October at 18:01. The site came back on 16 October at 15:33 (an @reboot line now starts
it); the site refresh, the model-check follower, the embeddings and the containers pulp-llm-8023 and
surya-vllm-8020 (run with --rm) did not. After the reboot the lab's citl containers took GPU 0 and GPU 2; GPU 1
holds the lab's vllm-qwen3-14b. Sujin's decision: this project uses GPU 3, and the embeddings run on a card.

Code: p50w (written on 15 October by Heejin's session and left uncommitted) and p51 (rules 2.7, toc_folio) committed
as 790d79b and 4260f49 (the git name on these two is "XZ", an old setting on Sujin's Mac); the set-aside list as
370d9da. The missing issues classified again with the p50w rules: 121 reviewed, 99 never downloaded and set aside
(87 not a scan, 6 bound volumes, 3 without images, 2 incomplete scans, 1 restricted), 22 to fetch or retry. The
duplicate check: 3,549 same-text story pairs and 519 issue pairs (408 another magazine: an edition or a reprint; 46
the same issue under two identifiers; the rest the same magazine under another date). Site v0.23.0.

The near-verbatim stage over the corpus (engineering dry run of 14 October 2026 onward; not the study's numbers).
The processor's partial embedding run of 15 October (334 of 846 chunks, fastembed) was moved aside so that all
vectors come from one run; bge-small-en-v1.5 through transformers on GPU 3 inside vllm/vllm-openai:latest (the
container needs USER and LOGNAME: the image has no name for uid 1001) embedded 16,904,488 passages in 2,990 s.
Neighbours (20 each, exact, torch on GPU 3) in 3,130 s; 381,942,102 candidate regions in 96 buckets; alignment in 60
processes: 362,699,077 candidates, 9,244,241 alignments at the keep score. Report: K=5 196,283, K=10 201,565, K=20
212,200 cross-issue alignments, about 11,200 clusters of 40 or more columns at each K. Review set (r06) 20261017_005345:
275 items in 11 strata. Background (r05): 36,286,370 matched pairs (exact k=6 or near-verbatim K=20, both dated) and
two samples of about 480,000 unmatched pairs, standing for 1,855,043,955 cross-issue pairs; 6,597 s.

Rules 2.7 on the corpus: the read-only report (10b) stopped at 3,500 of 7,316 issues. Three issues kept toc_folio
busy for hours: mammoth_detective_1946_07_4194607beb and naked_screaming_terror_undated_sue3gorbag have OCR lines of
thousands of characters (15,702 on one page), and new_worlds_1949_49akv10jpg a line of spaced leader dots that does
not end in a number; the row patterns' nested repetition took exponential time on them. toc_folio 1.1: lines longer
than 300 characters are not read as rows, and the leader groups of the two-entries pattern are a single character
class. On the 217 layout issues of the development and test sets the readings are identical except one, which gains
a true entry (wonder_stories_1936_01: "THE MAD WORLD by A. L. Burkholder..... 800"); the three issues now take 0.1 to
0.3 s. A regression test was added (242 tests).

### 2026-10-17, 11:20 KST — rules 2.7 over the corpus (10b) and on the verification sample (10c)

10b, the read-only comparison of the contents-page reading of rules 2.6 and toc_folio 1.1 over every assembled issue
(data/corpus/toc_folio_report.json; 117 s on 16 processes): 7,316 issues, 3 errors (circled digits read as page
numbers; toc_folio 1.2 fixes them). A contents page found: 5,726 issues with 2.6, 6,171 with 2.7; a contents page with
entries: 5,009 and 6,099. Entries: 60,880 and 78,385; of the 2.7 entries 62,698 are confirmed on the page they point to,
911 were found by title and by-line, 10,524 rest on the page number alone. 26 contents pages are a book's chapter list.
The folio map changed the page offset of 52 issues; 633 issues have inserted or missing leaves and 1,172 leaves are out
of order.

10c, the 150 issues of the verification sample re-assembled with rules 2.7 by Codex's protected upgrade
(scripts/upgrade_continuity.py; none held, none skipped): 138 complete, 12 refused with "cannot safely retain
cross-issue metadata for <record>". The 12 keep their 2.6 assembly. In the one looked at (weird_tales_1949_11, record
a019) the 2.6 record carries the contents entry "64. Final Blackout" (a serial part) over pages 23–25, which hold a
Jules de Grandin story: 2.7 no longer makes that record, and the upgrade will not drop its serial metadata without a
rule for it. The twelve: 10_short_novels_magazine_1938_10_1n01193810, amazing_stories_1926_10_ctober1926,
all_story_weekly_1914_05_0119140502, argosy_1919_09_90913ibcbc, blue_book_1921_11_4n01192111,
death_at_sea_by_richard_sale_1940_athsea1940, silken_threads_a_detective_s_1890_ardner1890,
strange_stories_of_coinciden_1891_redway1891, swift_nick_of_the_york_road__1913_3backcover,
the_complete_sherlock_holmes_1891_holmesvol2, weird_tales_1949_11_rgon776sas, hammer_s_house_of_horror_undated_sproutscan.
Sujin's reading of the sample starts with the 138; the 12 wait until each is looked at.

### 2026-10-17, 12:45 KST — the corpus run on GPU 3; archives read by their first bytes

The reading server ran on GPU 3 (surya-gpu3-8020, the recipe of PASTE 7i) and the corpus run started again at 11:23
with the set-aside list of 16 October (99 issues). It ended at 12:21 with "nothing left to do": 7,329 issues read and
assembled (23 more than on 15 October), 978,178 pages read. Twelve issues failed: four downloads of comic-book
archives stopped with "File is not a zip file" (wonder_stories_1935_04_6n11193504, h65r4ewsx2_1931_07_8019310718,
crack_detective_stories_1949_05_inationdpp, ten_detective_aces_1945_11_inationdpp), and eight .cbr archives could not
be unpacked with unrar (exit 10: argosy_1897_03_oundvolume, astounding_1934_11_4n03193411,
astounding_1942_04_04dtsg0318, wild_west_weekly_1907_12_1227tousey, griffit_m_300_years_hence_undated_yearshence;
exit 3: astounding_1934_03_3n01193403, spaceway_british_ed_1954_02_1n02195402, other_worlds_undated_5gorgon776).
The archive's file names do not say what the files are: s01c chose zip or RAR by the extension, so a .cbz that is a
RAR failed at the download check and a .cbr that is a zip failed at unrar ("no files to extract", exit 10). s01c now
reads the first bytes (archive_kind: zip, RAR or 7z) at both steps; the self-test has a zip named .cbr. Exit 3 is
unrar's checksum error: those archives may be damaged; the retry shows which.

### 2026-10-17, 17:35 KST — rules 2.7 over the whole corpus (10d)

10d, the protected upgrade over every assembled issue not yet on 2.7 (7,168 selected, 8 workers, 16:00–17:35): 6,533
installed, 635 refused with "cannot safely retain cross-issue metadata for <record>", all kept on 2.6. With the 169
already on 2.7, 6,702 of the 7,337 assembled issues are on rules 2.7 (91.3%). D5 sorted the 635 refused records by
what the refused record carries (data/corpus/p52-2026-10-16/refused_2.7.json): 347 a house or advertisement record
flagged as quoting a story (A), 159 a story whose serial information came from the contents line only (B), 27 a
serial marker read from the page and unlinked (B2), 96 a serial part linked to another issue (C), 5 a work identity
or title only (D, E).

### 2026-10-18, 14:30 KST — what the refusals were made of; one guard rule; six contents layouts (rules 2.8)

All 634 refused issues were fetched through the data door into Sujin's session and re-assembled there with 2.7, and
every record the guard refuses was traced to the new records holding its boxes (988 records; an issue stops at its
first refusal). Kind A (639 records) is 2.6's error almost throughout: a block cut out of a story or a book as "a
house announcement quoting a story" (its title a sentence of the story), which 2.7 puts back. Kind B (170) is the
guard protecting a better 2.6 reading: in those issues 2.7 read the contents line worse than 2.6 — the title line
dropped and the author's name taken as the title, so the story record had no title to match ("B. Wallis", no author,
typed poem, 187 boxes; Weird Tales 1937-12, 12 of 14 entries). The fault is in toc_folio 1.0 (p51), not in 1.1 or
1.2: the three versions were run on the same issue.

One rule was added to the guard (scripts/upgrade_continuity.py, absorbed_excerpt_inference): an old advertisement or
house record flagged as quoting a story, with no work identity and no serial, whose every box is retained in the new
assembly and which no advertisement/house record holds whole, has its excerpt flag retired into the audit when the
flag was local only (no story in the corpus matched it) or when every box is still advertising, house or contents
matter (the cross-issue pass re-matches those). A text-matched block absorbed into a story, feature, poem or letters
record stays refused. Over the 634 refused issues, whole-issue with validation: 175 pass (300 records retired), 459
still refuse. Codex's tests pass unchanged; six tests were added from the refused records' shapes.

Six contents layouts were fixed in toc_folio (1.3; the assembly stamps rules 2.8; the grouping of boxes is unchanged):
a title line ending in its leader with the author and the number on the next printed line (Weird Tales 1937-12);
"TITLE.....AUTHOR..... 689" in a cell list, which deglue broke after the leader (Argosy 1909-11); two-line heading
boxes "Title ....." over "AUTHOR 102", and a department's description carrying the number (Adventure 1947-09); a name
with its own leader under the title (Western Story 1935-07); a year in a title taken for a page number (Adventure
1928-06). On 150 of the refused issues the fixes change 33 entries in 6 issues, every one to the printed reading, and
leave the other 1,999 entries as they were; against 2.6, entries read with the author as the title fall from 29 to 3.
Three tests from the real pages (253 tests). Next: 10e, scripts/toc_entries_report.py over the corpus (read-only: how
many installed issues carry the fault, which entries change); 10f, the upgrade to 2.8 over the whole corpus; then
run_corpus.py --link, the cross-issue pass the upgrade does not do. The rules are written out in
pilot_export/p52_takeover/rules-p52-2026-10-18.md.

### 2026-10-18, 14:40 KST — 10e: the installed contents readings against toc_folio 1.3

scripts/toc_entries_report.py over the 7,347 issues with an assembly (176 s on 16 processes; data/corpus/p52-2026-10-16/
toc_entries_report.json): 76,559 installed contents entries against 78,870 read with 1.3; 73,288 the same. Of the 6,702
issues on rules 2.7, **137 change their reading**: 143 entries that 2.7 read with the author as the title now have their
title, 146 more are split into title and author ("by Isaac Asimov" / none → "THE DEEP" / Isaac Asimov), and no entry is
read with the author as the title any more. Of the 614 issues on 2.6 (the refused), 561 change, as 2.6 and 2.8 read
differently; in 39 of them 1.3 still reads an author as a title (section heads above a by-line: "SERIALS" / R. G. EMERY;
"(Two Part Serial—Conclusion)" / Skidmore) — left for a later round. One regression found and fixed before the 2.8 run:
in three issues of Avon Fantasy Reader (six scans) 1.3 took the publisher's list of titles at the back of the book,
laid out and labelled like a contents page, for the contents; at the back of an issue only a page that says CONTENTS
in words is read as one (patch 0008; a test from that book).

### 2026-10-18, 22:22 KST — rules 2.8 over the whole corpus (10f); the cross-issue pass (P52r)

10f, the protected upgrade to rules 2.8 over every assembled issue (7,337 selected, 8 workers, 14:52–22:22): 6,896
installed (94.0%), 441 refused, 0 skipped. 439 of the refused are issues the 2.7 upgrade had refused (they keep 2.6);
two were on 2.7 and stay there (weird_tales_1929_12_6192912sas, weird_tales_1938_04_04atlpmurf: their records changed
shape between the two readings). 440 refusals are "cannot safely retain cross-issue metadata for <record>", one
"conflicting excerpt_of in merged nonstory metadata". Of the 634 issues refused on 17 October, 195 passed: 175 through
the guard's new case, 20 through the contents fixes alone.

The 441 by the refused record's kind, after re-assembling all of them with 2.8 in Sujin's session: 153 B (a story
whose serial information came from the contents line; in 137 of 183 such records the story is still not found under
its author — the author's name read as the title where a section head or a descriptor line stands above the by-line,
the body in a feature or poem record, or the 2.6 record itself titled with a by-line; in 36 the same story is found
smaller, the old record having swallowed what follows); 162 A (an advertisement or house block whose text matched a
story in another issue, now inside a story, feature, poem or letters record: refused on purpose, 100 ad and 62
house); 93 C (a serial part linked to another issue); 29 B2 (a printed serial marker, unlinked); 4 other. No guard
rule for B: the refusals protect 2.6 assemblies that are better than the 2.8 ones in those issues; the release of B
is another round on the contents parser (the "section head or descriptor line above the by-line" layouts, 39 issues
listed by 10e) and on the assembler's start detection. Recommendation for corpus 1.0: the refused issues keep their
current assembly, recorded by backend in the manifest and the data paper.

P52r, the cross-issue pass (run_corpus.py --link) over every magazine, 22:45–22:50: 1,506 magazines linked — work
identities, serial links between issues and excerpt matches for the records the upgrade rebuilt. The upgrade carries
old links over by identity and computes no new ones; this pass had not been run after 10d either. The site refresh
then republished the records (23:38: 7,298 issues current, 39 held for human corrections; 326,165 records, 66,444
stories, 18,300 authors; 295 records verified by Sujin's reading so far). Weird Tales 1937-12, refused at 2.7 for its
author-as-title reading, is on 2.8.

### 2026-10-19, 11:30 KST — decisions 1 and 2: the corpus is pulp magazines; the sample is read at two levels

Sujin's morning examination of the project (project-status-2026-10-19-EN.md in the share) found the verification
sample on the critical path — six issues worked through in two days at about an hour each, 150 to read — and standalone
books in the corpus and in the sample (the first slot of the reading order is H. G. Wells's *The Plattner Story and
Others*, Methuen 1897; also *Silken Threads* 1890 and *The Shadow* 1931). Sujin decided both recommendations as proposed
(docs/decisions.md, 2026-10-19).

**Decision 1, the candidate rule (scripts/nonmagazine_candidates.py, rule 1.0).** Every selected issue is scored on
signals from the archive's item record (a Title - Author (Publisher, Year) title; a book's description with page count
and binding; no volume or number; subjects; a modern date; an index, comic or dime-novel name), the selection (a
"magazine" of one issue; a book's or a paperback series' name) and the assembly's reading (a chapter list for a
contents page; no by-lines on the pages; chapter heads; entries without authors; a dime novel's shape of 40 pages or
fewer before 1925), with strong magazine evidence counting against (a volume-and-number title, by-lines on several
pages and authors on the contents entries). Each signal carries a class; the item's class is the one with most points,
and the proposal is EXCLUDE at 5 points, LOOK at 3. Run in Sujin's session on a mirror of the server's meta.json and
analysis.json for all 7,440 selected issues (every file fetched through the data door; 8 s to score): **proposed
EXCLUDE 526** — 278 books, 195 dime-novel and nickel-weekly numbers (Wild West Weekly, New Nick Carter Weekly, Pluck and
Luck, Tip Top Weekly, Frank Reade Library, Blue and Gray Weekly, Chums ...), 42 single stories extracted from magazines,
9 indexes and portfolios, 2 comics — **LOOK 374** (96 dime novel, 71 not a fiction magazine — Physical Culture, True
Detective, the newspaper supplements —, 69 book, 59 outside the period, 41 comic, 38 single story), KEEP 6,540. In the verification
sample: 32 proposed EXCLUDE, 11 LOOK, 107 KEEP. The review table (nonmagazine_candidates_2026-10-19.md and .csv in the
share's p52_takeover folder) lists every EXCLUDE and LOOK row with its signals and evidence and every sample issue;
Sujin confirms item by item (or class by class, marking exceptions), scripts/set_aside_nonmagazine.py applies the
filled table to config/corpus_set_aside.json (class "not a magazine issue", the kind and signals kept with each entry)
and scripts/draw_verification_sample.py --replace redraws the sample slots the excluded issues held, within their
decade-and-genre cells, keeping each slot's order and second-reader mark; a cell the exclusion empties (every 1910s
western in the corpus was a Wild West Weekly number) gives its slot to its decade, so the sample keeps its 150 — on the
proposal as it stands, 32 slots would be redrawn, 13 of them from outside an emptied cell. Set-aside issues now leave the publication
(s13), the export (r00: their export files are removed) and the explorer's issue list; their files stay on disk. The
same script is to be run on the server for the record (P52t).

**Decision 2, the contents check (site v0.24.0).** /verify/contents/<issue>: the contents page's scan beside the entries
the assembly read from it, each with the record the machine made for it (found by the record's own contents entry,
else a reading record starting on the entry's scan page or one off, else by title), and a verdict per entry — right as
made, fixed, missing, not a piece — with the entries the parser missed counted below; saved as one line per check in
data/review/contents_check.jsonl under the reader's name. The Verification page gains the contents column (CHECK /
checked, with the issue's right-over-listed count and the readers), the figure of the study (listed pieces assembled
right, over all checked issues, against Supplement A's 95 percent; by decade and genre; the first reader's check
counts, a second reader's agreement is reported), a "contents check to do" filter, and the checklist in two levels.
docs/verification-reader-guide.md has the level-1 section. 272 tests.

### 2026-10-19, 14:30 KST — the B refusals looked at again: two more guard cases (Weird Tales 1949-11)

Sujin opened sample issue #7, Weird Tales 1949-11, for verification and found the stories cut to a page or two each.
The issue is one of the 441 kept on rules 2.6 by the upgrade's guard: 2.6 had taken a book club's numbered list on
page 5 ("*41. Minions of the Moon—Beyer", "74. Fox Woman", "32. Works of M. P. Shiel") for the contents page and
placed story starts from it, so "32. Works of M. P. Shiel" owned pp. 8–18 of Allison V. Harding's *The Underbody* and
"66. Legion of Space" pp. 25–31 of Seabury Quinn's *Conscience Maketh Cowards*. The 2.8 candidate reads the real
contents page and the eleven stories whole; the guard refused it because the seven fake records carry a serial read
from the contents and a work identity made from the list item, which no candidate record can take over by identity.
Yesterday's survey of the B refusals (one record per issue; "found under its author") undercounted this: many of the
2.6 records in B have no author at all, their title being the by-line.

Every refused metadata record of the 441 issues surveyed again against the cached 2.8 candidates (560 records: 231 A,
183 B, 109 C, 35 B2, 2 other). Of the 183 B records, the candidate's main holder covers all the old boxes in 121 and
sixty percent or more in 168; the holder is a story in 139, a feature in 40. By the relation between the old title
and the holder's: the old title is the holder's by-line ("By David M. Speaker") 21, a contents line read whole with
the holder's title inside it ("THE LUNAR CONSUL by Sidney Patszer", "DAWN TO DUSK a new novel by Eando Binder") 36,
the holder's author alone 5, a list item or a bare number 9; the same title with a different cut 36 (the old record
had swallowed the pieces after it, or was a two-box contents stub the candidate grew into the whole piece); the same
author under another title 13; the reverse fault — the candidate titled the piece with the author's name, where a
section head stands above the by-line — 14; no relation (the candidate lost the start, or titled the holder "May",
"Contents for July") 45.

Two named cases added to scripts/upgrade_continuity.py, in the style of Codex's: **retired_contents_misreading** — the
old record is a reading record whose serial came from the contents, with no link to another issue and no external
provenance; every box is retained; and either the old title is junk (a numbered list item whatever follows it; a bare
or roman numeral, chapter number or section word with no author read) or one candidate record holding sixty percent
of the boxes reads the piece with its own printed title and author and the old title is its by-line, its author, or a
contents line containing its title or author. The inference is retired into the audit; the candidate's own contents
reading supplies serial and work identity, and the cross-issue pass recomputes the links. The reverse fault, links,
provenance, a lost box and a holder under sixty percent all still refuse. **transferred_same_title_trimmed / grown** —
the same title (a trailing part marker apart, then with both authors read and equal), same author or one side unread,
and either the candidate record holds a subset of at least a quarter of the old boxes with every other old box in
furniture or in a reading record with its own printed title and author (a box cut off into an advertisement or an
untitled record refuses), or the old boxes all lie inside the candidate record; the old metadata is transferred as on
any match. Codex's tests unchanged; 10 new tests (test_continuity_contents_misreading.py); 282 pass.

Measured on the 441 refused issues in the session (the cached candidates): **90 pass** — 65 B with work_id, 3 B, 16 C
(an issue's other records), 6 B2 — 56 misreadings retired, 30 trimmed and 30 grown records transferred, 12 absorbed
excerpt inferences retired; 351 stay refused (163 A text-matched, 85 B, 77 C, 23 B2, 3 other). Of the sample's six
2.6 issues, Weird Tales 1949-11 (#7) and Argosy 1919-09 (#14) pass; Amazing Stories 1926-10 (#103: the candidate
merged a serial's conclusion into the editorial before it) and All-Story Weekly 1914-05 (#145: the candidate titled
the pieces of a 100-page novel "May", "The Cavalier (Weekly)") stay on 2.6, rightly. P52v runs the upgrade again on
the server (a plain run selects the issues below 2.8) and then the cross-issue pass.

Sujin's proposal in the feedback — bound each piece by the next piece's start page from the contents, with other rules
for advertisements and features mixed in — is what the assembler does when the contents page is read right (pieces
are placed from the contents entries and run to the next start; running heads and continuation notices are checked);
the fault here was the choice of the contents page, fixed in 2.7/2.8 (toc_folio's find_contents; cf. the Avon catalogue
of 18 October), and the guard's caution kept the old reading. Her two further rules of 17–18 October stand.

### 2026-10-19, 15:10 KST — the non-magazine review by clicks (site v0.25.0); P52v and P52w done

P52v (13:03–13:39): the upgrade over the 441 issues below rules 2.8 with the two new guard cases — **91 installed, 350
refused** (as measured in the session: 90/351); the cross-issue pass after it, 1,506 magazines. Weird Tales 1949-11 is
on 2.8 (eleven stories whole); its republication was held by the publisher because Sujin had made 358 actions on the
old, misread records that morning — the annotation log was moved to data/assembly_archive/2026-10-19_wt_1949_11/ with
the old live records, and the issue republished (P52w, 14:34; the site now 7,297 current, 40 held).

Sujin asked for the non-magazine review by clicks rather than in a CSV: **/review/nonmagazine** (WORKROOM → "Not a
magazine?") lists the candidate table's rows — proposed EXCLUDE or LOOK, and the sample's issues — with the cover
thumbnail, the selection name and the archive's title, date, pages, class and score, the signals (their meaning on
hover) and the evidence, a link to the issue and to archive.org; EXCLUDE / KEEP / ? per row with a note, and one
button to mark every undecided row of the current view (filters: proposal, class, decided or not, in the sample).
Every click is a line in data/review/nonmagazine_review.jsonl under the reader's name; the latest per item counts.
scripts/set_aside_nonmagazine.py --decisions reads the log joined to the candidate table (the CSV route stays).

### 2026-10-21, 12:30 KST — kinds, not exclusion: the book mode of the assembler (site v0.25.0, book mode 1.0)

Sujin, reviewing the candidates: books are not to be thrown out but told apart from magazines, and the assembler
cuts a novel's chapters into stories. Decided (docs/decisions.md, 2026-10-21): two kinds, magazine and book (the dime
novels with the books); what leaves the corpus leaves for a reason (excerpt of a magazine, not English, not a text,
comic, outside the period); the book mode now.

**The book mode** (pipeline/s08_book.py; s08 reads the kind from config/corpus_kinds.json or the issue dict): a second
pass over the engine's records for an item of kind book. A novel — the contents page a chapter list, most entries
chapter-numbered, or no contents — becomes one story record titled with the book's title and author, chapter heads
kept as chapter roles; what stands before the first chapter is one `other` record, the front matter. A collection —
the contents page lists pieces — becomes one record per listed piece, its boxes every reading record from the piece's
first page to the next piece's, the author the entry's or the book's. A reading record that reads like a publisher's
catalogue (prices and formats several times per thousand words, or a catalogue's title; never the holder of a listed
piece) becomes house matter. The book's title and author come from the archive's record ("Title - Author (Publisher,
Year)", "Surname, Initials - Title", "Title, by Author"; the creator field) or the selection's name. Measured in the
session on the server's layout pages: *Silken Threads* (1890) — one story, 333 pages, 29 chapters, 62,178 words (was
31 "features" and 59 chapter heads); *The Plattner Story and Others* (Methuen 1897) — the dedication as front matter,
17 stories by H. G. Wells placed from the contents (7,709 words for the title story … 9,714 for *A Slip Under the
Microscope*), Methuen's catalogue (two records, 10,500 words) as house matter. No box unassigned or owned twice.

**The review page** (/review/nonmagazine) asks for the kind or the reason by a click — MAGAZINE, BOOK, EXCERPT, NOT
ENGLISH, NOT A TEXT, COMIC, OUTSIDE, ? — with the rule's suggestion shown (book and dime novel → book; index → not a
text; comic; outside the period; single story → undecided: an excerpt is a duplicate only when its issue is in the
corpus). The 19 October exclude/keep clicks show as "earlier" and are migrated once (scripts/apply_kinds.py --migrate:
x on a Serials compilation or with "excerpt" in the note → excerpt; x or k on a book or dime novel → book).
**scripts/apply_kinds.py** writes config/corpus_kinds.json (tracked; empty until then) and the set-aside list, redraws
the sample's slots (books leave the sample too: scripts/draw_verification_sample.py --replace reads the kinds) and
runs **scripts/reassemble_books.py** (the book mode over every book, the annotation logs made on the chapter-split
records archived under data/assembly_archive/<stamp>_books/, each book published). The export carries `kind` on every
record (r00). 287 tests.

### 2026-10-21, 10:45 KST — the kinds applied; 629 books re-assembled; the contents check page fixed (v0.25.1)

P52y–P52u: Sujin reviewed the candidate table by cover and title on /review/nonmagazine and found the rule's
suggestions right; a bulk click on the dime-novel view marked 192 items "excerpt" by mistake and was corrected by
192 appended "book" lines (the log is append-only; the latest decision counts). apply_kinds.py wrote
config/corpus_kinds.json and the set-aside reasons, redrew the sample's slots, and reassemble_books.py re-read
**629 books in the book mode** (published 629, held 0; e.g. Work and Win no. 1030, 1918: one story of 17 records, 6
joined). The contents check page (/verify/contents) answered 502 on Weird Tales 1949-11: the analysis's `toc_pages`
is the list of the contents spread's scans there, not a count; read both ways now, and the route answers a message
instead of taking the site down. Site v0.25.1.

### 2026-10-21, 17:30 KST — the first 31 contents checks read back: the kinds of pieces (rules 2.9, site v0.26.0)

Sujin Kang checked 31 sample issues at level 1 on 21 October (data/review/contents_check.jsonl): 27 with entries,
every entry *right as made* except three *not a piece* — the start pages, titles and authors held — and her notes were
all about the **kind** the machine gave a piece. Read back as rules (pipeline/s08_assemble_rules.py 2.9,
type_toc_entries): an ARTICLES section, a "true story", helpful hints, a quiz are features, not stories (Blue Book
1952-08, Ranch Romances 1955-03, Top-Notch 1911-11); a FEATURED NOVELET is a story (Golden West Romances 1950);
VERSE, SONGS in a section or title make a poem (Weird Tales 1951-11, Fantasy Book 1949); the readers' and the editor's
departments are letters, kept apart from features (Our Air Mail, the Camp-Fire, the Log-Book, Ask Adventure; Argosy
1919-09, Adventure 1936-11); a part marker, a serial label or "In Five Parts" makes a serial part and the total is kept
(Fantasy Book, Argosy); a club notice is the publisher's (Weird Tales 1949-11; config/departments.json extended with
the departments her notes named, and the editor's columns there are letters now). The entries are repaired before
typing (repair_toc_entries): a name glued to the title ("The Albino CanaryHal Moore" — six entries of Fantasy Book
1949 had no author and were features for it), an initial glued to the title's end, a section word with its brace in
front of the title ("VERSE { HALLOWE'EN CANDLE"), the previous entry's chapter range in front of the title ("CHAPTERS
IX-XIII LUCK", Argosy 1919-09), a description in the author's place, a title that went into the previous entry's blurb
(Amazing Stories 1927-06, "The Moon Pool" — her note "item 7 is missing its title"). On the 31 checked issues the
kinds of 33 entries change, every one to her reading; the grouping of boxes does not change. 299 tests pass.

The contents-check page (site v0.26.0) gains a **kind** column — a click sets the kind the machine gave a piece to
story, poem, feature, letters, house or other; the change is saved with the check (`type_set`, counted as
`n_retyped`) and reported on the Verification page — so the notes become data. Four sample issues (slots #4, #9,
#10, #50) had no contents entries and were saved as complete with nothing in them; the page now asks instead whether
the issue has no contents page (it then counts for nothing at level 1 and is read at level 2) or has one the machine
did not read (its scan, its pieces, how many have a right record anyway), and the Verification page shows CHECK AGAIN
for a check that says nothing. Reader guide updated (the kinds). Next: upgrade the sample issues to 2.9
(scripts/upgrade_continuity.py --issues-file, the guard holding Sujin's corrected issues), then the corpus.

### 2026-10-21, 19:00 KST — rules 2.9 over the sample and the whole corpus; the cross-issue pass

P52ab (17:38–17:48): the 150 sample issues through the protected upgrade to 2.9 — 147 installed, 3 refused ("cannot
safely retain cross-issue metadata"): adventure_1919_05 "The Trail Ahead", a next-issue department that 2.8 had made
a serial linked across three issues (2.9 types it house through the departments list, so the chain cannot be carried
over — the right refusal; a guard case that retires a serial on a known house department will release it);
amazing_stories_1926_10 "By A. Hyatt Verill" (the author as title; the conclusion of A Columbus of Space);
all_story_weekly_1914_05 "The Haunted Legacy". P52ac (17:55–19:00, 8 workers; an hour, against 2.8's seven and a half,
the reading of the pages being cached): **6,823 of 7,190 selected issues installed (94.9%), 367 refused**, 0 skipped.
Of the 350 issues still refused after P52v, 342 remain and 8 are released by the 2.9 reading; 25 refusals are new,
of which 19 are advertisements and house blocks that the cross-issue pass of 18 October had since flagged as quoting
a story in another issue (the A kind: refused on purpose, the flag staying with the 2.8 record), 3 are chapter records
of items now of kind book with a work identity, 3 are serial or work-linked stories (The Dangerous Isles part four,
Everybody's 1927-09; Wit and Humor, Arm Chair Library 1890). The cross-issue pass ran in the same tmux session
(19:00–19:05): 1,362 magazines linked. The site after its refresh: 7,135 magazine issues read, 325,980 records,
**65,633 stories** (66,444 before: the articles, true stories, hints and quizzes that 2.8 had typed as stories are
features now), 288 verified. The refusals' log: data/corpus/p52-2026-10-16/upgrade_2.9.log.

### 2026-10-26, 11:30 KST — level 1 complete on 150 issues: 97.7%; rules 2.10 and site v0.27.0 from its notes

Sujin Kang finished the contents check (level 1) of all 150 sample issues on 25 October (163 saves; the latest per
issue counts). **2,059 contents entries: 2,025 right as made, 1 missing, 8 not a piece; 46 listed pieces missed by the
parser; 2,072 pieces, 2,025 right = 97.7%** (Supplement A asks for 95). By decade: 1890s–1910s 100%, 1920s 97.9, 1930s
98.7, 1940s 96.4, 1950s 94.9, undated 89.6; by genre: romance 93.8, the rest 96–100. The figure is a lower bound: the
46 missed pieces were counted as not right because the page's "assembled right anyway" field was not used (the "does
not list" field took the same number). 23 issues had no entries: 13 without a contents page, 6 with a page the machine
did not read, 4 unanswered; 6 checks incomplete. 100 kind clicks on 2,059 entries (4.9%): feature→story 52 (contents
pages that name no authors), poem↔story 20 (Weird Tales 1927–1932 prints "Verse" under the entry it belongs to),
feature→letters 13 (the rules' letters undone by the signed-letters test of 2.3, and "Galaxy" never matching the
departments list), month and volume lines 5, other 10. Her notes found ~12 sample slots that are not magazine issues:
books (Fu Manchu 1916, Two Western Action Books, Whiz, Horrophobic), partial files (Ilaria 1907, Star Weekly Novel
1953, two Argosy 1891 cover files), a 1990s magazine (Frank Frazetta Fantasy Illustrated), an unread scan (Thrilling
Wonder 1938-10), and bound volumes of several issues (Argosy 1897 ×2, English Illustrated 1899, Short Stories 1891 ×2).

Her answers of 26 October (docs/decisions.md) became **rules 2.10**: an unsigned entry on a contents page that names no
authors is a story; a true story is a story; a record the contents or the departments list typed letters stays letters;
the departments list matches a magazine by its first distinctive word; a contents poem whose text is prose is a story
and a short story whose text is verse a poem (looks_like_verse); a month, a volume line or CONTENTS JUNE is not a piece;
a reader's word on where the contents page is forces its reading (config/toc_page_overrides.json,
scripts/apply_contents_scans.py, toc_folio 1.4); kind **volume** beside book. **Site v0.27.0**: the check page lists the
reading records no entry claimed, to tick as missed-and-right; the kind is shown as letters/department; "this item is
not a magazine issue" buttons write to the non-magazine log (scripts/apply_kinds.py takes ids the candidate table does
not list); the figure counts the sample as it stands; the workbench chooses segments by Shift-click range, by role
chip, by Space, and gives a role to the chosen cards by a number key or the bar at the top (Sujin, 22 October: "one by
one is hard"). 304 tests. Next: patch 0019 applied, 2.10 over the corpus, the ~12 slots marked and redrawn, the
replacements checked, the figure recomputed and frozen.

### 2026-10-26, 10:30–13:00 KST — rules 2.10 over the corpus; a regression found in its refusals; rules 2.11

P52ad (09:35–10:24): the upgrade to 2.10 over every assembled issue — 6,940 of 7,337 installed, 397 refused; the
cross-issue pass after it, 1,362 magazines linked. Against 2.9's refusals: 354 the same, 13 released, **43 new**. The
43 were re-assembled in the session (the layout pages through the data door; the 2.9 rules file against a fresh
candidate; scripts/upgrade_continuity.py preserve_links): 35 are advertisement or house blocks flagged by the
cross-issue pass as quoting a story, and in 2.10 the block is **inside the story that precedes it** (True Detective
Mysteries 1929-02, the International Correspondence Schools coupon at the foot of "Inside Story of George Remus";
Short Stories 1925-06; Galaxy 1954-02; Fantastic Universe 1954-12; Adventure 1921-11). Bisecting 2.10's changes one by
one: the cause is typing — a 'true story' (decision 3) and the unsigned pieces of an unsigned contents page (the 52
clicks) became stories at the contents stage, and the story path keeps a block at its foot that the feature path cuts.
A weakness of the story path, masked until now because those pieces were features. So 2.10's installed issues carry the
same fault wherever a true-story section or an unsigned contents page occurs: **rules 2.11** assembles both as
features and retypes the records story once assembled (an unsigned piece only when the contents page names no authors
at all or the page gives the author; Adventure's unsigned departments stay features). On the eight refused issues
re-assembled with 2.11, seven are accepted; the eighth (Weird Tales 1950-01, a subscription notice inside "Dark
Rosaleen") is the old A kind, the same under 2.9 in the session. 304 tests. Next: 2.11 over the corpus (patch 0020),
then the kinds from the level-1 checks (P52ae). The remaining refusals — 342 old (2.6/2.7), a few dozen flagged
blocks — are reported by backend in the manifest, not fixed.

### 2026-10-26, 12:30 KST — rules 2.11 over the corpus; the kinds from the level-1 checks applied (first pass)

P52af (10:40–12:02): the upgrade to 2.11 over every assembled issue — **6,963 of 7,337 installed, 374 refused**
(against 2.10: one new refusal, 23 released; the regression's issues came through); the cross-issue pass after it,
1,362 magazines linked. P52ae (12:10) applied the first marks of the check page: 2 books and 5 excerpts, 4 sample
slots redrawn. Nine of Sujin's marks did not reach the files: the items were KEEP rows of the candidate table that the
review page does not show, and apply_kinds skipped a KEEP row whatever the log said — fixed (a decided row counts);
and the bulk click of 10:30 on nine Wild West Weekly and Blue and Gray Weekly numbers, meant as BOOK, had been
corrected to "magazine" (her note says BOOK), which took the nine out of the books: corrected in the log by the next
paste from her note. Second pass to follow (P52ag).

### 2026-10-26, 19:30 KST — the kinds applied; 60 items outside the period by rule; the cover (rules 2.12)

P52ae, P52ag and P52ai (12:10–15:00): every mark of the check page and the review page applied — books 633, bound
volumes 5, set aside 367 (excerpt 98, outside the period 118, comic 43, not a text 9, the earlier 99); 60 of the
outside-the-period marks by rule from the archive's metadata (55 horror-film magazines of the 1960s or later that are
undated in the archive — HorrorHound, Gore Gazette, Castle of Frankenstein, Midnight Marquee, Dark Terrors, Monsters
of the Movies … — and 9 items dated before 1896, the corpus's first year: Argosy 1891–94, The Black Cat volume 1,
Pearson's Library, Ally Sloper's, the Police Gazette); the sample's slots redrawn three times (69 replaced in all, 0
dropped); 14 books of the day re-assembled in the book mode. **The corpus is 6,435 magazine issues** (7,440 selected −
367 set aside − 633 books − 5 volumes). Two faults of the day's scripts fixed on the way (apply_kinds: a decided KEEP
row counts, patch 0021; an id outside the selection is skipped, patch 0022). Sujin read 13 of the redrawn slots at
level 1 by 18:10; 8 remain. Her notes: The Black Cat prints its contents on the cover only (no contents page; level 2
is the surer check there); Argosy 1897-10 "lacks both a TOC page and a cover"; "handle the cover; the files that have
no cover and begin with the text need looking at". Rules 2.12: the cover is a record of its own (type other,
department cover; the masthead, the cover lines and the price joined under the magazine's name — until now house_self
front matter); first_scan_kind() classifies an issue's first scan, and scripts/cover_survey.py runs it over the corpus
for the manifest. 305 tests.

### 2026-10-26, 19:30 KST — the cover survey; rules 2.12 over the corpus

P52aj (18:45–19:25): scripts/cover_survey.py over the 6,433 magazine issues — the first scan is a **cover in 5,735
(89%)**, something else (an advertisement, a title page, the inside front cover) in 552, a list of pieces with page
numbers in 80 (covers whose cover lines carry page numbers — Astounding 1935–36, Amazing 1929–32 — their contents
page proper is scan 3–5 and is read as before), **running text in 57** (no cover and no front matter in the file; in
29 the cover is the second scan, a page scanned out of order; in 28 the file is coverless — Wonder Stories 16 of the
57, Amazing 5, Astounding 4), blank in 9. The table is pilot_export/p52_takeover/cover-survey-2026-10-26.md and the
file data/corpus/p52-2026-10-16/cover_survey.json; it goes into the manifest as `first_scan`. Recommendation: the
coverless files stay (the text is complete as far as it goes; Supplement A does not require covers), flagged.
Then the upgrade to 2.12: **6,956 of 7,337 installed, 381 refused** — against 2.11 seven more, all dime-novel numbers
of kind book (Pluck and Luck, Wild West Weekly, Young Rough Riders, Multum in Parvo) whose first record changed shape
with the cover rule; they keep 2.11. Sujin, 18:40: the cover is never read as a contents page; a file without a
contents page goes by the rules.

### 2026-10-27, 11:00 KST — the cover record reaches the site (rules 2.13); the sample frozen

Sujin asked whether the covers were classified: on the site they were not. The published variant (rules_on_model)
takes the rules' records inside the printed page range and the model's old records for the pages outside it — the
cover page among them — so 2.12's cover record stayed in the rules variant and the site showed the model's old
advertisement and house blocks of the cover (24 issues sampled: the cover record on 8, the old blocks on 16). Rules
2.13 keeps the cover's record whatever the range; the upgrade to 2.13 republishes every issue. The last two open slots
of the sample (Voice of Fashion 1897, Captain Billy's Whiz Bang 1921) Sujin kept as magazine issues on 27 October:
**the sample is frozen** (scripts/draw_verification_sample.py --freeze; config/verification_sample.json `frozen`): its
150 slots are final, 69 of them replaced since 15 October; apply_kinds no longer redraws. Level 1: 141 of 150 checked
and complete; 9 to finish (Argosy 1897 ×5, Argosy 1909-02, The Black Cat 1897-04, Voice of Fashion's answer, Ten
Detective Aces 1935-02). Site v0.27.1 shows the freeze on the Verification page.

### 2026-10-28, 11:30 KST — the full run (the rehearsal) and its one failure

P52al ran the whole reuse pipeline on the rules-2.13 corpus (27 October 19:31 – 28 October 00:20). r00: 7,068 issues
exported (269 set-aside issues' export files removed; their data stays). r02: 66,122 stories of 6,906 issues, 447,360,079
tokens (63,041 and 423 million in the 2.7 dry run); k = 7: 10,346,419 cross-issue matches, 538,957 of ten tokens or more,
119,386 clusters; k = 8: 2,474,859, 543,807, 119,339. r03, the planted controls: verbatim recall 1.0 at every k,
near-verbatim 1.0, heavy edit 0.95 / 0.75 / 0.60 at k = 6 / 7 / 8. r04: 17,860,056 passages; embeddings 2,989 s and
neighbours on GPU 3 (the model lane stopped for them and started again); 405,600,328 candidate regions; 9,718,472
alignments at the keep score; K = 5 / 10 / 20: 163,414 / 167,553 / 177,164 cross-issue alignments, about 12,000
clusters of 40 or more columns. r06: review set 20261027_233322, 275 items in 11 strata. r05 stopped: 40,193,683
matched pairs (36.3 million in the dry run), the TF-IDF cosines done in 2,846 s, then the process was killed by the
kernel at the embedding cosine of the pairs — E[a] and E[b] taken whole in float64, 2 x 40 million x 384 x 8 bytes,
246 GB; the dry run's 36 million had just fitted. Fixed: pair_dots, half a million pairs at a time (1.5 GB); the
same numbers (checked against the old formula). r05 and the site's indexes to run again (P52am).

### 2026-10-28, 18:00 KST — r05 again: killed again, at the model; the model fit by L-BFGS-B; the report from the saved pairs

P52am's rerun of r05 (15:10–17:14) got through the step that had failed (the embedding cosines in chunks), drew the two
samples of unmatched pairs (493,284 and 493,084 from 25 cells), built and **saved the pair table** (41,180,051 rows,
pairs_machine.npy, 7.66 GB, complete), wrote the background curves and the unusual pairs — and was killed again, in
the two-part model's machinery check (--model, which the dry run had not run). The pilot's fit (statsmodels
BayesMixedGLM.fit_vb) optimizes by BFGS, which keeps a dense matrix of (2 x parameters)^2: with one random intercept
for each of the 66,122 stories that is 132,000 x 132,000 x 8 bytes, 140 GB, before BFGS's working copies. The tmux
line then printed FULLRUN-DONE although r05 had failed: the exit status of `r05 | tail` was tail's. Fixed: the corpus
fit uses L-BFGS-B (memory linear in the parameters; on 100,000 synthetic pairs with 40,000 story effects it takes 8 s
and 0.2 GB and recovers the planted coefficient 0.8 as 0.76 and the effect sd 0.5 as 0.55) over the effects of the
stories in the subsample only; the summary and the top-pairs file are written before the model, so a failure there
loses nothing else; `--from-pairs` writes the report from the saved pair table without building it again (the
self-test checks that the summary is the same); the run line uses pipefail. The pilot's own fit is unchanged.

### 2026-10-29 — the rehearsal on the website (site v0.27.2)

The Reuse tab opened the pilot's page; the corpus rehearsal of 27–28 October sat one link away at /reuse/corpus, and
there the background table's "by years apart" and "by topic quartile" columns read 0.00 % — the page looked the
survival curves up by integer keys after their JSON round trip had made them strings. Patch 0028: the Reuse tab opens
/reuse/corpus whenever the rehearsal's files are on the server (the pilot stays at /reuse, linked from the label); the
columns read correctly; the page adds the share by authorship, the share of pairs with a six-word match by decade of
the later story (raw, before any condition, with that said under it), the sampler check, the most unusual pairs (exact
and near-verbatim) with links to the stories, the topic-measure correlation, and the two-part model's machinery check of
28 October in a folded section labelled as such. Test tests/test_corpus_reuse_overview.py. The label names the snapshot
(2026-10-27 19:40). The duplicate-item section still reads "not computed": the 16 October check sat in the 2.7 dry-run
folder that was moved aside; P52aq runs scripts/duplicate_items.py on the 2.13 snapshot (the D-5 material).

### 2026-10-29 — the explorer's reuse figures from the corpus rehearsal (site v0.28.0)

Until now the explorer (Overview, Authors, Magazines, Stories, Pairs, the explorer's cluster pages) drew its reuse
figures from the pilot's files under data/reuse/ — 423 shared passages, 2,681 pairs, the ten pilot issues — while the
corpus counts beside them were the whole corpus. Patch 0029: the explorer reads the rehearsal's files
(data/reuse/corpus_dryrun/: the matches of ten tokens or more at every seed, the same-issue matches, the near-verbatim
alignments of 40 columns or more, the region overlap, the background summary) whenever they are on the server, the
pilot's otherwise (or when PULP_REUSE_SOURCE=pilot). The Overview says which source its figures come from; its section 2
(pairs with shared text by decade of the later story) is drawn from the rehearsal's background summary — raw shares,
labelled as such — and the genre-by-genre grid is not drawn for the corpus (genre is not among the protocol's strata);
the pair tiles and section 7 link to the corpus pages; the Pairs page explains where the corpus's pairs are (the
rehearsal keeps its 41 million rows as arrays, not in the explorer's database). The authors' and magazines' shared-passage
columns and links, and the explorer's cluster pages, are the rehearsal's. The database rebuilds at the next refresh
cycle (its sources changed). Tests: tests/test_explorer_reuse_source.py. Nothing of the pilot's is removed: its files,
its pages and its annotations stay as they were; the switch is a setting.

### 2026-10-29 — nine issues of 1891–1895 return to the corpus (P52ap)

The corpus window is 1890–1955 (main.tex §2). Nine fiction-magazine items dated 1891–1895 that had been set aside on
26 October return as magazine issues (Argosy 1891 ×4, 1892, 1894 ×2; The Black Cat vol. 1 no. 1, 1895; Pearson's
Library 1895); Ally Sloper's Half Holiday 1895 is set aside as a comic paper; the National Police Gazette 1891–92 and
early_pulp_fantasy_1893 wait for a person's look. The sample (frozen 27 October) is unchanged. The site's year strip
and sitemark read 1890–1955. The counts after the apply are the paste's output, to be written here with the manifest.

### 2026-11-04 — a People page (site v0.29.0)

Dennis Yi Tenen, replying to the progress report of 2 November, asked for "a brief 'people' page listing us as co-PIs
along with other team members participating". Patch 0030: /people, public before the passcode and in the Explore row,
reads config/people.json on every request — the three co-principal investigators in the order Tenen, Kim, Kang (set
by Sujin Kang on 4 November: the study was proposed and first designed by Tenen, Kim and Kang joined), each with
the lines they asked to be listed under, a one-line role on the project and links. Other participants are not yet
listed; a group is added to the file when they are. A line on the page is changed by editing the file. Tests:
tests/test_people_page.py.

### 2026-11-04 — the issues the archive holds twice: the plan (D-5; scripts/resolve_duplicates.py)

The duplicate check of 29 October (scripts/duplicate_items.py over the rehearsal's pair table) had joined 384 issue
pairs by same-text stories. Read again on 4 November with the two items' kinds, magazine names and dates, the pairs
are: **324 the same issue under two identifiers** (the magazine's name spelt two ways — Galaxy / "Galaxy Magazine
(May", Astounding / Astounding Stories, Authentic Science Fiction / … Monthly — the date given two ways, or the same
entry twice: 262 groups, 302 items to set aside, one scan kept per issue), **25 British, Canadian or Australian
editions** of an issue in the corpus (23 items set aside under the original), **5 fragments** of one or two stories cut
out of a fuller issue (set aside as excerpts), **10 pairs with the same contents under two dates** that cannot both be
right (a reader decides), **5 reprints** between issues of different dates (left to the reuse stage, which
consolidates reprints under the earliest witness), and **15 pairs that involve a book or an item already set aside**.
Patch 0032: scripts/resolve_duplicates.py sorts the pairs and, with --apply, adds the decisions to
config/corpus_set_aside.json (classes "duplicate scan of an issue in the corpus", "another edition of an issue in the
corpus", "excerpt of a magazine"; each entry names the issue it stands for), so that corpus_lib.set_aside() keeps every
stage, the explorer and the datasheet off them; the approved list is untouched. Which scan is kept: the one in the
frozen verification sample, then the one with records a person verified or modified, more stories, more pages, a full
date, a cover; an item of the sample is never set aside by the script. The explorer now watches the set-aside and
kinds files (site v0.29.2). The plan is written first (this entry); the apply follows the reader's ten decisions.

### 2026-11-04 — the issues the archive holds twice: applied (D-5)

The ten pairs with the same contents under two dates were decided from the scans on the site — the running heads,
covers and the archive's volume numbers: IF March 1953 is one issue under three identifiers (v02n01 kept; the item
the archive labels "v02n02 May 1953" is the March scan); Weird Tales August–September 1936 (one combined issue; the
v28n02 scan kept); the two "Amazing Stories 1950-1954" items are the August–September 1953 issue (v27n06 kept);
Frontier Stories Spring 1945 (the cover; the "Summer 1947" label is wrong); I Confess whole no. 25 (v09n01, January
1923; in the verification sample, kept); Adventure May 1949 (the spine; the "May 1945" label is wrong); Jungle Stories
Winter 1948–49 (v04n05); Wonder Stories October 1933 (the running head; the "1933 03 fixed" scan is the same issue).
scripts/resolve_duplicates.py --apply then added the entries to config/corpus_set_aside.json: the duplicate scans,
the editions and the fragments, each naming the issue it stands for (`duplicate_of`); nothing was removed from the
data. The counts are in the datasheet by class; the explorer was rebuilt. The set-aside list is now the record of
every item that is not in the corpus and why.

### 2026-11-04 — the Overview counts the magazine issues (site v0.29.3)

After the duplicates were set aside the Overview's first tile read 6,729 "complete issues": every assembled item that
is not set aside, the 633 books among them. Patch 0033: the explorer's issues table carries the item's kind
(config/corpus_kinds.json), the Overview and the landing page count the magazine issues — the corpus of the protocol —
and the books in a tile of their own ("kept as match partners"); the records, stories, words and authors of the
Overview are those of the magazine issues. The schema version is part of the database signature, so the database
rebuilds. Tests: tests/test_explorer_kind_column.py.

### 2026-11-04 — rules 2.14, step 2a: paratext boxes, serial notices, the by-line guard

The diagnosis of the rehearsal's matches (scripts/diagnose_story_text.py, pilot_export/story_text_diagnosis.md) read
again without the items set aside by D-5: 469,379 cross-issue matches of ten tokens or more, of which 100,726 are
standing blocks (the same 20+ tokens in 5+ stories of 2+ issues: the postal statement of ownership in 259 stories,
advertisements in prose in 1,950, Adventure's Camp-Fire paragraph 2,281 times), 58,439 sit at the foot of a record
and 30,993 at the head — in the random sample almost all advertising, masthead and publishers' address lines that
the assembly had given to a story. Recaps of 50 tokens or more: 167. So the matter in story records that is not
story is, overwhelmingly, paratext in plain text boxes, and rules 2.14 are written against that (docs/corpus-1.0-and-
stage-2-design.md §3). Step 2a, patch 0038: **R-B** — a text box that is the statement of ownership, the masthead, a
publisher's address line or a prose advertisement (two cues, or one cue in a short box) is its own house or ad
record before any piece claims it (ad_class house_masthead or trade; `paratext` names the family); **R-C** — a notice
about the serial ("This story began in the All-Story Weekly for …") is a note, never the blurb or the text; **R-D** —
editorial signatures and price strings are not authors (the Editor, THE EDITORS, THE $4.00 YEAR, Mail 30c, I, page);
house pseudonyms (An Old Scout, A Trainer) stay. The rules module stamps 2.14. scripts/compare_assembly.py assembles
issues in memory with the rules in the code and sets them against the candidates on disk, writing nothing: the
regression over the 10 pilot issues and the 30 double-read sample issues follows this entry. Steps 2b (the
recurring-box evidence) and 2c (R-A) come next; the corpus is not re-assembled until 2d has been read.

### 2026-11-04 — rules 2.14, step 2a: the regression over 40 issues (patches 0039–0040)

scripts/compare_assembly.py assembles each issue twice in memory, with the 2.14 rules on and off, and sets the two
against each other (the first comparison, against the candidates on disk, had counted every change since the pilot
issues' candidates of rules 2.3). Over the 10 pilot issues and the 30 double-read sample issues: story records 347
before and 347 after — none lost, none created; 2,439 words left the story records; 270 paratext records split out
(221 advertisements, 36 masthead and copyright lines, 13 statements of ownership); 32 story texts changed, every one by
a split or by a serial notice turned into a note ("This story began in THE SCRAP BOOK—Second Section—for August,
1908", four in The Cavalier 1908-10, four in All-Story Weekly 1919-12-20, four in Argosy 1905-08). Four of the 221
advertisement splits were story prose — a sports story's paragraph about a salary of $800, a letter inside Eneas
Africanus, a prospector's claim in Adventure, an editorial paragraph in The Tatler — so patch 0040 adds a narrative
guard to the advertisement family: a box in the third person past is not advertising without a strong selling cue (a
coupon, a department address, "send no money", a price per year or bottle). The regression runs a third time after
this entry; the corpus is not re-assembled until it reads clean.

### 2026-11-04 — rules 2.14, step 2a read clean; step 2b, the recurring-box evidence

The third regression (patch 0040 applied; the 10 pilot and the 30 double-read issues, the 2.14 rules on against off
in memory): story records 347 → 347; 1,868 words left the story records; 256 paratext records split out (207
advertisements, 36 masthead and copyright lines, 13 statements of ownership); 30 story texts changed, every one by
a split or a serial notice turned into a note; the four story paragraphs the advertisement family had taken are back.
Step 2a is done. Step 2b, patch 0041: scripts/box_recurrence.py reads every box a record owns from the layout, cuts
it into 8-word shingles, and hashes, sorts and counts them over the whole corpus (the array engine of the reuse
stage, on boxes instead of stories); a box of 15 tokens or more whose shingles recur in three or more issues at a
share of 0.6 or more is written to data/corpus/p52-2026-10-16/box_recurrence.json with its share, its reach and up
to eight partner records (issue, record, type, author, work title). The file is assembly evidence for the
recurring-box rule (R-A, step 2c), like config/toc_page_overrides.json: no pairs of stories, no dates, no topics; it
is deposited with corpus 1.0. The run follows this entry.

### 2026-11-05 — rules 2.14, step 2b: the recurrence run and its reading (patches 0041, 0045)

The run of scripts/box_recurrence.py (4 November, evening): 7,347 assembled issues, 17,255,730 boxes, 442,883,323
shingles (382,086,033 distinct), 198 seconds; 906,892 boxes of 15+ tokens recur at a share of 0.6+ in three or more
issues — by the record that owns them: story 458,333, advertisement 333,383, feature 52,789, house 32,421, letters
14,750, table of contents 12,444, other 1,936, poem 836. Half of the recurring boxes sit inside story records, which is
the contamination R-A is for; but the run counted the set-aside duplicate scans among the issues, so part of the
evidence is a text seen twice in the same issue's two scans, and the rule must not act on that. Before R-A is written,
patch 0045 adds scripts/box_recurrence_read.py, the reading: for every story record of the magazine issues (set-aside
items and books left out) it takes the boxes in reading order, counts their tokens, and reports the record's recurring
share and remainder, where the recurring boxes sit (a run at the head, at the tail, both, the whole record, or an
interior box; on a page shared with the record's own prose or alone), what their partners are (advertisement and
house records elsewhere, other stories, the same author or work — a series' own formula), their reach and size; then
the counts the guards need — how many records the proposed guard (recurring share under 50 %, 200+ tokens remaining)
would act on, how many it would only flag, how the count moves with the reach and share thresholds, how much evidence
rests on set-aside partners alone — the magazines in which the recurring story boxes concentrate, and examples to
read by hand. Written to pilot_export/box-recurrence-read-<date>/ (report.md, records.json); nothing in data/ is
touched. The thresholds of R-A are set from this reading, not before it.

### 2026-11-05 — rules 2.14, step 2b read; step 2c, the recurring-box rule R-A (patch 0046)

The reading (scripts/box_recurrence_read.py, 25 seconds over 6,099 magazine issues): 58,781 story records, 9,986 with a
recurring box (17.0 %); 6,311 of them recur by less than a tenth of their words. The boxes are advertisements (insurance,
patent medicines, correspondence schools), house notices ("WHEN you have read this issue … let us know") and
departments' standing matter. Three findings changed the design: (1) 9,008 of the 9,986 records have their recurring
boxes inside the box sequence, not at the head or tail — a story continued at the back runs through the
advertisement pages — so the position test of the design of 4 November would have left 785 of 7,499 records to act on;
it is dropped. (2) The 2,378 records recurring by half or more are reprints (Astounding's British editions, the Avon
readers, Famous Fantastic Mysteries, Fantastic Novels lead the magazine table; Lovecraft's "The Temple", Merritt,
Coblentz, del Rey among the examples): the study's object, which the record guard (half or more, or fewer than 200
words remaining → flag, no split) already leaves whole. (3) "Same author" among the partners is no protection on its
own: a regular author's stories carry the same advertisement issue after issue (Fox B. Holden in IF); the same work
title is (a reprint, a serial's recap), and so is every partner being a story by the same author. Boxes shared only
with other stories and without a selling cue (Kipling's "over the hills and far away" quoted in three stories) are
commonplaces, flagged and kept. The guard's thresholds move the count little (reach ≥ 4 other issues: 6,228 records;
share guard 0.25: 7,078; remainder 500: 7,166) and stay. 247 records rest on evidence from set-aside duplicate scans
alone, so the count is redone without them. Patch 0046: s08_assemble_rules.recurring_boxes (R-A as above, reading
box_recurrence/<issue>.json; new records carry paratext "recurring box", split_from and the evidence), box_recurrence.py
leaves the set-aside items out and writes the per-issue files (--split-only for an existing count), compare_assembly.py
lists the R-A splits with reach and partners, the flag-only records, and takes --random N issues; the design
(docs/corpus-1.0-and-stage-2-design.md §3.2, §10a) records the revision. Next: the recount, the regression over the 40
issues and 50 random ones, every changed record read.

### 2026-11-05 — rules 2.14, step 2d: the recount and the first regression of R-A (patch 0047)

The recount without the set-aside items (15:19; 607 set-aside items left out, 6,740 issues, 16,350,404 boxes, 419 M
shingles, 177 s): 619,159 recurring boxes, of them 216,672 in story records — against 458,333 when the duplicate scans
were counted: the duplicates had doubled the evidence for the story records. The count of 4 November is kept as
box_recurrence_2026-11-04.json; the per-issue files are in box_recurrence/. The first regression of R-A (patch 0046;
the 10 pilot, the 30 double-read and 50 random magazine issues, the 2.14 rules on against off in memory): story records
809 → 808, story words 5,464,369 → 5,440,460, 904 paratext records split out (advertisement 554, recurring box 248,
masthead 76, ownership statement 26), 121 story records changed, 64 flagged. Read record by record: the 248 recurring
boxes are advertisements (Blue Star blades, Anacin, Joan the Wad, correspondence schools), house notices and legal
matter — with two faults. (1) Two reprinted stories lost their pages: "Pygmalion's Spectacles" (Fantastic Story 1955,
6,061 → 3,530 words) and "In Amundsen's Tent" (Weird Tales 1928-01, 7,168 → 5,260): their text is found in two other
issues whose assembly had given it to a feature or an advertisement record, so the same-work test did not see the
reprint. Patch 0047: narrative prose (R-B's test) is split only when found in six or more other issues; below that it
is flagged `reprint?` and kept. The Psychiana advertisement, narrative in the first person and found in 46 issues
(Sweetheart Stories 1942-08, 345 words), is still split. (2) The owners' paragraph of a statement of ownership that
R-B's two-cue test missed ("2. That the owners are: Street & Smith Publications, Inc. …", found in 287 issues) came out
as a trade advertisement; a split recurring box that matches the ownership or masthead regex once is now named by
that family and classified house_masthead. The one story record that disappeared (Worlds Beyond 1951-02, "Farmer in the
Sky / Robert A. Heinlein; Scribner's, $2.50") is a book review in a review column whose by-line R-D rejects; it joins
the column — correct. The regression runs again after this entry.

### 2026-11-05 — rules 2.14, step 2d: the second regression of R-A (patch 0048)

The second regression (patch 0047; the same 90 issues): story words 5,464,369 → 5,444,216 (20,153 left the story
records, against 23,909 before), 874 paratext records split out, 121 story records changed, 75 flagged. The prose test
saved most of the reprints' pages but not their dialogue and diary entries: "In Amundsen's Tent" still lost 1,094 words
('"A coward?" said Sutherland …'; '6th.—Made 25 mi. today …'), "Pygmalion's Spectacles" 241; of the 58 boxes split with a
reach below six, about 25 were story text (dialogue of a reprinted story, a quoted verse, a story's own paragraph with
story-only partners) and the rest advertisements and house notices of three to five issues. Patch 0048 treats a reach
below six as weak evidence: (a) a reprint is recognised record by record — three or more of the record's weakly
recurring boxes sharing a partner issue mean that issue reprints the story, and every box shared with it is kept,
whatever its grammar; (b) narrative prose is kept; (c) a box without a selling cue is kept and flagged `weakly
recurring`; only a weakly recurring box with a selling cue is split. Boxes found in six or more other issues are judged
as before. The regression runs a third time after this entry; the corpus is not re-assembled until it reads clean.

### 2026-11-05 — rules 2.14, step 2d read clean; step 2e, the upgrade over the corpus (patch 0049)

The third regression (patch 0048; the same 90 issues): story words 5,464,369 → 5,447,276 (17,093 left the story
records), 819 paratext records split out, 115 story records changed, 124 flagged by R-A without a split (same work or
author 44, reprinted 35, weakly recurring 21, prose 13, commonplace 9, mostly recurring 2). The reprints keep their
text: "Pygmalion's Spectacles" 6,061 → 6,055 (its copyright line), "In Amundsen's Tent" 7,168 → 7,123 (two
advertisement boxes), "The Moon Pool" unchanged; "Marry In Haste" (Sweetheart Stories 1942-08) is recognised as a
reprint of a 1919 All-Story serial, 260 boxes kept, and the Psychiana advertisement found in 46 issues (345 words) still
leaves it. One box with a reach below six is split (a gun catalogue's price line); the 162 split with a reach of six or
more are advertisements, house notices and departments' standing matter (Adventure's "Ask Adventure" list of experts
among them), read one by one. One side effect to record: a story sharing its advertisement pages with two sister
magazines of the same publisher (Double Action Western 1955-03, "Hard Breed", with Famous Western and Science Fiction
Quarterly of 1955) is flagged as "reprinted" in them; its widely found advertisements (1,758 words) are split all the
same, and eight weakly recurring boxes stay, flagged. Step 2d is done; over the corpus the rule should take about
1.1 M words of advertising and notices out of the story text. Patch 0049 prepares step 2e: scripts/upgrade_continuity.py
leaves the set-aside items alone (they keep their assembly; named explicitly they are still upgraded) and copies
config/toc_page_overrides.json into the staged config — the assembler reads the file under the staged ROOT and caches
the first reading for the worker's life, so a reader's word on the contents page had not been reaching the bulk
upgrades since rules 2.10; the 2.14 upgrade applies it. The run (P52bq): a snapshot of data/assembly_v2,
data/annotations, data/assembly_archive and config to /mnt/sda/pulp/snapshots, then the upgrade to 2.14 over every
active assembled issue (8 workers), the cross-issue pass, the explorer rebuild. The refusals are compared with 2.13's 381
afterwards; the paratext splits reach the refused items as a post-process (decision §3.4 (ii)), step 2f.

### 2026-11-05, 18:50–19:40 KST — rules 2.14 over the corpus (P52bq); step 2f prepared (patch 0050)

P52bq: the snapshot (data/assembly_v2, data/annotations, data/assembly_archive, config → /mnt/sda/pulp/snapshots/
corpus-before-2.14-2026-11-05.tar.zst, 3.9 GB), then the upgrade to rules 2.14 over every active assembled issue —
**6,301 installed, 429 refused** (the set-aside items left alone for the first time), then the cross-issue pass and the
explorer rebuild (done 19:39). Of the 6,734 active issues: 6,301 at 2.14; 69 at 2.13 (refused by 2.14, accepted by
2.13: new refusals); 360 at 2.5–2.11 (refused before too; 2.13 had 381, so 21 of the old refusals came through); 4 not
assembled. Every refusal reads "cannot safely retain cross-issue metadata for <record>": a record linked across issues
whose identity the new candidate did not preserve — the new 69 are pieces that lost a paratext box and so changed shape
(Adventure 79, Amazing Stories 36, Wonder Stories 19, Short Stories 15 by magazine among all 429). The list is
pilot_export/upgrade-2.14-2026-11-05/refusals.json. Step 2f, decision §3.4 (ii): scripts/paratext_postprocess.py (patch
0050) assembles the 2.14 candidate of each refused active issue in memory, takes out of the installed pieces the boxes
the candidate gives to a paratext record (an advertisement, a masthead, an ownership statement, a recurring box),
rebuilds their text from the remaining boxes (exactly as s08 builds it when the assembly is recent; by removing the
paragraphs when it is older), and adds the paratext records at the end of the file with the candidate's family, class
and evidence and `split_from`. Record identities and links do not change; every box stays owned once (checked); the
rules file is written and the live file republished, or — where a correction log holds the live file — changed in
place, leaving alone any box or record a correction names; each file is copied first to data/corpus/paratext-<date>/.
The documents carry `paratext_postprocess`; their backend is unchanged. The plan runs first (nothing written), then
the application, then the explorer rebuild.

### 2026-11-11 — the state read again; the site refresh restarted; step 2f: a lock taken twice stopped the first application (patch 0051)

The server, read on 11 November 15:38 KST (PASTE P52bw, read only): no reboot since 15 October; git at 03ac329; the
site running; tmux `siterefresh` gone and the refresh log's last line at 8 November 16:55 (no error in the log, no
STOP_SITE file: the cause is not known); the plan of step 2f finished on 5 November 22:29 (429 issues read, 2 held by
hand corrections, 0 errors: 916 pieces changed, 2,740 paratext boxes out, 143,286 words out, 2,084 records added) and
never copied; the four cards free of this project's work; /mnt/sda 1.2 TB free. The refresh loop was started again at
15:52 (P52bx). Its first build counts 358,675 records, 66,688 stories, 17,993 authors, 348 verified, against 375,824,
70,508, 18,291 and 350 on 8 November: the status file now carries `set_aside: 706`, so the old loop, started before the
code of 4–5 November, had kept the set-aside items in the count; nothing was removed from the data.

The plan read: by backend, 2.6 305 issues (71,755 words out), 2.13 69 (32,567), 2.10 15 (25,558), 2.8 18, 2.5 9, 2.11
7, 2.9 5, 2.7 1; 81 issues unchanged; 908 pieces rebuilt exactly, 8 by paragraph (6 issues of 2.9 and 2.11); the most
words leave True Detective Mysteries 1927–1930 and Adventure 1925-03. Because the plan holds counts and no text, the
application was begun on 16 chosen issues (the largest, the largest boxes, the by-paragraph ones, the two held, two
plain ones), to be read record by record before the rest.

That application (17:13, P52bv-1) wrote the first issue and stopped: process_issue held the issue's write lock and
called s13_publish.publish_issue, which takes the same lock on a second file handle and waits for itself for ever
(the selftest runs outside the real root and never reached the publisher). The rules file of True Detective Mysteries
1929-12 was written whole (149 → 200 records, identities kept, 4,412 words out of 11 stories and a feature; the 51 new
records read: 49 advertisements, 2 house notices, no story text among them) and its copy is in
data/corpus/paratext-2026-11-11/; the live file was not republished; the site refresh, reaching the same issue,
waited behind the same lock from 17:12. The waiting process was ended by hand; the refresh then publishes the issue
itself. Patch 0051: the post-process calls the publisher's locked body (`_publish_issue_locked`) inside the lock it
already holds; a test runs process_issue with a stand-in publisher whose `publish_issue` fails if it is called.

### 2026-11-11 (evening) — step 2f tried on 16 issues and read; two items leave the corpus; the audit before the rest (patch 0052)

The trial (P52bv-1c, 18:50, after patch 0051): 16 chosen issues post-processed in 42 seconds; the first had been
written at 17:13. Checked on all 16: every record identity kept; the words of each issue the same before and after
(the text moves to new records, nothing is dropped); every new record in the live file; the two issues held by hand
corrections changed in place; the four rebuilt by paragraph in order. 193 new records, about 18,100 words.

Read record by record: all 50 R-A records split from stories (a box found in 6 to 470 other issues) are advertisements
or house matter — among them an advertisement written as dialogue ("How did you ever do it?" her husband asked), which
the count finds in seven issues. Of the R-B records split from stories (typographic cues, no count), every one of 40
words or more was read, and all 21 of True Detective Mysteries 1929-12: right in the fiction and true-story magazines
(10 Story Western, True Story, True Detective Mysteries, Wild West Weekly, Pluck and Luck, Amazing Stories, Fantastic
Adventures); wrong in three items — Ken, May 1938, a news magazine (936, 416, 174, 103 and 45 words of news briefs
and articles with dollar figures read as advertisements); the Deep Red Horror Handbook (the entries of a
bibliography, with publishers' addresses, read as mastheads); The Lovecraft Collector's Library, 1955 (one entry of a
checklist) — and one reply of Ask Adventure inside a story record of Adventure, 1 January 1930 (not story text, not
an advertisement either). In two departments (Other Worlds, July 1950; Amazing Stories, February 1943) readers'
notices were split as advertisements. The cues of R-B misfire on non-fiction prose that names prices, addresses and
publishers; the same rules have been on 6,301 issues since 5 November.

Decisions (Sujin Kang, 11 November): the Deep Red Horror Handbook, kept as a book on 21 October, is outside the
period (a film handbook of the late 1980s; the five Deep Red issues were set aside for that reason on 21 October);
Ken, May 1938, the one issue of a news magazine in the selection, is set aside as not a fiction magazine; the
remaining 413 issues of step 2f wait for an audit of the paratext records over the whole corpus.

Patch 0052. scripts/apply_kinds.py takes the reason `not_fiction` ("not a fiction magazine") and removes from
config/corpus_kinds.json an item that is set aside for a reason (the site's buttons do not offer the new reason yet;
the decision is written to the click log by the paste). scripts/paratext_audit.py (read-only) counts every paratext
record of the active issues by kind, rule, family and length; an R-B record is confirmed when one of its boxes is in
the issue's recurrence evidence (the same text in three or more issues) and unconfirmed otherwise; the unconfirmed
records of 40 words or more are listed with their text — the longest of each magazine and a seeded sample of 300 — and
summed by magazine, so that a title where the cues misfire stands out by its unconfirmed words per issue. Unconfirmed
does not mean wrong: an advertisement printed in one issue only is unconfirmed and right; the list is what a reader
judges. From its result: whether R-B needs a narrower test (rules 2.15), which titles are not fiction magazines, and
then the remaining 413 issues, the cross-issue pass and the explorer rebuild.

### 2026-11-12 — the paratext records audited; rules 2.15: R-B's second test (patch 0053)

The audit (scripts/paratext_audit.py, 12 November 03:01, 8 seconds; pilot_export/paratext-audit-2026-11-12/): 6,732
active issues (708 set aside), 54,789 paratext records. R-A: 9,270 records, 668,813 words. R-B confirmed by the
recurrence evidence (a box of the record stands in three or more issues): 29,153 records, 1,952,932 words. R-B
unconfirmed: 16,366 records, 836,629 words — advertisements 12,093 (753,257 words), mastheads 4,051, ownership
statements 222; 8,157 of them of 40 words or more (668,627 words). The seeded sample of 300 of those, read from the
text (sample_reading_2026-11-12.json; full texts in sample_full_text_2026-11-12.json): 250 advertisements or house
matter; 17 story prose (5.7 %, 95 % interval 3.6–8.9 %; mean 85 words) — dialogue or narration that names a sum of
money, a letter, a telegram or a shop sign inside a story, "or yore money back" in a character's mouth, two newsroom
scenes read as ownership statements for "managing editor", one "stamped envelope" read as a masthead; 29 text of a
department, a letter or an article (9.7 %) — replies of Ask Adventure, fanzine reviews, science fillers with dollar
figures; 4 unclear. Carried to the corpus: about 460 story passages (290–725; some 39,000 words) and about 790
department or article passages stand as advertisement records. They are spread over the main titles (Adventure,
Argosy, The Popular Magazine, Popular Detective, Astounding), not confined to magazines that are not fiction
magazines; the titles with the most unconfirmed words per issue are hobby, health and general magazines (Air Trails,
Physical Culture, Pictorial Review, Boys' Life, Science and Invention, The American Magazine) — a list for the kind
decisions, not a cause.

Decision (Sujin Kang, 12 November): R-B is narrowed before the remaining 413 issues of step 2f are touched.

Rules 2.15 (pipeline/s08_assemble_rules.py). A box that R-B's cues read as paratext is split as before when the
recurrence evidence confirms it (recurrence_confirms: three or more issues, partners not all stories). Otherwise it
must pass a second test (paratext_stands): an ownership statement needs two of its cues; a masthead a strong cue
(second-class entry, subscription price, copyright, "published monthly by", "printed in") with little narrative, or a
publisher's address in a short box; an advertisement two pieces of selling apparatus (a coupon, a department address,
"send no money", "write today", a free booklet, C.O.D., a trial offer, NAME…… blanks, …), or one with a narrative
score under 10 per hundred words, or none with a score under 6 and display type or copy addressed to "you". The
narrative score counts said-verbs three times, the third person and the past tense up to six each, quotation marks
two. A box that fails stays in the piece that claims it, and the piece carries "R-B withheld: n box(es) on p.… read
as … by their cues, not found in other issues and narrative in form: left in the piece (rules 2.15)". R-A's selling
test for weakly recurring boxes and for boxes whose partners are all stories (sells) uses the same second test. On
the full texts of the 300 labelled records: 232 of 250 advertisements still taken (93 %; 18,949 of 20,332 words), 15
of 17 story passages left in place, 21 of 29 department or article passages left in place. These figures are
in-sample (the test was written from these records); the regression and a fresh sample give the held-out ones. The
direction of the remaining error is chosen: a box left in place is text no other issue carries, so it cannot make a
reuse match, while a story passage taken out can lose one.

Tools. scripts/compare_assembly.py --against 2.14 assembles each issue twice in memory (rules 2.15 off and on) and
lists every paratext record of 2.14 that 2.15 leaves in its piece, with its text and the piece that holds it.
scripts/paratext_audit.py takes --min-words/--max-words (to sample the records under 40 words, not yet read) and
--text-chars. Not yet done: the regression read; the upgrade to 2.15 through the continuity guard; the 16 issues
post-processed on 11 November restored from data/corpus/paratext-2026-11-11/ and post-processed again with the rest.

### 2026-11-12 (evening) — rules 2.15, the first regression read; the ownership and masthead tests corrected (patch 0054)

The Stage 1 submission is on record since today: CHR-2026-0073, submitted by Prof. Tenen on 5 October 2026, "Awaiting
Reviewer Assignment" on 12 November (Stage 1 Latex/CHR-2026-0073_Proof_hi.pdf).

The regression (scripts/compare_assembly.py --against 2.14; the 10 pilot issues, the 30 double-read issues and 200
random magazine issues, seed 20261112; in memory; pilot_export/compare-2.15-2026-11-12/): 2,370 stories before and
after; story words 15,815,313 → 15,818,282; 2,150 paratext records under 2.14, of which 2.15 leaves 133 in their
piece (8,972 words; 87 advertisements, 32 mastheads, 14 ownership statements; 80 of 40 words or more); 36 story
records changed. Where the 133 went: a story 51, a feature 32, a letters record 10, an advertisement record next to
them 35, a house record 4.

All 133 were read. Right to leave in place (text of the piece): a letter of a story told in letters ("how much will I
take to resign straight out … I will accept $3,000", Blue Book, July 1919), an article on Navy pay (Adventure, July
1926), replies of Ask Adventure, science and railroad fillers with dollar figures, dialogue ("we'll need every cent
… on our capital stock", Short Stories, December 1923), a reader's letter enclosing gold for a subscription (The
Popular Magazine), the pen-friends' column of Amazing Stories. Wrong to leave in place, two classes that were the
test's own fault: (a) the ownership statement, which the layout sets in several boxes — its heading, "Before me, a
Notary Public …", "3. That the known bondholders …", "Sworn to and subscribed before me this 16th day of September" —
each carrying one cue where the test asked for two (14 boxes, among them whole statements of 211 and 427 words); (b)
short masthead lines — the copyright line under a story's title ('"The Book of the Tiger," copyright, 1926, by Harold
Lamb'), "Series began in the November, 1908, Railroad Man's Magazine. Single copies, 10 cents.", "Enclose a stamped,
self-addressed envelope …" — judged narrative because the score was taken per hundred words (one pair of quotation
marks in ten words). And a third class that stays: advertisements with no selling apparatus and no display type — a
land company's "Do You Know that Growers of Figs …", a tailor's "We deal directly with you", a travel page, a stamp
dealer's price list — about twelve of the 133.

Patch 0054. An ownership statement stands on any legal cue (statement of ownership, the Acts, notary, duly sworn,
deposes and says, bondholders, sworn to and subscribed, circulation figures), and "managing editor are" alone only
without narrative. A masthead box of 40 words or fewer is judged by its raw narrative score; a longer one needs two
cues or a publisher's address; "a stamped envelope" stands only as a request to the reader (enclose, send). Applied to
the 98 single-box records of the regression: 8 of 8 ownership boxes and 27 of 29 mastheads are taken again, 60 of 61
advertisements stay in their piece. On the 300 labelled records: 233 of 250 advertisements taken, 15 of 17 story
passages and 18 of 29 department or article passages left in place. The regression is run again with the same seed
before anything is installed.


### 2026-11-13 — rules 2.15, the checks before the install read (P52ca, 13:15–13:35 KST); the install (patch 0056, P52cc)

The checks (pilot_export/upgrade-2.15-2026-11-12/; the corpus only read). The plan: 6,728 active assembled issues
selected (708 set aside, 4 not assembled) — 6,301 at 2.14, 413 held at older rules, 14 of the step-2f trial. The guard
run for real in a separate root on 698 issues: of 600 drawn from the 6,301 installed at 2.14, 599 install at 2.15 and
1 is refused; all 84 drawn from the 413 held stay refused; the 14 trial issues, restored first, are refused — every
refusal "cannot safely retain cross-issue metadata". So the install should leave about 6,290 issues at 2.15 and about
440 held, which the post-process reaches. The held-out comparison (scripts/heldout_paratext.py; 150 magazine issues,
seed 20261113, outside the 605 issues the rules were written or corrected from): story words 10,189,759 → 10,191,559;
paratext records 1,359 → 1,287; 82 boxes (4,807 words) that 2.14 split and 2.15 leaves in place. All 82 read: 51 are
text of the piece or of the page (2,803 words back in stories, features and letters — an article on the national
wealth in The American Magazine, July 1932; replies of Ask Adventure on yachts, passports and Foreign Legion pay; a
story's sums in Argosy, June 1908; a ransom note and a reward in True Detective Mysteries; the readers' Trading Post
of Battle Stories; a telephone scene with "the managing editor"; 797 words of trade notes and notices that land in
advertisement or house records anyway); 31 are advertisements, of which 17 land in an advertisement or house record
all the same and 14 (569 words) stay inside a story or feature — short copy without apparatus (a Zippo price line, a
Gillette paragraph, "FREE—Write for …", a publisher's book offer of 1907). Held-out, then: for each word of
advertising left in a piece, about five words of the piece's own text are returned to it; the direction of the
remaining error is the chosen one (text no other issue carries cannot make a reuse match). Not a regression of 2.15
and left for later: both versions keep some coupon fragments inside stories ("Name ..... Address .....", a
department address line) where the layout cut a coupon into boxes of a few words.

Decision (Sujin Kang, 13 November): rules 2.15 are installed. P52cc, in one tmux session (up215): a snapshot
(/mnt/sda/pulp/snapshots/corpus-before-2.15-2026-11-13.tar.zst); the 14 active issues of the step-2f trial restored
(paratext_postprocess.py --restore); the upgrade through the continuity guard (8 workers); the refusals reported by
magazine, decade and reason (upgrade_report.py); the post-process applied to every active issue not at 2.15
(pilot_export/upgrade-2.15-2026-11-13/); the cross-issue pass; the explorer rebuild.

### 2026-11-14 — rules 2.15 installed (13 November, P52cc): the result, the held issues, the audit

The install (pilot_export/upgrade-2.15-2026-11-13/; 13 November 13:41–15:45 KST). Snapshot
/mnt/sda/pulp/snapshots/corpus-before-2.15-2026-11-13.tar.zst (3.88 GB). Of 6,728 active assembled issues, **6,295 are
at rules 2.15 and 433 were refused by the continuity guard** and keep their earlier assembly (2.6 305, 2.13 69, 2.8 18,
2.10 14, 2.5 9, 2.11 7, 2.14 6, 2.9 4, 2.7 1). Reasons: "cannot safely retain cross-issue metadata" 432, "conflicting
excerpt_of in merged nonstory metadata" 1 (weird_tales_1938_04_04atlpmurf). By decade (refused / named): 1890s 3/91,
1900s 8/175, 1910s 23/390, 1920s 94/1,056, 1930s 111/1,398, 1940s 108/1,743, 1950s 80/1,595, undated 6/280. By
magazine, 93 titles, the largest: Adventure 90/340, Amazing Stories 56/301, Fantastic Adventures 26/128, Wonder Stories
23/64, The Popular Magazine 19/256, Weird Tales 19/284, Short Stories 18/102, True Detective Mysteries 13/28, Startling
Stories 11/92 (upgrade_report.md). The cross-issue pass linked 1,308 magazines; the explorer was rebuilt.

The held issues. The paratext post-process (scripts/paratext_postprocess.py, with the 2.15 test) was applied to all 433:
323 changed, 2 held by hand corrections; 818 pieces changed, 2,514 boxes and 127,540 words out of their pieces, 1,876
records added; backups in data/corpus/paratext-2026-11-13/ (`--restore` undoes an issue). Sujin had asked on
12 November that the post-process not be applied to the refused issues wholesale, since it cannot return text wrongly
taken out; it was applied in the install of 13 November. On 14 November the question was put again and decided on a
reading: of 36 changed issues (seed 20261114; 186 added records), 110 of the 135 records split out of stories were read
(6,524 words): 106 rightly out, **4 story prose (3.6% of records, 98 words, 1.5% of the words)** — two passages naming
sums of money, a directory line set apart inside a story (seen on the scan), a line quoting Hamlet that R-A found in 100
other issues. Under the 5.7% that prompted 2.15 and not gathered in one title: **the post-process is kept** (Sujin Kang,
14 November, on that reading). The datasheet is to say: 6,295 issues assembled by rules 2.15; 433 by earlier rules
with the 2.15 paratext post-process (323 changed by it).

The audit after the install (scripts/paratext_audit.py, 14 November; pilot_export/paratext-audit-after-2.15-2026-11-14/).
Paratext records 54,789 → 53,787; unconfirmed R-B records 16,366 (836,629 words) → 14,078 (673,436 words), those of 40+
words 8,157 → 6,458. The seeded sample of 300 of the latter, read from the kept text as on 12 November: 283
advertisements or notices, **2 story prose (0.7%; before 2.15: 17, 5.7%)**, 13 department, letter or article text (4.3%;
before 29), 2 unclear. About 40 story passages wrongly split would remain in the corpus, against about 460; two in 300
is compatible with 0.2% to 2.4%.

Known and left as it is: R-A can take a much-quoted line for a recurring box; coupon fragments of a few words stay
inside some stories; the flags of the post-processed records name "rules 2.14" though the test applied was 2.15's.
No rule is added from samples already used to write the rules. Assembly is closed at 2.15 for corpus 1.0 unless a
later reading shows otherwise.

### 2026-11-30 — the state after two weeks; which items are fiction magazines; stories read as features (patch 0058)

Nothing was done on the corpus between 14 and 30 November. The server was rebooted on 17 November 12:43 and on
30 November 11:03 and 11:13; each reboot ended the site refresh (tmux `siterefresh`), which P52ch started again on
30 November 13:42; the site itself had been brought back by hand. Git 05f652a, no upgrade flag, 357,725 records; / at
93 % (134 GB free, of which ~/.cache/huggingface, shared, holds 94 GB), /mnt/sda 925 GB free.

For the freeze the list of items must be final, so the kind review of the non-fiction-leaning titles (open since
12 November) was begun. From the explorer's records (P52cj; pilot_export/kind-review-2026-11-30/): 6,727 active items
with records in 1,308 titles (magazine 6,094, book 628, volume 5); by the share of words in story records: under 0.10
205 items, 0.10–0.20 68, 0.20–0.35 158, 0.35–0.50 228, 0.50–0.70 577, 0.70 and over 5,491. Of the 431 under 0.35, 378
are of kind magazine (195 titles), 115 of them without one story record. Read title by title, the low share has two
causes. (a) Items that are not fiction magazines: Air Trails, Motor Boating, The Body Builder, Science and Invention,
Mechanix Illustrated, Everyday Astrology, Pictorial Review, The Circle, Coronet, Punch, Puck, Jim Jam Jems, Startling
Detective, True Police Cases, The National Police Gazette, studies and film books, fragments and lists. (b) Fiction
magazines whose stories the assembly typed as features: Astounding Stories of Super Science 1930 (story 0.00, feature
0.86), Science Stories (five issues, 0.06 and 0.83), Tops in Science Fiction, Super Science Stories (Canadian), two
issues of The Shadow, and single issues of the main titles (Argosy 20 of 125 under 0.35, Startling Stories 15 of 92,
Amazing Stories 14 of 301, The Popular Magazine 11 of 256, Famous Fantastic Mysteries 10 of 71). Class (b) was not in
the design of 4 November; its stories would be missing from the registered analysis. Cause not yet known.

Sujin Kang asked (30 November) that (b) be handled by a careful procedure and that (a) be decided by her on the site.
Patch 0058. scripts/kind_review_table.py reads every active magazine issue's candidate and analysis and writes
data/corpus/p52-2026-10-16/kind_review.json: per issue the words by type, the rules version, the contents page found
and its story entries, and the long features (800+ words) with a narrative reading of their text (said-verbs three,
the third person and the past tense one each, per hundred words over three 150-word samples; 12 or more reads as
narrative) — a screen for (b), not a classifier; per title the sums and a suggestion that only sorts the page
("assembly", "not fiction?", "mixed"). Site v0.30.0, /review/fiction ("Fiction magazine?" in the workroom row): the
listed titles with a bar of where their words are (stories, narrative features, other features), each title's page
with its issues, covers, assembly facts and longest features; decisions per title or per issue — FICTION MAGAZINE,
NOT FICTION, COMIC, OUTSIDE, NOT A TEXT, ASSEMBLY (kept, listed for the diagnosis), ? — written to the log of the
non-magazine review, which scripts/apply_kinds.py already applies ("assembly" it does not read); a fiction title with
single low issues shows only those. The procedure for (b) is docs/corpus-1.0-and-stage-2-design.md §3.6: measure,
mark, read a sample, count the causes, the least invasive remedy per cause, a check on an unread sample, a record in
the datasheet; an issue is never set aside for (b), and no record is retyped on the narrative screen alone.

### 2026-11-30 (evening) — one page for the review of the corpus (site v0.31.0); what it showed at once

Sujin Kang finished a first pass on /review/fiction (204 clicks, 14:02–17:04; 154 issues, the 89 titles suggested as
"not fiction?") and asked two things: that an issue she called a fiction magazine could also be badly assembled, and
that the two review tabs become one window in the order of the work still to do. Patch 0059: **/review/corpus**
("Corpus review" in the workroom row, in place of "Not a magazine?" and "Fiction magazine?"; /review/fiction leads to
it, /review/nonmagazine stays as the view of the first review's candidates). Two answers per item, kept apart: the
kind (data/review/nonmagazine_review.jsonl, the log scripts/apply_kinds.py reads — unchanged) and the assembly mark
"stories read as features" (data/review/assembly_flags.jsonl). Four steps: 1 kind, 2 assembly (the reading sample of
long features, data/review/feature_reading.jsonl; the issues with a guess at the cause), 3 to apply, 4 applied.
scripts/kind_review_table.py: the narrative line from the corpus instead of the fixed 12, up to eight windows, record
ids, two seeded samples (design, section 3.6, amended). No click changes the corpus.

Run on a copy of the day's log and table before the patch went out, step 3 showed four things nobody had listed:

1. **The nine issues of 1891–1895 were never returned.** Decided on 29 October (the window is 1890–1955), clicked
   "magazine" by P52ap, written into this log and docs/decisions.md — but commit 2b822b4 changed the documents and the
   site's year strip only: config/corpus_set_aside.json still holds all nine as "outside the period", the upgrades of
   5 and 13 November passed them by (they stand at rules 2.13), and they are not among the 6,098 magazine issues.
   scripts/apply_kinds.py adds items to the set-aside list and does not take one off. To be repaired with the apply
   of this review: the nine taken off the list, assembled at 2.15 through the usual path, the counts restated.
2. Four items marked "outside the period" by rule on 26 October (Castle of Frankenstein ×3, The House of Hammer) are
   in the log and not in the set-aside list; the next apply sets them aside.
3. Five issues of Science and Invention were clicked NOT FICTION and then ASSEMBLY (17:03): the apply step, which
   does not read "assembly", would set them aside against the last click. The page lists such items until a kind is
   clicked again.
4. Titles of one family decided differently or half decided: the true-crime magazines (Real Detective, Startling
   Detective, True Crime Detective set aside; True Detective, True Police Cases, Front Page Detective, Amazing
   Detective Cases, Women in Crime undecided; True Detective Mysteries, 28 issues, kept in October), Air Trails (four
   single-issue titles set aside, the title's four issues and one more undecided), Midnight, True Mystic.

Standing of the review at 17:30: 58 whole titles (124 issues) without a kind; 408 listed issues stay in the corpus
(43 marked); 88 items would be set aside by an apply (not a fiction magazine 68 — five of them the Science and
Invention conflict —, comic 12, outside the period 6, not a text 2), none in the verification sample.

### 2026-12-02 — the kind review applied: 176 items set aside, the nine issues of 1891–1895 back in the corpus; true-story magazines a class of their own

Sujin Kang decided the kind of every title listed on /review/corpus (30 November–2 December) and, on 2 December in the
session: Science and Invention stays; Voice of Fashion is not a fiction magazine; magazines true by their own published
statement are set aside as "true-story magazine", apart from the rest, to be studied on their own perhaps — how is
decided after the corpus has been shared with Prof. Tenen; a magazine true by packaging only stays (Ghost Stories);
True Detective Mysteries (28 issues, 1925–1930) stays and is to be checked (docs/true-story-magazines.md). Patches
0060–0062; P52co stopped at its check, P52cq applied (config 96d3881):

- **176 items set aside**: not a fiction magazine 138, comic 17, true-story magazine 12 (True Detective 1954, Master
  Detective 3, Complete Detective Cases 4, Uncensored Detective Magazine, Amazing Detective Cases, Women in Crime,
  Startling Detective), outside the period 5, not a text 3, excerpt of a magazine 1. All stay on disk and in the
  approved list. Four hold slots of the frozen verification sample (#10, #27, #58, #91): the slots stay.
- **Nine issues returned**: Argosy 1891 ×4, 1892, 1894 ×2, Pearson's Library 1895, The Black Cat 1895 — decided on
  29 October, never taken off the list until now (scripts/apply_kinds.py could only add; it now returns an item whose
  latest click keeps it). All nine passed the continuity guard and stand at rules 2.15 (pilot_export/apply-2026-12-02/).
- One bound volume (The Novel Magazine, volume 2).
- **The corpus: 5,930 magazine issues, 635 books and volumes, 875 items set aside.** Cross-issue pass, explorer and the
  review's table rebuilt (site records 357,713 → 347,003).

Correction to the entry of 30 November, point 2: the four "outside the period" marks of 26 October (Castle of
Frankenstein ×3, The House of Hammer) are of ids that are not in the selection; there was nothing to apply. The
apply's check caught it: the list confirmed in the session had 180 items, the server's plan 176, and nothing was
changed until the list was corrected. The page's step 3 now leaves such ids out (site v0.32.0).

### 2026-12-03 — fiction magazines whose stories were read as features: the sample read, the causes, a remedy put to the check

Design section 3.6, steps 3 to 5. Sujin Kang read sample A, 200 long features (800 words or more) of the 322 listed
issues that stay in the corpus (2–3 December; data/review/feature_reading.jsonl; a copy in pilot_export/p52_takeover/
assembly-diagnosis-2026-12-03/): **story 106 (53%)**, article 43, department 41, true story 6, cannot tell 4. By
words the stories are 2,010,129 of 2,269,296 (89%); all 37 records of 20,000 words or more are stories — lead novels,
and whole issues held in one record. 75 of the 106 are in issues at rules 2.15, 31 in issues held at 2.6–2.8. 198 of
the 200 carry no "typed …" flag: they are features by default, the piece having opened without a head the rules know
as a story's (the author's name, an advertisement's line or a number taken for the title; a chapter as a record of its
own; an issue in one record — Sujin's notes). Causes by the saved figures, per story read: contents page with story
entries 70, no entry typed story 18, one record holds most of the issue 16, no entries read 2.

The narrative screen (line 6.0): above it 132 features, 105 stories (80%); below it 68, one story. A remedy the
sample supports: **a feature of 5,000 words or more that reads as narrative, not a department by flag or title, is a
story** — on sample A 76 taken, 73 stories (96%), 2 true stories, 1 article; 69% of the stories and 95% of their
words. It would retype 383 records (8.5 million words) in 202 of the listed issues; it changes a type and no text or
id, so the continuity guard is not involved.

Not applied. The figures are from the sample the rule was read off, and no sample was ever drawn outside the listed
issues. Step 6 (site v0.32.0, patch 0063): two samples of 100 features the rule would retype, seed 20261203, read on
/review/corpus — from the listed issues (sample A left out) and from the rest of the corpus. The bar, set before
reading: nine in ten stories in a sample for the rule to be applied there. Known and outside this remedy: a record
that holds a whole issue or several stories becomes one "story" of 50–90 thousand words when retyped; such records
need splitting or a flag that keeps them out of the reuse run.

### 2026-12-14 — the check of the remedy read: the bar is not reached, nothing is retyped; the release export

**The check (design 3.6, step 6).** Sujin Kang read the two validation samples on 14 December (206 readings; a copy
in pilot_export/p52_takeover/remedy-check-2026-12-14/). The rule under check: a feature of 5,000 words or more whose
text reads as narrative (6.0 or more), not a department by flag or title, is a story. The bar, set on 3 December
before the reading: nine in ten stories in a sample for the rule to be applied there.

| sample | read | story | article | department | true story | stories by words |
|---|---|---|---|---|---|---|
| listed issues, sample A left out | 100 | **89** | 7 | 3 | 1 | 94% |
| the rest of the corpus | 100 | **78** | 12 | 5 | 5 | 82% |

**Neither sample reaches the bar; the rule is not applied anywhere, and the bar is not moved after the reading.** The
96% of sample A was the figure of the sample the rule was read off. Of the 33 records not read as stories, 15 carry
Sujin's note of a merge (the record opens with an article or a department and runs on into fiction: a boundary, which
a change of type cannot mend); the others are narrative non-fiction in general magazines (Bluebook 1953–54, The
American Magazine, Cosmopolitan) and fact pieces in pulps. No single cut on length or score brings the rest of the
corpus to nine in ten (8,000 words: 93% and 88%; narrative 10: 93% and 85% — looked at after the reading, as
description; a rule drawn from these samples would need a third, unread one). All 18 records of 40,000 words or more
are stories. This agrees with step 5 (ii) of the design, which allows a retyping "only where the contents page or the
by-line gives positive evidence of a story, never on the narrative screen alone": a remedy from the contents page is
left for 1.1.

**What is done instead (Sujin Kang, 14 December: the work to the freeze goes on).** The records the rule names are
*marked* in the release (`story_likely`), not retyped; the registered analysis runs on type "story" and the marked
records serve a sensitivity analysis stated before the run.

**Found while writing the export, to be kept in mind for every figure of 30 November to 3 December:**
scripts/kind_review_table.py reads the rules' records (data/assembly_v2/rules/<id>/articles.json), not the live
records the site, the explorer and the export show (data/articles/<id>/articles.json: the rules' records with the
model's applied changes — splits, joins, advertising moved out — and people's corrections). For most records the two
are the same; where the model split a record they are not (Scoops, 21 April 1934: the rules' one feature of 33,599
words, read by Sujin as "article, whole-issue merge", is live as a feature of 431 words, a story of 15,085 and a
feature of 17,948). The readings stand as readings of the text they showed; the counts "379 + 961 records the rule
would retype" are counts over the rules' records (and over the twelve longest features of an issue). The release
counts the mark over the live records.

**scripts/release_corpus.py (patch 0064)** writes data/release/<label>/ from the per-issue export files:
stories.jsonl (the story-level corpus: story records of fifty words or more, magazine issues), parallel.jsonl,
books.jsonl, issues.csv (every item of the approved list, set aside or not), authors.csv, author_variants.csv,
tables/ (by decade and genre, decade, genre, magazine), manifest.json (commit, sha256 of every file, counts, the
settings of the marks, the readings, the evidence files) and DATASHEET.md generated from it. Added to every record,
changing none: year and decade; `author_norm` (the by-line without "Author of …", titles and punctuation — pseudonyms
not resolved; the pairs one letter apart are listed, none merged); `ocr_quality` (main.tex, section 2: the share of
the record's tokens that are dictionary words; config/words.txt); `rules_version` and `paratext_postprocess`;
`story_likely`; `contents_inside` and `merge_suspect` (a story the contents page lists begins inside the record and no
record accounts for it — positive evidence only, precision not yet read, unknown for an issue without a contents
reading); `reader_type` (Sujin's reading, where the live record is still the record read). A release is never written
over; the script stops when an issue's export is older than its live records, or while an upgrade is under way. A
candidate (`1.0rc-<date>`) and the frozen corpus (`1.0`) are the same export under two labels. No reuse stage is run.

### 2026-12-14 (afternoon) — the first candidate read: OCR coverage (issues the reading left without output); the author layers

**The candidate 1.0rc-2026-12-14** (commit 7edafc6; pilot_export/p52_takeover/release-1.0rc-2026-12-14/): 5,930
magazine issues; the story-level corpus 59,544 records, 398,376,631 words; parallel 275,042 records, 84.9 million
words; books and volumes 12,412 records, 26.7 million. `story_likely` over the live records: 1,280 records, 18.5
million words, 899 issues (4.4% of the story words if all were stories; by decade 1.8% in the 1910s to 5.3% in the
1950s; by genre 1.3%–6.3%; Science Stories 93%, Scoops 52%, Texas Rangers 25%, Startling Stories 12%).
`merge_suspect`: 251 story records, 2.24 million words. Live at earlier rules: 461 magazine issues (315 changed by the
2.15 post-process; 49 corrected by people, whose live file the publisher does not write again). `ocr_quality` of the
stories: median 0.977, 311 under 0.90. 83 magazine issues have no story record.

**The 83 are not what they were first taken for.** Before anything was set aside their page counts were read: 50 of
the 53 with under 2,000 words are full scans of 116 to 768 pages (Argosy 1929–30 ×17, The Popular Magazine 1912–18
×10, Thrilling Wonder Stories ×8, Top-Notch ×3, …). Their state files say the reading stage took 8 to 58 seconds for
the whole issue and their layout files hold `"regions": []` on every page but the first: **the reading server
answered with empty pages and the run recorded the issue as read** (5–11 October; s02's validate_outputs checks that
every page has a well-formed file, not that the files hold anything). Their text is missing from the corpus; the
page images and the archive's own OCR text are there. No item is set aside for this — it is a fault of the pipeline.

scripts/ocr_coverage.py (patch 0065) measures it over every item — pages without OCR output, the longest run of
them, the text recognised against the archive's OCR text of the same scan — and gives each item an **OCR status**
(Sujin Kang, 14 December: formal labels): `recognition_failed` (half of the pages or more without output),
`recognition_incomplete` (eight or more consecutive pages without output), `low_text_yield` (under half of the
archive's text), `complete`, `not_processed`. The release carries it (`ocr_status` in issues.csv, `issue_ocr_status`
on the records) and the datasheet the counts. To follow, as steps of their own: the cause from the run's logs; a
check in the reading stage that refuses such output; the issues read again and assembled; the measure repeated.

**Authors: three layers, and nothing merged by the script (Sujin Kang, 14 December: to be put in order, and how to
be looked at again).** `author` is the by-line as assembled; `author_norm` is mechanical (credits, titles, degrees
and service letters cut: M.D., Ph.D., U.S.A.); `authors_norm` lists the names of a joint by-line; `author_id` is
author_norm after the merges of **config/author_table.json**, which holds only what a person has confirmed or
refused. The release *proposes* merges of misread forms (author_merges_proposed.csv: a form seen once or twice, one
letter from a form seen ten times or more, the letter inside a word of four letters or more — never an initial — or
only a space; on the first candidate's counts 285 forms, 326 records: edmond hamelton → edmond hamilton, hugo
gernsbach → hugo gernsback) and applies none; a rule that reads counts would give other merges at every release, a
reviewed table does not. Pseudonyms and house names (main.tex 4.1: shared authorship is judged on the writer, through
the reference works) are the author table's later rows, not this step.

### 2026-12-14 (afternoon, 2) — OCR coverage measured; the issues are read again, a trial first

**The measure** (scripts/ocr_coverage.py, 13:46): 6,565 items, 910,660 pages, 17,490 without OCR output (1.9%),
15,191 of them in items not complete. Magazine issues: complete 5,843, recognition_failed 79, recognition_incomplete
3, low_text_yield 1, not_processed 4; books and volumes: complete 613, failed 13, incomplete 7, low yield 2. The 79
failed magazine issues have 13,242 pages, 12,417 without output; the archive's OCR text of the same scans is 45.1 MB,
ours 1.9 MB — some 7 million words, 1.5% of the corpus. 59 are empty throughout, 20 in part. They fall on every day of
the run (4–17 October) and in every decade: a fault that came back all through the run, about one item in sixty; the
readings took 0.06–0.4 s a page against about 1 s; the run's events hold no error for them. None is corrected by
people. Most "incomplete" and "low yield" items are books whose text is there (plates and blank leaves in a row);
two magazine issues among them are to be read again (Argosy All-Story Weekly, November 1922, 176 of 374 pages;
Startling Stories, spring 1955, 56 of 116).

**The check that was missing** (patch 0066): pipeline/s02_layout_ocr.refuse_empty_reading — half of the pages or
more without a region is a failed reading (items under eight pages are not judged); run_corpus.read_issue calls it
after validate_outputs, so such a reading is marked failed and tried again instead of recorded as read.

**Reading again** (Sujin Kang, 14 December: "no need to wait; on the GPU again"). scripts/reread_issues.py, per
issue: refused if corrected by people; what is there kept under data/corpus/p52-2026-10-16/ocr_reread/<id>/before/
(layout, text, state, the rules' records and analysis, the live records; **moved there**: the model's decisions and
the issue's evidence of recurring boxes, which name boxes of the old reading by page and index); s02 --force through
a reading server; the reading measured, and an issue that comes back failed is not assembled; the state file's
"read" written again with the earlier record kept, the later stages done again by run_corpus._post_job (clean,
lemma, assembly with the rules of the tree). The reading server: a new container `surya-vllm-8025` on GPU 3 (the
image and the model of the run's `surya-vllm-8020`, bound to 127.0.0.1:8025, a share of the card's memory that
leaves what others hold on it); no other container is touched. First a trial of three issues — Argosy 12 July 1930
and Comet July 1941 (empty throughout), Startling Stories spring 1955 (empty in part). To follow for the whole set:
the cross-issue pass, the recount of recurring boxes and a second assembly with it, the model's check; until then
these issues are published as "rules (not yet checked by the model)" and rule R-A does nothing in them.

**Authors:** the pairing of misread forms is tightened to one edit (it took "robert casey" for "robert carse",
which share a deletion and are two edits apart).

### 2026-12-14 (afternoon, 3) — the trial of the re-reading: the cause is the page images, not the reading

**The trial** (P52cw, 14:05–14:10; a new reading server `surya-vllm-8025` on GPU 3, half of the card): Argosy
12 July 1930 came back with 146 of 148 pages without output, as before; Comet July 1941 with 131 of 132, as before;
Startling Stories spring 1955 with 56 of 116, the same 56. The same pages, on another server, another card, two
months later: the reading is not at fault, and what was written above about the reading server "answering with empty
pages" is wrong as to the cause.

**The cause.** The page images of those pages are black: data/pages/argosy_1930_07_0519300712/page_0002.jpg is a JPEG
of 19.5 kB in which every pixel is dark; page 50 of the issue of 7 June 1930, read well, is 695 kB. The master of the
failed issue is the archive's "_bw_jp2.zip": 1-bit JPEG 2000 leaves. Pillow decodes such a leaf with two values, 0
and 1 (the version on the Mac: 0 and 128); pipeline/s01c_fetch._save_working saved them as they were — a page with
ink at 0 and paper at 1, black to the eye and to the reading model. Checked on the leaf itself, fetched from the
archive: decoded L, values {0, 128}; scaled, it is the Listerine advertisement of the inside cover; saved with the
values 0 and 1 at 1480 by 2200 it is a JPEG of 17.7 kB. An issue scanned bitonal throughout is empty throughout; an
issue with bitonal text leaves among greyscale picture leaves (Startling Stories 1955) is empty in part. The site
has shown these pages black since October.

**The repair** (patch 0067). pipeline/s01c_fetch.normalise_levels, called by _save_working: a leaf with two grey
levels, the higher under 255, gets white at 255. scripts/ocr_coverage.py counts, among the pages without output,
those whose image is black (`black`), in every item — also in the items classed complete, where single bitonal leaves
may hide. scripts/reread_issues.py --reimage: the black images of an issue are moved to its "before" folder, the
master is fetched again from the archive (it was deleted after the run; size and md5 are checked by the downloader),
the imaging stage writes the missing pages — every other page image stays — and the master is removed again; then the
reading and the assembly as before. An issue whose black images remain is not read; an issue that comes back with as
many empty pages as before is not assembled, and what was moved aside for an issue that is not read anew is given
back. From the trial: Argosy and Comet were not assembled (their model decisions and recurrence evidence, moved
aside, concern two records of cover text); Startling Stories 1955 was assembled anew from the same reading and is
live as "rules (not yet checked by the model)" until it is read again with its black pages repaired.

### 2026-12-14 (afternoon, 4) — the second trial: the leaves are palettised, and the decoder on the server cannot read them

**The second trial** (P52cx, patch 0067 pushed, 6dc3c48): the masters were fetched again, the black pages imaged
again — and came out black again (Argosy 146 -> 146, Comet 131 -> 131, Startling Stories 56 -> 56); the script read
none of them ("black page images remain: not read") and put nothing in their place. normalise_levels never fired:
there were not two levels to scale, the pages were black before it saw them.

**The cause, one step further down.** The archive's bitonal leaves are *palettised* JPEG 2000: one bit a pixel, a
palette box (pclr) of two entries, 0 and 255, and a mapping box (cmap). Read off the leaf's header (Argosy 12 July
1930, leaf 1). Pillow 10.4.0 — the version on the server — cannot decode such a leaf: "broken data stream when reading
image file". decode_jp2 then makes its third try, with truncated images allowed ("a partly decoded page beats a blank
one"), and that try returns the canvas with nothing decoded on it: mode P, every pixel 0 — a black page, taken for a
page, with no word in the state file's bad_leaves. Reproduced with Pillow 10.4.0 on the leaf itself. (Newer Pillow —
12.3 on the Mac, 13.0 — decodes the leaf, ignoring the palette, with the values 0 and 128: what normalise_levels of
patch 0067 was written for.)

**The repair** (patch 0068). pipeline/s01c_fetch.jp2_palette takes the palette boxes out of the leaf's header and
returns the palette; decode_jp2 decodes a palettised leaf without them — which Pillow 10.4 does — and
apply_palette gives every index its palette value (an index of fewer than eight bits, scaled up by the decoder, is
scaled back; a palette of three columns gives RGB). On the real leaf Pillow 10.4.0 and 13.0.0 both give a page of
{0, 255} and, saved, the same file byte for byte (1,148,790 bytes; it was 19,535). And a tolerant decode that is
black all over is no longer a page: the leaf goes to bad_leaves and the repair from the PDF, as leaves Pillow cannot
decode always did.

### 2026-12-14 (afternoon, 5) — the third trial: the three issues are read; the whole set follows

**The third trial** (P52cy, patch 0068 pushed, 27621c1; 15:00–15:07):

| issue | black page images | pages without output | text against the archive's | records | stories |
|---|---|---|---|---|---|
| Argosy, 12 July 1930 (148 pages) | 146 -> 0 | 146 -> 0 | 0.001 -> 0.931 | 37 | 9 |
| Comet, July 1941 (132) | 131 -> 0 | 131 -> 0 | 0.000 -> 0.938 | 23 | 11 |
| Startling Stories, spring 1955 (116) | 56 -> 0 | 56 -> 0 | 0.429 -> 0.915 | 56 | 13 |

Page 2 of the Argosy issue is 1,308,692 bytes (it was 19,535). The reading took 0.7 to 1.6 s a page.

**A fault of the script, found in what the site published.** The Argosy issue went live as "rules, with the model's
changes applied", and for Startling Stories the publisher logged that the model's records could not be rebuilt on the
new records. The model's decisions and the recurrence evidence of the old boxes were in place again: the first trial
had moved them to "before", the second — which read nothing — had given them back, and the third did not move them
again because the "before" folder was already there. So the three issues were assembled with evidence, and
published with decisions, that name boxes of the old reading. Repaired (patch 0069): the move-aside is its own step
(set_aside_box_data), done every time an issue is about to be read or assembled anew, and nothing is moved before
that point, so nothing has to be given back; `--reassemble-only` makes the assembly of the three issues again from
the reading they now have. With --reimage an issue without black page images is left entirely alone ("nothing
done"): a run that is started again passes over what is already repaired, and no issue is read anew for nothing.

**The whole set** (P52cz): the measure again, now with the count of black page images; then, in tmux `reread`, every
item with status recognition_failed or with eight black page images or more, one after another — black images moved
to "before", master fetched from the archive, missing pages imaged, master removed, read through surya-vllm-8025,
cleaned, lemmatised, assembled. Items corrected by people are refused and listed. Items with fewer than eight black
pages are left for a repair page by page, which leaves their other boxes as they are. To stop the run: the file
data/corpus/STOP_REREAD. Afterwards for the set: the cross-issue pass, the recount of recurring boxes and a second
assembly, the model's check, the measure, a candidate.

### 2026-12-14 (afternoon, 6) — the author table's first rows; the whole set of black-imaged issues is being read

**config/author_table.json** (patch 0070; Sujin Kang, 14 December: "the 280 confirmed, the five left out"): 280
misread forms of a by-line merged into the frequent form (321 records on the candidate 1.0rc-2026-12-14b), five
pairs refused — robert casey / robert carse, arnold ward / harold ward, robert sampson / robert simpson, steve hall
/ steve hail (the rare form may be another person) and "editors and readers" (no name). The release gives every
record `author_id` from this table; it proposes further merges and applies none.

**The measure with the black page images counted** (15:30): 14,886 black page images in 153 items — 84 items with
fifty or more, 14 with eight to forty-nine, 55 with one to seven (176 pages); 433 of the black pages are in 63 items
whose status is complete. **The whole set** was started at 15:31 in tmux `reread`: 99 items, 18,297 page images
(status recognition_failed, or eight black pages or more; the three of the trial, assembled again without the old
box data, left out). The first: A Bullet for Cinderella 162 -> 0 black, text against the archive's 0.828; A Fighting
Man of Mars 257 -> 0, 0.961; All-Story August 1909 195 -> 0, 0.823; Amazing Stories February 1927 101 -> 0, 0.932.
The 55 items with one to seven black pages wait for a repair page by page.

### 2026-12-14 (evening) — the re-reading: slow downloads on the server, masters handed over from the Mac, three workers

The run's first twelve items took 27 minutes; from the thirteenth the server's downloads from archive.org ran at
about 30 kB a second (a master of 279 MB: an hour and three quarters; in October, 72 seconds), while the same files
came to Sujin's Mac at about 800 kB a second. Since 17:05 the masters of the items still to come are fetched on the
Mac, checked against the md5 of the state file, and handed to the server (paste P52db; a mover on the server puts
each in data/masters/<id>/ after checking the md5 again); the run takes a master that is in place and fetches
nothing. By 18:58: 37 of 99 items done — 36 read and assembled (text against the archive's 0.92–0.95 for the Argosy
issues of 1929–30; the bound Argosy of March 1904: 768 pages, 103 story records), one left alone
(argosy_all_story_weekly_1924_11_ly19241101: 99 of 166 pages without output but no black image — another cause, to
be looked at).

Patch 0071: `--shard k/n`, so that several workers take the list side by side (the run is stopped between two items
with data/corpus/STOP_REREAD and started again as three); and a run that was cut off after an item's black images
were moved away no longer leaves the item with pages missing — the next run takes the pages without an image as
work to do.

### 2026-12-14 (night) — the re-reading at 20:47; a second, smaller cause; the script takes every new reading through

**At 20:47**, three workers since 19:25: of the 99 items, 88 read and assembled, 8 still to come (1,598 pages), one
left alone, two read anew and not assembled.

**The two** (a book of 1931, 13 black leaves; The English Illustrated Magazine April–September 1899, 17): the leaves
were made again and are blank or plates — nothing to read — so the count of pages without output did not fall and
the script, by its rule for a reading that is no better, did not assemble them. Wrong: their reading on disk is the
new one. Patch 0072: an item that has been read anew is always taken through to its records, and the result says
what the reading achieved ("recognition_failed again", "as many pages without output as before");
`--reassemble-only --from-clean` finishes the two.

**The one left alone, and a second cause.** argosy_all_story_weekly_1924_11_ly19241101: 99 of its 166 pages have no
region, and none of them is a black image — page 11, looked at, is a clean colour scan of two columns of text. For
this issue the reading did return nothing for a readable page. By the measure (pages without output that are not
black images) four magazine issues are of this kind: Argosy All-Story Weekly 4 November 1922 (176 of 374 pages),
1 November 1924 (99 of 166), 6 September 1924 (59 of 180; status complete, text 0.60 of the archive's) and Love Story
Magazine 12 December 1931 (42 of 172; 0.65). They are read again as they are, without --reimage. The other items
with a few such pages are books whose text is whole (0.90 and more of the archive's): blank leaves and plates.

### 2026-12-15 — the re-reading done; the candidate 1.0rc-2026-12-15; the repair page by page

**The run** (14 December 15:31 to 21:00, three workers from 19:25; masters handed over from Sujin's Mac while the
server's downloads from the archive were slow): of the 99 items, 94 read and assembled — 14,651 black page images
made again, none left; 16,667 pages; 4,664 records, 1,225 story records; text read 4.4 MB before, 49.4 MB after;
against the archive's OCR text of the same scans a median of 0.933 (a tenth under 0.871). **The finishing work**
(15 December 15:09–15:24): the four books read anew and not assembled, assembled; of the four issues whose readable
pages the reading had returned empty, three mended by a second reading (99, 59 and 42 pages without output -> 0;
text 0.37, 0.60, 0.65 -> 0.93, 0.92, 0.92 of the archive's), one not (Argosy All-Story Weekly November 1922, 177 of
374 pages: to be looked at). **OCR coverage now**: 2,399 of 910,660 pages without output (0.3%; it was 17,490); no
item recognition_failed; 176 black page images left, in 55 items with one to seven each.

**Candidate 1.0rc-2026-12-15** (commit 4bbb777): story-level 60,370 records, 404,781,280 words (59,544 and
398,376,631 on 14 December); parallel 277,539 records, 85.9 million words; books and volumes 12,546 records, 27.5
million; magazine issues without a story record 32 (83): four tiny items for the kind review and 28 fiction issues
read as features. 277 merges of the author table applied. Interim: the items read anew have no cross-issue pass,
no recurrence evidence and no model check yet.

**The repair page by page** (patch 0073; Sujin Kang, 15 December: go on). For the 55 items with one to seven black
page images their masters would be 5.9 GB; the 176 leaves are a few hundred kB each. pipeline/s01c_fetch.RangeFile
reads a file on the archive by HTTP range requests, enough for `zipfile` to open a master's directory and take
single leaves out (tried on the Argosy master of 12 July 1930: four requests, 0.8 MB fetched, the leaf identical to
the one fetched whole); image_pages_remote images the named pages from their leaves (the n-th leaf by name, checked
against the issue's page count and the master's recorded size; zipfile checks each leaf's CRC).
pipeline/s02_layout_ocr.read_pages reads the named pages alone and writes only their layout and text.
scripts/reread_issues.py --pages-only does both, then cleans and lemmatises; nothing is set aside, because the boxes
of every other page — which records, corrections, the model's decisions and the recurrence evidence name — stay as
they are; the assembly goes in through the continuity guard (scripts/upgrade_continuity.py --force), which holds an
item people have corrected. Then, for the items read anew: the recount of recurring boxes
(scripts/box_recurrence.py), a second assembly with it (`--reassemble-only --keep-box-data --from-report`), the
cross-issue pass, the explorer. The model's check of those items follows when its server runs.

**Authors:** five more merges confirmed (millon lesser, leslie gordon barmard, loning brent, bob hoslins, dave
hommond) — 285 in config/author_table.json.


**What the remaining items without a reading are** (15 December, evening; looked at from outside, through the data
door and on the archive, while the page-by-page repair ran). *Argosy All-Story Weekly of 4 November 1922*
(`argosy_allstory_weekly_1922_11_ages202305`, status recognition_incomplete, 177 of 374 pages without output): not a
fault of the reading. Its master is a raw zip whose folder holds a hidden `.xvpics/` folder — the thumbnails an image
viewer wrote, one of 41 by 60 pixels for each of the 187 pages; the fetch stage took every image for a page, so pages
1–187 of the item are thumbnails and pages 188–374 are the issue. pipeline/s01c_fetch.page_leaf (patch 0074) leaves
out anything inside a hidden folder, and scripts/ocr_coverage.py counts, per item, the pages without output that are
under 300 pixels (`small`), so that the corpus can be searched for more of the kind; the issue itself is to be imaged
and read again as 187 pages. *The four items not_processed* are Comic Book RAR masters the imaging could not unpack
on 17 October: Astounding of November 1934 is a 7z archive under the name .cbr, intact, 164 pages (the server has
only unrar); Other Worlds no. 20 has one damaged page of 165 (page 59); Spaceway (British edition) of February 1954
is cut off at the archive, 3 pages of 133 lost (34–36); Astounding of March 1934 is cut off at the archive, pages
86–159 of 160 lost. The files are damaged at the archive itself (the md5 of the archive's own record agrees with the
damaged file). What is done with them is Sujin Kang's decision.

**The four items never processed, decided** (Sujin Kang, 15 December: the recommendation followed; patch 0075).
Three are taken in, one is set aside (docs/decisions.md). A correction to the paragraph above: Spaceway has 132 page
files (p000, p000a, p001–p128, p128a, p128b), not 133; three are lost. In the code: `s01c_fetch._extract_rar` falls
back to libarchive through its Python binding (libarchive-c) when no tool unpacks an archive — that reads the 7z —
and, for a master declared in config/damaged_masters.json alone, accepts an archive that unpacks in part (libarchive
file by file, or `unrar -kb`). `_image_from_archive` then opens every page file, stops unless the damage is exactly
the declared one (a file damaged and not declared, or declared and intact, is an error; the declaration carries the
master's md5), and writes the declared pages blank at the median size in their place in the order of names, as the
rule of 4 October does for a leaf that cannot be decoded; they are recorded as `lost_pages` in the state file. Tried
on the three real masters from the archive (on the Mac's VM, 15 December): Astounding November 1934 164 pages; Other
Worlds 165 pages, page 60 blank; Spaceway 132 pages, pages 36–38 blank. `scripts/reread_issues.py --image-anew`
images a whole item anew (pages, thumbs, layout and text moved into its "before" folder, nothing deleted), reads and
assembles it: for these three and for the Argosy All-Story Weekly of 4 November 1922, which becomes 187 pages.
`scripts/release_corpus.py`: `pages_lost_at_source` in issues.csv and in the datasheet; the datasheet's note on OCR
coverage no longer names the reading server as the cause of pages without output (the cause found on 14 December was
the imaging stage's decoder).

**The page-by-page repair, two items left** (15 December, 18:25): The Circle of March 1910 and Thrilling Wonder
Stories of December 1939 failed on "HTTP Error 500" from the archive at RangeFile's first request, which was not
tried again; their black page images were put back. Patch 0076: that request is tried again after 20, 60 and 180
seconds on a server error. The same command takes the two items up again (it selects what is still black).

**The model's check of the issues read anew; candidate 1.0rc-2026-12-22** (22 December; paste P52dj, tmux llm1222,
18:01–21:34). The model's server (pulp-llm-8023: qwen3-14b in vllm/vllm-openai:latest, image 228113d30448; bfloat16,
max-model-len 32768, max-num-seqs 128, reasoning-parser qwen3, as in the corpus run; on GPU 3 at 0.70 of the card,
the model folder read-only, the port on localhost) was up at 18:02; the follower (`s12_llm_link.py --follow`) took
the 108 issues without model data — exactly the ones read anew on 14–15 December — and checked all 108 by 20:55
(about 1.6 minutes an issue; none failed); the server was stopped, the container kept. The cross-issue pass
(20:55–21:19), the explorer, the site's restart, a quiet site refresh, then the release: approved 7,440; set aside
880; magazine issues 5,925; books and volumes 635; story-level 60,468 records, 405,000,608 words; parallel 277,924
records, 85,946,774 words; books 12,570 records, 27,525,669 words; rules 2.15 on 5,464 issues, 461 at earlier
rules; no story record 27; story_likely 1,300 records, 18,901,533 words; merge_suspect 260 story records. (An
earlier note of this log's writer that the model could not run beside another user's 10 GB on GPU 3 was wrong: the
cards have 96 GB.) The site refresh had stopped on 16 December without a reboot of the server and was started again
on 22 December (paste P52di); what ends it is not known.

**The magazines of true stories** (22–23 December). The five detective titles left "to be checked" on 2 December
were searched for their own statements (37 issues; the shared folder,
pilot_export/p52_takeover/true-story-check-2026-12-22/): by their own pages most present their stories as true.
Sujin Kang decided on 23 December that this does not take a magazine out of the corpus — true cases told as stories
are in, news is not — and that the twelve issues set aside on 2 December return (docs/decisions.md,
docs/true-story-magazines.md). Patch 0077 carries the documents; the marks, the return of the twelve and the excerpt
(Inside Detective, April 1939) go through scripts/apply_kinds.py with paste P52dl.

**Candidate 1.0rc-2026-12-23; the rule carried through the class "not a fiction magazine"** (23 December). Paste
P52dl returned the twelve issues of 2 December and set the fragment of Inside Detective aside (set aside 869;
magazine issues 5,936); the guard left Master Detective of March 1939 at rules 2.6 (post-processed in November);
coverage, the cross-issue pass, the explorer; the release, written 11:37 from commit 3f9e1fb: story-level 60,554
records, 405,402,621 words; parallel 278,948 / 86,301,752; rules 2.15 on 5,474 issues, 462 at earlier rules;
story_likely 1,319 records, 19,040,945 words; merge_suspect 264; the twelve in it with 87 story records and 405,067
story words. Then all 139 items set aside as "not a fiction magazine" were read by the narrative measure
(pilot_export/p52_takeover/fact-detective-check-2026-12-23/ in the shared folder): seven issues of detective titles
and one confession magazine are of the kind the rule keeps, and return by Sujin Kang's decision (paste P52dn).

**Candidate 1.0rc-2026-12-23b; two checks before the freeze** (23 December, afternoon). Paste P52dn returned the eight
issues of the class "not a fiction magazine" (set aside 861; magazine issues 5,944; all eight at rules 2.15); the
release, written 13:50 from commit 94ba073: story-level 60,601 records, 405,582,021 words; parallel 279,590 /
86,662,857; rules 2.15 on 5,482 issues, 462 at earlier rules; story_likely 1,343 records, 19,214,957 words;
merge_suspect 264; no story record 28. The group presented as true in it: 96 issues, 1,344 story records, 5,913,803
story words.

The 28 issues without a story record were looked at in issues.csv: 25 carry `story_likely` records (papers of one
long story an issue, and some ordinary issues in which nothing was typed story). Two pairs among them had the same
pages and almost the same words; a search of issues.csv for such pairs and a comparison of the issues' whole texts
found **five pairs that are the same issue scanned twice** (the shared folder,
pilot_export/p52_takeover/diagnoses-2026-12-23/duplicate-pairs.md). The duplicates of October had been found from
pairs of story records (scripts/duplicate_items.py on the dry run of 15 October): an issue without a story record
and text read after that run were outside its sight. **scripts/issue_duplicates.py** (patch 0079) compares every
magazine issue of the corpus with every other as wholes — the export without advertisements, house matter and
contents pages, cut into runs of six words; one run in 64 as a sketch to find candidates, the full sets to decide —
and classes a pair as the same issue twice (B), an edition (A), the same contents under two dates (C) or two names
(T), a part of a fuller issue (P), or a partial overlap (E, counted and not listed: not looked at before
acceptance). `--plan` changes nothing; `--apply` adds to the set-aside list only the decisions whose ids are in a
confirmed list. Tried on the 98 exports of the search: the five pairs, nothing else.

The 50 issues corrected by people that are live at earlier rules: one is post-processed already; for the other 49
the post-process was run as a plan (diagnoses-2026-12-23/corrected-issues-paratext-plan.md): 83 pieces in 33
issues, 217 boxes, 10,481 words, of them 6,199 words in 64 story records. Sujin Kang decided that it is applied
(docs/decisions.md). Paste P52dp runs the whole-corpus check as a plan and applies the post-process when the
server's plan gives the same totals.

**The whole-corpus check and the post-process, first run (23 December, paste P52dp, job 14:29–14:40).**
scripts/issue_duplicates.py over 5,944 magazine issues in 53 seconds: 329 pairs with half or more of the smaller
issue's runs in the other; 192 of them the same contents twice or a part of another issue, 137 partial overlaps
(counted, not listed). None of the 192 had been a pair of October's plan. As first written the script asked for
equal magazine names and sent 93 pairs to a reader that are the same issue under two spellings of the name
(Astounding / Astounding Science Fiction 31, Authentic Science Fiction / … Monthly 10, Avon Fantasy Reader under
its editor's name 9, Unknown / Unknown Worlds 9); and the keep order counted the explorer's word "undated" as a
full date (scripts/resolve_duplicates.py since 4 November — an undated scan could be kept before one dated by
year). Patch 0080: the same contents under dates that do not contradict each other is the same issue however the
name is spelt (class B); `date_form()` gives no date to an undated scan; `--by-hand` takes a reader's decisions for
pairs of class C, T and P, checked against the plan. With these: B 158 pairs in 135 groups (146 issues to set
aside), A 19, for a reader 14 (C 2, T 3, P 9). Decided by Sujin Kang: the 165 and ten of the fourteen are set aside
(docs/decisions.md); the four reprints stay. Of the set-aside issues 100 are science fiction and 30 fantasy; by
decade 1900s 1, 1910s 7, 1920s 7, 1930s 14, 1940s 61, 1950s 52, undated 23. Evidence in the shared folder:
pilot_export/p52_takeover/diagnoses-2026-12-23/ (server/plan.json and report.md as the job wrote them,
duplicates-replan.json and .md with the corrected classes, duplicate-pairs.md of the first five).

The post-process on the issues corrected by people: the server's plan gave the expected totals (83 pieces, 217
boxes, 10,481 words) and the application reported the same, **but only three live files were changed** (Adventure
June 1927, Argosy 1892, Super Science Stories British edition; 1,431 words). The script wrote an issue only when
its rules file changed, and the rules files of these issues are assemblies at rules 2.15 that hold no paratext in
their pieces, while the live files, held at rules 2.6–2.11 by the corrections, do. The job's own count showed it
("live files carrying the post-process: 4 of 50"). Patch 0080: the rules file and the live file are judged each for
itself; an issue held by corrections has its live file changed whenever that file holds paratext; `--restore`
undoes such an issue from live.before.json. Applied on a private copy of the fifty issues' data: 33 live files
changed, 174 records added (138 from stories, 36 from features), 7,754 words out of the stories, every piece's
identity, title, author, type and status as before, a second pass finds nothing to do. Paste P52dr applies it to
the 30 issues that remain (75 pieces, 185 boxes, 9,050 words, 153 records) when the server's plan agrees.

**Candidate 1.0rc-2026-12-23c; why October missed the duplicates; the release's additions** (23 December, evening).
Paste P52dr (job 15:25–16:11): the server's plan gave the 165 confirmed decisions and took the ten by hand; the 175
set aside (set aside 1,036; magazine issues 5,769); the post-process written on the 30 remaining corrected issues
(live files carrying it: 34 of 49; their story words 7,468 fewer than in the candidate before); coverage, the
cross-issue pass, the explorer; the release from commit c9c041c: story-level 59,292 records, 395,249,968 words;
parallel 274,328 / 84,534,883; rules 2.15 on 5,313 issues, 456 at earlier rules (345 post-processed); no story
record 25; story_likely 1,298 records, 18,590,845 words; merge_suspect 262; undated issues 139.

*Why October's search did not find the 175.* Read from the files of the dry run of 27 October
(data/reuse/corpus_dryrun/: duplicates/story_pairs.jsonl, issue_pairs.json, machine_k6_story_share.json — the
stories' ids and shares only). Of the 165 pairs decided by rule, both issues were in the dry run for 150 (for 15
one or both had no story then). In 146 of the 150 the stories of both issues were almost wholly covered by matches
(median share 0.8 or more): **the matching had found the shared text.** What failed is the rule that turned matches
into pairs of issues (scripts/duplicate_items.py): it needs pairs of *stories* that cover each other to 0.8 with
a match of 200 tokens, and half of the smaller issue's stories so joined. For 73 pairs no story pair passed; for 77
some did, but too few (1 of 5, 2 of 7, …). Two scans of one issue are often cut into stories differently (the
numbers of stories differ in 77 of the 165), and a story of one scan then never covers a story of the other. The
correction of this afternoon stands (an earlier entry gave "no story record" and "read later" as the cause; that
holds for 15). For the reuse stages: the engine's recall is not put in doubt by this, but any step that decides
"the same text twice" from whole stories — the consolidation of reprints under the earliest witness — has the same
weakness and is to be designed on passages or on issues, not on stories.

*Patch 0081, scripts/release_corpus.py.* (1) config/presented_as_true.json, the 96 issues of the group of S4:
`presented_as_true` in issues.csv and on the records, counted in the manifest. (2) config/cover_dates_read.json,
thirteen issues: the date laid over the approved list, `cover_date_source` and `cover_date_archive` in issues.csv,
the records' year, decade and date following. (3) The datasheet: the sentence on true-story magazines as a class
set aside, out of date since the morning, replaced; a limit on dates and identity and one on reprints; the fields
of every file described; terms of use and citation printed from docs/release-terms.md (a draft for the authors).
(4) One author merge added to the reviewed table. The read of the first eight scans of the thirteen issues and the
figures above: pilot_export/p52_takeover/diagnoses-2026-12-23/ in the shared folder.

**Five magazine issues had been recorded as books** (23 December, evening; patch 0082, paste P52dx). Paste P52dt
applied patch 0081 and stopped at its check of the two lists against the corpus on the server: True Romances of
July 1936, one of the 96 of config/presented_as_true.json, is of kind book. The 629 books of the candidate
1.0rc-2026-12-23c were looked at for others (many records and stories, or a magazine's name; not a reading): Wild
West Weekly of November 1929, November 1934, February 1937 and March 1940 (132–148 scans, 9–15 story records). The
other 43 items of that name are the Tousey nickel weekly of 1904–1925, books by the decision of 21 October; the
magazine issues of 1929–1943 under the same name number 39. The five were assembled on a private copy in both
modes: what is installed is the book mode's assembly (18, 1, 14, 13 and 15 story records); the magazine mode types
them otherwise (stories and features). Sujin Kang decided that their kind is magazine. Paste P52dx: the five marks
through scripts/apply_kinds.py (plan, check, apply: five entries leave config/corpus_kinds.json); then on the
server the model's decisions of the book-mode assemblies moved to the items' "before" folders, the assembly again
(scripts/reread_issues.py --reassemble-only --keep-box-data: the boxes are those of the same reading, so the
evidence of recurring boxes stands), the model's check of the five (qwen3-14b on GPU 3, the container started and
stopped), coverage, the cross-issue pass, the explorer, and the candidate.

### 2026-12-27 — the inspection queue (site v0.33.0, patch 0083)

*The candidate.* **1.0rc-2026-12-23d** was written on 23 December at 18:56 from commit ff45be9 by the job of paste
P52ea (the model's check of the five issues given the kind magazine; coverage; the cross-issue pass; the explorer):
7,440 items of the approved list, 1,036 set aside, 6,404 in the corpus — 5,774 magazine issues, 624 books, 6 bound
volumes; story records of fifty words or more: 59,345 in the magazine issues (395,561,659 words), 2,287 in the books
(22,236,378), 290 in the bound volumes (798,130). On 27 December the live records were those the candidate was
written from: the site refresh had published and exported nothing since 23 December, 18:49, and the newest
correction by a person is of 14 December.

*What was built.* `scripts/build_inspection_queue.py` (the queue from a release candidate; read-only on the corpus;
its counts checked against the candidate's own `issues.csv` and manifest), `webapp/inspect_pages.py` (the pages
under `/review/inspect` and the three files they write under `data/review/inspection/`: `readings.jsonl`,
`drafts.jsonl`, `positions.json`), `scripts/check_inspection.py` (a check of the pages and of saving on the server,
in a temporary copy), their wiring in `webapp/app.py`, and tests. The rules of the queue, the fields of a reading,
the saving and the readers' roles are in `docs/inspection-queue.md`.

*Counts from the candidate's `issues.csv`.* 25 magazine issues without a story record, with 41 features marked
`story_likely` in 22 of them; 46 magazine issues of the 1890s and 1900s without a contents reading (15 and 31), 2 of
them among the 25; 2 issues whose OCR status is not complete and 2 with pages lost at the source. The counts of the
selected cases are in `data/review/inspection/queue-report.md` once the builder has run.

*Tested* on a copy with the records and layout files of 64 issues: the whole suite; every item and record view of
the queue built on those issues; in a browser, the forms, the drafts, the recovery of unsaved text, the reader's
place and the scan viewer; over HTTP, savings by four accounts, after which every file of the data and configuration
folders outside `data/review/inspection/` had the checksum it had before.

No record, type or text was changed by this work, no reuse stage was run, and no release was written.
