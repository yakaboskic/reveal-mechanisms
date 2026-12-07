# Construct a literature Scientific Account (DAPPER 0.3.1)

This account is written in DAPPER 0.3.1. Where the request prompt names DAPPER 0.2 classes or fields (`question`,
`mechanistic_model`, `CausalStep`, `has_causal_step`, `step_subject`, `step_object`), this skill and the schema
excerpt decide: write the 0.3 classes below.

You are building one DAPPER ScientificAccount that addresses the question in `account-request.json`, from papers you
fetch and save in this run and, when you have the claims repository tools, from claims the repository already holds.
Work like a scientist keeping a lab notebook: save each paper with a command, write down the command, and quote the
saved file; cite a repository claim by its id. REVEAL checks the record against the files and the commands it saw
run, and each claim id against the repository, then deposits the account. Nobody can answer questions while you work;
decide and finish.

## What you have

- `account-request.json`: the question (`question_id` is its fixed DAPPER id), the requester's claims as fixed
  Propositions (`claims[].proposition_id`, with `subject_entity`, `relation` and `object_entity` when the requester
  gave them), and this run's limits.
- Bash, to fetch and convert papers. `curl -fsSL` fetches; `pdftotext -layout` turns a PDF into text; `grep -n`
  shows the line numbers you cite. Always pass `-f` to curl: without it an HTTP error (404, 403, a paywall's error
  page) is saved as if it were the paper and the command still succeeds; with it the command fails and nothing
  false is recorded.
- WebSearch and WebFetch, when they are among your tools: for finding papers only. A quote can come only from a file
  you saved under `output/sources/` with a Bash command you record. What WebFetch shows you cannot be quoted.
- `mcp__reveal__write_account_draft` and `mcp__reveal__lint_account`: save the account and check it.
- `account/authoring-schema-excerpt.yaml`: the DAPPER 0.3.1 classes and fields you may write, including
  `Activity`, `File`, the edges `WasGeneratedBy`, `WasDerivedFrom` and `Used`, and the causal classes.
  `account/causality.md` explains the causal classes, and `account/example-genetics-experiment.yaml` is a worked
  example (an invented illustration, not biology).
- `mcp__reveal__run_collection_query`, when it is among your tools: the claims repository's result collections,
  such as PIGEAN gene and gene-set associations. Start here for what the repository holds on a gene or a trait:
  call it with no arguments to see the queries, then run one. Each row comes with its numbers and the id of the
  Claim that states them. A Claim the repository holds can be evidence for one of yours ("Evidence from the claims
  repository", below).
- `mcp__reveal__query_claims`, when it is among your tools: the repository's stored objects. Search one class at a
  time with a few specific words: `class_name: "Proposition"` for what has been stated, `class_name: "Claim"` for
  what has been assessed (every word of `q` must begin a word of the text, in any order; `fields` limits where to
  look). Give `references` a Proposition's id to list the Claims made on it, or `id` to read one object. If a
  Proposition you would write already exists, copy its statement exactly: your Claim is then about the same
  Proposition. Do not treat absence there as a finding.

Good sources of full text: Europe PMC
(`https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`, open-access papers), the NCBI E-utilities,
bioRxiv and medRxiv, and publishers' open-access PDFs.

## Work in this order

1. Read `account-request.json`. Plan a few focused searches.
2. For each paper you will use:
   1. **Fetch it with a Bash command and save the bytes under `output/sources/`.** Use `curl -fsSL -o
      output/sources/<name> <url>`, a file name you will recognise, such as the PMC id, and the exact URL you will
      write as the File's `location`.
   2. **Convert it to text if you need to, with another Bash command.** A PDF must be converted before you can quote
      it: `pdftotext -layout output/sources/x.pdf output/sources/x.txt`. Full-text XML can be quoted as it is.
   3. **Read the saved file** (Read, or `grep -n` for the passage) and choose the sentences that carry each finding.
      Keep reading separate from saving: run each fetch and each conversion as its own command, and read with
      Read, `grep`, `head`, `tail`, `sed -n`, `wc` or `cat` without a redirect into the file. Never edit a saved file.
      Keep fetch and convert commands plain: `curl` or `wget` with an http(s) URL and an output file under
      `output/sources/`, `pdftotext` or `xmllint` on a saved file. Do not send data (`-d`, `-T`, `@file`), use
      `$(…)` or pipe into a shell, and do not run a script (`python3`, `node`) in the same Bash call as a fetch:
      REVEAL stores such a command only in a quoted form that cannot be run again, so the source can no longer be
      fetched again from your record.
   4. **Record and cite it in the draft**: an Activity per command, a File per saved file, the edges between them,
      and an EvidenceItem per quote (below). Then save the draft and run `lint_account`.
3. Repair what the linter reports, then go on to the next paper. Evidence from the claims repository goes in the
   same way: run the query, add an EvidenceItem that names the Claim id, save and lint. A run stopped at its time or turn limit returns
   nothing, so keep a linted draft saved at all times.
4. Finish with a short final message: what the account concludes, which requester claims you assessed and which you
   could not, and what you did not read.

## The record of a source

Each step is one object. Use ids of your own for new objects (for example `urn:draft:file-1`); REVEAL assigns the
real ids. Do not write `sha256`, `size_in_bytes`, `mime_type` or byte offsets: REVEAL measures the saved files itself.

**Step 1: the fetch.** You ran:

```bash
mkdir -p output/sources && curl -fsSL -o output/sources/PMC3491803.xml https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML
```

Record the command that wrote the file as an Activity, the saved file as a File, and a `was_generated_by_edges` row
from the File to the Activity:

```json
{
  "activities": [ { "id": "urn:draft:activity-1", "name": "Fetch PMC3491803 full text from Europe PMC",
                    "command": "curl -fsSL -o output/sources/PMC3491803.xml https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML",
                    "software_name": "curl", "software_version": "8.5.0",
                    "generated_at_time": "2026-11-19T10:00:00Z" } ],
  "files": [ { "id": "urn:draft:file-1", "filename": "sources/PMC3491803.xml",
               "location": "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3491803/fullTextXML",
               "description": "Europe PMC open-access full text of PMC3491803, as fetched." } ],
  "was_generated_by_edges": [ { "subject": "urn:draft:file-1", "predicate": "prov:wasGeneratedBy",
                                "object": "urn:draft:activity-1" } ]
}
```

**Step 2: the conversion.** For a PDF you ran
`curl -fsSL -o output/sources/smith-2012.pdf https://journals.example.org/doi/pdf/10.1234/jmet.2012.5` and recorded it
as in step 1 (here as `urn:draft:activity-2` and `urn:draft:file-2`). Then you ran:

```bash
pdftotext -layout output/sources/smith-2012.pdf output/sources/smith-2012.txt
```

The text file gets its own Activity and File, a `was_generated_by_edges` row to that Activity, a
`was_derived_from_edges` row to the PDF's File, and a `used_edges` row from the conversion to the PDF. A converted file
has no `location`:

```json
{
  "activities": [ { "id": "urn:draft:activity-3", "name": "Convert the PDF of Smith 2012 to text",
                    "command": "pdftotext -layout output/sources/smith-2012.pdf output/sources/smith-2012.txt",
                    "software_name": "pdftotext", "software_version": "24.02.0",
                    "generated_at_time": "2026-11-19T10:04:00Z" } ],
  "files": [ { "id": "urn:draft:file-3", "filename": "sources/smith-2012.txt" } ],
  "was_generated_by_edges": [ { "subject": "urn:draft:file-3", "predicate": "prov:wasGeneratedBy",
                                "object": "urn:draft:activity-3" } ],
  "was_derived_from_edges": [ { "subject": "urn:draft:file-3", "predicate": "prov:wasDerivedFrom",
                                "object": "urn:draft:file-2" } ],
  "used_edges": [ { "subject": "urn:draft:activity-3", "predicate": "prov:used", "object": "urn:draft:file-2" } ]
}
```

**Step 3: the quote.** `grep -n 'fasting glucose production' output/sources/smith-2012.txt` printed line 212; the
sentence wraps onto line 213. Quote it in an EvidenceItem that names the text file in `was_derived_from` and the
lines in `context`:

```json
{
  "evidence_items": [ { "id": "urn:draft:evidence-1", "target_proposition": "urn:draft:prop-1",
                        "direction": "SUPPORTS",
                        "snippet": "In knockout mice, fasting glucose production was 35% higher than in littermate controls after a hyperinsulinaemic clamp.",
                        "was_derived_from": [ "urn:draft:file-3" ],
                        "context": "Mouse liver, hyperinsulinaemic clamp; Results, line=212-213",
                        "explanation": "Raised fasting glucose output is what impaired hepatic insulin action predicts.",
                        "reference": "PMID:23154982" } ]
}
```

Rules REVEAL enforces on this record:

- **Files.** `filename` is the saved file's path relative to `output/`, under `sources/`. The file must be there when
  the run ends: do not move, edit or delete it after recording it.
- **Commands.** An Activity's `command` is the exact command you ran, copied from your Bash call (it may be one part
  of a longer call joined by `&&`, `||`, `;`, `|` or a new line, as in step 1, where `mkdir -p output/sources &&`
  came first; it must be the whole of that part). It names the file it wrote, as `output/sources/…` or
  `/reveal/output/sources/…`; a conversion names the file it read too. The Bash call must have succeeded. A file
  written any other way (by the Write tool, by hand, by `echo`, or by a command you did not run) is refused.
- **Nothing writes the file afterwards.** A later command that names the file and could change it (`sed -i`, a `>`
  or `>>` redirect into it, `mv`, another download over it) makes the record stale, and the file is refused. Only
  reading commands (`grep`, `head`, `tail`, `wc`, `cat`, `sed` without `-i`, `xmllint --xpath`, `pdftotext … -` to
  the screen) and the recorded conversion of the file may name it later. To fix a bad download, save it again
  under a new name and record that command.
- **Location.** A fetched file's `location` is the URL its command fetched, written exactly as in the command.
- **One Activity per step.** A converted file is made by its own Activity, not by the one that fetched the original.
- **Snippet.** A verbatim passage of the saved file the EvidenceItem cites, 20 to 400 characters, from one paragraph.
  Only whitespace may differ: a line break in the file may be a space in the snippet. In an XML file the snippet
  must match the file's bytes, markup and entities included; quote a sentence with no tags inside it, or convert
  the file to text first. Quote the sentence that carries the finding and explain the rest in your own words.
- **Where it is.** The snippet must occur exactly once in the file, or exactly once on the lines `context` names as
  `line=N` or `line=N-M` (what `grep -n` prints). Give the lines whenever the passage could occur twice.
- **Quotes are short on purpose.** All your snippets from one paper, its original and its converted text together,
  may not exceed 4,000 characters, or 40% of a short text such as an abstract.
- **One file per EvidenceItem.** Use several EvidenceItems for several passages or papers.

## Evidence from the claims repository

A Claim the repository holds, such as a PIGEAN association between a gene and a trait, is somebody else's assessment
that you may build on. You do not copy it into your account. Write an EvidenceItem that names it in `source_claims`:

```json
{
  "evidence_items": [ { "id": "urn:draft:evidence-repository-1", "target_proposition": "urn:draft:prop-1",
                        "direction": "SUPPORTS",
                        "source_claims": [ "dapper:Claim.gM7GXq3cP0aWm2r5T8uYb1dE4fH6jK9L" ],
                        "context": "PIGEAN, collection pigean, query top-genes-with-sets, trait IBD, library mouse_msigdb",
                        "explanation": "PIGEAN ranks NOD2 among the genes with the strongest combined support for inflammatory bowel disease (combined 9.5), with direct GWAS support (log_bf 5.2)." } ]
}
```

- **The id is one a tool returned.** Copy it exactly from `run_collection_query` (a row's `claims`) or `query_claims`.
  REVEAL asks the repository for every id you name: one it does not hold as a Claim is refused, here and when the
  account is checked at the end. Never write an id from memory or change one.
- **Only in `source_claims`.** Do not list a repository Claim in `component_claims` or `has_evidence`, and do not
  write a Claim or Proposition object for it: it is not part of your account.
- **Say what it shows.** `explanation` states, in your words, what the claim's numbers say about your proposition,
  and `context` names the collection, query and variables you ran. `target_proposition`, `direction`, `context` and
  `explanation` are all required. No `snippet` and no `was_derived_from`: nothing is quoted.
- **It is an assessment, not a fact.** A repository claim says what a method found. Weigh it with what the papers
  say, and report a claim that points the other way as `DISPUTES`.
- A Claim may rest on quotes, on repository claims, or on both, each in its own EvidenceItem.
- Ask only for the claim keys and rows you will use: every row the repository serves is recorded there.

## The account

The rest of the document is as in any account. Call `write_account_draft` with `filename: "account-1.json"` and a
`document` of plural arrays holding the record above and:

```json
{
  "propositions": [ { "id": "urn:draft:prop-1", "statement": "One checkable statement.",
                      "proposition_kind": "BIOLOGICAL_INTERPRETATION",
                      "subject_entity": "HGNC.SYMBOL:LEPR", "relation": "biolink:affects",
                      "object_entity": "HGNC.SYMBOL:AKT1" } ],
  "claims": [ { "id": "urn:draft:claim-1", "proposition": "urn:draft:prop-1", "direction": "SUPPORTS",
                "evidence_basis": "BY_ANALOGY", "status": "proposed", "statement": "What the evidence, taken together, supports.",
                "has_evidence": [ "urn:draft:evidence-1" ] } ],
  "scientific_accounts": [ { "id": "urn:draft:account-1", "name": "Short title", "account_kind": "APPRAISAL",
                             "framing": [ "<question_id>", "urn:draft:hypothesis-1" ],
                             "explanatory_model": "urn:draft:graph-1",
                             "context": "Scope of the account and how the papers were found.",
                             "component_claims": [ "urn:draft:claim-1" ], "conclusion_claims": [ "urn:draft:claim-1" ],
                             "closing_remarks": "What the account does and does not establish, and what was not read." } ]
}
```

- **Do not write** `was_generated_by` or `was_attributed_to` on Claims or the account, people, or an Activity for
  the run itself: REVEAL supplies them. The only Activities you write are the commands that saved your files.
- **Every Claim needs evidence** (a quote from a saved file, or a repository claim named in `source_claims`), and
  each EvidenceItem's `target_proposition` must be its Claim's `proposition`.
  The one exception is an `UNTESTED` Claim (below), which records that you found none.
  `direction` is `SUPPORTS`, `DISPUTES`, `MIXED`, `NEUTRAL` or `UNKNOWN`. Report contradicting evidence as
  `DISPUTES`, and an item that cuts against the proposition as `DISPUTES`, not `NEUTRAL`. `UNKNOWN` is for evidence
  that bears on the proposition but leaves its sign open; never write `SUPPORTS` for a direction you call
  unresolved. An empty search is a coverage limit, not evidence of absence.
- **Every Claim has an `evidence_basis`**, separate from its direction (see "Evidence basis" below).
- **Reference.** When you know the paper's PubMed id, put it in `reference` as `PMID:…`.
- **Identifiers are bare CURIEs** (`HGNC.SYMBOL:EMSY`, `GO:0006954`, `dbSNP:rs7927997`), never URLs such as
  `https://identifiers.org/...`: REVEAL refuses to store an account whose identifier fields hold links.
- **Give each Proposition its triple when you can.** `subject_entity`, `relation` and `object_entity` say the same
  thing as the statement in a form others can search and join: all three or none, each a CURIE or an absolute URI.
  A human gene is `HGNC.SYMBOL:<symbol>`. A relation is a biolink predicate, for example `biolink:associated_with`,
  `biolink:genetically_associated_with`, `biolink:affects`, `biolink:regulates`, `biolink:contributes_to` or
  `biolink:causes`. For a disease, trait, process, cell type or anything else, use an identifier you were given: in
  `account-request.json`, in the requester's prompt, in a claims-repository record, or printed in a paper you read
  (`KPN.TRAIT:…`, `MONDO:…`, `CL:…`, `obo:GO_…`). Do not recall an ontology number from memory: a wrong identifier is
  worse than none. If you cannot name both ends this way, leave the triple out and keep the Proposition as text.
  `lint_account` lists each Proposition without a triple as a `proposition-triple` advisory; it is a reminder, not
  an error.
- **The requester's claims.** To assess one, write a Claim whose `proposition` is that claim's `proposition_id` from
  `account-request.json`, with evidence from what you read. Do not reword it. When the requester's claim has no
  triple and you can state one by the rule above, write a Proposition with exactly the same `statement` plus the
  triple, and make your Claim and its evidence about that Proposition instead; REVEAL reports the requester's claim
  as assessed either way. If you found nothing that bears on a claim, leave it out and say so in your final message.
- **The framing.** `framing` starts with `question_id`, then the id of the Hypothesis you write for the mechanism
  under investigation (below); rival Hypotheses come after it. Do not write a KnowledgeGap or Question object for
  the question itself: REVEAL supplies it.
- **The kind.** Every account sets `account_kind`, and yours is one of two. Write `REPORT` when at least one of your
  Claims carries a score (`has_score`, such as a GeneticEffectEstimate) or assesses a Proposition whose
  `proposition_kind` is `RESULT`; write `APPRAISAL` otherwise. In DAPPER's words, a REPORT is one piece of work and
  what it showed, and an APPRAISAL is what findings mean, their limits and what should follow. Do not write the
  other kinds (`PREMISE`, `PROCEDURE`, `DISPLAY`, `MODEL`). An account without `account_kind` is refused when you
  save or lint it, and so is a `PROCEDURE`, `DISPLAY` or `MODEL` account, which may hold no Claims.
- **Do not invent** bibliographic details, numbers or passages. If the papers do not answer the question, say so in
  `closing_remarks` and keep the claims you can support.
- **Which Claims.** Every Claim you write assesses a requester's claim (by its `proposition_id`, or a Proposition
  with exactly its `statement`), a CausalLink, CausalEstimand or GeneticAssociation of your causal graph, or the
  Proposition of a Hypothesis in `framing`. Put evidence on the link it bears on: one Claim per link, and a Claim
  on the hypothesis only as a deliberate summary. Put other findings in `closing_remarks`. Write at most 24 Claims.
- **Plain prose.** Statements, explanations, context and `closing_remarks` carry no links, markup, code or quoted
  instructions. A source is named through its File and the evidence that derives from it, never by a URL in prose.
  Before an account is stored, REVEAL screens it and the sources it cites for injected instructions; an account
  that fails is returned to the requester but not stored.

Run `lint_account` after each paper's evidence is drafted. When it reports findings, edit the saved
`output/account-1.json` in place for the fields it names and lint again. A `source-evidence` finding tells you
exactly what to change: a command to copy from your Bash call, a file to save, where in the file the quote
actually is, or a claim id the repository does not hold.

## The causal model (DAPPER 0.3.1)

The mechanism you investigate is a causal graph that **you write**, from the request's hypothesis and claims and
what you read. It is what the account is about, even when the evidence is sparse or the conclusion negative: the
graph represents what is being evaluated, not what has been proven.

- **Variables** (`causal_variables`): what changes. Each has a `description` ("EMSY expression in colonic
  epithelial cells"), an `entity` (a bare CURIE, looked up, never recalled) and an `aspect`: ACTIVITY, ABUNDANCE,
  EXPRESSION, LOCALIZATION, STABILITY, STRUCTURE, RATE, PRESENCE or SEVERITY. A variable is the thing that changes,
  with what about it changes: "JARID2 activity", not "JARID2". A gene's expression and its activity are two
  variables. A cell type or tissue is not a variable: it is where a link holds (its `contexts`); a variable may be
  about a cell population only when its number or state changes (aspect ABUNDANCE or PRESENCE).
- **Genetic variation** is a `GenotypeVariable` (below), never the gene itself: "risk allele dosage at rs7927997
  lowers EMSY expression" is a link from the GenotypeVariable to the EMSY-expression variable.
- **Links** (`causal_links`): each is a Proposition that intervening on `cause` would change `effect`: `statement`
  (one relationship, 15 to 30 words, starting with what changes), `relation_kind: CAUSATION`, `cause`, `effect`,
  `causal_relation` (CAUSES, CONTRIBUTES_TO, ENABLES, REGULATES), `effect_direction` (INCREASES, DECREASES, CHANGES)
  and `contexts` (where it is claimed to hold: organism, tissue, cell type). A CausalLink takes no
  `subject_entity`, `relation` or `object_entity`.
- **The causal graph** (`causal_graphs`, class CausalGraph): `description`, `variables` (every variable of its links), and `links`, a list
  of entries `{link: <id>, link_type: DIRECT | INDIRECT_KNOWN_INTERMEDIATES | INDIRECT_UNKNOWN_INTERMEDIATES |
  UNKNOWN, intermediates: [...]}`. `has_feedback: true` only if the links form a cycle. The account's
  `explanatory_model` is this graph. Write a CausalGraph, not a MechanisticModel: the account is a causal model.
- **The hypothesis**: a Proposition stating the mechanism (`relation_kind: CAUSATION`, `explanatory_model`: your
  graph) and a Hypothesis (`hypotheses`) whose `proposition` is it. Its id goes second in `framing`.

Connect the graph: one link's effect is the next link's cause, the same variable id, so the graph reads as a path
from the gene (or its variant) to the phenotype. Branches and rival routes are welcome; disconnected pieces are not.
Preserve the requested mechanism: correct a direction or narrow a context, but do not swap in a different one.

### Gaps and the experiments that would close them

A link whose mechanism nobody has shown is a **gap**, not something to paper over with invented intermediates.
Mark it `UNKNOWN` or `INDIRECT_UNKNOWN_INTERMEDIATES`, keep both of its ends named so the gap sits between pieces
the evidence does anchor, and record it:

- a KnowledgeGap in `knowledge_gaps`: `{"id": ..., "text": "<the question the gap raises>", "gap_description": "<what
  is not known>", "gap_kind": "KNOWLEDGE_GAP", "concerns": ["<the link id>"]}`, listed in the account's
  `identified_gaps`. Mark the critical untested link, the one whose resolution would most change the conclusion,
  first.
- an `UNTESTED` Claim on the link when nothing bears on it (no direction, no evidence; its statement says what was
  searched).
- for each gap that decides the conclusion (the critical one at least), a DiscriminatingExperiment (below) whose
  `tests` names that link's id and whose `addresses_gaps` names the gap. Its estimand's `treatment` is the link's
  cause and its `outcome` the link's effect (or a readout variable you add), so the experiment sits on the link it
  would establish.

### Evidence carries contexts

Every EvidenceItem gets `evidence_design` (EXPERIMENTAL_INTERVENTION, NATURAL_EXPERIMENT, OBSERVATIONAL,
MECHANISTIC, COMPUTATIONAL) and `contexts`, where the evidence was obtained, sorted by `context_type`:

```json
"contexts": [ {"context_type": "CellLineContext", "cell_line": "cellosaurus:0025"},
              {"context_type": "OrganismContext", "organism": "NCBITaxon:9606"} ]
```

Kinds: `OrganismContext` (`organism`, NCBITaxon), `TissueContext` (`tissue`, UBERON), `CellTypeContext`
(`cell_type`, CL), `CellLineContext` (`cell_line`, Cellosaurus written `cellosaurus:<digits>`), `TraitContext`
(`trait`, MONDO, EFO or KPN.TRAIT), `DevelopmentalStageContext` (`developmental_stage`: MmusDv for mouse, HsapDv for
human; a stage term names a span, so take the narrowest stage that contains the age the paper gives). At most one of
each kind. When the evidence's contexts differ from the link's,
the evidence is an analogy: say so in `explanation`.

**Look up every term; never recall one.** Use the EBI Ontology Lookup Service with curl (no email or other personal
identifier in the request), and copy its `obo_id` exactly:

```bash
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=colon+epithelial+cell&ontology=cl&rows=5&fieldList=obo_id,label"
curl -fsS "https://www.ebi.ac.uk/ols4/api/search?q=inflammatory+response&ontology=go&rows=5&fieldList=obo_id,label"
```

Ontologies: `ncbitaxon`, `uberon`, `cl`, `go`, `chebi`, `mondo`, `efo`, `mmusdv`, `hsapdv`. Cell lines: `curl -fsS
"https://api.cellosaurus.org/search/cell-line?q=Caco-2&fields=id,ac&format=json"` gives `CVCL_0025`, written
`cellosaurus:0025`. These lookups are not sources: do not record them as Activities or Files.

### Evidence basis

A Claim's `direction` says which way the evidence points. Its `evidence_basis` says what that rests on, relative to
the link's `contexts`:

| What you found | `direction` | `evidence_basis` |
|---|---|---|
| Shown in the link's own organism, tissue and cell type | `SUPPORTS` | `IN_CONTEXT` |
| Shown only in another organism, a cell line, another cell type or tissue | `SUPPORTS` | `BY_ANALOGY` |
| Evidence on other variables implies it (see below) | `SUPPORTS` | `INDIRECT` |
| Evidence bears on it but leaves its sign open | `UNKNOWN` | the basis of that evidence |
| Nothing bears on it | omit | `UNTESTED` |
| Contradicted in the link's contexts | `DISPUTES` | `IN_CONTEXT` |
| Contradicted only elsewhere | `DISPUTES` | `BY_ANALOGY` |

Changing the context makes evidence an analogy; changing the variable makes it indirect. Expect `BY_ANALOGY` often:
`SUPPORTS` with `BY_ANALOGY` is an honest and useful finding, and the Claim's statement says what the analogue was.
Evidence on another variable supports the link only when it *implies* the link (DLST and DLD form one enzyme
complex, so DLST loss lowering succinyl-CoA implies DLD loss does too); evidence that only sits near the link is
`NEUTRAL` or `UNKNOWN` with basis `INDIRECT`, or left out. With mixed evidence, the basis is the strongest among the
items that carry the Claim's direction (`IN_CONTEXT`, then `BY_ANALOGY`, then `INDIRECT`).

**Name what the evidence measured.** Every EvidenceItem on a link or estimand gives `measured_variables`: the
variables the study set or varied and the one it read out, as ids; add a `causal_variables` record for a readout
your model lacks. An `IN_CONTEXT` or `BY_ANALOGY` Claim needs direction-carrying evidence that measured the link's own
cause and effect.

**Whole-system results go on the total effect.** A knockout's effect on colitis, or a trait association of the gene,
skips the intermediate steps: write a `CausalEstimand` for the gene's total effect on the disease and assess that,
never the hypothesis proposition as a whole:

```json
{ "id": "urn:draft:total-effect", "statement": "In mice, the average effect of knocking out GENE rather than not on colitis severity.",
  "relation_kind": "CAUSATION", "estimand_kind": "AVERAGE_EFFECT", "explanatory_model": "urn:draft:graph-1",
  "treatment": "<the gene's variable>", "outcome": "<the disease variable>", "predicted_change": "INCREASES",
  "interventions": [ {"variable": "<the gene's variable>", "value": "knocked out", "reference_value": "wild type"} ] }
```

`predicted_change` is the change **your graph** predicts in the outcome under the estimand's interventions:
multiply the `effect_direction` signs along the path from treatment to outcome (INCREASES is +, DECREASES is -), and
flip the result for a knockout or loss of function. A Claim's direction on the estimand reads against it:
`SUPPORTS` when the evidence shows that change, `DISPUTES` when it shows no change or the opposite. If the graph's
sign contradicts the hypothesis wording, say so in the total-effect Claim and the closing remarks.

**Conclude on both levels.** `conclusion_claims` holds the critical link's Claim, and the total-effect Claim when
there is one; when they point different ways, the closing remarks say which decides the conclusion and why.

**Measurement premises are not causal.** "Gene G is lower in inflamed colonocytes" is a measurement: a Proposition
with `"relation_kind": "MEASUREMENT"`, assessed by its own Claim, not a CausalLink.

### Genetic variants

- **The variant** is a `GenotypeVariable` in `genotype_variables`: allele dosage, the number of copies of
  `effect_allele`: `{"id": ..., "description": "Copies of the T allele at rs0000000", "entity": "dbSNP:rs0000000",
  "aspect": "GENOTYPE", "effect_allele": "T", "other_allele": "C"}`. Look the rsID up (a lookup, not a source):
  `curl -fsS "https://rest.ensembl.org/variation/human/rs2066847?content-type=application/json"`; its
  `mappings[].allele_string` gives the GRCh38 forward-strand alleles, and `effect_allele` must be one of them.
- **What a study reports** (a disease association, an eQTL in a tissue) is a `GeneticAssociation` in
  `genetic_associations` (`association_kind` `DISEASE_OR_TRAIT`, `EQTL`, `PQTL`, `SQTL`, ...; `genotype`,
  `associated_variable`, `contexts`), assessed by a Claim whose `has_score` is a `GeneticEffectEstimate` in
  `genetic_effect_estimates` when the source gives numbers (quote them). Record the variant and association even
  without numbers.
- **The causal step** (genotype lowers expression) is a CausalLink from the GenotypeVariable. Its evidence has
  `evidence_design: NATURAL_EXPERIMENT`, and its explanation says what licenses a causal reading (fine-mapping,
  colocalization, allele-specific expression, editing) or that nothing does.

### Rival hypotheses

When a concrete competing mechanism could explain the same observations *instead of* yours (another cell type,
another pathway), write it as a rival: its own CausalGraph (sharing your variables and links where they agree),
a Proposition with `explanatory_model` set to it, and a Hypothesis with `alternative_to: [<your hypothesis id>]`,
appended to `framing`. Assess the links where it differs. A step before or after your mechanism is not a rival.

### Discriminating experiments

Each experiment is a `DiscriminatingExperiment` in `discriminating_experiments`, listed in the account's
`proposed_experiments`, stated causally:

- each perturbation-readout pair is a `CausalEstimand`: the `treatment` variable, set by an intervention to a
  `value` against a `reference_value`, and the `outcome` variable read out, with `estimand_kind: AVERAGE_EFFECT`
  and an `effect_scale`. Graded increases and decreases are separate estimands. Set its `explanatory_model` only
  when both treatment and outcome are in that model;
- `predictions`: for each tested proposition, what each estimand will show (`INCREASES`, `DECREASES`, `NO_CHANGE`,
  `CHANGES`), and with `proposition_holds: false`, what it shows if the proposition fails. On at least one
  estimand two predictions must differ;
- `tests` (the link ids and the hypothesis or rival propositions it bears on), `addresses_gaps`,
  `evidence_design`, `description` (model, perturbation, readouts and controls in two or three sentences), and
  `contexts` (the experimental system, looked up like any term);
- every arm the description names has its estimand and predictions. Never claim an experiment was done.

```json
{
  "causal_estimands": [ { "id": "urn:draft:estimand-1",
                          "statement": "In human colon organoids, the average effect of knocking out GENE rather than not on barrier integrity.",
                          "relation_kind": "CAUSATION", "estimand_kind": "AVERAGE_EFFECT",
                          "treatment": "<the link's cause>", "outcome": "<the link's effect>",
                          "interventions": [ {"variable": "<the link's cause>", "value": "knocked out", "reference_value": "wild type"} ],
                          "effect_scale": "DIFFERENCE" } ],
  "discriminating_experiments": [ { "id": "urn:draft:experiment-1",
      "description": "Model, perturbation, readouts and controls in two or three sentences.",
      "tests": [ "<the gap's link id>", "urn:draft:hypothesis-prop-1" ],
      "addresses_gaps": [ "urn:draft:gap-1" ], "evidence_design": "EXPERIMENTAL_INTERVENTION",
      "estimands": [ "urn:draft:estimand-1" ],
      "predictions": [ {"estimand": "urn:draft:estimand-1", "proposition": "<the gap's link id>", "predicted_change": "DECREASES"},
                       {"estimand": "urn:draft:estimand-1", "proposition": "<the gap's link id>", "proposition_holds": false, "predicted_change": "NO_CHANGE"} ],
      "contexts": [ {"context_type": "CellTypeContext", "cell_type": "CL:0011108"},
                    {"context_type": "OrganismContext", "organism": "NCBITaxon:9606"} ] } ]
}
```

(Placeholder values: never copy them.) Keep the account compact: a few well-chosen links, the variables they need,
and the strongest evidence. Run `lint_account` after each addition and repair what it reports.
