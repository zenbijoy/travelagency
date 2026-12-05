import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Download,
  Landmark,
  FileText,
} from 'lucide-react';
import { useAgency } from '../../context/AgencyContext';
import { agencyService } from '../../services/agencyApi';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Skeleton } from '../ui/Skeleton';
import { PayoutRequestModal } from './PayoutRequestModal';

export const CommissionsView: React.FC = () => {
  const queryClient = useQueryClient();
  const { currentTenant, showToast } = useAgency();
  const [isPayoutModalOpen, setIsPayoutModalOpen] = useState(false);

  const { data: balances, isLoading: balLoading } = useQuery({
    queryKey: ['agency', 'earnings', 'summary', currentTenant.id],
    queryFn: () => agencyService.getEarningsSummary(),
    enabled: Boolean(currentTenant.id),
  });

  const { data: commissions = [], isLoading: commLoading } = useQuery({
    queryKey: ['agency', 'commissions', currentTenant.id],
    queryFn: () => agencyService.listCommissions(),
    enabled: Boolean(currentTenant.id),
  });

  const { data: payouts = [], isLoading: payLoading } = useQuery({
    queryKey: ['agency', 'payouts', currentTenant.id],
    queryFn: () => agencyService.listPayouts(),
    enabled: Boolean(currentTenant.id),
  });

  const { data: bankAccounts = [] } = useQuery({
    queryKey: ['agency', 'bank-accounts', currentTenant.id],
    queryFn: () => agencyService.listBankAccounts(),
    enabled: Boolean(currentTenant.id),
  });

  const payoutMutation = useMutation({
    mutationFn: ({ amount, bankAccountId }: { amount: number; bankAccountId: string }) =>
      agencyService.requestPayout(amount, bankAccountId),
    onSuccess: (_data, vars) => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'payouts'] });
      void queryClient.invalidateQueries({ queryKey: ['agency', 'earnings'] });
      showToast({
        type: 'success',
        title: 'Payout Request Submitted',
        message: `Request for ৳${vars.amount.toLocaleString()} queued for finance disbursement.`,
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'Payout Failed',
        message: err instanceof Error ? err.message : 'Unable to submit payout request.',
      });
    },
  });

  const availableBalance = (balances?.available_paisa ?? 0) / 100;
  const pendingPayout = (balances?.pending_paisa ?? 0) / 100;
  const paidPayout = (balances?.paid_paisa ?? 0) / 100;
  const totalEarnedCommissions = commissions.reduce((sum, c) => sum + c.commissionEarnedBDT, 0);

  const handleDownloadStatement = async () => {
    try {
      const statement = await agencyService.getMonthlyStatement();
      if (!statement) {
        throw new Error('Statement data not returned from server.');
      }
      const lines: Array<Array<string | number>> = [
        ['Agency ID', statement.agency_id],
        ['Period Start', statement.start_date],
        ['Period End', statement.end_date],
        ['Total Sales (BDT)', statement.total_sales],
        ['Commission Earned (BDT)', statement.commission_earned],
        ['Payouts Completed (BDT)', statement.payouts_completed],
        ['Current Balance (BDT)', statement.current_balance],
        [],
        ['Date', 'Reference', 'Description', 'Type', 'Amount (BDT)', 'Balance After (BDT)'],
        ...(statement.entries || []).map((entry) => [
          entry.date,
          entry.reference,
          entry.description,
          entry.type,
          entry.amount,
          entry.balance_after,
        ]),
      ];
      const csv = lines.map((row) => row.map((v) => `"${String(v ?? '')}"`).join(',')).join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const fileSlug = `statement-${statement.start_date}-${statement.end_date}`;
      const a = document.createElement('a');
      a.href = url;
      a.download = `${fileSlug}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast({
        type: 'success',
        title: 'Monthly Statement Exported',
        message: `Downloaded ledger statement (${statement.start_date} to ${statement.end_date}).`,
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Statement Unavailable',
        message: err instanceof Error ? err.message : 'Unable to fetch monthly statement.',
      });
    }
  };

  if (balLoading || commLoading || payLoading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
        <Skeleton className="h-72 rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Commissions & Settlement Ledger</h1>
          <p className="text-sm text-slate-400 mt-1">
            Reconcile double-entry commission disbursements and initiate bank payouts
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            leftIcon={<FileText className="w-4 h-4" />}
            onClick={() => void handleDownloadStatement()}
          >
            Monthly Statement
          </Button>
          <Button
            variant="primary"
            leftIcon={<Landmark className="w-4 h-4" />}
            onClick={() => setIsPayoutModalOpen(true)}
          >
            Request Payout
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-5 rounded-xl bg-slate-900/70 border border-emerald-500/30 backdrop-blur-md">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider block">
            Available for Payout
          </span>
          <div className="text-2xl font-bold text-emerald-400 mt-2 font-mono">
            ৳{availableBalance.toLocaleString()}
          </div>
          <span className="text-[11px] text-slate-400 mt-1 block">
            Cleared ledger balance ready for settlement
          </span>
        </div>

        <div className="p-5 rounded-xl bg-slate-900/70 border border-amber-500/30 backdrop-blur-md">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider block">
            Pending Clearance / Escrow
          </span>
          <div className="text-2xl font-bold text-amber-400 mt-2 font-mono">
            ৳{pendingPayout.toLocaleString()}
          </div>
          <span className="text-[11px] text-slate-400 mt-1 block">
            Awaiting trip completion or clearing window
          </span>
        </div>

        <div className="p-5 rounded-xl bg-slate-900/70 border border-slate-800 backdrop-blur-md">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider block">
            Cumulative Commission Earned
          </span>
          <div className="text-2xl font-bold text-white mt-2 font-mono">
            ৳{Math.max(totalEarnedCommissions, paidPayout + availableBalance).toLocaleString()}
          </div>
          <span className="text-[11px] text-emerald-400 mt-1 block">
            Total Paid Out: ৳{paidPayout.toLocaleString()}
          </span>
        </div>
      </div>

      <Card
        title="Commission Earnings Ledger"
        subtitle="Verified booking commission yield breakdown"
      >
        {commissions.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            No commission entries recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto -mx-5 -my-2">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-3 px-5 font-semibold">Booking Ref</th>
                  <th className="py-3 px-4 font-semibold">Customer</th>
                  <th className="py-3 px-4 font-semibold text-right">Gross GMV</th>
                  <th className="py-3 px-4 font-semibold text-right">Rate</th>
                  <th className="py-3 px-4 font-semibold text-right">Agency Yield</th>
                  <th className="py-3 px-4 font-semibold text-center">Status</th>
                  <th className="py-3 px-5 font-semibold text-right">Tax Invoice</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {commissions.map((comm) => (
                  <tr key={comm.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="py-3 px-5">
                      <span className="font-mono font-bold text-white block">{comm.bookingReference}</span>
                      <span className="text-[10px] text-slate-400 capitalize">{comm.serviceType} Booking</span>
                    </td>
                    <td className="py-3 px-4 text-slate-300 font-medium">{comm.customerName}</td>
                    <td className="py-3 px-4 text-right font-mono text-white">
                      ৳{comm.grossVolumeBDT.toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-slate-400">
                      {comm.commissionRatePercent}%
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-emerald-400">
                      +৳{comm.commissionEarnedBDT.toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-center">
                      <Badge
                        variant={
                          comm.status === 'available'
                            ? 'emerald'
                            : comm.status === 'settled'
                            ? 'blue'
                            : 'amber'
                        }
                        size="sm"
                      >
                        {comm.status.replace('_', ' ')}
                      </Badge>
                    </td>
                    <td className="py-3 px-5 text-right">
                      <button
                        onClick={() => void handleDownloadStatement()}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors"
                        title="Download Monthly Tax Statement"
                      >
                        <Download className="w-3.5 h-3.5 text-emerald-400" />
                        <span className="font-mono text-[11px]">{comm.invoiceNumber}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card
        title="Bank Disbursement History"
        subtitle="Record of payouts transferred or queued for agency bank accounts"
      >
        {payouts.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            No payout requests submitted yet.
          </div>
        ) : (
          <div className="space-y-3 pt-1">
            {payouts.map((po) => (
              <div
                key={po.id}
                className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
              >
                <div className="flex items-center gap-3">
                  <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-emerald-400">
                    <Landmark className="w-4 h-4" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-white text-sm">{po.bankName}</span>
                      <Badge
                        variant={
                          po.status === 'completed'
                            ? 'emerald'
                            : po.status === 'processing'
                            ? 'amber'
                            : 'purple'
                        }
                        size="sm"
                      >
                        {po.status}
                      </Badge>
                    </div>
                    <span className="text-slate-400 font-mono mt-0.5 block">
                      Ref: {po.referenceNumber}
                    </span>
                  </div>
                </div>

                <div className="text-right">
                  <span className="text-base font-bold text-emerald-400 font-mono block">
                    ৳{po.amountBDT.toLocaleString()}
                  </span>
                  <span className="text-[11px] text-slate-400">Requested {po.requestedAt}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <PayoutRequestModal
        isOpen={isPayoutModalOpen}
        onClose={() => setIsPayoutModalOpen(false)}
        availableBalanceBDT={availableBalance}
        bankAccounts={bankAccounts}
        onPayoutSubmitted={(amount, bankId) => payoutMutation.mutate({ amount, bankAccountId: bankId })}
      />
    </div>
  );
};
