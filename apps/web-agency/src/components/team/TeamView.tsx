import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { UserPlus, Trash2 } from 'lucide-react';
import { useAgency } from '../../context/AgencyContext';
import { agencyService } from '../../services/agencyApi';
import { AgencyRole } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Skeleton } from '../ui/Skeleton';
import { InviteMemberModal } from './InviteMemberModal';

export const TeamView: React.FC = () => {
  const queryClient = useQueryClient();
  const { currentTenant, hasPermission, showToast } = useAgency();
  const canManageTeam = hasPermission('team.manage');
  const [isInviteModalOpen, setIsInviteModalOpen] = useState(false);

  const { data: teamMembers = [], isLoading, error, refetch } = useQuery({
    queryKey: ['agency', 'team', currentTenant.id],
    queryFn: () => agencyService.listTeam(),
    enabled: Boolean(currentTenant.id),
  });

  const inviteMutation = useMutation({
    mutationFn: (payload: { name: string; email: string; role: AgencyRole }) =>
      agencyService.inviteTeamMember(payload),
    onSuccess: (member) => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'team'] });
      showToast({
        type: 'success',
        title: 'Invitation Recorded',
        message: `${member.email} added with role ${member.role.replace('AGENCY_', '')}.`,
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'Invite Failed',
        message: err instanceof Error ? err.message : 'Could not invite team member.',
      });
    },
  });

  const roleMutation = useMutation({
    mutationFn: ({ memberId, role }: { memberId: string; role: AgencyRole }) =>
      agencyService.updateTeamMember(memberId, { role }),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'team'] });
      showToast({
        type: 'success',
        title: 'Role Updated',
        message: `Staff member role updated to ${updated.role.replace('AGENCY_', '')}`,
      });
    },
    onError: (err) => {
      showToast({
        type: 'error',
        title: 'Role Update Failed',
        message: err instanceof Error ? err.message : 'Unable to update role.',
      });
    },
  });

  const removeMutation = useMutation({
    mutationFn: (memberId: string) => agencyService.removeTeamMember(memberId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['agency', 'team'] });
      showToast({ type: 'info', title: 'Member Removed', message: 'Staff member removed from agency workspace.' });
    },
  });

  const roleMeta: Record<AgencyRole, { label: string; badge: 'purple' | 'blue' | 'emerald' | 'amber' }> = {
    AGENCY_OWNER: { label: 'Owner', badge: 'purple' },
    AGENCY_MANAGER: { label: 'Manager', badge: 'blue' },
    AGENCY_AGENT: { label: 'Agent', badge: 'emerald' },
    AGENCY_FINANCE: { label: 'Finance', badge: 'amber' },
  };

  if (isLoading) {
    return <Skeleton className="h-72 rounded-xl max-w-7xl mx-auto" />;
  }

  if (error) {
    return (
      <div className="max-w-7xl mx-auto p-6 rounded-xl border border-rose-500/30 bg-rose-950/20 text-rose-200 flex items-center justify-between">
        <span className="text-sm">{error instanceof Error ? error.message : 'Unable to load team roster.'}</span>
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
          <h1 className="text-2xl font-bold text-white tracking-tight">Staff & Workforce Governance</h1>
          <p className="text-sm text-slate-400 mt-1">
            Delegate ticketing desks, assign RBAC personas, and manage authorized agency staff
          </p>
        </div>
        <Button
          variant="primary"
          leftIcon={<UserPlus className="w-4 h-4" />}
          onClick={() => {
            if (!canManageTeam) {
              showToast({
                type: 'error',
                title: 'Restricted',
                message: 'Only Agency Owner or Manager can invite staff.',
              });
              return;
            }
            setIsInviteModalOpen(true);
          }}
        >
          Invite Staff
        </Button>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden shadow-2xl backdrop-blur-md">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/80 text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-3 px-5 font-semibold">Staff Member</th>
                <th className="py-3 px-4 font-semibold">Assigned Role</th>
                <th className="py-3 px-4 font-semibold text-center">Status</th>
                <th className="py-3 px-4 font-semibold text-right">Joined</th>
                <th className="py-3 px-5 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {teamMembers.map((member) => (
                <tr key={member.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="py-3.5 px-5">
                    <div className="flex items-center gap-3">
                      <div className="w-9 h-9 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center font-bold text-slate-300">
                        {member.name.slice(0, 2).toUpperCase()}
                      </div>
                      <div>
                        <span className="font-semibold text-white block">{member.name}</span>
                        <span className="text-[11px] text-slate-400">{member.email}</span>
                      </div>
                    </div>
                  </td>
                  <td className="py-3.5 px-4">
                    {canManageTeam && member.role !== 'AGENCY_OWNER' ? (
                      <select
                        value={member.role}
                        onChange={(e) =>
                          roleMutation.mutate({
                            memberId: member.id,
                            role: e.target.value as AgencyRole,
                          })
                        }
                        className="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                      >
                        <option value="AGENCY_MANAGER">Manager</option>
                        <option value="AGENCY_AGENT">Agent</option>
                        <option value="AGENCY_FINANCE">Finance</option>
                      </select>
                    ) : (
                      <Badge variant={roleMeta[member.role]?.badge || 'emerald'} size="sm">
                        {roleMeta[member.role]?.label || member.role}
                      </Badge>
                    )}
                  </td>
                  <td className="py-3.5 px-4 text-center">
                    <Badge
                      variant={
                        member.status === 'active'
                          ? 'emerald'
                          : member.status === 'pending_invite'
                          ? 'amber'
                          : 'slate'
                      }
                      size="sm"
                    >
                      {member.status === 'pending_invite' ? 'Pending Invite' : member.status}
                    </Badge>
                  </td>
                  <td className="py-3.5 px-4 text-right text-slate-400 font-mono text-[11px]">
                    {member.joinedDate}
                  </td>
                  <td className="py-3.5 px-5 text-right">
                    {canManageTeam && member.role !== 'AGENCY_OWNER' && (
                      <button
                        type="button"
                        onClick={() => removeMutation.mutate(member.id)}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                        title="Remove staff member"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <InviteMemberModal
        isOpen={isInviteModalOpen}
        onClose={() => setIsInviteModalOpen(false)}
        onInvite={(newMember) => inviteMutation.mutate(newMember)}
      />
    </div>
  );
};
