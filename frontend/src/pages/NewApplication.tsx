import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, MemoryStick, Sparkles } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { api, ApiError } from '../api';
import { Callout, Card, Field, PageHeader, Pill, useUi } from '../components/ui';
import {
  emptyPosting,
  PostingForm,
  postingPayload,
  type ParsedPostingValue,
} from '../components/PostingForm';
import type { Application } from '../types';

const blankTracking = {
  url: '',
  deadline: '',
  salary_expectation: '',
  contact_person: '',
  contact_email: '',
  notes: '',
};

export function NewApplicationPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { confirm, notify } = useUi();
  const { data: meta } = useQuery({ queryKey: ['meta'], queryFn: api.meta });
  const [raw, setRaw] = useState('');
  const [posting, setPosting] = useState<ParsedPostingValue>(emptyPosting);
  const [tracking, setTracking] = useState(blankTracking);
  const [normalized, setNormalized] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);

  const extract = useMutation({
    mutationFn: async () => {
      const provider = meta?.providers.find((item) => item.key === meta.provider);
      let cloudConfirmed = false;
      if (provider && !provider.is_local) {
        cloudConfirmed = await confirm({
          title: `Send data to ${provider.label}?`,
          message: `${provider.description} The posting and selected profile facts may be sent. Your contact details are not included.`,
          ok: 'Send to cloud',
        });
        if (!cloudConfirmed) throw new Error('Cloud extraction cancelled.');
      }
      return api.extract({ text: raw, cloud_confirmed: cloudConfirmed });
    },
    onSuccess: (result) => {
      const parsed = result.parsed as unknown as ParsedPostingValue;
      setPosting(parsed);
      setWarnings(parsed.warnings ?? []);
      setNormalized(result.normalized_text);
      notify('Extracted posting fields. Check every field before saving.');
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });

  const save = useMutation<Application, Error, boolean>({
    mutationFn: async (allowDuplicate: boolean) => {
      const cleanPosting = postingPayload(posting);
      if (!cleanPosting.title || !cleanPosting.company) {
        throw new Error('Job title and company are required.');
      }
      return api.createApplication({
        application: {
          ...tracking,
          company: cleanPosting.company,
          job_title: cleanPosting.title,
          location: cleanPosting.location,
          deadline: tracking.deadline || null,
          url: tracking.url || null,
          salary_expectation: tracking.salary_expectation || null,
          contact_person: tracking.contact_person || null,
          contact_email: tracking.contact_email || null,
          notes: tracking.notes || null,
          date_found: null,
          date_applied: null,
        },
        posting:
          raw.trim() ||
          cleanPosting.requirements.length ||
          cleanPosting.nice_to_haves.length ||
          cleanPosting.tech_stack.length ||
          cleanPosting.application_instructions ||
          cleanPosting.no_cover_letter
            ? cleanPosting
            : null,
        raw_posting: raw || null,
        normalized_posting: normalized,
        allow_duplicate: allowDuplicate,
      });
    },
    onSuccess: (app) => {
      notify('Application saved.');
      void queryClient.invalidateQueries({ queryKey: ['applications'] });
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      navigate(`/applications/${app.id}`);
    },
    onError: async (cause) => {
      if (cause instanceof ApiError && cause.status === 409) {
        const proceed = await confirm({
          title: 'Possible duplicate',
          message: 'A similar application may already exist. Save anyway?',
        });
        if (proceed) save.mutate(true);
        return;
      }
      notify(cause.message, 'negative');
    },
  });

  return (
    <div className="page">
      <PageHeader title="New application" subtitle="Paste a job posting, let jobapp pull out the details, then review and save." />
      <div className="even-grid">
        <Card>
          <div className="step-heading">
            <span>1</span><div><h2>Paste the posting</h2><p>The full text works best — copy it straight from the ad</p></div>
          </div>
          <textarea
            className="posting-text"
            placeholder="Paste the job posting text here…"
            rows={16}
            value={raw}
            onChange={(event) => setRaw(event.target.value)}
          />
          <div className="row-between wrap">
            <button className="button primary" disabled={!raw.trim() || extract.isPending} onClick={() => extract.mutate()}>
              <Sparkles /> {extract.isPending ? 'Extracting…' : 'Extract fields'}
            </button>
            <Pill icon={<MemoryStick />}>
              using {meta?.provider === 'template' ? 'offline parser' : meta?.provider}
            </Pill>
          </div>
          <div className="list-stack">
            {posting.no_cover_letter && (
              <Callout kind="warning" title="This posting asks for no cover letter (CV only).">
                You can still write a short “message only” text later.
              </Callout>
            )}
            {warnings.map((warning) => <Callout kind="warning" key={warning}>{warning}</Callout>)}
            {normalized && (
              <div className="success-line"><CheckCircle2 /> Extracted. Check every field on the right.</div>
            )}
          </div>
        </Card>
        <Card>
          <div className="step-heading">
            <span>2</span><div><h2>Review and save</h2><p>Check every field — you can edit anything later</p></div>
          </div>
          <PostingForm value={posting} onChange={setPosting} />
          <span className="eyebrow section-label">Tracking</span>
          <Field label="Posting URL">
            <input type="url" value={tracking.url} onChange={(event) => setTracking({ ...tracking, url: event.target.value })} />
          </Field>
          <div className="form-grid">
            <Field label="Deadline"><input type="date" value={tracking.deadline} onChange={(event) => setTracking({ ...tracking, deadline: event.target.value })} /></Field>
            <Field label="Salary expectation"><input value={tracking.salary_expectation} onChange={(event) => setTracking({ ...tracking, salary_expectation: event.target.value })} /></Field>
            <Field label="Contact person"><input value={tracking.contact_person} onChange={(event) => setTracking({ ...tracking, contact_person: event.target.value })} /></Field>
            <Field label="Contact email"><input type="email" value={tracking.contact_email} onChange={(event) => setTracking({ ...tracking, contact_email: event.target.value })} /></Field>
          </div>
          <Field label="Notes"><textarea rows={3} value={tracking.notes} onChange={(event) => setTracking({ ...tracking, notes: event.target.value })} /></Field>
          <div className="right-actions">
            <button className="button primary" disabled={save.isPending} onClick={() => save.mutate(false)}>
              <CheckCircle2 /> {save.isPending ? 'Saving…' : 'Save application'}
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
}
