import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Bell,
  BriefcaseBusiness,
  Check,
  TrendingDown,
  TrendingUp,
  UsersRound,
  Waypoints,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import {
  Callout,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Loading,
  PageHeader,
  Pill,
  useUi,
} from '../components/ui';

const statuses = [
  ['In progress', 'slate'],
  ['Applied', 'sky'],
  ['Interview', 'violet'],
  ['Closed - Hired', 'mint'],
  ['Closed - Rejected', 'rose'],
] as const;

function percent(value: number | null) {
  return value === null ? '–' : `${Math.round(value * 100)}%`;
}

function Stat({
  label,
  value,
  icon,
  tone,
  hint,
}: {
  label: string;
  value: string;
  icon: React.ReactNode;
  tone: string;
  hint: string;
}) {
  return (
    <Card className="stat-card">
      <div>
        <span className="muted">{label}</span>
        <span className={`icon-tile tone-${tone}`}>{icon}</span>
      </div>
      <strong>{value}</strong>
      <small>{hint}</small>
    </Card>
  );
}

export function DashboardPage() {
  const { notify } = useUi();
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard'],
    queryFn: api.dashboard,
  });
  const followUp = useMutation({
    mutationFn: api.followUp,
    onSuccess: () => {
      notify('Follow-up recorded.');
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (cause) => notify(cause.message, 'negative'),
  });

  if (isLoading) return <Loading />;
  if (error) return <ErrorState error={error} />;
  if (!data) return null;

  const active =
    data.total -
    (data.counts_by_status['Closed - Hired'] ?? 0) -
    (data.counts_by_status['Closed - Rejected'] ?? 0);
  const maxWeek = Math.max(1, ...data.per_week.map((item) => item[1]));

  return (
    <div className="page">
      <PageHeader title="Dashboard" subtitle="Your job search at a glance." />
      {data.profile_problems.length > 0 && (
        <Callout kind="warning" title="Finish your profile to generate letters">
          {data.profile_problems.map((problem) => <div key={problem}>{problem}</div>)}
          <Link className="text-link" to="/profile">
            Open profile <ArrowRight />
          </Link>
        </Callout>
      )}
      {data.total === 0 ? (
        <EmptyState
          icon={<BriefcaseBusiness />}
          title="No applications yet"
          hint="Paste a job posting and jobapp extracts the role, requirements and tech stack."
          action={
            <Link className="button primary" to="/applications/new">
              Add your first application
            </Link>
          }
        />
      ) : (
        <>
          <div className="kpi-grid">
            <Stat label="Total applications" value={String(data.total)} icon={<BriefcaseBusiness />} tone="primary" hint={`${active} still open`} />
            <Stat label="Response rate" value={percent(data.response_rate)} icon={<TrendingUp />} tone="sky" hint={`${data.responded} of ${data.ever_applied} applications answered`} />
            <Stat label="Interviews" value={String(data.interviews)} icon={<UsersRound />} tone="violet" hint="reached the interview stage" />
            <Stat label="Rejections" value={String(data.rejections)} icon={<TrendingDown />} tone="rose" hint={`rejection rate ${percent(data.rejection_rate)}`} />
          </div>
          <Card>
            <CardHeader title="Pipeline" subtitle="Where every application stands" icon={<Waypoints />} />
            <div className="pipeline-bar">
              {statuses.map(([status, tone]) => {
                const count = data.counts_by_status[status] ?? 0;
                return count > 0 ? (
                  <span
                    className={`bg-tone-${tone}`}
                    key={status}
                    style={{ flex: count }}
                    title={`${status}: ${count}`}
                  />
                ) : null;
              })}
            </div>
            <div className="legend-grid">
              {statuses.map(([status, tone]) => (
                <div className="legend-item" key={status}>
                  <span className={`dot bg-tone-${tone}`} />
                  <span>{status}</span>
                  <strong>{data.counts_by_status[status] ?? 0}</strong>
                </div>
              ))}
            </div>
          </Card>
          <div className="split-grid">
            <Card>
              <CardHeader title="Weekly activity" subtitle={`Applications sent per week · last ${data.weeks} weeks`} icon={<TrendingUp />} tone="sky" />
              <div className="bar-chart">
                {data.per_week.map(([week, count]) => (
                  <div className="bar-column" key={week} title={`${week}: ${count}`}>
                    <div className="bar-value" style={{ height: `${Math.max(3, (count / maxWeek) * 100)}%` }} />
                    <small>{week.replace(/^\d{4}-W/, '')}</small>
                  </div>
                ))}
              </div>
            </Card>
            <Card>
              <CardHeader title="Follow-ups" subtitle={`'Applied' with no update for ${data.reminder_days}+ days`} icon={<Bell />} tone="amber" />
              {data.stale.length === 0 ? (
                <div className="caught-up"><Check /><span>You're all caught up.</span></div>
              ) : (
                <div className="list-stack">
                  {data.stale.map((app) => (
                    <div className="list-row" key={app.id}>
                      <div className="row-between">
                        <Link className="strong" to={`/applications/${app.id}`}>{app.company}</Link>
                        <Pill tone="amber">{app.idle_days} days</Pill>
                      </div>
                      <span className="muted">{app.job_title}</span>
                      <button className="text-button" disabled={followUp.isPending} onClick={() => followUp.mutate(app.id)}>
                        Mark followed up
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
