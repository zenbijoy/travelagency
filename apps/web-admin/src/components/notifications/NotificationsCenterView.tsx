import React, { useCallback, useEffect, useState } from 'react';
import {
  BellRing,
  Send,
  Mail,
  Activity,
  AlertOctagon,
  RefreshCw,
  RotateCcw,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { StatCard } from '@/components/ui/StatCard';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';

export const NotificationsCenterView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canSend = hasPermission('notifications.send');

  const [tab, setTab] = useState<'composer' | 'campaigns' | 'templates' | 'outbox' | 'health'>('composer');
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState<any>(null);
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [templates, setTemplates] = useState<any[]>([]);
  const [outbox, setOutbox] = useState<any[]>([]);
  const [dlq, setDlq] = useState<any[]>([]);
  const [providers, setProviders] = useState<any[]>([]);

  const [form, setForm] = useState({
    title: '',
    message: '',
    channel: 'auto' as 'auto' | 'push' | 'in_app' | 'email' | 'sms',
    category: 'marketing',
    destination: '',
    deep_link: '/(tabs)',
    cta_label: 'Explore Now',
  });
  const [sending, setSending] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ana, camp, tpl, out, dlqRes, hp] = await Promise.all([
        adminService.getNotificationAnalytics().catch(() => null),
        adminService.listNotificationCampaigns().catch(() => []),
        adminService.listNotificationTemplates().catch(() => []),
        adminService.listNotificationOutbox().catch(() => []),
        adminService.listNotificationDlq().catch(() => []),
        adminService.getNotificationProviderHealth().catch(() => []),
      ]);
      setAnalytics(ana);
      setCampaigns(Array.isArray(camp) ? camp : []);
      setTemplates(Array.isArray(tpl) ? tpl : []);
      setOutbox(Array.isArray(out) ? out : []);
      setDlq(Array.isArray(dlqRes) ? dlqRes : []);
      setProviders(Array.isArray(hp) ? hp : []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleBroadcast = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim() || !form.message.trim()) return;
    setSending(true);
    try {
      const res = await adminService.sendNotificationBroadcast({
        ...form,
        destination: form.destination.trim() || undefined,
      });
      addToast({
        type: 'success',
        title: `Broadcast dispatched (${res?.dispatched_count ?? res?.data?.dispatched_count ?? 'queued'})`,
      });
      setForm((f) => ({ ...f, title: '', message: '' }));
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Broadcast failed' });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Notifications & Personalization Command Center</h2>
          <p className="text-sm text-slate-400">
            Broadcast personalized push, email, SMS & in-app alerts, manage templates, outbox queues, and DLQ replays.
          </p>
        </div>
        <div className="flex gap-2">
          {canSend && (
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                await adminService.processNotificationOutbox();
                addToast({ type: 'success', title: 'Outbox drain triggered' });
                await loadAll();
              }}
            >
              Process Outbox
            </Button>
          )}
          <Button size="sm" variant="outline" onClick={loadAll}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Active Campaigns"
          value={campaigns.length}
          icon={<BellRing className="w-5 h-5" />}
          highlightColor="emerald"
          subtitle="24-step personalization pipeline"
        />
        <StatCard
          title="Templates Catalog"
          value={templates.length}
          icon={<Mail className="w-5 h-5" />}
          highlightColor="blue"
          subtitle="EN & BN templates"
        />
        <StatCard
          title="Outbox Queue"
          value={outbox.length}
          icon={<Activity className="w-5 h-5" />}
          highlightColor="purple"
          subtitle={`Delivered total: ${analytics?.total_sent ?? analytics?.delivered_count ?? 0}`}
        />
        <StatCard
          title="Dead-Letter Queue (DLQ)"
          value={dlq.length}
          icon={<AlertOctagon className="w-5 h-5" />}
          highlightColor="amber"
          subtitle="Failed deliveries awaiting replay"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: 'composer', label: 'Broadcast Composer' },
          { id: 'campaigns', label: `Campaigns (${campaigns.length})` },
          { id: 'templates', label: `Templates (${templates.length})` },
          { id: 'outbox', label: `Outbox & DLQ (${outbox.length + dlq.length})` },
          { id: 'health', label: 'Provider Health' },
        ].map((item) => (
          <Button
            key={item.id}
            size="sm"
            variant={tab === item.id ? 'primary' : 'outline'}
            onClick={() => setTab(item.id as any)}
          >
            {item.label}
          </Button>
        ))}
      </div>

      {tab === 'composer' && (
        <Card className="space-y-4">
          <h3 className="font-semibold text-slate-100 flex items-center gap-2">
            <Send className="w-4 h-4 text-emerald-400" /> Evaluate & Dispatch Broadcast
          </h3>
          <form onSubmit={handleBroadcast} className="space-y-3 text-sm">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Notification Title (EN/BN)" />
              <select value={form.channel} onChange={(e) => setForm({ ...form, channel: e.target.value as any })} className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
                <option value="auto">Auto Channel Selection</option>
                <option value="push">Expo Push</option>
                <option value="in_app">In-App Inbox</option>
                <option value="email">Email (SMTP)</option>
                <option value="sms">SMS Gateway</option>
              </select>
              <Input value={form.destination} onChange={(e) => setForm({ ...form, destination: e.target.value })} placeholder="Target Destination (optional)" />
            </div>
            <textarea
              required
              rows={4}
              value={form.message}
              onChange={(e) => setForm({ ...form, message: e.target.value })}
              placeholder="Write announcement or offer copy..."
              className="w-full bg-navy-950 border border-navy-800 rounded-lg p-3 text-slate-200 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <Input value={form.deep_link} onChange={(e) => setForm({ ...form, deep_link: e.target.value })} placeholder="Deep Link (e.g. /(tabs))" />
              <Input value={form.cta_label} onChange={(e) => setForm({ ...form, cta_label: e.target.value })} placeholder="CTA Label" />
              <div className="flex justify-end">
                <Button type="submit" disabled={!canSend || sending}>
                  <Send className="w-4 h-4 mr-1.5" /> {sending ? 'Dispatching...' : 'Send Broadcast'}
                </Button>
              </div>
            </div>
          </form>
        </Card>
      )}

      {tab === 'campaigns' && (
        <Card className="space-y-2">
          {campaigns.length === 0 ? (
            <p className="text-sm text-slate-400">No notification campaigns recorded yet.</p>
          ) : (
            campaigns.map((c: any) => (
              <div key={c.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-slate-100">{c.title}</div>
                  <div className="text-xs text-slate-400">{c.channel} • {c.description}</div>
                </div>
                <Badge variant="emerald" size="sm">{c.status || 'active'}</Badge>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'templates' && (
        <Card className="space-y-2">
          {templates.length === 0 ? (
            <p className="text-sm text-slate-400">No notification templates stored yet.</p>
          ) : (
            templates.map((t: any) => (
              <div key={t.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-mono text-emerald-400 text-xs">{t.key || t.template_key || t.id}</div>
                  <div className="font-semibold text-slate-100">{t.name || t.title_template}</div>
                </div>
                <Badge variant="blue" size="sm">{t.channel || 'multi'}</Badge>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'outbox' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="space-y-2">
            <h3 className="font-semibold text-slate-100">Outbox Queue ({outbox.length})</h3>
            {outbox.length === 0 ? (
              <p className="text-xs text-slate-400">Outbox queue is empty.</p>
            ) : (
              outbox.slice(0, 20).map((o: any) => (
                <div key={o.id} className="bg-navy-950 border border-navy-800 rounded p-2.5 text-xs flex justify-between">
                  <span className="text-slate-200">{o.event_type || o.channel}</span>
                  <Badge variant="slate" size="sm">{o.status}</Badge>
                </div>
              ))
            )}
          </Card>

          <Card className="space-y-2">
            <h3 className="font-semibold text-slate-100">Dead-Letter Queue ({dlq.length})</h3>
            {dlq.length === 0 ? (
              <p className="text-xs text-slate-400">Zero failed items in DLQ.</p>
            ) : (
              dlq.map((d: any) => (
                <div key={d.id} className="bg-navy-950 border border-rose-500/30 rounded p-2.5 text-xs flex justify-between items-center">
                  <div>
                    <div className="text-rose-300 font-semibold">{d.channel || d.event_type}</div>
                    <div className="text-slate-400">{d.error_message || d.reason}</div>
                  </div>
                  {canSend && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        await adminService.replayNotificationDlq(d.id);
                        addToast({ type: 'success', title: 'DLQ item queued for replay' });
                        await loadAll();
                      }}
                    >
                      <RotateCcw className="w-3.5 h-3.5 mr-1" /> Replay
                    </Button>
                  )}
                </div>
              ))
            )}
          </Card>
        </div>
      )}

      {tab === 'health' && (
        <Card className="space-y-2">
          <h3 className="font-semibold text-slate-100">Delivery Channel Health</h3>
          {providers.length === 0 ? (
            <p className="text-xs text-slate-400">No provider metrics reported yet.</p>
          ) : (
            providers.map((p: any, idx: number) => (
              <div key={idx} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded p-3 text-sm">
                <span className="text-slate-100 uppercase font-mono">{p.channel || p.provider}</span>
                <Badge variant={p.status === 'healthy' || p.healthy ? 'emerald' : 'amber'} size="sm">
                  {p.status || (p.healthy ? 'healthy' : 'degraded')}
                </Badge>
              </div>
            ))
          )}
        </Card>
      )}
    </div>
  );
};
