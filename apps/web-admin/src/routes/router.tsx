import React from 'react';
import {
  createRouter,
  createRoute,
  createRootRoute,
  RouterProvider,
  Outlet,
  useLocation,
  useNavigate
} from '@tanstack/react-router';
import { AdminShell } from '@/components/layout/AdminShell';
import { DashboardView } from '@/components/dashboard/DashboardView';
import { AgencyManagementTable } from '@/components/tenants/AgencyManagementTable';
import { KycReviewQueue } from '@/components/tenants/KycReviewQueue';
import { HotelManagementTable } from '@/components/tenants/HotelManagementTable';
import { TransactionLedgerTable } from '@/components/oversight/TransactionLedgerTable';
import { GatewayStatusPanel } from '@/components/oversight/GatewayStatusPanel';
import { RefundQueueTable } from '@/components/refunds/RefundQueueTable';
import { RoleAssignmentsTable } from '@/components/rbac/RoleAssignmentsTable';
import { AuditLogTable } from '@/components/rbac/AuditLogTable';
import { SupplierMonitoringPanel } from '@/components/suppliers/SupplierMonitoringPanel';
import { TourismImageApprovalDashboard } from '@/components/tourism/TourismImageApprovalDashboard';
import { BookingsView } from '@/components/bookings/BookingsView';
import { BookingDetailView } from '@/components/bookings/BookingDetailView';
import { CouponsView } from '@/components/coupons/CouponsView';
import { CampaignsView } from '@/components/coupons/CampaignsView';
import { AdminLoginView } from '@/components/auth/AdminLoginView';
import { useAuth } from '@/context/AuthContext';
import { SystemSettingsView } from '@/components/settings/SystemSettingsView';
import { BackupRecoveryView } from '@/components/settings/BackupRecoveryView';
import { CommissionsAndPayoutsView } from '@/components/commissions/CommissionsAndPayoutsView';
import { ToursManagementView } from '@/components/tours/ToursManagementView';
import { VehiclesFleetView } from '@/components/vehicles/VehiclesFleetView';
import { ReviewsModerationView } from '@/components/reviews/ReviewsModerationView';
import { SupportCenterView } from '@/components/support/SupportCenterView';
import { FraudDashboardView } from '@/components/fraud/FraudDashboardView';
import { AnalyticsView } from '@/components/analytics/AnalyticsView';
import { AgencyAnalyticsView } from '@/components/analytics/AgencyAnalyticsView';
import { CorporateGroupsView } from '@/components/groups/CorporateGroupsView';
import { ReportsView } from '@/components/reports/ReportsView';
import { UsersDirectoryView } from '@/components/users/UsersDirectoryView';
import { FlightsManagementView } from '@/components/flights/FlightsManagementView';
import { GuidesManagementView } from '@/components/guides/GuidesManagementView';
import { NotificationsCenterView } from '@/components/notifications/NotificationsCenterView';
import { CmsManagementView } from '@/components/cms/CmsManagementView';

function RootComponent() {
  const { user, canAccessModule } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  if (!user) {
    return <AdminLoginView />;
  }

  // Route protection based on module access
  const checkRouteAccess = (path: string): boolean => {
    // Map paths to modules
    const pathToModule: Record<string, string> = {
      '/': 'dashboard',
      '/users': 'users',
      '/bookings': 'bookings',
      '/flights': 'flights',
      '/guides': 'guides',
      '/notifications': 'notifications',
      '/cms': 'cms',
      '/tenants/agencies': 'agencies',
      '/tenants/kyc': 'agencies',
      '/tenants/hotels': 'hotels',
      '/tourism/images': 'destinations',
      '/oversight/transactions': 'payments',
      '/oversight/gateways': 'payments',
      '/refunds': 'refunds',
      '/suppliers': 'monitoring',
      '/rbac/roles': 'rbac',
      '/rbac/audit': 'audit',
      '/coupons': 'coupons',
      '/campaigns': 'campaigns',
      '/system-settings': 'monitoring',
      '/backups': 'monitoring',
      '/commissions': 'commissions',
      '/tours': 'tours',
      '/vehicles': 'vehicles',
      '/reviews': 'reviews',
      '/support': 'support',
      '/fraud': 'fraud',
      '/analytics': 'analytics',
      '/analytics/agency': 'analytics',
      '/groups/corporate': 'bookings',
      '/reports': 'reports'
    };

    const normalized = path.startsWith('/bookings/') ? '/bookings' : path;
    const module = pathToModule[normalized];
    if (!module) return true; // Allow unknown routes
    return canAccessModule(module);
  };

  return (
    <AdminShell
      currentPath={location.pathname}
      onNavigate={(path) => navigate({ to: path })}
    >
      {checkRouteAccess(location.pathname) ? (
        <Outlet />
      ) : (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-200">
          Access denied: your administrator role does not include this module.
        </div>
      )}
    </AdminShell>
  );
}

const rootRoute = createRootRoute({
  component: RootComponent
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: () => {
    const navigate = useNavigate();
    return <DashboardView onNavigate={(p) => navigate({ to: p })} />;
  }
});

const agenciesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/tenants/agencies',
  component: AgencyManagementTable
});

const kycRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/tenants/kyc',
  component: KycReviewQueue
});

const hotelsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/tenants/hotels',
  component: HotelManagementTable
});

const transactionsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/oversight/transactions',
  component: TransactionLedgerTable
});

const gatewaysRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/oversight/gateways',
  component: GatewayStatusPanel
});

const refundsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/refunds',
  component: RefundQueueTable
});

const rolesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/rbac/roles',
  component: RoleAssignmentsTable
});

const auditRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/rbac/audit',
  component: AuditLogTable
});

const suppliersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/suppliers',
  component: SupplierMonitoringPanel
});

const tourismImagesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/tourism/images',
  component: TourismImageApprovalDashboard
});

const systemSettingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/system-settings',
  component: SystemSettingsView
});

const backupsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/backups',
  component: BackupRecoveryView
});

const bookingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/bookings',
  component: BookingsView
});

const bookingDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/bookings/$bookingId',
  component: () => {
    const { bookingId } = bookingDetailRoute.useParams();
    return <BookingDetailView bookingId={bookingId} />;
  }
});

const commissionsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/commissions',
  component: () => <CommissionsAndPayoutsView />
});

const couponsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/coupons',
  component: CouponsView
});

const campaignsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/campaigns',
  component: CampaignsView
});

const toursRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/tours',
  component: ToursManagementView
});

const vehiclesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/vehicles',
  component: VehiclesFleetView
});

const reviewsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/reviews',
  component: ReviewsModerationView
});

const supportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/support',
  component: SupportCenterView
});

const fraudRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/fraud',
  component: FraudDashboardView
});

const analyticsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/analytics',
  component: AnalyticsView
});

const reportsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/reports',
  component: ReportsView
});

const usersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/users',
  component: UsersDirectoryView
});

const flightsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/flights',
  component: FlightsManagementView
});

const guidesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/guides',
  component: GuidesManagementView
});

const notificationsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/notifications',
  component: NotificationsCenterView
});

const cmsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/cms',
  component: CmsManagementView
});

const agencyAnalyticsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/analytics/agency',
  component: AgencyAnalyticsView
});

const corporateGroupsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/groups/corporate',
  component: CorporateGroupsView
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  usersRoute,
  flightsRoute,
  guidesRoute,
  notificationsRoute,
  cmsRoute,
  bookingsRoute,
  bookingDetailRoute,
  toursRoute,
  vehiclesRoute,
  reviewsRoute,
  supportRoute,
  fraudRoute,
  analyticsRoute,
  agencyAnalyticsRoute,
  corporateGroupsRoute,
  reportsRoute,
  agenciesRoute,
  kycRoute,
  commissionsRoute,
  hotelsRoute,
  transactionsRoute,
  gatewaysRoute,
  refundsRoute,
  rolesRoute,
  auditRoute,
  suppliersRoute,
  tourismImagesRoute,
  systemSettingsRoute,
  backupsRoute,
  couponsRoute,
  campaignsRoute
]);

const basePath =
  (((import.meta as unknown as { env?: Record<string, string | undefined> }).env?.BASE_URL) || '/').replace(/\/+$/, '') || '/';

export const router = createRouter({ routeTree, basepath: basePath });

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router;
  }
}
