import React from 'react';
import { Outlet } from '@tanstack/react-router';
import { useAgency } from '../../context/AgencyContext';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { ToastContainer } from '../ui/Toast';
import { AgencyLoginView } from '../auth/AgencyLoginView';

export const AgencyLayout: React.FC = () => {
  const { isAuthenticated, isLoading, currentTenant } = useAgency();

  if (isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-200">
        <div className="text-sm font-medium">Verifying agency session and tenant membership...</div>
      </main>
    );
  }

  if (!isAuthenticated || !currentTenant.id) {
    return <AgencyLoginView />;
  }

  return (
    <div className="flex h-screen bg-slate-950 text-slate-100 overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
      <ToastContainer />
    </div>
  );
};
