import React from 'react';
import ReactDOM from 'react-dom/client';
import { RouterProvider } from '@tanstack/react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AgencyProvider, useAgency } from './context/AgencyContext';
import { AgencyLoginView } from './components/auth/AgencyLoginView';
import { router } from './routes/router';
import './index.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 5,
      refetchOnWindowFocus: false,
    },
  },
});

const AgencyGate: React.FC = () => {
  const { isAuthenticated, isLoading } = useAgency();
  if (isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-700">
        <p className="text-sm font-medium">Verifying agency session...</p>
      </main>
    );
  }
  if (!isAuthenticated) {
    return <AgencyLoginView />;
  }
  return <RouterProvider router={router} />;
};

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <AgencyProvider>
        <AgencyGate />
      </AgencyProvider>
    </QueryClientProvider>
  </React.StrictMode>
);
