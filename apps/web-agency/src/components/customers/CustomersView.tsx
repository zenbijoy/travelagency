import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Search, Crown, Eye, Mail, Phone } from 'lucide-react';
import { Customer } from '../../types';
import { useAgency } from '../../context/AgencyContext';
import { agencyService } from '../../services/agencyApi';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Skeleton } from '../ui/Skeleton';
import { CustomerProfileDrawer } from './CustomerProfileDrawer';

export const CustomersView: React.FC = () => {
  const { currentTenant } = useAgency();
  const [searchQuery, setSearchQuery] = useState('');
  const [vipFilter, setVipFilter] = useState<'all' | 'vip' | 'regular'>('all');
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  const { data: customers = [], isLoading, error, refetch } = useQuery({
    queryKey: ['agency', 'customers', currentTenant.id],
    queryFn: () => agencyService.listCustomers(),
    enabled: Boolean(currentTenant.id),
  });

  const filteredCustomers = customers.filter((c) => {
    const matchSearch =
      searchQuery === '' ||
      c.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      c.email.toLowerCase().includes(searchQuery.toLowerCase()) ||
      c.phone.includes(searchQuery);

    const matchVIP =
      vipFilter === 'all' ||
      (vipFilter === 'vip' && c.isVIP) ||
      (vipFilter === 'regular' && !c.isVIP);

    return matchSearch && matchVIP;
  });

  if (isLoading) {
    return (
      <div className="space-y-4 max-w-7xl mx-auto">
        <Skeleton className="h-16 rounded-xl" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-48 rounded-xl" />
          <Skeleton className="h-48 rounded-xl" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="max-w-7xl mx-auto p-6 rounded-xl border border-rose-500/30 bg-rose-950/20 text-rose-200 flex items-center justify-between">
        <span className="text-sm">{error instanceof Error ? error.message : 'Unable to load customers.'}</span>
        <Button variant="outline" size="sm" onClick={() => void refetch()}>
          Retry
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Customer Relationship Management</h1>
          <p className="text-sm text-slate-400 mt-1">
            Traveler profiles, corporate VIP tiers, and credit balance reconciliation from live bookings
          </p>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 flex flex-col sm:flex-row items-center justify-between gap-3 backdrop-blur-md">
        <div className="relative w-full sm:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search customers by name, phone or email..."
            className="w-full pl-9 pr-4 py-2 bg-slate-950/70 border border-slate-800 rounded-lg text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
          />
        </div>

        <div className="flex items-center gap-2">
          <div className="flex bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs">
            {(['all', 'vip', 'regular'] as const).map((filter) => (
              <button
                key={filter}
                onClick={() => setVipFilter(filter)}
                className={`px-3 py-1 rounded capitalize font-medium transition-all ${
                  vipFilter === filter ? 'bg-emerald-600 text-white shadow-sm' : 'text-slate-400 hover:text-white'
                }`}
              >
                {filter === 'vip' ? 'VIP Only' : filter}
              </button>
            ))}
          </div>
        </div>
      </div>

      {filteredCustomers.length === 0 ? (
        <div className="p-10 rounded-xl border border-slate-800 bg-slate-900/60 text-center text-xs text-slate-400">
          No customer records found. Customers appear automatically as agency bookings are issued.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredCustomers.map((c) => (
            <div
              key={c.id}
              className="p-5 rounded-xl bg-slate-900/70 border border-slate-800 hover:border-slate-700 transition-all backdrop-blur-md flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-12 h-12 rounded-xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center font-bold text-emerald-300 text-sm">
                      {c.name
                        .split(' ')
                        .map((part) => part[0])
                        .slice(0, 2)
                        .join('')
                        .toUpperCase()}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-bold text-white">{c.name}</h3>
                        {c.isVIP && (
                          <Badge variant="amber" size="sm">
                            <Crown className="w-3 h-3 mr-1" />
                            VIP
                          </Badge>
                        )}
                      </div>
                      <span className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
                        <Mail className="w-3 h-3" /> {c.email}
                      </span>
                      {c.phone && (
                        <span className="text-xs text-slate-400 flex items-center gap-1 mt-0.5">
                          <Phone className="w-3 h-3" /> {c.phone}
                        </span>
                      )}
                    </div>
                  </div>

                  <Button
                    variant="outline"
                    size="sm"
                    leftIcon={<Eye className="w-3.5 h-3.5" />}
                    onClick={() => {
                      setSelectedCustomer(c);
                      setIsDrawerOpen(true);
                    }}
                  >
                    Profile
                  </Button>
                </div>

                <div className="grid grid-cols-3 gap-2 mt-4 pt-3 border-t border-slate-800/70 text-xs">
                  <div>
                    <span className="text-slate-400 block">Bookings</span>
                    <strong className="text-white font-mono">{c.totalBookings}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Total Spend</span>
                    <strong className="text-emerald-400 font-mono">৳{c.totalSpentBDT.toLocaleString()}</strong>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Outstanding</span>
                    <strong className="text-amber-400 font-mono">৳{c.outstandingBalanceBDT.toLocaleString()}</strong>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <CustomerProfileDrawer
        customer={selectedCustomer}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
      />
    </div>
  );
};
