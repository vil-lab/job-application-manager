export type Provider = {
  key: string;
  label: string;
  is_local: boolean;
  description: string;
};

export type Meta = {
  demo: boolean;
  providers: Provider[];
  provider: string;
  privacy_label: string;
  data_folder: string;
  database: string;
  exports: string;
};

export type Dashboard = {
  total: number;
  counts_by_status: Record<string, number>;
  per_week: [string, number][];
  ever_applied: number;
  responded: number;
  interviews: number;
  rejections: number;
  response_rate: number | null;
  rejection_rate: number | null;
  weeks: number;
  reminder_days: number;
  profile_problems: string[];
  stale: { id: number; company: string; job_title: string; idle_days: number }[];
};

export type Posting = {
  raw_text: string;
  normalized_text: string;
  title: string | null;
  company: string | null;
  location: string | null;
  requirements: string[];
  nice_to_haves: string[];
  tech_stack: string[];
  application_instructions: string | null;
  no_cover_letter: boolean;
  language: string | null;
  method: string;
  model: string | null;
};

export type HistoryItem = {
  id: number;
  from_status: string | null;
  to_status: string;
  changed_at: string;
  note: string | null;
};

export type Application = {
  id: number;
  company: string;
  job_title: string;
  url: string | null;
  location: string | null;
  date_found: string | null;
  date_applied: string | null;
  deadline: string | null;
  salary_expectation: string | null;
  contact_person: string | null;
  contact_email: string | null;
  notes: string | null;
  status: string;
  status_changed_at: string;
  last_follow_up_at: string | null;
  created_at: string;
  updated_at: string;
  posting: Posting | null;
  status_history: HistoryItem[];
  stale: boolean;
  idle_days: number;
};

export type ApplicationListItem = Pick<
  Application,
  | 'id'
  | 'company'
  | 'job_title'
  | 'status'
  | 'location'
  | 'date_found'
  | 'date_applied'
  | 'deadline'
  | 'stale'
  | 'idle_days'
>;

export type ApplicationInput = {
  company: string;
  job_title: string;
  url: string | null;
  location: string | null;
  date_found: string | null;
  date_applied: string | null;
  deadline: string | null;
  salary_expectation: string | null;
  contact_person: string | null;
  contact_email: string | null;
  notes: string | null;
};

export type Duplicate = Pick<Application, 'id' | 'company' | 'job_title' | 'status'>;

export type Achievement = {
  id: number;
  text: string;
  metric: string | null;
  metric_context: string | null;
  tags: string[];
  active: boolean;
};

export type Experience = {
  id: number;
  company: string;
  role: string;
  location: string | null;
  start: string | null;
  end: string | null;
  employment_type: string | null;
  description: string | null;
  achievements: Achievement[];
};

export type Project = {
  id: number;
  name: string;
  description: string | null;
  url: string | null;
  start: string | null;
  end: string | null;
  achievements: Achievement[];
};

export type Skill = {
  id: number;
  name: string;
  category: string | null;
  level: string | null;
  years: number | null;
  aliases: string[];
};

export type Education = {
  id: number;
  institution: string;
  degree: string | null;
  field: string | null;
  start: string | null;
  end: string | null;
  notes: string | null;
};

export type Language = { id: number; language: string; proficiency: string | null };
export type Reference = {
  id: number;
  name: string;
  job_title: string | null;
  company: string | null;
  email: string | null;
  phone: string | null;
  relation: string | null;
};
export type Preferences = {
  tone: string;
  length: string;
  language: string;
  gap_handling: string;
  signature: string | null;
};
export type Contact = {
  full_name: string;
  headline: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  website: string | null;
  linkedin: string | null;
  github: string | null;
};

export type Profile = {
  contact: Contact;
  summary: string | null;
  preferences: Preferences;
  experience: Experience[];
  projects: Project[];
  achievements: Achievement[];
  skills: Skill[];
  education: Education[];
  languages: Language[];
  references: Reference[];
};

export type Settings = {
  provider: string;
  reminder_days: number;
  anthropic_model: string | null;
  gemini_model: string | null;
  ollama_model: string | null;
  cloud_consent_at: string | null;
  providers: Provider[];
  effective_models: Record<string, string | null>;
};

export type GenerationOptions = {
  tone: string;
  length: string;
  language: string;
  mode: string;
  gap_handling: string;
};

export type GapItem = {
  id: number;
  requirement_text: string;
  kind: string;
  coverage: string;
  evidence_fact_ids: string[];
  note: string | null;
};

export type LetterVersion = {
  id: number;
  version_no: number;
  origin: string;
  mode: string;
  body_text: string;
  tone: string | null;
  length: string | null;
  language: string | null;
  provider: string | null;
  model: string | null;
  is_cloud: boolean;
  prompt_version: string | null;
  fact_ids_used: string[];
  validation_status: string;
  validation_issues: Record<string, string>[];
  warnings_acknowledged: boolean;
  is_final: boolean;
  created_at: string;
  gap_items: GapItem[];
};

export type Letters = {
  defaults: GenerationOptions;
  profile_problems: string[];
  no_cover_letter: boolean;
  has_posting: boolean;
  provider: Provider;
  fact_text: Record<string, string>;
  versions: LetterVersion[];
};
