import React, { useCallback, useEffect, useState } from 'react';
import { Plus, RefreshCw, Pause, Play, BarChart3 } from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { Input } from '@/components/ui/Input';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';

interface CampaignRow {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  channel: string;
  budget_paisa: number;
  spent_paisa: number;
  starts_at: string;
  expires_at: string | null;
  is_active: boolean;
  created_at: string;
}

export const CampaignsView: React.FC = () => {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [items, setItems] = useState<CampaignRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState('');
  const [openModal, setOpenModal] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: '',
    slug: '',
    description: '',
    channel: 'app' as const,
    budget_paisa: '0',
    starts_at: '',
    expires_at: '',
    is_active: true,
  });

  const canManage =
    user?.permissions.some((p: string) =>
      p.startsWith('campaigns.') || p.startsWith('marketing.')
    ) ?? false;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.listMarketingCampaigns();
      const data = Array.isArray(res) ? res : [];
      setItems(
        data.filter((c: any) =>
          c.name.toLowerCase().includes(filter.toLowerCase())
        )
      );
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to load campaigns' });
    } finally {
      setLoading(false);
    }
  }, [filter, addToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to manage campaigns' });
      return;
    }
    try {
      const payload = {
        name: form.name.trim(),
        slug: form.slug.trim().toLowerCase().replace(/\s+/g, '-'),
        description: form.description || undefined,
        channel: form.channel,
        budget_paisa: Number(form.budget_paisa),
        starts_at: form.starts_at || new Date().toISOString(),
        expires_at: form.expires_at || undefined,
        is_active: form.is_active,
      };
      if (editMode && editingId) {
        const { slug: _slug, ...updatePayload } = payload;
        await adminService.updateMarketingCampaign(editingId, updatePayload);
        addToast({ type: 'success', title: 'Campaign updated' });
      } else {
        await adminService.createMarketingCampaign(payload);
        addToast({ type: 'success', title: 'Campaign created' });
      }
      setOpenModal(false);
      setEditMode(false);
      setEditingId(null);
      setForm({
        name: '',
        slug: '',
        description: '',
        channel: 'app',
        budget_paisa: '0',
        starts_at: '',
        expires_at: '',
        is_active: true,
      });
      load();
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to save campaign' });
    }
  };

  const handleToggle = async (id: string) => {
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to toggle campaigns' });
      return;
    }
    try {
      const item = items.find((c) => c.id === id);
      await adminService.updateCampaignStatus(id, item?.is_active ? 'paused' : 'active');
      addToast({ type: 'success', title: `Campaign ${item?.is_active ? 'paused' : 'activated'}` });
      load();
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to toggle campaign' });
    }
  };

  const openCreate = () => {
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to manage campaigns' });
      return;
    }
    setEditMode(false);
    setEditingId(null);
    setForm({
      name: '',
      slug: '',
      description: '',
      channel: 'app',
      budget_paisa: '0',
      starts_at: '',
      expires_at: '',
      is_active: true,
    });
    setOpenModal(true);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Marketing Campaigns</h2>
          <p className="text-sm text-slate-400">
            Manage campaigns, budget, and rollout status.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            onClick={openCreate}
            disabled={!canManage}
            className={!canManage ? 'opacity-50 cursor-not-allowed' : ''}
          >
            <Plus className="w-4 h-4 mr-2" /> Add Campaign
          </Button>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="w-4 h-4" />
          </Button>
        </div>
      </div>

      <div className="flex gap-2">
        <Input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Search campaigns..."
          className="w-[260px]"
        />
      </div>

      <Card className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                <th className="p-3 font-semibold">Campaign</th>
                <th className="p-3 font-semibold">Channel</th>
                <th className="p-3 font-semibold">Budget</th>
                <th className="p-3 font-semibold">Spent</th>
                <th className="p-3 font-semibold">Status</th>
                <th className="p-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="p-6 text-center text-slate-400">
                    Loading...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={6} className="p-6 text-center text-slate-400">
                    No campaigns found
                  </td>
                </tr>
              ) : (
                items.map((r) => (
                  <tr key={r.id} className="border-b border-navy-800/50 hover:bg-navy-850/30 transition-colors">
                    <td className="p-3 font-semibold text-slate-200">{r.name}</td>
                    <td className="p-3 text-slate-300 text-xs uppercase">
                      {r.channel}
                    </td>
                    <td className="p-3 text-slate-300">৳{(r.budget_paisa / 100).toFixed(0)}</td>
                    <td className="p-3 text-slate-300">৳{(r.spent_paisa / 100).toFixed(0)}</td>
                    <td className="p-3">
                      <Badge
                        variant={
                          r.is_active ? 'emerald' : r.slug === 'paused' ? 'slate' : 'rose'
                        }
                        size="sm"
                      >
                        {r.is_active ? 'Active' : 'Paused'}
                      </Badge>
                    </td>
                    <td className="p-3 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleToggle(r.id)}
                        className="h-8 w-8 p-0"
                      >
                        {r.is_active ? (
                          <Pause className="w-4 h-4" />
                        ) : (
                          <Play className="w-4 h-4" />
                        )}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setEditMode(true);
                          setEditingId(r.id);
                          setForm({
                            name: r.name,
                            slug: r.slug,
                            description: r.description || '',
                            channel: r.channel as any,
                            budget_paisa: String(r.budget_paisa),
                            starts_at: r.starts_at,
                            expires_at: r.expires_at || '',
                            is_active: r.is_active,
                          });
                          setOpenModal(true);
                        }}
                        className="h-8 w-8 p-0"
                      >
                        <BarChart3 className="w-4 h-4" />
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal
        isOpen={openModal}
        onClose={() => setOpenModal(false)}
        title={editMode ? 'Edit Campaign' : 'Create Campaign'}
        subtitle="Set budget, channel & validity window"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Name</label>
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Slug</label>
              <Input
                value={form.slug}
                onChange={(e) => setForm({ ...form, slug: e.target.value })}
                placeholder="summer-sale-2026"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Channel</label>
              <select
                className="w-full bg-navy-950 border border-navy-700/80 rounded-lg px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                value={form.channel}
                onChange={(e) => setForm({ ...form, channel: e.target.value as any })}
              >
                <option value="app">App</option>
                <option value="sms">SMS</option>
                <option value="email">Email</option>
                <option value="social">Social</option>
                <option value="referral">Referral</option>
              </select>
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Budget (paisa)</label>
              <Input
                type="number"
                value={form.budget_paisa}
                onChange={(e) => setForm({ ...form, budget_paisa: e.target.value })}
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Starts At</label>
              <Input
                type="datetime-local"
                value={form.starts_at}
                onChange={(e) => setForm({ ...form, starts_at: e.target.value })}
              />
            </div>
          </div>
          <div className="space-y-2">
            <label className="text-[10px] font-bold text-slate-400 uppercase">Description</label>
            <Input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </div>
          <div className="space-y-2">
            <label className="text-[10px] font-bold text-slate-400 uppercase">Expires At</label>
            <Input
              type="datetime-local"
              value={form.expires_at}
              onChange={(e) => setForm({ ...form, expires_at: e.target.value })}
              placeholder="optional"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
            <Button variant="outline" size="sm" onClick={() => setOpenModal(false)}>
              Cancel
            </Button>
            <Button disabled={!canManage} className={!canManage ? 'opacity-50 cursor-not-allowed' : ''}>
              {editMode ? 'Save Changes' : 'Create Campaign'}
            </Button>
          </div>
        </form>
      </Modal>

      {!canManage && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          Access denied: your administrator role does not include campaign management.
        </div>
      )}
    </div>
  );
};
