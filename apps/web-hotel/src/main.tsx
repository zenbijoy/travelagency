import React from 'react';
import ReactDOM from 'react-dom/client';
import { 
  createRootRoute, 
  createRoute, 
  createRouter, 
  RouterProvider, 
  Outlet 
} from '@tanstack/react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HotelPMSApp } from './App';
import { HotelAuthProvider, useHotelAuth } from './context/HotelAuthContext';
import { HotelLoginView } from './components/auth/HotelLoginView';
import './index.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60,
      refetchOnWindowFocus: false,
    },
  },
});

function RootComponent() {
  const { isAuthenticated, isLoading } = useHotelAuth();

  if (isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#0b0f19] text-slate-300">
        <p className="text-sm font-medium">Verifying hotel session and property access...</p>
      </main>
    );
  }

  if (!isAuthenticated) {
    return <HotelLoginView />;
  }

  return <Outlet />;
}

// Root Route
const rootRoute = createRootRoute({
  component: () => (
    <HotelAuthProvider>
      <QueryClientProvider client={queryClient}>
        <RootComponent />
      </QueryClientProvider>
    </HotelAuthProvider>
  ),
});

// Index Route rendering the PMS App
const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: HotelPMSApp,
});

// Dashboard Route
const dashboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/dashboard',
  component: HotelPMSApp,
});

// Rooms Route
const roomsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/rooms',
  component: HotelPMSApp,
});

// Reservations Route
const reservationsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/reservations',
  component: HotelPMSApp,
});

// Housekeeping Route
const housekeepingRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/housekeeping',
  component: HotelPMSApp,
});

// Rates Route
const ratesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/rates',
  component: HotelPMSApp,
});

// Reports Route
const reportsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/reports',
  component: HotelPMSApp,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  dashboardRoute,
  roomsRoute,
  reservationsRoute,
  housekeepingRoute,
  ratesRoute,
  reportsRoute,
]);

const basePath =
  (((import.meta as unknown as { env?: Record<string, string | undefined> }).env?.BASE_URL) || '/').replace(/\/+$/, '') || '/';

const router = createRouter({ routeTree, basepath: basePath });

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}

const rootElement = document.getElementById('root');
if (rootElement && !rootElement.innerHTML) {
  const root = ReactDOM.createRoot(rootElement);
  root.render(
    <React.StrictMode>
      <RouterProvider router={router} />
    </React.StrictMode>
  );
}
