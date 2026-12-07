import React, { useEffect, useRef, useState } from 'react';
import {
  Bell,
  Search,
  RefreshCw,
  ShieldCheck,
  Circle,
  HelpCircle
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { adminService } from '@/services/adminService';
import { Badge } from '@/components/ui/Badge';

interface AdminHeaderProps {
  currentPath: string;
  onNavigate?: (path: string) => void;
  onRefresh?: () => void;
  isRefreshing?: boolean;
}

export const AdminHeader: React.FC<AdminHeaderProps> = ({
  currentPath,
  onNavigate,
  onRefresh,
  isRefreshing = false
}) => {
  const { role } = useAuth();
  const [showNotifications, setShowNotifications] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if (e.key === 'Escape') {
        setSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await adminService.globalSearch(q);
        setSearchResults(res);
        setSearchOpen(true);
      } catch {
        setSearchResults([]);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const getBreadcrumbTitle = (path: string) => {
    switch (path) {
      case '/':
        return 'Executive Command Dashboard';
      case '/users':
        return 'Customer Management > Traveler Directory & CRM';
      case '/tenants/agencies':
        return 'Tenant Management > B2B Agencies Directory';
      case '/tenants/kyc':
        return 'Tenant Management > Agency KYC Review Queue';
      case '/tenants/hotels':
        return 'Tenant Management > Hotel Inventory & Oversight';
      case '/bookings':
        return 'Travel Operations > All Bookings';
      case '/flights':
        return 'Travel Operations > Flights, Airlines, PNR & Disruptions';
      case '/guides':
        return 'Travel Operations > Local Guides & Live SOS';
      case '/notifications':
        return 'Marketing & Promotions > Notifications Command Center';
      case '/cms':
        return 'Content & Localization > Website CMS, Blogs & SEO';
      case '/tours':
        return 'Travel Operations > Tour Packages, Itineraries & Departures';
      case '/vehicles':
        return 'Travel Operations > Fleet Vehicles, Drivers & Live Spatial Map';
      case '/oversight/transactions':
        return 'Booking & Payment Oversight > Transaction Ledger';
      case '/oversight/gateways':
        return 'Booking & Payment Oversight > Payment Gateway Telemetry';
      case '/refunds':
        return 'Financial Operations > Refunds & Disputes Queue';
      case '/commissions':
        return 'Financial Operations > Commissions, Rules & Payout Batches';
      case '/suppliers':
        return 'Supplier Telemetry > External API Uptime & Latency';
      case '/tourism/images':
        return 'Content Intelligence > Bangladesh Tourism Image Approval';
      case '/rbac/roles':
        return 'Platform Governance > Role-Based Access Control (RBAC)';
      case '/rbac/audit':
        return 'Platform Governance > Immutable Regulatory Audit Logs';
      default:
        return 'ShopnoJatra Admin Portal';
    }
  };

  return (
    <header className="h-16 bg-navy-900 border-b border-navy-800 flex items-center justify-between px-6 z-10">
      {/* Breadcrumb / Title */}
      <div className="flex items-center gap-3">
        <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
          {getBreadcrumbTitle(currentPath)}
        </h2>
        <span className="hidden sm:inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-mono">
          <Circle className="w-1.5 h-1.5 fill-emerald-400 text-emerald-400 animate-pulse" />
          Production CDC Live
        </span>
      </div>

      {/* Header Actions */}
      <div className="flex items-center gap-3">
        {/* Global Search Bar (Ctrl+K) */}
        <div className="relative hidden md:block w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            ref={searchInputRef}
            type="text"
            value={searchQuery}
            onFocus={() => searchResults.length > 0 && setSearchOpen(true)}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search Order, Customer, Agency... (Ctrl+K)"
            className="w-full bg-navy-950 border border-navy-800 rounded-lg pl-9 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-400 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500"
          />
          {searchOpen && searchResults.length > 0 && (
            <div className="absolute left-0 right-0 mt-1.5 bg-navy-900 border border-navy-700 rounded-xl shadow-2xl p-1.5 z-50 max-h-80 overflow-y-auto">
              {searchResults.map((item) => (
                <button
                  key={`${item.kind}-${item.id}`}
                  type="button"
                  onClick={() => {
                    setSearchOpen(false);
                    setSearchQuery('');
                    onNavigate?.(item.href);
                  }}
                  className="w-full text-left px-3 py-2 rounded-lg hover:bg-navy-800 transition-colors"
                >
                  <div className="text-xs font-semibold text-slate-100">{item.title}</div>
                  <div className="text-[11px] text-slate-400">{item.subtitle}</div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Refresh Button */}
        {onRefresh && (
          <button
            onClick={onRefresh}
            disabled={isRefreshing}
            title="Refresh Data Telemetry"
            className="p-2 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-navy-800 transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${isRefreshing ? 'animate-spin text-emerald-400' : ''}`} />
          </button>
        )}

        {/* System Health Status Indicator */}
        <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-xs">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <span className="text-slate-400">Services:</span>
          <span className="font-semibold text-emerald-400">100% Operational</span>
        </div>

        {/* Notifications Alert Dropdown */}
        <div className="relative">
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className="p-2 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-navy-800 transition-colors relative"
          >
            <Bell className="w-4 h-4" />
          </button>

          {showNotifications && (
            <div className="absolute right-0 mt-2 w-80 bg-navy-900 border border-navy-700 rounded-xl shadow-2xl p-4 z-50 animate-in fade-in zoom-in-95">
              <div className="flex items-center justify-between pb-3 border-b border-navy-800">
                <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider">Operational Governance</h4>
                <span className="text-[10px] text-emerald-400 font-semibold">Live</span>
              </div>
              <div className="py-2 space-y-2 text-xs">
                <div className="p-2 rounded-lg bg-navy-950/60 border border-navy-800">
                  <p className="font-semibold text-slate-200">Real-Time Queue Monitoring Active</p>
                  <p className="text-slate-400 text-[11px] mt-0.5">Review pending KYC submissions and refund requests from their dedicated queues.</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
