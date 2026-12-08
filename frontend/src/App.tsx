import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  BriefcaseBusiness,
  FlaskConical,
  LayoutDashboard,
  LockKeyhole,
  Menu,
  Plus,
  Settings2,
  UserRound,
  X,
} from 'lucide-react';
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { api } from './api';
import { ApplicationDetailPage } from './pages/ApplicationDetail';
import { ApplicationsPage } from './pages/Applications';
import { DashboardPage } from './pages/Dashboard';
import { NewApplicationPage } from './pages/NewApplication';
import { ProfilePage } from './pages/Profile';
import { SettingsPage } from './pages/Settings';
import { Loading, Pill, UiProvider } from './components/ui';

const nav = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard, end: true },
  { label: 'Applications', to: '/applications', icon: BriefcaseBusiness },
  { label: 'Profile', to: '/profile', icon: UserRound },
  { label: 'Settings', to: '/settings', icon: Settings2 },
];

function Brand() {
  return (
    <Link className="brand" to="/">
      <span className="brand-mark">
        <BriefcaseBusiness />
      </span>
      <strong>jobapp</strong>
    </Link>
  );
}

function AppShell() {
  const [drawer, setDrawer] = useState(false);
  const { pathname } = useLocation();
  const { data: meta, isLoading } = useQuery({ queryKey: ['meta'], queryFn: api.meta });

  if (isLoading) return <Loading label="Starting jobapp…" />;

  return (
    <div className="app-frame">
      <aside className={`sidebar ${drawer ? 'open' : ''}`}>
        <div className="sidebar-top">
          <Brand />
          <button className="icon-button sidebar-close" onClick={() => setDrawer(false)}>
            <X />
          </button>
        </div>
        <Link
          className="button primary new-application"
          to="/applications/new"
          onClick={() => setDrawer(false)}
        >
          <Plus />
          New application
        </Link>
        <span className="eyebrow">Menu</span>
        <nav>
          {nav.map(({ label, to, icon: Icon, end }) => (
            <NavLink
              className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
              end={end}
              key={to}
              onClick={() => setDrawer(false)}
              to={to}
            >
              <Icon />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <span className="eyebrow">Privacy</span>
        <div className="privacy-area">
          {meta && (
            <Link to="/settings">
              <Pill icon={<LockKeyhole />} tone={meta.provider === 'anthropic' || meta.provider === 'gemini' ? 'amber' : 'mint'}>
                {meta.privacy_label}
              </Pill>
            </Link>
          )}
          {meta?.demo && (
            <Pill icon={<FlaskConical />} tone="amber">
              Demo data
            </Pill>
          )}
        </div>
      </aside>
      {drawer && <button aria-label="Close menu" className="scrim" onClick={() => setDrawer(false)} />}
      <div className="app-main">
        <header className="mobile-bar">
          <button aria-label="Open menu" className="icon-button" onClick={() => setDrawer(true)}>
            <Menu />
          </button>
          <Brand />
        </header>
        <main className="page-shell" key={pathname}>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/applications" element={<ApplicationsPage />} />
            <Route path="/applications/new" element={<NewApplicationPage />} />
            <Route path="/applications/:id" element={<ApplicationDetailPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<div>Page not found.</div>} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export function App() {
  return (
    <UiProvider>
      <AppShell />
    </UiProvider>
  );
}
