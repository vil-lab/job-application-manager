import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Badge,
  Bolt,
  CheckCircle2,
  ContactRound,
  Copy,
  Download,
  Edit3,
  FileCode2,
  GraduationCap,
  Plus,
  Rocket,
  Save,
  Settings2,
  Trash2,
  Upload,
  UserRound,
  UsersRound,
  History as WorkHistory,
} from 'lucide-react';
import { api } from '../api';
import {
  Card,
  CardHeader,
  ErrorState,
  Field,
  Loading,
  Modal,
  PageHeader,
  Pill,
  useUi,
} from '../components/ui';
import type { Achievement, Profile } from '../types';

type FormValues = Record<string, unknown>;
type FieldSpec = {
  name: string;
  label: string;
  kind?: 'text' | 'textarea' | 'number' | 'checkbox' | 'select' | 'date';
  options?: string[];
  required?: boolean;
};

const deleteKinds: Record<string, string> = {
  experiences: 'experience',
  projects: 'project',
  achievements: 'achievement',
  skills: 'skill',
  education: 'education',
  languages: 'language',
  references: 'reference',
};

function ItemDialog({
  title,
  fields,
  initial,
  onClose,
  onSave,
}: {
  title: string;
  fields: FieldSpec[];
  initial?: FormValues;
  onClose: () => void;
  onSave: (values: FormValues) => Promise<void>;
}) {
  const { notify } = useUi();
  const [values, setValues] = useState<FormValues>(
    Object.fromEntries(fields.map((field) => [field.name, initial?.[field.name] ?? (field.kind === 'checkbox' ? true : '')])),
  );
  const [saving, setSaving] = useState(false);
  const update = (name: string, value: unknown) => setValues((current) => ({ ...current, [name]: value }));

  return (
    <Modal onClose={onClose} size="large">
      <div className="dialog-title">{title}</div>
      <div className="dialog-grid">
        {fields.map((field) => (
          <Field key={field.name} label={field.label} className={field.kind === 'textarea' ? 'col-span-full' : ''}>
            {field.kind === 'textarea' ? (
              <textarea required={field.required} rows={4} value={String(values[field.name] ?? '')} onChange={(event) => update(field.name, event.target.value || null)} />
            ) : field.kind === 'checkbox' ? (
              <input type="checkbox" checked={Boolean(values[field.name])} onChange={(event) => update(field.name, event.target.checked)} />
            ) : field.kind === 'select' ? (
              <select value={String(values[field.name] ?? '')} onChange={(event) => update(field.name, event.target.value || null)}>
                <option value="" />
                {field.options?.map((option) => <option key={option}>{option}</option>)}
              </select>
            ) : (
              <input
                required={field.required}
                type={field.kind === 'number' ? 'number' : field.kind === 'date' ? 'date' : 'text'}
                value={String(values[field.name] ?? '')}
                onChange={(event) => update(field.name, field.kind === 'number' ? (event.target.value ? Number(event.target.value) : null) : event.target.value || null)}
              />
            )}
          </Field>
        ))}
      </div>
      <div className="dialog-actions">
        <button className="button ghost" type="button" onClick={onClose}>Cancel</button>
        <button className="button primary" disabled={saving} onClick={async () => {
          setSaving(true);
          try {
            await onSave(values);
            onClose();
          } catch (cause) {
            notify(cause instanceof Error ? cause.message : 'Could not save.', 'negative');
          } finally {
            setSaving(false);
          }
        }} type="button"><Save /> Save</button>
      </div>
    </Modal>
  );
}

function SectionHeader({
  title,
  subtitle,
  icon,
  tone,
  children,
}: {
  title: string;
  subtitle: string;
  icon: ReactNode;
  tone?: string;
  children?: ReactNode;
}) {
  return (
    <Card>
      <CardHeader title={title} subtitle={subtitle} icon={icon} tone={tone} actions={children} />
    </Card>
  );
}

function AchievementRow({
  item,
  onEdit,
  onDelete,
}: {
  item: Achievement;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <div className="achievement-row">
      <CheckCircle2 className={item.active ? 'success-icon' : 'subtle'} />
      <div className="grow">
        <p>{item.text}</p>
        <div className="inline-actions">
          {item.metric && <Pill tone="mint">{item.metric}</Pill>}
          {item.tags.map((tag) => <Pill key={tag}>{tag}</Pill>)}
        </div>
      </div>
      <button className="icon-button" aria-label="Edit achievement" onClick={onEdit}><Edit3 /></button>
      <button className="icon-button danger-text" aria-label="Delete achievement" onClick={onDelete}><Trash2 /></button>
    </div>
  );
}

function ProfileContent({ profile: initial }: { profile: Profile }) {
  const { notify, confirm } = useUi();
  const queryClient = useQueryClient();
  const [profile, setProfile] = useState(initial);
  const [dialog, setDialog] = useState<{
    title: string;
    fields: FieldSpec[];
    initial?: FormValues;
    onSave: (values: FormValues) => Promise<void>;
  } | null>(null);
  const refresh = (next: Profile) => {
    setProfile(next);
    void queryClient.setQueryData(['profile'], next);
  };
  const removeItem = async (kind: string, id: number, label: string) => {
    if (!(await confirm({ title: `Delete ${label}?`, message: `This deletes the ${label}.`, ok: 'Delete', danger: true }))) return;
    await api.profileDelete(deleteKinds[kind], id);
    const next = await api.profile();
    if (next) refresh(next);
    notify('Deleted.');
  };
  const saveContact = useMutation({
    mutationFn: (body: { contact: Profile['contact']; summary: string | null }) => api.saveContact(body),
    onSuccess: (next) => { refresh(next); notify('Saved.'); },
    onError: (cause) => notify(cause.message, 'negative'),
  });
  const savePreferences = useMutation({
    mutationFn: (body: Profile['preferences']) => api.savePreferences(body),
    onSuccess: (next) => { refresh(next); notify('Saved.'); },
  });

  const editItem = (kind: string, title: string, fields: FieldSpec[], initial?: FormValues, id?: number, transform?: (values: FormValues) => unknown) => {
    setDialog({
      title,
      fields,
      initial,
      onSave: async (values) => {
        const payload = transform ? transform(values) : values;
        const next = id
          ? await api.profileUpdate(kind, id, payload)
          : await api.profileCreate(kind, payload);
        refresh(next);
        notify('Saved.');
      },
    });
  };
  const editAchievement = (item?: Achievement, experienceId?: number, projectId?: number) => {
    editItem(
      'achievements',
      'Achievement',
      [
        { name: 'text', label: 'What you did and the result (one fact)', kind: 'textarea', required: true },
        { name: 'metric', label: 'Metric, exactly as stated (e.g. 40%)' },
        { name: 'tags', label: 'Tags (comma separated)' },
        { name: 'active', label: 'Use in letters', kind: 'checkbox' },
      ],
      item ? { ...item, tags: item.tags.join(', ') } : undefined,
      item?.id,
      (values) => ({
        achievement: {
          ...values,
          tags: String(values.tags ?? '').split(',').map((value) => value.trim()).filter(Boolean),
          active: Boolean(values.active),
          metric_context: null,
        },
        experience_id: experienceId ?? null,
        project_id: projectId ?? null,
      }),
    );
  };

  const tabs: [string, ReactNode][] = [
    ['Contact & summary', <Card key="contact">
      <CardHeader title="Contact & summary" subtitle="Only added to the letter header on your machine — never sent to a language model." icon={<Badge />} />
      <div className="form-grid">
        <Field label="Full name *"><input required value={profile.contact.full_name} onChange={(event) => setProfile({ ...profile, contact: { ...profile.contact, full_name: event.target.value } })} /></Field>
        {(['headline', 'email', 'phone', 'location', 'website', 'linkedin', 'github'] as const).map((field) => (
          <Field key={field} label={field[0].toUpperCase() + field.slice(1)}><input value={profile.contact[field] ?? ''} onChange={(event) => setProfile({ ...profile, contact: { ...profile.contact, [field]: event.target.value || null } })} /></Field>
        ))}
      </div>
      <Field label="Summary"><textarea rows={4} value={profile.summary ?? ''} onChange={(event) => setProfile({ ...profile, summary: event.target.value || null })} /></Field>
      <div className="right-actions"><button className="button primary" onClick={() => saveContact.mutate({ contact: profile.contact, summary: profile.summary })}><CheckCircle2 /> Save contact & summary</button></div>
    </Card>],
    ['Experience', <div className="page-stack" key="experience">
      <SectionHeader title="Work history" subtitle="Jobs and the concrete results you achieved there" icon={<WorkHistory />}>
        <button className="button primary" onClick={() => editItem('experiences', 'Job', [
          { name: 'company', label: 'Company *', required: true }, { name: 'role', label: 'Role *', required: true }, { name: 'location', label: 'Location' },
          { name: 'start', label: 'Start date (YYYY-MM-DD) *', kind: 'date', required: true }, { name: 'end', label: 'End date', kind: 'date' },
          { name: 'employment_type', label: 'Employment type' }, { name: 'description', label: 'Description', kind: 'textarea' },
        ], undefined, undefined, (values) => ({ ...values, achievements: [] }))}><Plus /> Add job</button>
      </SectionHeader>
      {profile.experience.map((item) => (
        <Card key={item.id}>
          <div className="row-between"><div><h2>{item.role} — {item.company}</h2><p className="subtle">{item.start} – {item.end ?? 'present'}{item.location ? ` · ${item.location}` : ''}</p></div><div><button className="icon-button" onClick={() => editItem('experiences', 'Job', [
            { name: 'company', label: 'Company *', required: true }, { name: 'role', label: 'Role *', required: true }, { name: 'location', label: 'Location' },
            { name: 'start', label: 'Start date *', kind: 'date', required: true }, { name: 'end', label: 'End date', kind: 'date' },
            { name: 'employment_type', label: 'Employment type' }, { name: 'description', label: 'Description', kind: 'textarea' },
          ], item as unknown as FormValues, item.id, (values) => ({ ...values, achievements: [] }))}><Edit3 /></button><button className="icon-button danger-text" onClick={() => void removeItem('experiences', item.id, 'experience')}><Trash2 /></button></div></div>
          {item.description && <p className="muted">{item.description}</p>}
          {item.achievements.map((achievement) => <AchievementRow key={achievement.id} item={achievement} onEdit={() => editAchievement(achievement, item.id)} onDelete={() => void removeItem('achievements', achievement.id, 'achievement')} />)}
          <button className="text-button" onClick={() => editAchievement(undefined, item.id)}><Plus /> Add achievement</button>
        </Card>
      ))}
    </div>],
    ['Projects & other', <div className="page-stack" key="projects">
      <SectionHeader title="Projects & other" subtitle="Side projects, talks, volunteering and awards" icon={<Rocket />} tone="violet">
        <button className="button secondary" onClick={() => editAchievement()}><Plus /> Other achievement</button>
        <button className="button primary" onClick={() => editItem('projects', 'Project', [
          { name: 'name', label: 'Name *', required: true }, { name: 'description', label: 'Description', kind: 'textarea' }, { name: 'url', label: 'URL' },
          { name: 'start', label: 'Start date', kind: 'date' }, { name: 'end', label: 'End date', kind: 'date' },
        ], undefined, undefined, (values) => ({ ...values, achievements: [] }))}><Plus /> Add project</button>
      </SectionHeader>
      {profile.projects.map((item) => <Card key={item.id}>
        <div className="row-between"><div><h2>{item.name}</h2>{item.url && <a href={item.url}>{item.url}</a>}</div><div><button className="icon-button" onClick={() => editItem('projects', 'Project', [
          { name: 'name', label: 'Name *', required: true }, { name: 'description', label: 'Description', kind: 'textarea' }, { name: 'url', label: 'URL' }, { name: 'start', label: 'Start date', kind: 'date' }, { name: 'end', label: 'End date', kind: 'date' },
        ], item as unknown as FormValues, item.id, (values) => ({ ...values, achievements: [] }))}><Edit3 /></button><button className="icon-button danger-text" onClick={() => void removeItem('projects', item.id, 'project')}><Trash2 /></button></div></div>
        {item.description && <p className="muted">{item.description}</p>}
        {item.achievements.map((achievement) => <AchievementRow key={achievement.id} item={achievement} onEdit={() => editAchievement(achievement, undefined, item.id)} onDelete={() => void removeItem('achievements', achievement.id, 'achievement')} />)}
        <button className="text-button" onClick={() => editAchievement(undefined, undefined, item.id)}><Plus /> Add achievement</button>
      </Card>)}
      {profile.achievements.length > 0 && <Card><h2>Other achievements</h2>{profile.achievements.map((item) => <AchievementRow key={item.id} item={item} onEdit={() => editAchievement(item)} onDelete={() => void removeItem('achievements', item.id, 'achievement')} />)}</Card>}
    </div>],
    ['Skills', <div className="page-stack" key="skills"><SectionHeader title="Skills" subtitle="Click a skill to edit it; remove it with the ×" icon={<Bolt />} tone="teal"><button className="button primary" onClick={() => editItem('skills', 'Skill', [
      { name: 'name', label: 'Name *', required: true }, { name: 'category', label: 'Category', kind: 'select', options: ['language', 'framework', 'tool', 'platform', 'domain', 'soft'] },
      { name: 'level', label: 'Level', kind: 'select', options: ['basic', 'intermediate', 'advanced', 'expert'] }, { name: 'years', label: 'Years', kind: 'number' }, { name: 'aliases', label: 'Other spellings (comma separated)' },
    ], undefined, undefined, (values) => ({ ...values, aliases: String(values.aliases ?? '').split(',').map((item) => item.trim()).filter(Boolean) }))}><Plus /> Add skill</button></SectionHeader>
      <Card className="chip-list">{profile.skills.map((skill) => <span className="skill-chip" key={skill.id}><button onClick={() => editItem('skills', 'Skill', [
        { name: 'name', label: 'Name *', required: true }, { name: 'category', label: 'Category', kind: 'select', options: ['language', 'framework', 'tool', 'platform', 'domain', 'soft'] }, { name: 'level', label: 'Level', kind: 'select', options: ['basic', 'intermediate', 'advanced', 'expert'] }, { name: 'years', label: 'Years', kind: 'number' }, { name: 'aliases', label: 'Other spellings' },
      ], { ...skill, aliases: skill.aliases.join(', ') } as unknown as FormValues, skill.id, (values) => ({ ...values, aliases: String(values.aliases ?? '').split(',').map((item) => item.trim()).filter(Boolean) }))}>{skill.name}{skill.level ? ` · ${skill.level}` : ''}{skill.years != null ? ` · ${skill.years}y` : ''}</button><button aria-label="Delete skill" onClick={() => void removeItem('skills', skill.id, 'skill')}>×</button></span>)}</Card>
    </div>],
    ['Education & languages', <div className="page-stack" key="education">
      <Card><CardHeader title="Education" subtitle="Degrees, courses and certificates" icon={<GraduationCap />} actions={<button className="button ghost" onClick={() => editItem('education', 'Education', [
        { name: 'institution', label: 'Institution *', required: true }, { name: 'degree', label: 'Degree' }, { name: 'field', label: 'Field' }, { name: 'start', label: 'Start date', kind: 'date' }, { name: 'end', label: 'End date', kind: 'date' }, { name: 'notes', label: 'Notes', kind: 'textarea' },
      ])}><Plus /> Add education</button>} />{profile.education.map((item) => <div className="list-row row-between" key={item.id}><div><strong>{[item.degree, item.field].filter(Boolean).join(' ') || item.institution}</strong><p className="subtle">{item.institution} · {item.start ?? '?'} – {item.end ?? 'present'}</p></div><div><button className="icon-button" onClick={() => editItem('education', 'Education', [
        { name: 'institution', label: 'Institution *', required: true }, { name: 'degree', label: 'Degree' }, { name: 'field', label: 'Field' }, { name: 'start', label: 'Start date', kind: 'date' }, { name: 'end', label: 'End date', kind: 'date' }, { name: 'notes', label: 'Notes', kind: 'textarea' },
      ], item as unknown as FormValues, item.id)}><Edit3 /></button><button className="icon-button danger-text" onClick={() => void removeItem('education', item.id, 'education')}><Trash2 /></button></div></div>)}</Card>
      <Card><CardHeader title="Languages" subtitle="Spoken languages and level" icon={<UserRound />} tone="sky" actions={<button className="button ghost" onClick={() => editItem('languages', 'Language', [{ name: 'language', label: 'Language *', required: true }, { name: 'proficiency', label: 'Level (A1–C2, native)' }])}><Plus /> Add language</button>} />{profile.languages.map((item) => <div className="list-row row-between" key={item.id}><div className="inline-actions"><strong>{item.language}</strong><Pill tone="sky">{item.proficiency || '–'}</Pill></div><div><button className="icon-button" onClick={() => editItem('languages', 'Language', [{ name: 'language', label: 'Language *', required: true }, { name: 'proficiency', label: 'Level (A1–C2, native)' }], item as unknown as FormValues, item.id)}><Edit3 /></button><button className="icon-button danger-text" onClick={() => void removeItem('languages', item.id, 'language')}><Trash2 /></button></div></div>)}</Card>
    </div>],
    ['References', <div className="page-stack" key="references"><SectionHeader title="References" subtitle="People who can vouch for you. Copy details into application forms — never used in letters or sent to a model." icon={<ContactRound />} tone="amber"><button className="button primary" onClick={() => editItem('references', 'Reference', [
      { name: 'name', label: 'Name *', required: true }, { name: 'job_title', label: 'Work title' }, { name: 'company', label: 'Company' }, { name: 'email', label: 'Email' }, { name: 'phone', label: 'Phone' }, { name: 'relation', label: 'How they know you' },
    ])}><Plus /> Add reference</button></SectionHeader>{profile.references.map((item) => <Card key={item.id}><div className="row-between"><div><h2>{item.name}</h2><p className="subtle">{item.relation}</p></div><div className="inline-actions"><button className="button ghost" onClick={() => void navigator.clipboard.writeText([item.name, [item.job_title, item.company].filter(Boolean).join(', '), item.email, item.phone, item.relation ? `Relationship: ${item.relation}` : ''].filter(Boolean).join('\n')).then(() => notify('Reference copied.'))}><Copy /> Copy all</button><button className="icon-button" onClick={() => editItem('references', 'Reference', [
      { name: 'name', label: 'Name *', required: true }, { name: 'job_title', label: 'Work title' }, { name: 'company', label: 'Company' }, { name: 'email', label: 'Email' }, { name: 'phone', label: 'Phone' }, { name: 'relation', label: 'How they know you' },
    ], item as unknown as FormValues, item.id)}><Edit3 /></button><button className="icon-button danger-text" onClick={() => void removeItem('references', item.id, 'reference')}><Trash2 /></button></div></div>{(['name', 'job_title', 'company', 'email', 'phone'] as const).map((field) => item[field] && <div className="reference-row" key={field}><span>{field.replace('_', ' ')}</span><strong>{item[field]}</strong><button className="icon-button" onClick={() => void navigator.clipboard.writeText(item[field]!).then(() => notify(`${field} copied.`))}><Copy /></button></div>)}</Card>)}</div>],
    ['Letter preferences', <Card key="preferences"><CardHeader title="Letter preferences" subtitle="Defaults used when you generate a letter" icon={<Settings2 />} /><div className="form-grid"><Field label="Default tone"><select value={profile.preferences.tone} onChange={(event) => setProfile({ ...profile, preferences: { ...profile.preferences, tone: event.target.value } })}>{['professional', 'warm', 'enthusiastic', 'concise'].map((value) => <option key={value}>{value}</option>)}</select></Field><Field label="Default length"><select value={profile.preferences.length} onChange={(event) => setProfile({ ...profile, preferences: { ...profile.preferences, length: event.target.value } })}><option value="short">Short</option><option value="standard">Standard</option></select></Field><Field label="Requirements you don't meet"><select value={profile.preferences.gap_handling} onChange={(event) => setProfile({ ...profile, preferences: { ...profile.preferences, gap_handling: event.target.value } })}><option value="honest_sentence">Write an honest sentence</option><option value="placeholder">Insert a placeholder</option><option value="omit">Leave gaps out</option></select></Field><Field label="Letter language"><select value="en"><option value="en">English</option></select></Field><Field label="Signature"><input value={profile.preferences.signature ?? ''} onChange={(event) => setProfile({ ...profile, preferences: { ...profile.preferences, signature: event.target.value || null } })} /></Field></div><div className="right-actions"><button className="button primary" onClick={() => savePreferences.mutate(profile.preferences)}><Save /> Save preferences</button></div></Card>],
    ['Import / export (YAML)', <YamlPanel key="yaml" onImported={refresh} />],
  ];
  const [active, setActive] = useState(tabs[0][0]);

  return (
    <>
      <div className="side-grid profile-grid">
        <div className="vertical-tabs">
          {tabs.map(([label], index) => {
            const icons = [Badge, WorkHistory, Rocket, Bolt, GraduationCap, UsersRound, Settings2, FileCode2];
            const Icon = icons[index];
            return <button className={active === label ? 'active' : ''} key={label} onClick={() => setActive(label)}><Icon />{label}</button>;
          })}
        </div>
        <div>{tabs.find(([label]) => label === active)?.[1]}</div>
      </div>
      {dialog && <ItemDialog {...dialog} onClose={() => setDialog(null)} />}
    </>
  );
}

function YamlPanel({ onImported }: { onImported: (profile: Profile) => void }) {
  const { confirm, notify } = useUi();
  const { data, isLoading, error } = useQuery({
    queryKey: ['profile-yaml'],
    queryFn: api.profileYaml,
  });
  const [text, setText] = useState('');
  const current = text || data || '';
  const validate = async () => {
    try { await api.validateYaml(current); notify('YAML is valid.'); } catch (cause) { notify(cause instanceof Error ? cause.message : 'Invalid YAML.', 'negative'); }
  };
  const importYaml = async () => {
    if (!(await confirm({ title: 'Replace profile?', message: 'This will replace your entire stored profile with the YAML below.', ok: 'Replace profile', danger: true }))) return;
    try { onImported(await api.importYaml(current)); notify('Profile imported.'); } catch (cause) { notify(cause instanceof Error ? cause.message : 'Import failed.', 'negative'); }
  };
  const upload = async (file: File | undefined) => {
    if (file) setText(await file.text());
  };
  if (isLoading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  return (
    <Card>
      <CardHeader title="Import / export" subtitle="Edit the whole profile as YAML, or import a file. Importing REPLACES the stored profile." icon={<FileCode2 />} />
      <textarea aria-label="Profile YAML" className="yaml-editor" rows={22} value={current} onChange={(event) => setText(event.target.value)} />
      <div className="row-between wrap">
        <label className="button secondary file-button"><Upload /> Import a .yaml file<input type="file" accept=".yaml,.yml,text/yaml" onChange={(event) => void upload(event.target.files?.[0])} /></label>
        <div className="inline-actions">
          <button className="button ghost" onClick={() => void validate()}><CheckCircle2 /> Validate</button>
          <button className="button primary" onClick={() => void importYaml()}><Upload /> Replace profile from YAML</button>
          <button className="button secondary" onClick={() => { const blob = new Blob([current], { type: 'text/yaml' }); const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = 'profile.yaml'; link.click(); URL.revokeObjectURL(url); }}><Download /> Download YAML</button>
        </div>
      </div>
    </Card>
  );
}

export function ProfilePage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['profile'], queryFn: api.profile });
  if (isLoading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  const profile = data ?? {
    contact: { full_name: 'Your Name', headline: null, email: null, phone: null, location: null, website: null, linkedin: null, github: null },
    summary: null,
    preferences: { tone: 'professional', length: 'standard', language: 'en', gap_handling: 'honest_sentence', signature: null },
    experience: [], projects: [], achievements: [], skills: [], education: [], languages: [], references: [],
  };
  return (
    <div className="page">
      <PageHeader title="Profile" subtitle="Enter your experience once. Letters may only use facts written here — nothing else." />
      <ProfileContent key={data ? 'profile' : 'empty'} profile={profile} />
    </div>
  );
}
