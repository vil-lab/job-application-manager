import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlarmClock, BriefcaseBusiness, Download, Plus, Search } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { api, download } from '../api';
import { EmptyState, ErrorState, Loading, PageHeader, Pill, statusTone, useUi } from '../components/ui';

const statuses = [
  'In progress',
  'Applied',
  'Interview',
  'Closed - Hired',
  'Closed - Rejected',
];
const sorts = {
  date_found_desc: 'Date found (newest)',
  date_found_asc: 'Date found (oldest)',
  date_applied_desc: 'Date applied (newest)',
  date_applied_asc: 'Date applied (oldest)',
  updated_desc: 'Last updated',
  company_asc: 'Company (A–Z)',
};

function dateText(value: string | null) {
  if (!value) return '—';
  const [year, month, day] = value.split('-');
  return `${day}/${month}/${year}`;
}

export function ApplicationsPage() {
  const navigate = useNavigate();
  const { notify } = useUi();
  const [search, setSearch] = useState('');
  const [selectedStatuses, setSelectedStatuses] = useState<string[]>([]);
  const [sort, setSort] = useState('date_found_desc');
  const params = useMemo(() => {
    const result = new URLSearchParams({ sort });
    if (search.trim()) result.set('search', search.trim());
    selectedStatuses.forEach((status) => result.append('statuses', status));
    return result;
  }, [search, selectedStatuses, sort]);
  const { data, isLoading, error } = useQuery({
    queryKey: ['applications', params.toString()],
    queryFn: () => api.applications(params),
  });

  const exportCsv = async () => {
    try {
      await download(`/api/applications/export/csv?${params}`);
      notify('CSV exported.');
    } catch (cause) {
      notify(cause instanceof Error ? cause.message : 'Export failed.', 'negative');
    }
  };

  return (
    <div className="page">
      <PageHeader
        title="Applications"
        subtitle="Every role you have found, applied for or closed."
        actions={
          <>
            <button className="button secondary" onClick={exportCsv}>
              <Download /> Export CSV
            </button>
            <Link className="button primary" to="/applications/new">
              <Plus /> New application
            </Link>
          </>
        }
      />
      <div className="filter-row">
        <label className="search-input">
          <Search />
          <input
            aria-label="Search applications"
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search company, title or location…"
            value={search}
          />
        </label>
        <details className="status-picker">
          <summary>Status{selectedStatuses.length ? ` (${selectedStatuses.length})` : ''}</summary>
          <div>
            {statuses.map((status) => (
              <label className="checkbox-row" key={status}>
                <input
                  checked={selectedStatuses.includes(status)}
                  onChange={(event) =>
                    setSelectedStatuses((items) =>
                      event.target.checked
                        ? [...items, status]
                        : items.filter((item) => item !== status),
                    )
                  }
                  type="checkbox"
                />
                {status}
              </label>
            ))}
          </div>
        </details>
        <label className="compact-select">
          <span>Sort by</span>
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            {Object.entries(sorts).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
      </div>
      {isLoading ? <Loading /> : error ? <ErrorState error={error} /> : !data?.length ? (
        <EmptyState
          icon={<BriefcaseBusiness />}
          title={search || selectedStatuses.length ? 'No applications match' : 'No applications yet'}
          action={!search && !selectedStatuses.length ? (
            <Link className="button primary" to="/applications/new">Add application</Link>
          ) : undefined}
        />
      ) : (
        <>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Company</th><th>Job title</th><th>Status</th><th>Location</th>
                  <th>Found</th><th>Applied</th><th>Deadline</th>
                </tr>
              </thead>
              <tbody>
                {data.map((app) => (
                  <tr key={app.id} onClick={() => navigate(`/applications/${app.id}`)}>
                    <td><strong>{app.company}</strong></td>
                    <td>{app.job_title}</td>
                    <td>
                      <div className="status-cell">
                        <Pill tone={statusTone(app.status)}>{app.status}</Pill>
                        {app.stale && <AlarmClock className="warning-icon" aria-label={`No update for ${app.idle_days} days`} />}
                      </div>
                    </td>
                    <td className="muted">{app.location || '—'}</td>
                    <td className="muted">{dateText(app.date_found)}</td>
                    <td className="muted">{dateText(app.date_applied)}</td>
                    <td className="muted">{dateText(app.deadline)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <span className="subtle count-label">{data.length} application(s)</span>
        </>
      )}
    </div>
  );
}
