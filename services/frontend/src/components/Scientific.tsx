"use client";
import { onWorkspaceChange } from "@/lib/workspace-events";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api, messageOf, type Schema } from "@/lib/client";
import { AccountLoading, AccountNavigation } from "./AccountLoading";
import { LoadingPulse, LoadingSurface } from "./LoadingSurface";
import { ParagraphActivity } from "./ParagraphActivity";
import { AccountPublication } from "./AccountPublication";
import { useIdentity } from "./Session";
import { paragraphStateFromJob } from "@/lib/paragraph-state";
import { sourceDownloadPath } from "@/lib/source-download";
import { ReferenceArchiveBanner, ReferenceBadge, requestSettings } from "./ReferenceArchive";
import { CitationReference } from "./CitationReference";
import { AccountGraph } from "./AccountGraph";
import { AccountLineage, ClaimDatasets, MechanismLink, useAccountLineage, type AccountLineageState } from "./AccountLineage";
import { inputRoleLabel, type AccountGraphNode } from "@/lib/account-graph";
import { publicSourceHref } from "@/lib/provenance-view";
import { traitPageHref } from "@/lib/factor-links";
import { OrganizationBadge } from "./OrganizationBadge";
import "./scientific.css";
import { accountGap } from "@/lib/account-gap";

type Document = Schema<"DapperDocument">;
type Claim = Schema<"DapperClaim">;
type Proposition = Schema<"DapperProposition">;
const human = (value?: string | null) => value ? value.toLowerCase().replaceAll("_", " ").replace(/^./, c => c.toUpperCase()) : "Not specified";
const accountHref = (id: string) => `/accounts/${encodeURIComponent(id)}`;
const claimHref = (id: string, accountId?: string | null) => `/claims/${encodeURIComponent(id)}${accountId ? `?account=${encodeURIComponent(accountId)}` : ""}`;
const objectHref = (id: string) => `/id/${encodeURIComponent(id)}`;
const recordNodes = (document: Document) => Object.values(document).flatMap<unknown>(value => Array.isArray(value) ? value : []).filter(value => value && typeof value === "object" && "id" in value) as { id: string; name?: string | null }[];
const entityLabel = (document: Document, id?: string | null) => !id ? "Not specified" : recordNodes(document).find(node => node.id === id)?.name || (/^(urn:cfde:gene:|gene:)/.test(id) ? id.split(":").at(-1)! : id);
const entityKind = (id?: string | null) => !id ? null : /^(urn:cfde:gene:|gene:)/.test(id) ? "Gene" : id.startsWith("dapper:GeneSet.") ? "Gene set" : /^(dapper:Mechanism\.|factor:)/.test(id) ? "mechanism" : /^(urn:cfde:trait:|trait:|KPN.TRAIT:)/.test(id) ? "trait" : null;
function relationship(proposition?: Proposition) {
  const subject = entityKind(proposition?.subject_entity), object = entityKind(proposition?.object_entity);
  if (subject && object) return `${subject} → ${object}`;
  return proposition?.relation ? human(proposition.relation.split(/[\/#:]/).at(-1)?.replaceAll("-", " ")) : "Unspecified relationship";
}

export function Tabs({ labels, value, onChange, pending }: { labels: string[]; value: string; onChange: (value: string) => void; pending?: string }) {
  const id = useId();
  return <div className="reading-tabs" role="tablist" aria-label="Reading view">{labels.map((label, i) => <button key={label} role="tab" id={`${id}-${i}`} aria-label={label} aria-describedby={pending === label ? `${id}-pending-${i}` : undefined} aria-selected={value === label} tabIndex={value === label ? 0 : -1} onClick={() => onChange(label)} onKeyDown={e => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return; e.preventDefault();
    const index = e.key === "Home" ? 0 : e.key === "End" ? labels.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + labels.length) % labels.length;
    onChange(labels[index]); document.getElementById(`${id}-${index}`)?.focus();
  }}>{label}{pending === label && <><span className="statement-progress" aria-hidden="true"><LoadingPulse /></span><span id={`${id}-pending-${i}`} className="sr-only">Preparing cited research statement</span></>}</button>)}</div>;
}
function useAccount(id: string) {
  const { me, ready, status } = useIdentity();
  const binding = `${id}:${me?.user_id || "visitor"}:${status.canClaim}`;
  const [loaded, setLoaded] = useState<{ binding: string; value: Schema<"AccountResult"> } | null>(null);
  const [failure, setFailure] = useState<{ binding: string; message: string } | null>(null);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    if (!ready) return;
    let active = true;
    setFailure(null);
    const load = async () => { try { const value = await api.account(id); if (!active) return; setLoaded({ binding, value }); setFailure(null); } catch (error) { if (active) setFailure({ binding, message: messageOf(error) }); } };
    void load(); return () => { active = false; };
  }, [id, binding, ready, refresh]);
  useEffect(() => onWorkspaceChange((reset, event) => {
    if (reset) { setLoaded(null); return; }
    if (!event || event.collections.some(collection => ["accounts", "catalog", "identity"].includes(collection))) setRefresh(value => value + 1);
  }), []);
  // Keep an already loaded account readable during a status refresh, while
  // never displaying a previous account's data or errors after navigation.
  return { result: ready && loaded?.binding === binding ? loaded.value : null, error: ready && failure?.binding === binding ? failure.message : "",
    reload: () => { setLoaded(null); setRefresh(n => n + 1); }, retry: () => setRefresh(n => n + 1) };
}
function AccountRefreshError({ error, onRetry }: { error: string; onRetry: () => void }) {
  return error ? <div className="error account-refresh-error" role="alert"><span>{error}</span><button onClick={onRetry}>Retry</button></div> : null;
}
function paragraphStatus(state: Schema<"ParagraphState">) {
  if (["cancel_requested"].includes(state.status)) return "Stopping statement generation…";
  return ({ succeeded: "Cited statement ready", queued: "Preparing cited statement…", running: "Preparing cited statement…", failed: "Statement needs attention", cancelled: "Statement stopped", not_requested: "Statement not requested" })[state.status];
}
export function AccountPreview({ id }: { id: string }) {
  const { result, error, reload, retry } = useAccount(id);
  const account = result?.document.scientific_accounts?.find(item => item.id === id);
  if (!result || !account) return <section className="account-preview" aria-label="Scientific account"><LoadingSurface compact title={error || result ? "Account preview is unavailable" : "Opening your saved account"} description="Retrieving its conclusions and associated claims." error={error || (result ? "The saved document did not contain the requested account." : undefined)} onRetry={reload} rows={1} /></section>;
  const claims = result.document.claims?.filter(item => (account.component_claims || []).includes(item.id)) || [];
  const evidence = new Set(claims.flatMap(claim => claim.has_evidence || []));
  return <section className="account-preview" aria-label="Scientific account"><div className="account-preview-heading"><h3>Scientific account</h3><span className="account-preview-state"><ReferenceBadge archive={result.archive} />Saved</span></div><AccountRefreshError error={error} onRetry={retry} /><article className="account-result"><h4>{account.name || "Scientific account"}</h4><p className="account-result-closing">{account.closing_remarks || account.context}</p><div className="account-facts"><span><b>{account.component_claims?.length || 0}</b> {account.component_claims?.length === 1 ? "claim" : "claims"}</span><span><b>{evidence.size}</b> evidence {evidence.size === 1 ? "item" : "items"}</span></div><div className="account-result-actions"><Link className="inspect-account" href={accountHref(id)}>View account <span aria-hidden="true">↗</span></Link><div className="account-parts"><Link href={`${accountHref(id)}?view=statement`}>Research statement</Link><span className="account-paragraph-status" role="status">{paragraphStatus(result.research_statement)}</span></div></div></article></section>;
}

type ReadingState = { tab: string; claimsOpen: boolean; expanded: string | null; search: string; relationship: string; filtersOpen: boolean };
const defaultReading: ReadingState = { tab: "Overview", claimsOpen: false, expanded: null, search: "", relationship: "All", filtersOpen: false };
function useReadingState(id: string) {
  const requestedView = useSearchParams().get("view");
  const [view, setView] = useState<ReadingState>(defaultReading), [loaded, setLoaded] = useState("");
  useEffect(() => {
    let saved: Partial<ReadingState> = {};
    try { const raw = JSON.parse(sessionStorage.getItem(`reveal.account-reading.${id}`) || "{}"); saved = { claimsOpen: raw.claimsOpen === true, expanded: typeof raw.expanded === "string" ? raw.expanded : null, search: typeof raw.search === "string" ? raw.search : "", relationship: typeof raw.relationship === "string" ? raw.relationship : "All", filtersOpen: raw.filtersOpen === true }; } catch { /* Reading preferences are optional. */ }
    // Fresh account navigation starts at Overview; only an explicit link picks a tab.
    if (requestedView === "statement") saved.tab = "Research Statement";
    if (requestedView === "conclusions") saved.tab = "Conclusions";
    if (requestedView === "overview") saved.tab = "Overview";
    if (requestedView === "lineage") saved.tab = "Data lineage";
    setView({ ...defaultReading, ...saved }); setLoaded(id);
  }, [id, requestedView]);
  useEffect(() => { if (loaded === id) { try { const { tab: _tab, ...preferences } = view; sessionStorage.setItem(`reveal.account-reading.${id}`, JSON.stringify(preferences)); } catch { /* Storage may be unavailable. */ } } }, [id, loaded, view]);
  return { view, update: (patch: Partial<ReadingState>) => setView(previous => ({ ...previous, ...patch })) };
}
export function AccountView({ id, embedded = false }: { id: string; embedded?: boolean }) {
  const { result, error, reload, retry } = useAccount(id), { view, update } = useReadingState(id), lineage = useAccountLineage(id);
  const account = result?.document.scientific_accounts?.find(item => item.id === id);
  const claims = account?.component_claims?.flatMap(claimId => result?.document.claims?.find(claim => claim.id === claimId) || []) || [];
  const proposition = (claim: Claim) => result?.document.propositions?.find(item => item.id === claim.proposition);
  const groups = ["All", ...new Set(claims.map(claim => relationship(proposition(claim))))];
  const terms = view.search.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const visible = claims.filter(claim => (view.relationship === "All" || relationship(proposition(claim)) === view.relationship) && terms.every(term => `${claim.statement || ""} ${proposition(claim)?.statement || ""} ${relationship(proposition(claim))}`.toLocaleLowerCase().includes(term)));
  const expandedVisible = !view.expanded || visible.some(claim => claim.id === view.expanded);
  useEffect(() => { if (result && !expandedVisible) update({ expanded: null }); }, [result, expandedVisible]); // Filtered-out claims must not reopen invisibly.
  const returnFocus = useRef(false);
  useEffect(() => { if (result && view.tab === "Conclusions" && view.expanded && !returnFocus.current) { returnFocus.current = true; requestAnimationFrame(() => document.getElementById(`claim-toggle-${view.expanded}`)?.focus({ preventScroll: true })); } }, [result, view.tab, view.expanded]);
  if (!result) return <AccountLoading key={id} embedded={embedded} error={error} onRetry={reload} />;
  if (!account) return <AccountLoading key={id} embedded={embedded} error="The saved document did not contain the requested account." onRetry={reload} />;
  const gapId = accountGap(account);
  const gap = result.document.knowledge_gaps?.find(item => item.id === gapId) || result.document.questions?.find(item => item.id === gapId);
  const mechanisms = result.document.mechanisms || [];
  const model = [...(result.document.causal_graphs || []), ...(result.document.mechanistic_models || [])].find(item => item.id === account.explanatory_model);
  const claimsBody = `claims-${id}`, filtersId = `filters-${id}`;
  return <section className={`scientific account-study ${embedded ? "embedded" : ""}`} aria-label="Scientific account">
    {!embedded && <><AccountNavigation /><header className="account-gap"><p className="gap-source">{gap ? `${gap.id.startsWith("dapper:KnowledgeGap.") ? "Knowledge gap" : "Question"}${gap.scope ? ` · ${gap.scope}` : ""}` : "Scientific account"}</p><div className="account-gap-heading"><h1>{gap?.text || account.name || "Scientific account"}</h1><AccountPublication key={id} id={id} publication={result.publication} onRefresh={retry} /></div>{!!mechanisms.length && <div className="account-mechanisms" aria-label="Mechanism records">{mechanisms.map(mechanism => <MechanismLink key={mechanism.id} className="account-mechanism" id={mechanism.id} from={accountHref(id)} title={mechanism.id}>{mechanism.name || "Mechanism record"}</MechanismLink>)}</div>}{model && <Link className="account-mechanism" href={objectHref(model.id)}>{model.name || "Causal graph"}</Link>}</header></>}
    {result.archive && <ReferenceArchiveBanner archive={result.archive} subject="scientific account" gapId={result.archive.gap?.id || gapId} settings={requestSettings(result.archive)} />}
    <AccountRefreshError error={error} onRetry={retry} />
    {embedded && <div className="account-embedded-tools"><AccountPublication key={id} id={id} publication={result.publication} onRefresh={retry} /></div>}
    <Tabs labels={["Overview", "Conclusions", "Research Statement", "Data lineage"]} pending={["queued", "running", "cancel_requested"].includes(result.research_statement.status) ? "Research Statement" : undefined} value={view.tab} onChange={tab => update({ tab })} />
    <div role="tabpanel" aria-label={view.tab}>
    {view.tab === "Overview" ? <AccountGraph key={id} result={result} onReload={reload} inspector={(node, snapshot) => <ScientificInspector key={node.objectId} node={node} result={snapshot} lineage={lineage} />} /> : view.tab === "Data lineage" ? <AccountLineage lineage={lineage} accountId={id} claimHref={claim => claimHref(claim, id)} /> : <section className="account-summary" aria-label="Account synthesis"><h2>{account.name || "Scientific account"}</h2>{view.tab === "Conclusions" ? <><p className="account-conclusions">{account.closing_remarks || "This account has no separate closing synthesis. Inspect its component claims and scope below."}</p><details className="scope-disclosure"><summary>Approach and scope</summary><p>{account.context}</p>{account.assumptions?.map(assumption => <p key={assumption}>{assumption}</p>)}</details><Attribution document={result.document} ids={account.was_attributed_to} />{!result.coverage.complete && <p className="notice">This source view is bounded. Missing records are not evidence of absence.</p>}</> : <ParagraphView key={`${id}:${result.publication?.can_manage === true}`} state={result.research_statement} accountId={id} onRefresh={retry} canManage={result.publication?.can_manage === true} />}</section>}
    {view.tab === "Conclusions" && <section className="account-claims-section"><button className="account-claims-toggle" aria-expanded={view.claimsOpen} aria-controls={claimsBody} onClick={() => update({ claimsOpen: !view.claimsOpen })}><span>Associated claims <small>{claims.length}</small></span><span className="claims-toggle-caret" aria-hidden="true">⌄</span></button>
      <div id={claimsBody} className="account-claims-body" hidden={!view.claimsOpen}><span className="sr-only" role="status">{visible.length} of {claims.length} matching claims</span><div className="claim-search-toolbar"><label className="claim-search"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4 4" /></svg><input type="search" aria-label="Search associated claims" placeholder="Search claims…" value={view.search} onChange={event => update({ search: event.target.value })} /></label><button className={`claim-filter-toggle ${view.relationship !== "All" ? "has-filter" : ""}`} aria-expanded={view.filtersOpen} aria-controls={filtersId} aria-label={view.relationship === "All" ? "Filters" : `Filters, ${view.relationship} selected`} onClick={() => update({ filtersOpen: !view.filtersOpen })}><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M3 7h4m4 0h10M3 17h10m4 0h4" /><circle cx="9" cy="7" r="2" /><circle cx="15" cy="17" r="2" /></svg>Filters{view.relationship !== "All" && <span className="claim-filter-count">1</span>}</button></div><div id={filtersId} className="claim-filters" role="group" aria-label="Filter by relationship" hidden={!view.filtersOpen}>{groups.map(group => <button key={group} aria-pressed={view.relationship === group} onClick={() => update({ relationship: group })}>{group}</button>)}</div>
        <div className="account-claim-results">{visible.map(claim => <article className={`account-claim-card ${view.expanded === claim.id ? "is-expanded" : ""}`} key={claim.id}><button id={`claim-toggle-${claim.id}`} className="account-claim-option" aria-expanded={view.expanded === claim.id} aria-controls={`claim-inline-${claim.id}`} onClick={() => update({ expanded: view.expanded === claim.id ? null : claim.id })}><span className="claim-ref">C{claims.indexOf(claim) + 1}</span><span><span className="claim-option-text">{proposition(claim)?.statement || claim.statement || claim.proposition}</span><span className="claim-option-meta"><span>{relationship(proposition(claim))}</span><span>{claim.has_evidence?.length || 0} evidence items</span></span></span><span className="claim-selection-caret" aria-hidden="true">⌄</span></button><div id={`claim-inline-${claim.id}`} className="claim-inline-body" hidden={view.expanded !== claim.id}><p className="claim-inline-assessment">{claim.statement || "No separate assessment text was supplied."}</p><div className="claim-inline-status"><span>{human(claim.direction)}</span><span>{claim.status ? human(claim.status) : "Review status not specified"}</span></div><div className="claim-inline-sources">{(claim.has_evidence || []).map(evidenceId => { const evidence = result.document.evidence_items?.find(item => item.id === evidenceId); return <p key={evidenceId}>{evidence?.name || evidence?.reference_title || "Evidence item"}<small>{evidence?.direction ? human(evidence.direction) : "Direction not specified"}</small></p>; })}</div><Link className="claim-page-link" href={claimHref(claim.id, id)}>Open claim page <span aria-hidden="true">↗</span></Link></div></article>)}</div>
        {!visible.length && <div className="claim-empty"><p>No claims found</p><span>Try a different search or relationship.</span><button onClick={() => update({ search: "", relationship: "All", expanded: null })}>Clear search and filters</button></div>}
      </div></section>}
    {view.tab !== "Overview" && <details className="account-records"><summary>Scientific identity and provenance</summary><p>Scientific attribution and content identifiers are independent of workspace ownership.</p><Link href={objectHref(id)}>Account record</Link><p className="idline">{id}</p><Technical label="Schema and exact payload observations" value={{ schema: result.schema, payloads: result.payloads }} />{result.artifacts.map(artifact => <SourceArtifact key={artifact.file.id} artifact={artifact} />)}</details>}
    </div>
  </section>;
}
function Attribution({ document, ids }: { document: Document; ids: string[] }) {
  return <p className="attribution">Attributed to {ids.map(id => { const person = document.persons?.find(item => item.id === id); const organization = document.organizations?.find(item => item.id === id); return person ? person.name || [person.given_name, person.family_name].filter(Boolean).join(" ") || id : organization?.name || id; }).join(", ")}</p>;
}
export function ParagraphView({ state: savedState, accountId, onRefresh, canManage = false }: { state: Schema<"ParagraphState">; accountId: string; onRefresh: () => void; canManage?: boolean }) {
  const [submitted, setSubmitted] = useState<Schema<"Job"> | null>(null);
  const [observed, setObserved] = useState<Schema<"Job"> | null>(null);
  const submitKey = useRef<string | null>(null), submitting = useRef(false), refreshed = useRef("");
  const jobId = canManage ? submitted?.id || savedState.job_id : null;
  const snapshot = observed?.id === jobId ? observed : submitted;
  const observedState = snapshot && paragraphStateFromJob(snapshot, accountId);
  // An in-flight account refresh may still describe the previous attempt. Keep
  // the newly submitted job, and never regress a completed saved statement.
  const state = observedState && (savedState.job_id !== jobId || !["succeeded", "failed", "cancelled"].includes(savedState.status) || ["succeeded", "failed", "cancelled"].includes(observedState.status)) ? observedState : savedState;
  const currentJob = useRef(jobId); currentJob.current = jobId;
  useEffect(() => { if (submitted?.id === savedState.job_id) setSubmitted(null); }, [submitted?.id, savedState.job_id]);
  const updateJob = (job: Schema<"Job">) => {
    if (job.id !== currentJob.current || !paragraphStateFromJob(job, accountId)) return;
    setObserved(previous => previous?.id === job.id && BigInt(previous.last_event_id) > BigInt(job.last_event_id) ? previous : job);
    if (["succeeded", "failed", "cancelled"].includes(job.status) && refreshed.current !== `${job.id}:${job.status}`) {
      refreshed.current = `${job.id}:${job.status}`; onRefresh();
    }
  };
  const [result, setResult] = useState<Schema<"ParagraphObjectResult"> | null>(null);
  const [citations, setCitations] = useState<Schema<"CitationRendering"> | null>(null);
  const [error, setError] = useState(""); const [notice, setNotice] = useState(""); const [pending, setPending] = useState(false); const [exporting, setExporting] = useState(false); const [readAttempt, setReadAttempt] = useState(0);
  const [manualCopy, setManualCopy] = useState(""); const copyArea = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (manualCopy) { copyArea.current?.focus(); copyArea.current?.select(); } }, [manualCopy]);
  useEffect(() => {
    setResult(null); setCitations(null); setError(""); setManualCopy("");
    if (!state.paragraph_id) return; let active = true;
    void Promise.all([api.paragraph(state.paragraph_id), api.render(state.paragraph_id)]).then(([paragraph, rendering]) => { if (active) { if (!paragraph.document.paragraphs?.some(item => item.id === state.paragraph_id)) throw new Error("The saved document did not contain the requested research statement."); setResult(paragraph); setCitations(rendering); } }).catch(e => { if (active) setError(messageOf(e)); });
    return () => { active = false; };
  }, [state.paragraph_id, readAttempt]);
  const generate = async () => {
    if (!canManage || submitting.current) return;
    submitting.current = true; setPending(true); setError("");
    submitKey.current ||= crypto.randomUUID();
    try {
      const job = await api.submit({ kind: "paragraph", account_id: accountId, language: "en", target_words: 180 }, submitKey.current);
      if (!paragraphStateFromJob(job, accountId)) throw new Error("The server returned an unexpected research statement job.");
      setSubmitted(job); setObserved(job); submitKey.current = null; onRefresh();
    } catch (failure) { setError(messageOf(failure)); }
    finally { submitting.current = false; setPending(false); }
  };
  const exportParagraph = async (format: Schema<"ParagraphExport">["format"]) => {
    if (!state.paragraph_id || exporting) return;
    setExporting(true); setError("");
    try {
      const value = await api.export(state.paragraph_id, format);
      if (format === "rich-text") {
        try {
          if (!navigator.clipboard?.write || typeof ClipboardItem === "undefined") throw new Error("Clipboard unavailable");
          await navigator.clipboard.write([new ClipboardItem({ "text/html": new Blob([value.content], { type: "text/html" }), "text/plain": new Blob([value.plain_text || ""], { type: "text/plain" }) })]);
          setManualCopy(""); setNotice("Copied with formatting and references. Paste into Word.");
        } catch {
          if (!value.plain_text) throw new Error("Automatic copy is unavailable. Download Markdown or LaTeX instead.");
          // Render the server's plain-text alternative as a textarea value, never as HTML.
          setManualCopy(value.plain_text); setNotice("Automatic formatted copy is unavailable. Copy the selected plain text below with ⌘C or Ctrl+C.");
        }
      } else {
        const url = URL.createObjectURL(new Blob([value.content], { type: value.media_type })); const anchor = document.createElement("a"); anchor.href = url; anchor.download = value.filename; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
        setNotice(value.required_companions.length ? `Also download ${value.required_companions.join(", ")} for this export.` : `${value.filename} downloaded.`);
      }
      if (value.warnings.length) setNotice(n => `${n} ${value.warnings.join(" ")}`);
    } catch (failure) { setError(messageOf(failure)); } finally { setExporting(false); }
  };
  const paragraph = result?.document.paragraphs?.find(p => p.id === state.paragraph_id);
  const bibliography = Array.from(new Set((paragraph?.citations || []).map(c => `${c.target_id}@${c.citation_metadata_revision}`))).flatMap(key => citations?.bibliography.find(b => `${b.target_id}@${b.citation_metadata_revision}` === key) || []);
  const renderText = () => {
    if (!paragraph) return null;
    // DAPPER offsets count Unicode code points, not UTF-16 units.
    const points = Array.from(paragraph.text); const parts: ReactNode[] = []; let cursor = 0;
    const occurrences = (paragraph.citations || []).map((citation, index) => ({ ...citation, index })).sort((a, b) => a.end - b.end);
    for (const occurrence of occurrences) {
      parts.push(points.slice(cursor, occurrence.end).join("")); cursor = occurrence.end;
      const ref = bibliography.findIndex(b => b.target_id === occurrence.target_id && b.citation_metadata_revision === occurrence.citation_metadata_revision) ?? -1;
      parts.push(<sup key={`${occurrence.index}-${occurrence.end}`}><a href={`#reference-${ref + 1}`} aria-label={`Citation ${ref + 1}`}>[{ref + 1}]</a></sup>);
    }
    parts.push(points.slice(cursor).join("")); return parts;
  };
  return <div className="paragraph-view">
    {!paragraph && (!canManage && !state.paragraph_id ? <p className="statement-explanation">No research statement is included in this published snapshot.</p> : pending ? <LoadingSurface compact title="Starting your research statement" description="Saving your request and connecting to the writing agent." skeleton="none" /> : ["queued", "running", "cancel_requested"].includes(state.status) ? jobId ? <p className="statement-explanation">The agent is writing a cited explanation from this account’s accepted claims. Follow its progress below.</p> : <LoadingSurface compact title="Preparing your research statement" description="Your scientific account is saved. We’re waiting for the writing job to start." skeleton="none" /> : state.status === "succeeded" ? <LoadingSurface compact title={error ? "Research statement is unavailable" : "Opening your research statement"} description="Loading the cited text and its references." error={error} onRetry={() => setReadAttempt(value => value + 1)} rows={2} /> : <div className="empty"><p>{state.status === "failed" ? "Statement generation failed. Your scientific account is saved." : state.status === "cancelled" ? "Statement generation was stopped. Your scientific account is saved." : "A research statement has not been requested."}</p><button onClick={generate} disabled={pending}>{state.status === "not_requested" ? "Generate research statement" : "Retry paragraph generation"}</button></div>)}
    {paragraph && <><p className="research-prose">{renderText()}</p><div className="research-downloads" aria-label="Copy and download research statement"><button className="copy-button" disabled={exporting} onClick={() => void exportParagraph("rich-text")}>Copy for Word</button>{(["markdown", "latex", "bibtex"] as const).map(format => <button className="text-button" key={format} disabled={exporting} onClick={() => void exportParagraph(format)}>{({ markdown: "Markdown", latex: "LaTeX", bibtex: "BibTeX" })[format]}</button>)}</div><p role="status" className="muted">{notice}</p>{manualCopy && <div className="manual-paragraph-copy"><label htmlFor={`copy-${state.paragraph_id}`}>Paragraph and references · plain text</label><textarea id={`copy-${state.paragraph_id}`} ref={copyArea} readOnly value={manualCopy} rows={9} /><div><button className="text-button" onClick={() => { copyArea.current?.focus(); copyArea.current?.select(); }}>Select all text</button><button className="text-button" onClick={() => setManualCopy("")}>Close copy preview</button></div></div>}<p className="paragraph-export-note">For LaTeX, also download references.bib and save both files in the same folder.</p><section className="research-references references"><h3>References <span>{bibliography.length}</span></h3><ol>{bibliography.map((reference, index) => {
      const metadata = result?.citation_metadata.find(item => item.target_id === reference.target_id && item.metadata_revision === reference.citation_metadata_revision);
      const href = reference.target_id.startsWith("dapper:Claim.") ? claimHref(reference.target_id, accountId) : objectHref(reference.target_id);
      const byline = metadata?.byline.map(person => person.display_name || [person.given_name, person.family_name].filter(Boolean).join(" ")).filter(Boolean).join("; ");
      return <li key={`${reference.target_id}-${reference.citation_metadata_revision}`} id={`reference-${index + 1}`} tabIndex={-1}><p>{byline && <span>{byline}{metadata?.issued_date ? ` (${metadata.issued_date.slice(0, 4)})` : ""}. </span>}<CitationReference title={metadata?.title || reference.text} href={href} targetId={reference.target_id} /></p><div className="reference-meta">{metadata ? `DAPPER ${metadata.target_class} · ${metadata.issued_date || "Date unavailable"} · ` : ""}Metadata revision {reference.citation_metadata_revision}</div><details className="formatted-reference"><summary>Formatted reference</summary><p>{reference.text}</p></details></li>;
    })}</ol></section><details className="paragraph-technical technical-disclosure"><summary>Paragraph record and citation metadata</summary><p className="idline">{paragraph.id}</p><Link href={objectHref(paragraph.id)}>Inspect paragraph record</Link><pre className="scientific-json">{JSON.stringify({ paragraph, citation_metadata: result?.citation_metadata, rendering_manifest: citations?.rendering_manifest, schema: result?.schema }, null, 2)}</pre></details></>}
    {canManage && jobId && <ParagraphActivity key={jobId} jobId={jobId} accountId={accountId} initial={snapshot} onJob={updateJob} deferred={state.status === "succeeded"} />}
    {error && (paragraph || state.status !== "succeeded") && <p role="alert" className="error">{error}</p>}
  </div>;
}

function Technical({ label = "DAPPER record", value }: { label?: string; value: unknown }) {
  return <details className="technical-disclosure"><summary>{label}</summary><Record value={value} /></details>;
}
function safeDownload(value?: string | null) {
  if (!value || typeof window === "undefined") return null;
  return sourceDownloadPath(value, window.location.origin);
}
function SourceArtifact({ artifact }: { artifact: Schema<"ArtifactAccess"> }) {
  const href = safeDownload(artifact.download_url), file = artifact.file;
  return <section className="source-artifact-card"><div className="source-artifact-heading"><div><Link href={objectHref(file.id)}>{file.filename || file.name || "Source file"}</Link><small>{human(artifact.availability)}{file.size_in_bytes != null ? ` · ${file.size_in_bytes.toLocaleString()} bytes` : ""} · {human(artifact.verification)}</small></div>{href && artifact.availability === "available" && <ArtifactDownload href={href} filename={file.filename || "source-artifact"} />}</div>{file.description && <p>{file.description}</p>}{file.location && <div className="graph-storage-location"><strong>Recorded location</strong><br /><code>{file.location}</code></div>}<Technical label="Source record and checksum" value={artifact} /></section>;
}
function ScoreList({ document, ids }: { document: Document; ids?: string[] | null }) {
  if (!ids?.length) return null;
  return <div className="evidence-metrics">{ids.map(id => { const score = document.claim_scores?.find(item => item.id === id); return score ? <div className="metric-observation" key={id}><span>{score.interpretation}<small>{score.metric} · {human(score.score_kind)}</small></span><b>{score.value}</b></div> : <p className="small-note" key={id}>Score not included in this view: {id}</p>; })}</div>;
}
function EvidenceView({ claim, evidenceIds, result, accountId }: { claim?: Claim; evidenceIds?: string[]; result: Schema<"ClaimResult">; accountId: string | null }) {
  const document = result.document;
  const linked = evidenceIds || claim?.has_evidence || [];
  return <><h2>Evidence for this proposition</h2>{!linked.length && <p className="small-note">This claim has no linked evidence-use records.</p>}{linked.map(id => {
    const item = document.evidence_items?.find(evidence => evidence.id === id);
    if (!item) return <p className="notice" key={id}>This evidence record is not included in the authorized view: {id}</p>;
    const sourceClaims = (item.source_claims || []).map(sourceId => document.claims?.find(source => source.id === sourceId));
    const fileIds = new Set([...(item.was_derived_from || []), ...sourceClaims.flatMap(source => source?.was_derived_from || [])]);
    const artifacts = result.artifacts.filter(artifact => fileIds.has(artifact.file.id));
    return <section className="claim-evidence" key={id}><div className="evidence-heading"><h3>{item.name || item.reference_title || "Evidence item"}</h3>{item.direction && <span className="evidence-direction">{human(item.direction)}</span>}</div>{item.explanation && <p>{item.explanation}</p>}{item.context && <p className="small-note">{item.context}</p>}{item.assumptions?.length ? <details><summary>Interpretation assumptions</summary>{item.assumptions.map(assumption => <p key={assumption}>{assumption}</p>)}</details> : null}{sourceClaims.map((source, index) => <section className="source-assessment" key={item.source_claims![index]}><h4>Source assessment</h4>{source ? <><p>{source.statement || document.propositions?.find(proposition => proposition.id === source.proposition)?.statement || "No assessment text supplied."}</p><ScoreList document={document} ids={source.has_score} />{source.source_locator && <p className="source-locator">{source.source_locator}</p>}<Link className="claim-page-link" href={claimHref(source.id, accountId)}>Inspect source claim <span aria-hidden="true">↗</span></Link></> : <p className="small-note">Not included in this authorized view: {item.source_claims![index]}</p>}</section>)}{item.snippet && <details><summary>Observed source excerpt</summary><blockquote className="source-snippet">{item.snippet}</blockquote>{item.reference && <p className="small-note">{item.reference}</p>}</details>}{artifacts.map(artifact => <SourceArtifact key={artifact.file.id} artifact={artifact} />)}{[...fileIds].filter(fileId => !artifacts.some(artifact => artifact.file.id === fileId)).map(fileId => <p className="small-note" key={fileId}>Source record <Link href={objectHref(fileId)}>{entityLabel(document, fileId)}</Link> · bytes not included in this view</p>)}<Technical label="EvidenceItem record" value={item} /></section>;
  })}</>;
}
function ProvenanceView({ claim, result }: { claim: Claim; result: Schema<"ClaimResult"> }) {
  const document = result.document, activity = document.activities?.find(item => item.id === claim.was_generated_by);
  return <><h2>Follow the evidence to its source</h2><p className="small-note">{result.coverage.complete ? "Complete authorized upstream view." : "Bounded upstream view. Missing records are not evidence of absence."}</p>{result.artifacts.length ? result.artifacts.map(artifact => <SourceArtifact key={artifact.file.id} artifact={artifact} />) : <p className="small-note">No downloadable source artifacts are included in this view.</p>}<section className="construction-provenance"><h3>Construction provenance</h3>{activity ? <><p>{activity.name || "Generating activity"}</p>{activity.description && <p>{activity.description}</p>}<dl className="scientific-keyval">{activity.software_name && <><dt>Software</dt><dd>{activity.software_name}{activity.software_version ? ` ${activity.software_version}` : ""}</dd></>}{activity.generated_at_time && <><dt>Generated</dt><dd><time dateTime={activity.generated_at_time}>{activity.generated_at_time}</time></dd></>}</dl><Technical label="Activity record and execution details" value={activity} /></> : <p className="small-note">The generating activity is not included in this view. <Link href={objectHref(claim.was_generated_by)}>Inspect activity</Link></p>}</section>{document.gene_sets?.length ? <section className="referenced-records"><h3>Referenced gene sets</h3>{document.gene_sets.map(set => <Link key={set.id} href={objectHref(set.id)}>{set.name || set.id}</Link>)}</section> : null}<details className="technical-disclosure"><summary>Exact payload observations and traversal coverage</summary><Record value={result.schema} /><Record value={result.payloads} /><Record value={result.coverage} /></details><Technical label="Claim record" value={claim} /></>;
}

const routeLabels: Record<string, string> = { proposition_reference: "Named in the claim's proposition", evidence_derivation: "Cited by the claim's evidence",
  inherited_source_claim: "Through a source claim", factor_projection: "Through a mechanism's projected gene sets",
  trait_gwas: "Through a KPN trait's published GWAS" };
/** A KPN trait's GWAS bottom-line artifact on the Translator provenance portal: the release names it, nothing was fetched. */
const isGwasSource = (dataset?: { kind?: string }) => dataset?.kind === "gwas_bottom_line";
/** A dataset the account's stored trace reaches for one claim: reference lineage, not a record of the account. */
function TracedDatasetView({ node, result }: { node: AccountGraphNode; result: Schema<"AccountResult"> }) {
  const sources = result.data_sources, connection = node.trace!;
  const dataset = sources?.datasets?.find(item => item.id === node.objectId);
  const organizations = new Map((sources?.organizations || []).map(item => [item.id, item]));
  const via = new Map((sources?.via || []).map(item => [item.id, item]));
  const claims = result.document.claims || [], location = publicSourceHref(dataset?.location);
  const viaLink = (id: string) => {
    const claim = claims.find(item => item.id === id), number = (result.document.scientific_accounts?.[0]?.component_claims || []).indexOf(id);
    if (claim) return <Link key={id} href={claimHref(id, result.root_id)}>{number >= 0 ? `Claim C${number + 1}` : "Source claim"}</Link>;
    const name = via.get(id)?.name || via.get(id)?.filename || entityLabel(result.document, id);
    return id.startsWith("dapper:") ? <Link key={id} href={objectHref(id)} title={id}>{name}</Link> : <span key={id}>{name}</span>;
  };
  const gwas = isGwasSource(dataset);
  return <>
    {dataset?.description && <p>{dataset.description}</p>}
    {gwas && <p>The bottom-line GWAS summary statistics of the KPN trait this claim reaches, as the reference release names them. The provenance portal holds this artifact and its upstream GWAS studies.</p>}
    <dl className="scientific-keyval">
      <dt>Role</dt><dd>{gwas ? "Trait GWAS (bottom line)" : human(inputRoleLabel(connection.input_roles))}</dd>
      {gwas && dataset?.ancestry_name && <><dt>Ancestry</dt><dd>{dataset.ancestry_name}</dd></>}
      {gwas && dataset?.kpn_trait_id && <><dt>Trait</dt><dd>{traitPageHref(dataset.kpn_trait_id, accountHref(result.root_id))
        ? <Link href={traitPageHref(dataset.kpn_trait_id, accountHref(result.root_id))!}>{dataset.kpn_trait_id}</Link> : dataset.kpn_trait_id}</dd></>}
      {gwas && dataset?.artifact_id && <><dt>Artifact</dt><dd><code>{dataset.artifact_id}</code></dd></>}
      {dataset?.version && <><dt>Version</dt><dd>{dataset.version}</dd></>}
      <dt>Reached through</dt><dd className="traced-dataset-links">{connection.via_ids.map(viaLink)}</dd>
      <dt>How</dt><dd className="traced-dataset-routes">{connection.routes.map(route => <span key={route}>{routeLabels[route] || human(route)}</span>)}</dd>
      <dt>Credited</dt><dd className="traced-dataset-organizations">{connection.organizations.length ? connection.organizations.map(item => {
        const organization = organizations.get(item.organization_id);
        return <OrganizationBadge key={item.organization_id} organization={{ id: item.organization_id, name: organization?.name, ror: organization?.ror }} roles={item.roles} />;
      }) : gwas ? "Not recorded by the portal's GWAS lineage" : "No organization recorded"}</dd>
    </dl>
    {location && <p><a href={location} target="_blank" rel="noreferrer">{gwas ? "GWAS provenance on the portal ↗" : "Dataset source ↗"}</a></p>}
    {!!connection.curation_ids.length && <p className="small-note">REVEAL curated the step from the gene set&apos;s construction to this dataset ({connection.curation_ids.join(", ")}); the source gene set files do not record it.</p>}
    {sources?.status === "incomplete" && <p className="small-note">Some of this account&apos;s sources have no recorded lineage, so its data sources are a lower bound.</p>}
    <p className="small-note">{sources?.traced_at && <>Traced <time dateTime={sources.traced_at}>{sources.traced_at.slice(0, 10)}</time>. </>}Organization roles are recorded credit, not data production.</p>
  </>;
}
/** The account's traced data sources: each dataset, how many claims reach it, and who is credited for it. */
function DataSourcesSummary({ result }: { result: Schema<"AccountResult"> }) {
  const sources = result.data_sources;
  if (!sources || !["complete", "incomplete"].includes(sources.status)) return null;
  const organizations = new Map((sources.organizations || []).map(item => [item.id, item.name || "Organization"]));
  const reach = new Map<string, { claims: number; organizations: Set<string> }>();
  for (const claim of sources.claims || []) for (const item of claim.datasets) {
    const entry = reach.get(item.dataset_id) || { claims: 0, organizations: new Set<string>() };
    entry.claims += 1; item.organizations.forEach(org => entry.organizations.add(organizations.get(org.organization_id) || "Organization"));
    reach.set(item.dataset_id, entry);
  }
  return <section className="account-data-sources" aria-label="Data sources"><h4>Data sources</h4>{sources.datasets?.length ? <ul>{sources.datasets.map(dataset => {
    const entry = reach.get(dataset.id);
    return <li key={dataset.id}>{dataset.name || "Dataset"}<small>{isGwasSource(dataset) ? "Trait GWAS · " : ""}{entry?.claims || 0} {entry?.claims === 1 ? "claim" : "claims"}{entry?.organizations.size ? ` · ${[...entry.organizations].join(", ")}` : ""}</small></li>;
  })}</ul> : <p className="small-note">No claim reaches a recorded dataset.</p>}{sources.status === "incomplete" && <p className="small-note">Some sources have no recorded lineage; this list is a lower bound.</p>}</section>;
}

/** Reuses the same evidence/provenance renderers as the full claim page. The
 * inspector reads only the selected account's observation, including its pages. */
function ScientificInspector({ node, result, lineage }: { node: AccountGraphNode; result: Schema<"AccountResult">; lineage?: AccountLineageState }) {
  const [tab, setTab] = useState("Assessment");
  const document = result.document, claim = document.claims?.find(value => value.id === node.objectId);
  const claimResult: Schema<"ClaimResult"> = { ...result, document: { ...document, claims: document.claims || [] } };
  const dataset = document.datasets?.find(value => value.id === node.objectId);
  const file = document.files?.find(value => value.id === node.objectId);
  const activity = document.activities?.find(value => value.id === node.objectId);
  const account = document.scientific_accounts?.find(value => value.id === node.objectId);
  const artifact = result.artifacts.find(value => value.file.id === node.objectId);
  const record = recordNodes(document).find(value => value.id === node.objectId);
  return <div className="graph-record-content">
    {node.missing ? <p>This referenced record is not included in the loaded account view. Load more source records when available.</p> : account ? <><p>{account.closing_remarks || "No separate closing synthesis was recorded."}</p><details><summary>Approach and scope</summary><p>{account.context}</p></details><DataSourcesSummary result={result} /></> : claim ? <>
      <p>{claim.statement || document.propositions?.find(value => value.id === claim.proposition)?.statement}</p>
      <Tabs labels={lineage ? ["Assessment", "Evidence", "Provenance", "Datasets"] : ["Assessment", "Evidence", "Provenance"]} value={tab} onChange={setTab} /><div role="tabpanel" aria-label={`Selected claim ${tab.toLowerCase()}`}>
        {tab === "Assessment" && <><dl className="scientific-keyval"><dt>Direction</dt><dd>{human(claim.direction)}</dd><dt>Review status</dt><dd>{human(claim.status)}</dd><dt>Evidence</dt><dd>{claim.has_evidence?.length || 0} linked items</dd></dl><ScoreList document={document} ids={claim.has_score} /><Attribution document={document} ids={claim.was_attributed_to} /></>}
        {tab === "Evidence" && <EvidenceView claim={claim} result={claimResult} accountId={result.root_id} />}
        {tab === "Provenance" && <ProvenanceView claim={claim} result={claimResult} />}
        {tab === "Datasets" && lineage && <ClaimDatasets lineage={lineage} claimId={claim.id} accountId={result.root_id} />}
      </div><Link className="claim-page-link" href={claimHref(claim.id, result.root_id)}>Open claim page ↗</Link>
    </> : node.kind === "evidence" ? <EvidenceView evidenceIds={[node.objectId]} result={claimResult} accountId={result.root_id} /> : node.trace && !dataset ? <TracedDatasetView node={node} result={result} /> : dataset ? <>
      {dataset.description && <p>{dataset.description}</p>}{dataset.location && <div className="graph-storage-location"><strong>Dataset location</strong><br /><code>{dataset.location}</code></div>}<p>A dataset location may describe a storage prefix. Only explicitly linked files are shown as its distributions.</p><dl className="scientific-keyval"><dt>Files</dt><dd>{dataset.has_file?.length || 0} explicitly linked</dd>{dataset.version && <><dt>Version</dt><dd>{dataset.version}</dd></>}</dl><Technical label="Dataset record" value={dataset} />
    </> : file ? <SourceArtifact artifact={artifact || { file, download_url: null, expires_at: null, availability: "not_available", verification: "source_reported" }} /> : activity ? <>
      {activity.description && <p>{activity.description}</p>}<p>Computational inputs record what this activity used. They do not by themselves establish support for a claim.</p><dl className="scientific-keyval">{activity.software_name && <><dt>Software</dt><dd>{activity.software_name}{activity.software_version ? ` ${activity.software_version}` : ""}</dd></>}{activity.generated_at_time && <><dt>Generated</dt><dd>{activity.generated_at_time}</dd></>}</dl><Technical label="Activity record" value={activity} />
    </> : <Technical label="Scientific record" value={record} />}
    {!(node.trace && !dataset) && <Link className="account-explorer-record-link" href={objectHref(node.objectId)}>Open scientific record ↗</Link>}
  </div>;
}
export function ClaimView({ id }: { id: string }) {
  const [result, setResult] = useState<Schema<"ClaimResult"> | null>(null), [error, setError] = useState("");
  const [tab, setTab] = useState("Assessment"), [accountId, setAccountId] = useState<string | null>(null), [refresh, setRefresh] = useState(0);
  useEffect(() => { let active = true; setAccountId(new URLSearchParams(window.location.search).get("account")); setResult(null); setError(""); void api.claim(id).then(value => { if (active) setResult(value); }).catch(failure => { if (active) setError(messageOf(failure)); }); return () => { active = false; }; }, [id, refresh]);
  if (!result) return <main id="main" className="reading-page claim-page account-study"><nav className="account-topbar" aria-label="Claim navigation"><Link href={accountId ? accountHref(accountId) : "/workspace?tab=accounts"}>← Back to scientific account</Link><Link href={objectHref(id)}>DAPPER record</Link></nav><LoadingSurface key={id} title={error ? "Claim is unavailable" : "Opening scientific claim"} description="Loading its assessment, evidence and provenance." error={error} onRetry={() => setRefresh(value => value + 1)} skeleton="record" /></main>;
  const claim = result.document.claims?.find(item => item.id === id), proposition = result.document.propositions?.find(item => item.id === claim?.proposition);
  if (!claim) return <main id="main" className="reading-page"><p role="alert">The saved document did not contain this claim.</p></main>;
  const account = result.document.scientific_accounts?.find(item => item.id === accountId);
  return <main id="main" className="reading-page claim-page account-study"><nav className="account-topbar" aria-label="Claim navigation"><Link href={accountId ? accountHref(accountId) : "/workspace?tab=accounts"}>← Back to scientific account</Link><Link href={objectHref(id)}>DAPPER record</Link></nav><header className="claim-page-heading"><p className="claim-page-kind">Proposition</p><h1>{proposition?.statement || claim.statement || claim.proposition}</h1>{accountId && <p className="claim-page-account">From <Link href={accountHref(accountId)}>{account?.name || "scientific account"}</Link></p>}</header><section className="claim-detail-panel" aria-label="Claim details"><Tabs labels={["Assessment", "Proposition", "Evidence", "Provenance"]} value={tab} onChange={setTab} /><div role="tabpanel" aria-label={tab}>
    {tab === "Assessment" && <><h2>The assessment</h2><p className="detail-proposition">{claim.statement || "No separate assessment text was recorded."}</p><dl className="scientific-keyval"><dt>Assessment</dt><dd>{human(claim.direction)}</dd><dt>Review status</dt><dd>{human(claim.status)}</dd><dt>Evidence</dt><dd>{claim.has_evidence?.length || 0} linked items</dd></dl><ScoreList document={result.document} ids={claim.has_score} /><Attribution document={result.document} ids={claim.was_attributed_to} /><button className="text-button" onClick={() => setTab("Evidence")}>Inspect the evidence</button><Technical label="Claim record" value={claim} /></>}
    {tab === "Proposition" && <><h2>What is being assessed</h2><p className="detail-proposition">{proposition?.statement || "The proposition is not included in this view."}</p>{proposition && <><dl className="scientific-keyval"><dt>Content</dt><dd>{human(proposition.proposition_kind)}</dd>{proposition.subject_entity && <><dt>Subject</dt><dd>{entityLabel(result.document, proposition.subject_entity)}</dd></>}{proposition.relation && <><dt>Relationship</dt><dd>{human(proposition.relation.split(/[\/#:]/).at(-1)?.replaceAll("-", " "))}</dd></>}{proposition.object_entity && <><dt>Object</dt><dd>{entityLabel(result.document, proposition.object_entity)}</dd></>}{proposition.negated != null && <><dt>Negated</dt><dd>{proposition.negated ? "Yes" : "No"}</dd></>}</dl>{proposition.scope && <><h3>Scope</h3><p>{proposition.scope}</p></>}<Technical label="Proposition record" value={proposition} /></>}</>}
    {tab === "Evidence" && <EvidenceView claim={claim} result={result} accountId={accountId} />}
    {tab === "Provenance" && <ProvenanceView claim={claim} result={result} />}
  </div></section></main>;
}
function ArtifactDownload({ href, filename }: { href: string; filename: string }) {
  const [status, setStatus] = useState("");
  const download = async () => {
    setStatus("Downloading…");
    try {
      const response = await fetch(href, { credentials: "same-origin", cache: "no-store" });
      if (!response.ok) throw new Error("The captured artifact is unavailable for this workspace.");
      const url = URL.createObjectURL(await response.blob()); const anchor = document.createElement("a");
      anchor.href = url; anchor.download = filename.replace(/[/\\]/g, "_"); anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000); setStatus("Downloaded.");
    } catch (failure) { setStatus(messageOf(failure)); }
  };
  return <><button className="text-button" onClick={() => void download()} disabled={status === "Downloading…"}>Download captured artifact</button>{status && <small role="status">{status}</small>}</>;
}
export function Record({ value }: { value: unknown }) {
  if (value == null) return null;
  if (Array.isArray(value)) return <div className="record-list">{value.map((item, index) => <Record key={index} value={item} />)}</div>;
  if (typeof value !== "object") return <span>{String(value)}</span>;
  return <dl className="record">{Object.entries(value).map(([key, item]) => {
    let download: string | null = null;
    if (key === "download_url" && typeof item === "string" && typeof window !== "undefined") {
      download = sourceDownloadPath(item, window.location.origin);
    }
    const file = (value as { file?: { filename?: string } }).file;
    return <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{download ? <ArtifactDownload href={download} filename={file?.filename || "source-artifact"} /> : typeof item === "object" && item !== null ? <Record value={item} /> : String(item ?? "Not recorded")}</dd></div>;
  })}</dl>;
}
