import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Landmark,
  ShieldCheck,
  FileCheck2,
  Upload,
  Plus,
  Percent,
} from 'lucide-react';
import { useAgency } from '../../context/AgencyContext';
import { agencyService } from '../../services/agencyApi';
import { KycDocument } from '../../types';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';
import { Modal } from '../ui/Modal';
import { Skeleton } from '../ui/Skeleton';

export const SettingsView: React.FC = () => {
  const queryClient = useQueryClient();
  const { currentTenant, hasPermission, showToast } = useAgency();
  const canManageSettings = hasPermission('settings.manage');
  const canManageBanking = hasPermission('banking.manage');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [pendingUploadDocType, setPendingUploadDocType] = useState<KycDocument['type'] | null>(null);

  const { data: profile, isLoading: profileLoading } = useQuery({
    queryKey: ['agency', 'profile', currentTenant.id],
    queryFn: () => agencyService.getProfile(),
    enabled: Boolean(currentTenant.id),
  });

  const { data: bankAccounts = [], isLoading: banksLoading } = useQuery({
    queryKey: ['agency', 'bank-accounts', currentTenant.id],
    queryFn: () => agencyService.listBankAccounts(),
    enabled: Boolean(currentTenant.id),
  });

  const { data: kycData, isLoading: kycLoading } = useQuery({
    queryKey: ['agency', 'kyc', currentTenant.id],
    queryFn: () => agencyService.getKycDocuments(),
    enabled: Boolean(currentTenant.id),
  });

  const [agencyName, setAgencyName] = useState(currentTenant.name);
  const [phone, setPhone] = useState(currentTenant.phone);
  const [email, setEmail] = useState(currentTenant.email);
  const [address, setAddress] = useState(currentTenant.address);
  const [flightMarkupPercent, setFlightMarkupPercent] = useState('4.0');
  const [hotelMarkupPercent, setHotelMarkupPercent] = useState('8.5');

  useEffect(() => {
    if (profile) {
      setAgencyName(profile.name);
      setPhone(profile.phone);
      setEmail(profile.email);
      setAddress(profile.address);
      setFlightMarkupPercent(String(profile.flightMarkupPercent));
      setHotelMarkupPercent(String(profile.hotelMarkupPercent));
    }
  }, [profile]);

  const [isBankModalOpen, setIsBankModalOpen] = useState(false);
  const [newBankName, setNewBankName] = useState('');
  const [newAccountName, setNewAccountName] = useState(currentTenant.name);
  const [newAccountNumber, setNewAccountNumber] = useState('');
  const [newRoutingNumber, setNewRoutingNumber] = useState('');
  const [newBranch, setNewBranch] = useState('');

  const updateProfileMutation = useMutation({
    mutationFn: (payload: Parameters<typeof agencyService.updateProfile>[0]) =>
      agencyService.updateProfile(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'profile'] });
      showToast({
        type: 'success',
        title: 'Agency Settings Saved',
        message: 'Branding and markup policies updated in backend.',
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'Save Failed',
        message: err instanceof Error ? err.message : 'Unable to save settings.',
      });
    },
  });

  const addBankMutation = useMutation({
    mutationFn: () =>
      agencyService.createBankAccount({
        bank_name: newBankName.trim(),
        branch_name: newBranch.trim() || 'Main Branch',
        account_number: newAccountNumber.trim(),
        routing_number: newRoutingNumber.trim(),
        account_name: newAccountName.trim(),
      }),
    onSuccess: (acc) => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'bank-accounts'] });
      setIsBankModalOpen(false);
      setNewBankName('');
      setNewAccountNumber('');
      setNewRoutingNumber('');
      setNewBranch('');
      showToast({
        type: 'success',
        title: 'Bank Account Linked',
        message: `${acc.bankName} connected for settlements.`,
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'Failed to Link Bank',
        message: err instanceof Error ? err.message : 'Validation or server error.',
      });
    },
  });

  const setPrimaryMutation = useMutation({
    mutationFn: (bankId: string) => agencyService.setPrimaryBankAccount(bankId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'bank-accounts'] });
      showToast({
        type: 'success',
        title: 'Primary Settlement Updated',
        message: 'Next disbursement batch will settle to the selected account.',
      });
    },
  });

  const uploadKycMutation = useMutation({
    mutationFn: ({ docType, file }: { docType: KycDocument['type']; file: File }) =>
      agencyService.uploadAndSubmitKycDocument(docType, file),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'kyc'] });
      showToast({
        type: 'success',
        title: 'KYC Document Submitted',
        message: 'Document uploaded via presigned storage and queued for admin review.',
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'KYC Upload Failed',
        message: err instanceof Error ? err.message : 'Unable to upload document.',
      });
    },
  });

  if (profileLoading || banksLoading || kycLoading) {
    return <Skeleton className="h-96 rounded-xl max-w-7xl mx-auto" />;
  }

  const kycDocs = kycData?.documents || [];
  const overallKycStatus = kycData?.overallStatus || 'unsubmitted';

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <input
        ref={fileInputRef}
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file && pendingUploadDocType) {
            uploadKycMutation.mutate({ docType: pendingUploadDocType, file });
          }
          e.target.value = '';
        }}
      />

      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Agency Administration & Governance</h1>
        <p className="text-sm text-slate-400 mt-1">
          KYC compliance, settlement bank accounts, white-label branding, and markup policies
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <Card
            title="Institutional KYC & Compliance Status"
            subtitle="Regulatory documents uploaded via presigned storage"
            headerAction={
              <Badge variant={overallKycStatus === 'verified' ? 'emerald' : 'amber'} size="md">
                <ShieldCheck className="w-4 h-4 mr-1.5" />
                {overallKycStatus.replace('_', ' ')}
              </Badge>
            }
          >
            <div className="space-y-3 pt-2">
              {kycDocs.map((doc) => (
                <div
                  key={doc.type}
                  className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800/80 flex items-center justify-between gap-3 text-xs"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                      <FileCheck2 className="w-4 h-4" />
                    </div>
                    <div>
                      <span className="font-bold text-white block">{doc.title}</span>
                      <span className="text-[11px] text-slate-400 font-mono mt-0.5 block">
                        {doc.fileName || 'Not uploaded yet'}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <Badge variant={doc.status === 'verified' ? 'emerald' : doc.status === 'rejected' ? 'rose' : 'amber'} size="sm">
                      {doc.status.replace('_', ' ')}
                    </Badge>
                    <Button
                      variant="outline"
                      size="sm"
                      leftIcon={<Upload className="w-3.5 h-3.5" />}
                      disabled={uploadKycMutation.isPending}
                      onClick={() => {
                        setPendingUploadDocType(doc.type);
                        fileInputRef.current?.click();
                      }}
                    >
                      Upload
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card
            title="Settlement Bank Accounts"
            subtitle="Linked commercial accounts for automated commission disbursements"
            headerAction={
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Plus className="w-4 h-4" />}
                onClick={() => {
                  if (!canManageBanking) {
                    showToast({
                      type: 'error',
                      title: 'Permission Denied',
                      message: 'Only the Agency Owner can connect new bank accounts.',
                    });
                    return;
                  }
                  setIsBankModalOpen(true);
                }}
              >
                Add Account
              </Button>
            }
          >
            {bankAccounts.length === 0 ? (
              <div className="py-6 text-center text-xs text-slate-400">
                No bank accounts linked yet.
              </div>
            ) : (
              <div className="space-y-3 pt-2">
                {bankAccounts.map((account) => (
                  <div
                    key={account.id}
                    className={`p-4 rounded-xl border transition-all text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                      account.isPrimary
                        ? 'bg-slate-900/90 border-emerald-500/50'
                        : 'bg-slate-950/60 border-slate-800/80'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className="p-2.5 rounded-lg border bg-slate-900 text-emerald-400 border-slate-800">
                        <Landmark className="w-5 h-5" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-white text-sm">{account.bankName}</span>
                          {account.isPrimary && <Badge variant="emerald" size="sm">Primary</Badge>}
                        </div>
                        <span className="text-slate-400 font-mono mt-0.5 block">
                          A/C: {account.accountNumber} • Routing: {account.routingNumber}
                        </span>
                        <span className="text-[11px] text-slate-400 block mt-0.5">
                          {account.accountName} ({account.branchName})
                        </span>
                      </div>
                    </div>

                    {!account.isPrimary && canManageBanking && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setPrimaryMutation.mutate(account.id)}
                      >
                        Make Primary
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Agency Identity" subtitle="Customer-facing branding on invoices & vouchers">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!canManageSettings) return;
                updateProfileMutation.mutate({ name: agencyName, phone, email, address });
              }}
              className="space-y-4 pt-1"
            >
              <Input label="Registered Business Name" value={agencyName} onChange={(e) => setAgencyName(e.target.value)} />
              <Input label="Official Helpline Phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
              <Input label="Reservations Email" value={email} onChange={(e) => setEmail(e.target.value)} />
              <Input label="Commercial Office Address" value={address} onChange={(e) => setAddress(e.target.value)} />
              <Button variant="primary" size="sm" type="submit" className="w-full" disabled={!canManageSettings || updateProfileMutation.isPending}>
                Save Agency Profile
              </Button>
            </form>
          </Card>

          <Card title="Global Markup Policies" subtitle="Margin appended onto net supplier fares">
            <div className="space-y-4 pt-1 text-xs">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Flight Net Fare Markup (%)</label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.1"
                    value={flightMarkupPercent}
                    onChange={(e) => setFlightMarkupPercent(e.target.value)}
                    className="w-full bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 pr-8"
                  />
                  <Percent className="w-4 h-4 text-slate-400 absolute right-3 top-1/2 -translate-y-1/2" />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Hotel Room Markup (%)</label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.1"
                    value={hotelMarkupPercent}
                    onChange={(e) => setHotelMarkupPercent(e.target.value)}
                    className="w-full bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 pr-8"
                  />
                  <Percent className="w-4 h-4 text-slate-400 absolute right-3 top-1/2 -translate-y-1/2" />
                </div>
              </div>

              <Button
                variant="outline"
                size="sm"
                className="w-full"
                disabled={!canManageSettings || updateProfileMutation.isPending}
                onClick={() =>
                  updateProfileMutation.mutate({
                    flight_markup_percent: Number(flightMarkupPercent),
                    hotel_markup_percent: Number(hotelMarkupPercent),
                  })
                }
              >
                Update Markup Engine
              </Button>
            </div>
          </Card>
        </div>
      </div>

      <Modal
        isOpen={isBankModalOpen}
        onClose={() => setIsBankModalOpen(false)}
        title="Connect Settlement Account"
        description="Verify commercial checking account for electronic BEFTN/NPSB payouts."
        maxWidth="md"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addBankMutation.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Bank Name" required value={newBankName} onChange={(e) => setNewBankName(e.target.value)} placeholder="e.g. City Bank PLC" />
          <Input label="Account Title" required value={newAccountName} onChange={(e) => setNewAccountName(e.target.value)} />
          <Input label="Account Number" required value={newAccountNumber} onChange={(e) => setNewAccountNumber(e.target.value)} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Routing Number" required value={newRoutingNumber} onChange={(e) => setNewRoutingNumber(e.target.value)} />
            <Input label="Branch Name" value={newBranch} onChange={(e) => setNewBranch(e.target.value)} />
          </div>
          <div className="pt-3 flex justify-end gap-2">
            <Button variant="ghost" size="sm" type="button" onClick={() => setIsBankModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" disabled={addBankMutation.isPending}>
              {addBankMutation.isPending ? 'Saving...' : 'Save Account'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
