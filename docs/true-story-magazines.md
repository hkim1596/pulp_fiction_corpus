# True-story magazines: what is classed apart, what stays, what is still to be checked

Decided by Sujin Kang on 2 December 2026, while the kind review of the corpus (/review/corpus) was being applied.

## The rule

- The corpus is American pulp **fiction** magazines. A magazine of stories that are **true by the magazine's own
  published statement** — true crime above all — is not part of it. It is set aside under a reason of its own,
  **"true-story magazine"** (`true_story` in the review log and in scripts/apply_kinds.py), so that these magazines
  stay together as a group: they may be studied for reuse on their own later.
- **"Verified as true" means the magazine's own announced standard** (Sujin: "실화 확인이라 함은 해당 매거진의 공표
  기준입니다"): what its pages say of its stories — a statement of policy, an editor's note that real names were
  changed, a call for writers with access to official records. Not what a later reader believes of it.
- A magazine that is **presented as true and is fiction by its nature** (true by packaging) **stays in the corpus**.
  Ghost Stories is the case named (2 December).
- How the true-story group is used is decided after the corpus has been shared with Prof. Tenen once. Until then the
  classification is kept, nothing is deleted, and the items stay assembled on disk like every set-aside item.

## Classed as true-story magazines (set aside, 2 December 2026)

The statement quoted was found in the issue named, in the corpus's own text; one issue per title was read for it.

| title | issues | the magazine's statement |
|---|---|---|
| True Detective | 1 (1954) | contents page, October 1954: "For more than a quarter century the objective of TRUE DETECTIVE has been to publish only 'A fair and true account of the facts.'" — "The authentic magazine of crime detection" |
| Master Detective | 3 (1939, 1947, 1955) | March 1939: "(For obvious reasons, the actual name of one of the characters in the foregoing story has been withheld, and a fictitious one substituted …" |
| Complete Detective Cases | 4 (1939–1947) | January 1947: "While all facts in this story are true, for obvious reasons the names used are fictitious." |
| Uncensored Detective Magazine | 1 (1946) | December 1946, editor's note: the names "are fictitious to save embarrassment to persons innocently involved" |
| Amazing Detective Cases | 1 (1948) | April 1948: "To protect innocent persons, the names … as used in this story, are fictitious." |
| Women in Crime | 1 (1948) | June 1948: a name "is fictitious in order to protect the identity of an innocent person" |
| Startling Detective | 1 (1936) | October 1936: "Newspaper reporters, police officials, free lance writers and others who have access to official records and sources of material on outstanding solved crime cases are asked to write the editor"; notes that names are fictitious "for the protection of innocent persons" |

Twelve issues. Four of them (True Detective, Amazing Detective Cases, Women in Crime, Startling Detective) had been
clicked "not a fiction magazine" on the review page and are re-labelled.

## Still to be checked against the magazine's own statement

No statement was found in the one issue searched (a search of the assembled text for a few phrases, not a reading of
the masthead). Each stays as it is until its statement is read.

| title | issues | where it stands now |
|---|---|---|
| **True Detective Mysteries** | 28 (1925–1930) | **in the corpus** (Sujin, 2 December, on the recommendation: the magazine began in 1924 with mystery fiction and fact mixed and dropped fiction in the 1930s — Wikipedia, "True Detective (magazine)"; the corpus's issues are of the mixed years). To be read issue by issue. |
| Startling Detective Adventures | 4 (1930–1932) | in the corpus |
| Inside Detective | 3 (1939–1950) | in the corpus |
| Best True Fact Detective | 1 (1950) | in the corpus |
| Sensational Crime Confessions | 1 (1946) | in the corpus |
| Front Page Detective | 3 (1949–1955) | set aside as "not a fiction magazine" (Sujin's click) |
| Real Detective | 1 (1932) | set aside as "not a fiction magazine" |
| American Detective | 1 (1936) | set aside as "not a fiction magazine" |
| True Crime Detective | 1 (1944) | set aside as "not a fiction magazine" |
| True Police Cases | 1 (1954) | set aside as "not a fiction magazine" |

Secondary accounts name several of these as "fact crime" magazines (Jim Fisher, "True Detective Magazine's Golden Era",
2011: True Detective Mysteries, Master Detective, Front Page Detective, Official Detective; U.S. National Library of
Medicine, Visible Proofs: Inside Detective, May 1935, a "true crime" magazine). By the rule above that is a reason to
look, not the verification.

## Presented as true, staying in the corpus

Ghost Stories (17 issues, 1926–1931; Macfadden) — decided. By the same reading, unless their own statement says
otherwise when read: the confession magazines True Story and True Story Magazine (7), True Confessions (6), Modern
Romances (3), True Romances (2), True Experiences (1), True Strange Stories (1) — Encyclopedia.com, "Confession
Magazines": True Story began with readers' manuscripts; after a libel suit of 1927 professionals were hired to rewrite
and create stories — and the men's magazines True (1955), True—The Man's Magazine (1947), Real (1954). In all of
these the assembly reads the pieces as stories, so their story share is high and the review page never listed them.

Not concerned: Real Western, Real Western Romances, Real Western Stories, Real Detective Tales and Mystery Stories —
fiction magazines with "real" in the name.

## Where it is recorded

config/corpus_set_aside.json (class "true-story magazine"); data/review/nonmagazine_review.jsonl (the decisions, with
the statement in the note); docs/decisions.md and docs/corpus-build-log.md (2 December 2026); the datasheet counts the
class apart.
