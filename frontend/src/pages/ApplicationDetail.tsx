import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlarmClock,
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  Cloud,
  Download,
  ExternalLink,
  FileText,
  History,
  Info,
  MapPin,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, download } from '../api';
import {
  emptyPosting,
  PostingForm,
  postingPayload,
  type ParsedPostingValue,
} from '../components/PostingForm';
import {
  Callout,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Field,
  Loading,
  Pill,
  statusTone,
  useUi,
} from '../components/ui';
import type { Application, ApplicationInput, GenerationOptions } from '../types';

const statusOptions = [
  'In progress',
  'Applied',
  'Interview',
  'Closed - Hired',
  'Closed - Rejected',
];

function inputValue(value: string | null) {
  return value ?? '';
}

function OverviewTab({ app }: { app: Application }) {
  const { confirm, notify } = useUi();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [details, setDetails] = useState<ApplicationInput>({
    company: app.company,
    job_title: app.job_title,
    url: app.url,
    location: app.location,
    date_found: app.date_found,
    date_applied: app.date_applied,
    deadline: app.deadline,
    salary_expectation: app.salary_expectation,
    contact_person: app.contact_person,
    contact_email: app.contact_email,
    notes: app.notes,
  });
  const [status, setStatus] = useState(app.status);
  const [note, setNote] = useState('');

  const update = useMutation({
    mutationFn: () => api.updateApplication(app.id, details),
    onSuccess: () => {
      notify('Saved.');
      void queryClient.invalidateQueries({ queryKey: ['application', app.id] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const change = useMutation({
    mutationFn: async () => {
      let reopen = false;
      if (['Closed - Hired', 'Closed - Rejected'].includes(app.status) && status !== app.status) {
        reopen = await confirm({
          title: 'Re-open application?',
          message: `This application is ${app.status}. Change it to ${status}?`,
          ok: 'Re-open',
        });
        if (!reopen) throw new Error('Status change cancelled.');
      }
      return api.changeStatus(app.id, { status, note: note || null, reopen });
    },
    onSuccess: () => {
      notify(`Status changed to ${status}.`);
      void queryClient.invalidateQueries({ queryKey: ['application', app.id] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const follow = useMutation({
    mutationFn: () => api.followUp(app.id),
    onSuccess: () => {
      notify('Follow-up recorded; reminder timer reset.');
      void queryClient.invalidateQueries({ queryKey: ['application', app.id] });
    },
  });
  const remove = useMutation({
    mutationFn: () => api.deleteApplication(app.id),
    onSuccess: () => {
      notify('Deleted.');
      void queryClient.invalidateQueries({ queryKey: ['applications'] });
      navigate('/applications');
    },
  });

  const patch = (field: keyof ApplicationInput, value: string) =>
    setDetails((current) => ({ ...current, [field]: value || null }));
  const deleteApplication = async () => {
    if (
      await confirm({
        title: 'Delete application?',
        message: 'This removes the application, its posting, history and all letter versions.',
        ok: 'Delete',
        danger: true,
      })
    ) {
      remove.mutate();
    }
  };

  return (
    <div className="split-grid">
      <Card>
        <CardHeader title="Details" subtitle="Company, role, dates and contacts" icon={<Info />} />
        <div className="form-grid">
          <Field label="Company"><input required value={details.company} onChange={(event) => patch('company', event.target.value)} /></Field>
          <Field label="Job title"><input required value={details.job_title} onChange={(event) => patch('job_title', event.target.value)} /></Field>
          <Field label="URL"><input type="url" value={inputValue(details.url)} onChange={(event) => patch('url', event.target.value)} /></Field>
          <Field label="Location"><input value={inputValue(details.location)} onChange={(event) => patch('location', event.target.value)} /></Field>
        </div>
        <span className="eyebrow section-label">Dates</span>
        <div className="form-grid-3">
          <Field label="Date found"><input type="date" value={inputValue(details.date_found)} onChange={(event) => patch('date_found', event.target.value)} /></Field>
          <Field label="Date applied"><input type="date" value={inputValue(details.date_applied)} onChange={(event) => patch('date_applied', event.target.value)} /></Field>
          <Field label="Deadline"><input type="date" value={inputValue(details.deadline)} onChange={(event) => patch('deadline', event.target.value)} /></Field>
        </div>
        <span className="eyebrow section-label">Contact & salary</span>
        <div className="form-grid-3">
          <Field label="Salary expectation"><input value={inputValue(details.salary_expectation)} onChange={(event) => patch('salary_expectation', event.target.value)} /></Field>
          <Field label="Contact person"><input value={inputValue(details.contact_person)} onChange={(event) => patch('contact_person', event.target.value)} /></Field>
          <Field label="Contact email"><input type="email" value={inputValue(details.contact_email)} onChange={(event) => patch('contact_email', event.target.value)} /></Field>
        </div>
        <Field label="Notes"><textarea rows={4} value={inputValue(details.notes)} onChange={(event) => patch('notes', event.target.value)} /></Field>
        <div className="row-between">
          <button className="button ghost danger-text" onClick={deleteApplication}><Trash2 /> Delete</button>
          <button className="button primary" disabled={update.isPending} onClick={() => update.mutate()}><Save /> Save details</button>
        </div>
      </Card>
      <Card>
        <CardHeader title="Status" subtitle="Move the application along" icon={<ArrowRight />} tone={statusTone(app.status)} />
        <div className="current-status"><span>Current</span><Pill tone={statusTone(app.status)}>{app.status}</Pill></div>
        <Field label="New status">
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            {statusOptions.map((value) => <option key={value}>{value}</option>)}
          </select>
        </Field>
        <Field label="Note (optional)"><input value={note} onChange={(event) => setNote(event.target.value)} /></Field>
        <button className="button primary wide" disabled={change.isPending || status === app.status} onClick={() => change.mutate()}>
          <ArrowRight /> Change status
        </button>
        {app.status === 'Applied' && (
          <>
            <hr />
            <p className="subtle">Sent a reminder email or called them?</p>
            <button className="button secondary wide" disabled={follow.isPending} onClick={() => follow.mutate()}>
              <Send /> Mark followed up
            </button>
          </>
        )}
      </Card>
    </div>
  );
}

function PostingTab({ app }: { app: Application }) {
  const { notify } = useUi();
  const queryClient = useQueryClient();
  const [posting, setPosting] = useState<ParsedPostingValue>(
    app.posting
      ? {
          title: app.posting.title ?? app.job_title,
          company: app.posting.company ?? app.company,
          location: app.posting.location,
          requirements: app.posting.requirements,
          nice_to_haves: app.posting.nice_to_haves,
          tech_stack: app.posting.tech_stack,
          application_instructions: app.posting.application_instructions,
          no_cover_letter: app.posting.no_cover_letter,
          language: app.posting.language,
          method: app.posting.method,
          model: app.posting.model,
        }
      : { ...emptyPosting, title: app.job_title, company: app.company },
  );
  const save = useMutation({
    mutationFn: () => api.updatePosting(app.id, postingPayload(posting)),
    onSuccess: () => {
      notify('Posting fields saved. Generate a new letter to use them.');
      void queryClient.invalidateQueries({ queryKey: ['application', app.id] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  return (
    <div className="page-stack">
      <Card>
        <CardHeader title="Extracted fields" subtitle="Correct anything that was picked up wrongly" icon={<FileText />} tone="teal" />
        <PostingForm value={posting} onChange={setPosting} />
        {app.posting && (
          <small className="subtle">
            Extraction: {app.posting.method}{app.posting.model ? ` (${app.posting.model})` : ''}
            {app.posting.language ? ` · language: ${app.posting.language}` : ''}
          </small>
        )}
        <div className="right-actions"><button className="button primary" onClick={() => save.mutate()}><Save /> Save posting fields</button></div>
      </Card>
      {app.posting?.raw_text && (
        <details className="card expansion">
          <summary><FileText /> Original posting text</summary>
          <pre>{app.posting.raw_text}</pre>
        </details>
      )}
    </div>
  );
}

function HistoryTab({ app }: { app: Application }) {
  return (
    <Card>
      <CardHeader title="Status history" subtitle="Every change, newest first" icon={<History />} tone="violet" />
      <div className="timeline">
        {[...app.status_history].reverse().map((item) => (
          <div className="timeline-item" key={item.id}>
            <span className="timeline-dot" />
            <div>
              <strong>{item.from_status ? `${item.from_status} → ${item.to_status}` : `Created: ${item.to_status}`}</strong>
              <time>{new Date(item.changed_at).toLocaleString()}</time>
              {item.note && <p>{item.note}</p>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function LettersTab({ app }: { app: Application }) {
  const { confirm, notify } = useUi();
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['letters', app.id],
    queryFn: () => api.letters(app.id),
  });
  const [selected, setSelected] = useState<number | null>(null);
  const [editor, setEditor] = useState('');
  const [options, setOptions] = useState<GenerationOptions | null>(null);

  useEffect(() => {
    if (!data) return;
    setOptions((current) => current ?? data.defaults);
    const next = data.versions.find((version) => version.id === selected)
      ?? data.versions[data.versions.length - 1];
    if (next) {
      setSelected(next.id);
      setEditor(next.body_text);
    }
  }, [data, selected]);

  const generate = useMutation({
    mutationFn: async (useTemplate: boolean) => {
      if (!options || !data) throw new Error('Generation options are unavailable.');
      const cloud = !useTemplate && !data.provider.is_local
        ? await confirm({
            title: `Send data to ${data.provider.label}?`,
            message: `${data.provider.description} Your job posting and selected profile facts will be sent; contact details are not included.`,
            ok: 'Send to cloud',
          })
        : false;
      if (!useTemplate && !data.provider.is_local && !cloud) throw new Error('Cloud generation cancelled.');
      return api.generate(app.id, options, useTemplate, cloud);
    },
    onSuccess: (result) => {
      notify(`Saved as version ${result.version.version_no}.`);
      result.notes.forEach((note) => notify(note, 'warning'));
      void queryClient.invalidateQueries({ queryKey: ['letters', app.id] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const saveEdit = useMutation({
    mutationFn: () => api.editLetter(app.id, selected!, editor),
    onSuccess: (result) => {
      setSelected(result.version.id);
      notify(`Saved as a new version (check: ${result.version.validation_status}).`, result.version.validation_status === 'passed' ? 'positive' : 'warning');
      void queryClient.invalidateQueries({ queryKey: ['letters', app.id] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const finalize = useMutation({
    mutationFn: async () => {
      try {
        return await api.finalizeLetter(app.id, selected!, false);
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 409) {
          const acknowledged = await confirm({
            title: 'Unsupported sentences',
            message: 'This version may contain sentences unsupported by your profile. Confirm that you have reviewed them and they are true.',
            ok: 'Confirm and mark final',
          });
          if (acknowledged) return api.finalizeLetter(app.id, selected!, true);
        }
        throw cause;
      }
    },
    onSuccess: () => {
      notify('Marked as final.');
      void queryClient.invalidateQueries({ queryKey: ['letters', app.id] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });

  const version = data?.versions.find((item) => item.id === selected);
  const validationTone = version?.validation_status === 'passed' ? 'mint' : version?.validation_status === 'failed' ? 'rose' : 'amber';
  const validationLabel = version?.validation_status === 'passed'
    ? 'Fact check passed'
    : version?.validation_status === 'failed'
      ? 'Fact check: possible invented facts'
      : 'Fact check: warnings';

  const exportVersion = async (format: string) => {
    if (!version || !data) return;
    let placeholdersConfirmed = false;
    const matches = editor.match(/\[\[(.*?)\]\]/g) ?? [];
    if (matches.length) {
      placeholdersConfirmed = await confirm({
        title: 'Placeholders left',
        message: `The letter still contains placeholders: ${matches.join(', ')}. Export anyway?`,
        ok: 'Export anyway',
      });
      if (!placeholdersConfirmed) return;
    }
    try {
      const name = await download(
        `/api/applications/${app.id}/letters/${version.id}/export/${format}`,
        { body_unchanged: editor === version.body_text, placeholders_confirmed: placeholdersConfirmed },
      );
      notify(`Saved ${name}`);
    } catch (cause) {
      notify(cause instanceof Error ? cause.message : 'Export failed.', 'negative');
    }
  };

  if (isLoading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  if (!data || !options) return null;

  return (
    <div className="page-stack">
      {data.no_cover_letter && (
        <Callout kind="warning" title="No cover letter needed">
          The posting says no cover letter is needed. Consider “Message only” for a short application-form text.
        </Callout>
      )}
      {data.profile_problems.length > 0 && (
        <Callout kind="warning" title="Your profile is not ready for letters yet">
          {data.profile_problems.map((problem) => <div key={problem}>{problem}</div>)}
          <Link className="text-link" to="/profile">Open profile <ArrowRight /></Link>
        </Callout>
      )}
      {!data.has_posting && <Callout>No requirements saved. Add them in the Posting tab for a better match and gap report.</Callout>}
      <Card>
        <CardHeader title="Generate" subtitle="Choose the style, then generate a draft" icon={<Sparkles />} />
        <div className="generation-grid">
          <Field label="Mode"><select value={options.mode} onChange={(event) => setOptions({ ...options, mode: event.target.value })}><option value="letter">Cover letter</option><option value="message">Message only</option></select></Field>
          <Field label="Length"><select value={options.length} onChange={(event) => setOptions({ ...options, length: event.target.value })}><option value="short">Short</option><option value="standard">Standard</option></select></Field>
          <Field label="Tone"><select value={options.tone} onChange={(event) => setOptions({ ...options, tone: event.target.value })}>{['professional', 'warm', 'enthusiastic', 'concise'].map((value) => <option key={value}>{value}</option>)}</select></Field>
          <Field label="Gaps"><select value={options.gap_handling} onChange={(event) => setOptions({ ...options, gap_handling: event.target.value })}><option value="honest_sentence">Honest sentence</option><option value="placeholder">Placeholder</option><option value="omit">Leave out</option></select></Field>
          <Field label="Language"><select value={options.language}><option value="en">English</option></select></Field>
        </div>
        <div className="inline-actions">
          {data.provider.key !== 'template' && <button className="button primary" disabled={generate.isPending} onClick={() => generate.mutate(false)}><Sparkles /> Generate with {data.provider.label}</button>}
          <button className="button secondary" disabled={generate.isPending} onClick={() => generate.mutate(true)}><FileText /> Template (no AI)</button>
          {!data.provider.is_local && <Pill tone="amber" icon={<Cloud />}>Sends the posting and selected facts to the provider</Pill>}
        </div>
      </Card>
      {!data.versions.length ? (
        <div className="no-letters"><FileText /><span>No letter yet. Generate one above.</span></div>
      ) : (
        <>
          <Field label="Version">
            <select value={selected ?? ''} onChange={(event) => setSelected(Number(event.target.value))}>
              {[...data.versions].reverse().map((item) => (
                <option key={item.id} value={item.id}>v{item.version_no} · {item.origin} · {new Date(item.created_at).toLocaleString()}{item.is_final ? ' · FINAL' : ''}</option>
              ))}
            </select>
          </Field>
          {version && (
            <div className="letter-grid">
              <Card>
                <div className="letter-version-header">
                  <div><h2>Version {version.version_no}</h2>{version.is_final && <Pill tone="mint" icon={<CheckCircle2 />}>Final</Pill>}</div>
                  <span className="subtle">{version.origin} · {version.mode}{version.provider ? ` · ${version.provider}${version.model ? ` (${version.model})` : ''}` : ''}</span>
                  <Pill tone={version.is_cloud ? 'amber' : 'mint'} icon={version.is_cloud ? <Cloud /> : <ShieldCheck />}>{version.is_cloud ? 'cloud' : 'local'}</Pill>
                </div>
                <Field label="Letter"><textarea className="letter-editor" rows={22} value={editor} onChange={(event) => setEditor(event.target.value)} /></Field>
                <div className="row-between wrap">
                  <div className="inline-actions">
                    <button className="button primary" disabled={saveEdit.isPending} onClick={() => saveEdit.mutate()}><Save /> Save as new version</button>
                    <button className="button secondary" disabled={finalize.isPending} onClick={() => finalize.mutate()}><CheckCircle2 /> Mark final</button>
                  </div>
                  <div className="inline-actions export-actions"><span>Export</span>{['docx', 'pdf', 'md', 'txt'].map((format) => <button className="button ghost small" key={format} onClick={() => void exportVersion(format)}>{format.toUpperCase()} <Download /></button>)}</div>
                </div>
              </Card>
              <div className="page-stack">
                <Card>
                  <CardHeader title={validationLabel} icon={<ShieldCheck />} tone={validationTone} />
                  {version.validation_issues.length === 0 ? <p className="muted">No validation issues.</p> : (
                    <ul className="issue-list">{version.validation_issues.map((issue, index) => <li key={index}>{issue.message ?? JSON.stringify(issue)}</li>)}</ul>
                  )}
                </Card>
                <Card>
                  <CardHeader title="Gap report" subtitle="Coverage and evidence for each requirement" icon={<Check />} tone="violet" />
                  {version.gap_items.length === 0 ? <p className="muted">No gap report items.</p> : version.gap_items.map((gap) => (
                    <div className="gap-item" key={gap.id}>
                      <div className="row-between"><strong>{gap.requirement_text}</strong><Pill tone={gap.coverage === 'met' ? 'mint' : gap.coverage === 'partial' ? 'amber' : 'rose'}>{gap.coverage === 'not_covered' ? 'Not covered' : gap.coverage === 'partial' ? 'Partly met' : 'Met'}</Pill></div>
                      {gap.note && <p className="muted">{gap.note}</p>}
                      {gap.evidence_fact_ids.length > 0 && <ul>{gap.evidence_fact_ids.map((id) => <li key={id}><strong>{id}</strong> — {data.fact_text[id] ?? ''}</li>)}</ul>}
                    </div>
                  ))}
                </Card>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function ApplicationDetailPage() {
  const { id } = useParams();
  const appId = Number(id);
  const [tab, setTab] = useState('Overview');
  const { data: app, isLoading, error } = useQuery({
    queryKey: ['application', appId],
    queryFn: () => api.application(appId),
    enabled: Number.isFinite(appId),
  });

  if (isLoading) return <Loading />;
  if (error) {
    return (
      <EmptyState
        icon={<FileText />}
        title="Application not found"
        hint={error.message}
        action={<Link className="button primary" to="/applications"><ArrowLeft /> Back to applications</Link>}
      />
    );
  }
  if (!app) return null;

  return (
    <div className="page detail-page">
      <div className="detail-titlebar">
        <Link className="icon-button" to="/applications" aria-label="Back to applications"><ArrowLeft /></Link>
        <div>
          <h1>{app.job_title}</h1>
          <div className="detail-meta">
            <span><Building2 /> <strong>{app.company}</strong></span>
            {app.location && <span><MapPin /> {app.location}</span>}
            {app.url && <a href={app.url} rel="noreferrer" target="_blank"><ExternalLink /> Posting</a>}
          </div>
          <div className="inline-actions">
            <Pill tone={statusTone(app.status)}>{app.status}</Pill>
            {app.stale && <Pill tone="amber" icon={<AlarmClock />}>No update for {app.idle_days} days — follow up?</Pill>}
            {app.posting?.no_cover_letter && <Pill tone="amber">Posting: no cover letter</Pill>}
          </div>
        </div>
      </div>
      <div className="tabs">
        {['Overview', 'Letter', 'Posting', 'History'].map((label) => (
          <button className={tab === label ? 'active' : ''} key={label} onClick={() => setTab(label)}>{label}</button>
        ))}
      </div>
      {tab === 'Overview' && <OverviewTab app={app} />}
      {tab === 'Letter' && <LettersTab app={app} />}
      {tab === 'Posting' && <PostingTab app={app} />}
      {tab === 'History' && <HistoryTab app={app} />}
    </div>
  );
}
