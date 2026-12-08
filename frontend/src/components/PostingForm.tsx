import { Field } from './ui';

export type ParsedPostingValue = {
  title: string | null;
  company: string | null;
  location: string | null;
  requirements: string[];
  nice_to_haves: string[];
  tech_stack: string[];
  application_instructions: string | null;
  no_cover_letter: boolean;
  language: string | null;
  method: 'llm' | 'heuristic' | 'manual' | string;
  model: string | null;
  warnings?: string[];
};

export const emptyPosting: ParsedPostingValue = {
  title: null,
  company: null,
  location: null,
  requirements: [],
  nice_to_haves: [],
  tech_stack: [],
  application_instructions: null,
  no_cover_letter: false,
  language: null,
  method: 'manual',
  model: null,
};

export function postingPayload(value: ParsedPostingValue): ParsedPostingValue {
  const blankToNull = (text: string | null) => text?.trim() || null;
  return {
    ...value,
    title: blankToNull(value.title),
    company: blankToNull(value.company),
    location: blankToNull(value.location),
    requirements: value.requirements.map((item) => item.trim()).filter(Boolean),
    nice_to_haves: value.nice_to_haves.map((item) => item.trim()).filter(Boolean),
    tech_stack: value.tech_stack.map((item) => item.trim()).filter(Boolean),
    application_instructions: blankToNull(value.application_instructions),
  };
}

export function PostingForm({
  value,
  onChange,
}: {
  value: ParsedPostingValue;
  onChange: (value: ParsedPostingValue) => void;
}) {
  const patch = (update: Partial<ParsedPostingValue>) => onChange({ ...value, ...update });
  return (
    <>
      <div className="form-grid">
        <Field label="Job title *">
          <input
            required
            value={value.title ?? ''}
            onChange={(event) => patch({ title: event.target.value || null })}
          />
        </Field>
        <Field label="Company *">
          <input
            required
            value={value.company ?? ''}
            onChange={(event) => patch({ company: event.target.value || null })}
          />
        </Field>
        <Field label="Location" className="col-span-full">
          <input
            value={value.location ?? ''}
            onChange={(event) => patch({ location: event.target.value || null })}
          />
        </Field>
      </div>
      <span className="eyebrow section-label">Requirements</span>
      <Field label="Must have (one per line)">
        <textarea
          rows={4}
          value={value.requirements.join('\n')}
          onChange={(event) =>
            patch({ requirements: event.target.value.split('\n').map((line) => line.trim()) })
          }
        />
      </Field>
      <Field label="Nice to have (one per line)">
        <textarea
          rows={4}
          value={value.nice_to_haves.join('\n')}
          onChange={(event) =>
            patch({ nice_to_haves: event.target.value.split('\n').map((line) => line.trim()) })
          }
        />
      </Field>
      <Field label="Tech stack (comma separated)">
        <input
          value={value.tech_stack.join(', ')}
          onChange={(event) =>
            patch({
              tech_stack: event.target.value.split(',').map((item) => item.trim()),
            })
          }
        />
      </Field>
      <span className="eyebrow section-label">How to apply</span>
      <Field label="Application instructions">
        <textarea
          rows={3}
          value={value.application_instructions ?? ''}
          onChange={(event) =>
            patch({ application_instructions: event.target.value || null })
          }
        />
      </Field>
      <label className="checkbox-row">
        <input
          checked={value.no_cover_letter}
          onChange={(event) => patch({ no_cover_letter: event.target.checked })}
          type="checkbox"
        />
        The posting says: no cover letter / CV only
      </label>
    </>
  );
}
