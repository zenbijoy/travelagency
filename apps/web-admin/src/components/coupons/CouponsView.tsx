import React, { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  RefreshCw,
  Trash2,
  Edit3,
  Pause,
  Play,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { Input } from '@/components/ui/Input';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';

interface PromoCodeRow {
  id: string;
  code: string;
  description: string | null;
  discount_type: string;
  discount_amount: number;
  max_discount_paisa: number | null;
  min_order_value_paisa: number;
  max_uses_total: number | null;
  max_uses_per_user: number;
  applicable_user_type: string;
  is_active: boolean;
  redeemed_count: number;
  starts_at: string;
  expires_at: string | null;
  created_at: string;
}

export const CouponsView: React.FC = () => {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [items, setItems] = useState<PromoCodeRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [filterCode, setFilterCode] = useState('');
  const [filterActive, setFilterActive] = useState<boolean | null>(null);
  const [openModal, setOpenModal] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({
    code: '',
    description: '',
    discount_type: 'percentage' as const,
    discount_amount: '10',
    max_discount_paisa: '',
    min_order_value_paisa: '0',
    max_uses_total: '',
    max_uses_per_user: '1',
    applicable_user_type: 'all' as const,
    starts_at: '',
    expires_at: '',
    is_active: true,
  });

  const canManage =
    user?.permissions.some((p: string) => p.startsWith('coupons.')) ?? false;

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.listPromoCodes({
        page,
        page_size: pageSize,
        is_active: filterActive ?? undefined,
        code: filterCode || undefined,
      });
      setItems(res.items ?? []);
      setTotal(res.total ?? 0);
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to load promo codes' });
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, filterCode, filterActive, addToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to create promo codes' });
      return;
    }
    try {
      const payload = {
        code: form.code.trim().toUpperCase(),
        description: form.description || undefined,
        discount_type: form.discount_type,
        discount_amount: Number(form.discount_amount),
        max_discount_paisa: form.max_discount_paisa ? Number(form.max_discount_paisa) : null,
        min_order_value_paisa: Number(form.min_order_value_paisa),
        max_uses_total: form.max_uses_total ? Number(form.max_uses_total) : null,
        max_uses_per_user: Number(form.max_uses_per_user),
        applicable_user_type: form.applicable_user_type,
        starts_at: form.starts_at || new Date().toISOString(),
        expires_at: form.expires_at || undefined,
        is_active: form.is_active,
      };
      if (editMode && editingId) {
        const { code: _code, ...updatePayload } = payload;
        await adminService.updatePromoCode(editingId, updatePayload);
        addToast({ type: 'success', title: 'Promo code updated' });
      } else {
        await adminService.createPromoCode(payload);
        addToast({ type: 'success', title: 'Promo code created' });
      }
      setOpenModal(false);
      setEditMode(false);
      setEditingId(null);
      setForm({
        code: '',
        description: '',
        discount_type: 'percentage',
        discount_amount: '10',
        max_discount_paisa: '',
        min_order_value_paisa: '0',
        max_uses_total: '',
        max_uses_per_user: '1',
        applicable_user_type: 'all',
        starts_at: '',
        expires_at: '',
        is_active: true,
      });
      load();
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to save promo code' });
    }
  };

  const handleToggle = async (id: string, active: boolean) => {
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to toggle promo codes' });
      return;
    }
    try {
      await adminService.togglePromoCode(id);
      addToast({ type: 'success', title: `Promo code ${active ? 'deactivated' : 'activated'}` });
      load();
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to toggle promo code' });
    }
  };

  const handleDelete = async (id: string) => {
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to delete promo codes' });
      return;
    }
    if (!window.confirm('Delete this promo code?')) return;
    try {
      await adminService.deletePromoCode(id);
      addToast({ type: 'success', title: 'Promo code deleted' });
      load();
    } catch (err: any) {
      addToast({ type: 'error', title: err.message || 'Failed to delete promo code' });
    }
  };

  const openCreate = () => {
    if (!canManage) {
      addToast({ type: 'error', title: 'Insufficient RBAC permission to create promo codes' });
      return;
    }
    setEditMode(false);
    setEditingId(null);
    setForm({
      code: '',
      description: '',
      discount_type: 'percentage',
      discount_amount: '10',
      max_discount_paisa: '',
      min_order_value_paisa: '0',
      max_uses_total: '',
      max_uses_per_user: '1',
      applicable_user_type: 'all',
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
          <h2 className="text-xl font-bold text-slate-100">Promo Codes</h2>
          <p className="text-sm text-slate-400">
            Create, edit, enable/disable and delete platform promo codes.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            onClick={openCreate}
            disabled={!canManage}
            className={!canManage ? 'opacity-50 cursor-not-allowed' : ''}
          >
            <Plus className="w-4 h-4 mr-2" /> Add Promo Code
          </Button>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="w-4 h-4" />
          </Button>
        </div>
      </div>

      <Card className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                <th className="p-3 font-semibold">Code</th>
                <th className="p-3 font-semibold">Discount</th>
                <th className="p-3 font-semibold">Min Order</th>
                <th className="p-3 font-semibold">Uses</th>
                <th className="p-3 font-semibold">Validity</th>
                <th className="p-3 font-semibold">Status</th>
                <th className="p-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-6 text-center text-slate-400">
                    Loading...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-6 text-center text-slate-400">
                    No promo codes found
                  </td>
                </tr>
              ) : (
                items.map((r) => (
                  <tr key={r.id} className="border-b border-navy-800/50 hover:bg-navy-850/30 transition-colors">
                    <td className="p-3 font-mono text-slate-200">{r.code}</td>
                    <td className="p-3 text-slate-300">
                      {r.discount_type === 'percentage'
                        ? `${r.discount_amount}%`
                        : `৳${(r.discount_amount / 100).toFixed(0)}`}
                    </td>
                    <td className="p-3 text-slate-300">
                      ৳{(r.min_order_value_paisa / 100).toFixed(0)}
                    </td>
                    <td className="p-3 text-slate-300">
                      {r.redeemed_count}{r.max_uses_total != null ? ` / ${r.max_uses_total}` : ''}
                    </td>
                    <td className="p-3 text-slate-300 text-xs">
                      {new Date(r.starts_at).toLocaleDateString()} -{' '}
                      {r.expires_at ? new Date(r.expires_at).toLocaleDateString() : '∞'}
                    </td>
                    <td className="p-3">
                      <Badge variant={r.is_active ? 'emerald' : 'rose'} size="sm">
                        {r.is_active ? 'Active' : 'Inactive'}
                      </Badge>
                    </td>
                    <td className="p-3 text-right">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleToggle(r.id, r.is_active)}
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
                            code: r.code,
                            description: r.description || '',
                            discount_type: r.discount_type as any,
                            discount_amount: String(r.discount_amount),
                            max_discount_paisa: String(r.max_discount_paisa ?? ''),
                            min_order_value_paisa: String(r.min_order_value_paisa),
                            max_uses_total: String(r.max_uses_total ?? ''),
                            max_uses_per_user: String(r.max_uses_per_user),
                            applicable_user_type: r.applicable_user_type as any,
                            starts_at: r.starts_at,
                            expires_at: r.expires_at || '',
                            is_active: r.is_active,
                          });
                          setOpenModal(true);
                        }}
                        className="h-8 w-8 p-0"
                      >
                        <Edit3 className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => handleDelete(r.id)}
                        className="h-8 w-8 p-0"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-navy-800 px-4 py-3 flex items-center justify-between text-xs text-slate-400">
          <div>
            Showing <b>{items.length}</b> of <b>{total}</b> promo codes
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page === 1}
              onClick={() => setPage(page - 1)}
            >
              Prev
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={(page - 1) * pageSize >= total}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>

      <Modal
        isOpen={openModal}
        onClose={() => setOpenModal(false)}
        title={editMode ? 'Edit Promo Code' : 'Create Promo Code'}
        subtitle="Configure discount, eligibility & validity"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Code</label>
              <Input
                value={form.code}
                onChange={(e) => setForm({ ...form, code: e.target.value })}
                placeholder="SHOPNO10"
                disabled={editMode}
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Type</label>
              <select
                className="w-full bg-navy-950 border border-navy-700/80 rounded-lg px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                value={form.discount_type}
                onChange={(e) =>
                  setForm({ ...form, discount_type: e.target.value as any })
                }
              >
                <option value="percentage">Percentage</option>
                <option value="fixed">Fixed</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Discount Amount</label>
              <Input
                type="number"
                value={form.discount_amount}
                onChange={(e) => setForm({ ...form, discount_amount: e.target.value })}
                placeholder="10"
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Max Discount (paisa)</label>
              <Input
                type="number"
                value={form.max_discount_paisa}
                onChange={(e) => setForm({ ...form, max_discount_paisa: e.target.value })}
                placeholder="optional"
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Min Order (paisa)</label>
              <Input
                type="number"
                value={form.min_order_value_paisa}
                onChange={(e) => setForm({ ...form, min_order_value_paisa: e.target.value })}
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Max Uses / User</label>
              <Input
                type="number"
                value={form.max_uses_per_user}
                onChange={(e) => setForm({ ...form, max_uses_per_user: e.target.value })}
              />
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Max Uses Total</label>
              <Input
                type="number"
                value={form.max_uses_total}
                onChange={(e) => setForm({ ...form, max_uses_total: e.target.value })}
                placeholder="optional"
              />
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">User Type</label>
              <select
                className="w-full bg-navy-950 border border-navy-700/80 rounded-lg px-3.5 py-2 text-sm text-slate-100 focus:outline-none focus:ring-1 focus:ring-emerald-500"
                value={form.applicable_user_type}
                onChange={(e) =>
                  setForm({ ...form, applicable_user_type: e.target.value as any })
                }
              >
                <option value="all">All Users</option>
                <option value="new">New Users Only</option>
                <option value="existing">Existing Users Only</option>
              </select>
            </div>
            <div className="space-y-2">
              <label className="text-[10px] font-bold text-slate-400 uppercase">Starts At</label>
              <Input
                type="datetime-local"
                value={form.starts_at}
                onChange={(e) => setForm({ ...form, starts_at: e.target.value })}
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
          </div>
          <div className="space-y-2">
            <label className="text-[10px] font-bold text-slate-400 uppercase">Description</label>
            <Input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="e.g. Eid travel voucher"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
            <Button variant="outline" size="sm" onClick={() => setOpenModal(false)}>
              Cancel
            </Button>
            <Button
              disabled={!canManage}
              className={!canManage ? 'opacity-50 cursor-not-allowed' : ''}
            >
              {editMode ? 'Save Changes' : 'Create Code'}
            </Button>
          </div>
        </form>
      </Modal>

      {!canManage && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
          Access denied: your administrator role does not include coupon management.
        </div>
      )}
    </div>
  );
};
