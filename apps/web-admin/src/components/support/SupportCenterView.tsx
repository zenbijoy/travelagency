import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Headphones,
  Plus,
  Send,
  Paperclip,
  Clock,
  AlertTriangle,
  ArrowUpRight,
  GitMerge,
  Forward,
  CheckCircle,
  RotateCcw,
  UserPlus,
  Star,
  RefreshCw,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const ALL_12_CATEGORIES = [
  'booking_issue',
  'payment_billing',
  'refund_cancellation',
  'flight_change',
  'hotel_check_in',
  'tour_package',
  'vehicle_transport',
  'account_kyc',
  'agency_partner',
  'technical_bug',
  'safety_emergency',
  'general_inquiry',
];

const PRIORITIES = ['low', 'normal', 'high', 'urgent'];
const STATUSES = ['open', 'in_progress', 'waiting_customer', 'escalated', 'resolved', 'closed'];

function priorityBadge(p: string): 'rose' | 'amber' | 'blue' | 'slate' {
  if (p === 'urgent') return 'rose';
  if (p === 'high') return 'amber';
  if (p === 'normal') return 'blue';
  return 'slate';
}

export const SupportCenterView: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('support.manage');

  const [tickets, setTickets] = useState<any[]>([]);
  const [selectedTicket, setSelectedTicket] = useState<any | null>(null);
  const [analytics, setAnalytics] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const [categoryFilter, setCategoryFilter] = useState('all');
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');

  // Live Chat Workspace state
  const [messageMode, setMessageMode] = useState<'reply' | 'internal-note'>('reply');
  const [messageText, setMessageText] = useState('');
  const [pendingAttachments, setPendingAttachments] = useState<any[]>([]);
  const [uploadingFile, setUploadingFile] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [typingLabel, setTypingLabel] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Create Ticket modal
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({
    user_name: '',
    user_email: '',
    subject: '',
    description: '',
    category: 'booking_issue',
    priority: 'normal',
    auto_assign: true,
  });

  // Action modal (merge / forward / escalate / csat)
  const [actionModal, setActionModal] = useState<{
    type: null | 'merge' | 'forward' | 'escalate' | 'csat';
    input: string;
    score: number;
  }>({ type: null, input: '', score: 5 });

  const loadTicketsAndAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const [tRes, aRes] = await Promise.all([
        adminService.listSupportTickets({
          category: categoryFilter,
          priority: priorityFilter,
          status: statusFilter,
          search,
          page: 1,
          page_size: 40,
        }),
        adminService.getSupportAnalytics(),
      ]);
      const items = tRes?.items || [];
      setTickets(items);
      setAnalytics(aRes || null);
      if (selectedTicket) {
        const refreshed = items.find((i: any) => i.id === selectedTicket.id);
        if (refreshed) setSelectedTicket(refreshed);
      } else if (items.length > 0) {
        setSelectedTicket(items[0]);
      }
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load support tickets' });
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, priorityFilter, statusFilter, search, selectedTicket?.id, addToast]);

  useEffect(() => {
    loadTicketsAndAnalytics();
  }, [categoryFilter, priorityFilter, statusFilter, search]);

  // Real-time WebSocket subscription for the selected ticket (/ws/support/{ticket_id})
  useEffect(() => {
    if (!selectedTicket?.id) return;
    const url = adminService.getSupportWebSocketUrl(selectedTicket.id);
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(url);
      wsRef.current = ws;
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === 'typing' && msg.is_typing) {
            setTypingLabel(`${msg.sender_name || 'User'} is typing...`);
            setTimeout(() => setTypingLabel(null), 2500);
          } else if (msg.type === 'new_message' || msg.type === 'internal_note') {
            const newMsg = msg.data;
            setSelectedTicket((prev: any) => {
              if (!prev || prev.id !== selectedTicket.id) return prev;
              const exists = (prev.messages || []).some((m: any) => m.id === newMsg.id);
              if (exists) return prev;
              return { ...prev, messages: [...(prev.messages || []), newMsg] };
            });
          } else if (msg.type === 'ticket_updated' || msg.type === 'ticket_closed' || msg.type === 'ticket_reopened') {
            setSelectedTicket(msg.data);
          }
        } catch {
          // Ignore pong or non-JSON frames
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      if (ws) ws.close();
      wsRef.current = null;
      setWsConnected(false);
    };
  }, [selectedTicket?.id]);

  const handleUploadAttachment = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedTicket) return;
    setUploadingFile(true);
    try {
      const uploaded = await adminService.uploadSupportAttachment(selectedTicket.id, file);
      setPendingAttachments((prev) => [...prev, uploaded]);
      addToast({ type: 'success', title: `Uploaded ${uploaded.file_name} to R2` });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Attachment upload failed' });
    } finally {
      setUploadingFile(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleSendMessage = async () => {
    if (!selectedTicket || !messageText.trim()) return;
    try {
      const saved = await adminService.supportTicketAction(selectedTicket.id, messageMode, {
        message: messageText.trim(),
        attachments: pendingAttachments,
      });
      setMessageText('');
      setPendingAttachments([]);
      setSelectedTicket((prev: any) => {
        if (!prev) return prev;
        const exists = (prev.messages || []).some((m: any) => m.id === saved.id);
        return exists ? prev : { ...prev, messages: [...(prev.messages || []), saved] };
      });
      addToast({ type: 'success', title: messageMode === 'internal-note' ? 'Internal note saved' : 'Reply sent' });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to dispatch message' });
    }
  };

  const handleLifecycleAction = async (
    action: 'assign' | 'close' | 'reopen',
    payload: Record<string, unknown> = {}
  ) => {
    if (!selectedTicket) return;
    try {
      const updated = await adminService.supportTicketAction(selectedTicket.id, action, payload);
      setSelectedTicket(updated);
      await loadTicketsAndAnalytics();
      addToast({ type: 'success', title: `Ticket ${action} completed` });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || `Action ${action} failed` });
    }
  };

  const handleCreateTicket = async () => {
    if (!createForm.subject.trim()) return;
    try {
      const created = await adminService.createSupportTicket(createForm);
      setCreateOpen(false);
      setCreateForm({
        user_name: '',
        user_email: '',
        subject: '',
        description: '',
        category: 'booking_issue',
        priority: 'normal',
        auto_assign: true,
      });
      setSelectedTicket(created);
      await loadTicketsAndAnalytics();
      addToast({ type: 'success', title: `Created ticket ${created.ticket_number}` });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create ticket' });
    }
  };

  const handleConfirmActionModal = async () => {
    if (!selectedTicket || !actionModal.type) return;
    try {
      if (actionModal.type === 'merge') {
        const updated = await adminService.supportTicketAction(selectedTicket.id, 'merge', {
          target_ticket_id: actionModal.input.trim(),
        });
        setSelectedTicket(updated);
      } else if (actionModal.type === 'forward') {
        const updated = await adminService.supportTicketAction(selectedTicket.id, 'forward', {
          forward_to: actionModal.input.trim(),
        });
        setSelectedTicket(updated);
      } else if (actionModal.type === 'escalate') {
        const updated = await adminService.supportTicketAction(selectedTicket.id, 'escalate', {
          reason: actionModal.input.trim() || 'Escalated by supervisor',
        });
        setSelectedTicket(updated);
      } else if (actionModal.type === 'csat') {
        const updated = await adminService.supportTicketAction(selectedTicket.id, 'csat', {
          score: actionModal.score,
          comment: actionModal.input.trim() || undefined,
        });
        setSelectedTicket(updated);
      }
      setActionModal({ type: null, input: '', score: 5 });
      await loadTicketsAndAnalytics();
      addToast({ type: 'success', title: 'Ticket action applied' });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Ticket action failed' });
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <Headphones className="w-5 h-5 text-emerald-400" /> Support Center & Live Chat Workspace
          </h2>
          <p className="text-xs text-slate-400">
            12-category ticketing, SLA timer tracking, R2 attachments, CSAT surveys & real-time WebSocket workspace
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={loadTicketsAndAnalytics}>
            <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Refresh
          </Button>
          {canManage && (
            <Button size="sm" variant="primary" onClick={() => setCreateOpen(true)}>
              <Plus className="w-3.5 h-3.5 mr-1.5" /> New Ticket
            </Button>
          )}
        </div>
      </div>

      {/* Analytics KPIs */}
      {analytics && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Card className="p-3">
            <p className="text-[11px] text-slate-400">Open / Active</p>
            <p className="text-lg font-bold text-slate-100">{analytics.open_count}</p>
          </Card>
          <Card className="p-3">
            <p className="text-[11px] text-slate-400">Escalated</p>
            <p className="text-lg font-bold text-amber-400">{analytics.escalated_count}</p>
          </Card>
          <Card className="p-3">
            <p className="text-[11px] text-slate-400">SLA Compliance</p>
            <p className="text-lg font-bold text-emerald-400">{analytics.sla_compliance_percent}%</p>
          </Card>
          <Card className="p-3">
            <p className="text-[11px] text-slate-400">Avg First Response</p>
            <p className="text-lg font-bold text-blue-400">{analytics.avg_first_response_minutes}m</p>
          </Card>
          <Card className="p-3">
            <p className="text-[11px] text-slate-400">CSAT Score</p>
            <p className="text-lg font-bold text-amber-300 flex items-center gap-1">
              <Star className="w-4 h-4 fill-amber-400 text-amber-400" /> {analytics.csat_average} ({analytics.csat_responses})
            </p>
          </Card>
        </div>
      )}

      {/* Filter Bar */}
      <Card className="p-3 grid grid-cols-1 md:grid-cols-4 gap-3">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search ticket #, subject, customer..."
          className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
        />
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
        >
          <option value="all">Category: All 12</option>
          {ALL_12_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c.replace(/_/g, ' ').toUpperCase()}
            </option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
        >
          <option value="all">Priority: All</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p.toUpperCase()}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
        >
          <option value="all">Status: All</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, ' ').toUpperCase()}
            </option>
          ))}
        </select>
      </Card>

      {/* Split Live Chat Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Ticket Queue */}
        <Card className="lg:col-span-4 p-3 space-y-2 max-h-[680px] overflow-y-auto">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 px-1">
            Ticket Queue ({tickets.length})
          </p>
          {loading && tickets.length === 0 ? (
            <p className="text-xs text-slate-400 p-4 text-center">Loading tickets...</p>
          ) : tickets.length === 0 ? (
            <p className="text-xs text-slate-400 p-4 text-center">No tickets found.</p>
          ) : (
            tickets.map((t) => {
              const active = selectedTicket?.id === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => setSelectedTicket(t)}
                  className={`w-full text-left p-3 rounded-lg border transition-colors space-y-1.5 ${
                    active
                      ? 'bg-emerald-500/10 border-emerald-500/40'
                      : 'bg-navy-950/60 border-navy-800 hover:border-navy-700'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] font-bold text-emerald-400">{t.ticket_number}</span>
                    <div className="flex items-center gap-1">
                      {t.sla_breached && (
                        <Badge variant="rose" size="sm">
                          SLA BREACH
                        </Badge>
                      )}
                      <Badge variant={priorityBadge(t.priority)} size="sm">
                        {t.priority}
                      </Badge>
                    </div>
                  </div>
                  <p className="text-xs font-semibold text-slate-100 truncate">{t.subject}</p>
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span>{t.category.replace(/_/g, ' ')}</span>
                    <span className="uppercase">{t.status.replace(/_/g, ' ')}</span>
                  </div>
                </button>
              );
            })
          )}
        </Card>

        {/* Live Chat & Controls */}
        <Card className="lg:col-span-8 p-4 flex flex-col min-h-[680px] max-h-[680px]">
          {!selectedTicket ? (
            <div className="flex-1 flex items-center justify-center text-xs text-slate-400">
              Select a ticket from the queue to open the Live Chat Workspace.
            </div>
          ) : (
            <>
              {/* Header */}
              <div className="pb-3 border-b border-navy-800 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-emerald-400">
                        {selectedTicket.ticket_number}
                      </span>
                      <Badge variant={priorityBadge(selectedTicket.priority)} size="sm">
                        {selectedTicket.priority.toUpperCase()}
                      </Badge>
                      <Badge variant={selectedTicket.status === 'closed' ? 'emerald' : 'blue'} size="sm">
                        {selectedTicket.status.replace(/_/g, ' ').toUpperCase()}
                      </Badge>
                      <span className="text-[11px] flex items-center gap-1 text-slate-400">
                        {wsConnected ? (
                          <span className="text-emerald-400 flex items-center gap-1">
                            <Wifi className="w-3 h-3" /> Live WS
                          </span>
                        ) : (
                          <span className="text-slate-500 flex items-center gap-1">
                            <WifiOff className="w-3 h-3" /> Sync Ready
                          </span>
                        )}
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-slate-100 mt-1">{selectedTicket.subject}</h3>
                    <p className="text-[11px] text-slate-400">
                      Customer: {selectedTicket.user_name} ({selectedTicket.user_email || 'N/A'}) • Assignee:{' '}
                      {selectedTicket.assigned_to_name || 'Unassigned'} • SLA Remaining:{' '}
                      <span className={selectedTicket.sla_breached ? 'text-rose-400 font-bold' : 'text-emerald-400'}>
                        {selectedTicket.sla_breached
                          ? 'BREACHED'
                          : `${selectedTicket.sla_remaining_minutes ?? 0} mins`}
                      </span>
                    </p>
                  </div>

                  {canManage && (
                    <div className="flex flex-wrap gap-1.5">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleLifecycleAction('assign', { auto_assign: true })}
                      >
                        <UserPlus className="w-3 h-3 mr-1" /> Auto-Assign
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setActionModal({ type: 'forward', input: '', score: 5 })}
                      >
                        <Forward className="w-3 h-3 mr-1" /> Forward
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setActionModal({ type: 'merge', input: '', score: 5 })}
                      >
                        <GitMerge className="w-3 h-3 mr-1" /> Merge
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setActionModal({ type: 'escalate', input: '', score: 5 })}
                      >
                        <ArrowUpRight className="w-3 h-3 mr-1" /> Escalate
                      </Button>
                      {selectedTicket.status !== 'closed' ? (
                        <Button size="sm" variant="primary" onClick={() => handleLifecycleAction('close', { send_csat: true })}>
                          <CheckCircle className="w-3 h-3 mr-1" /> Close + CSAT
                        </Button>
                      ) : (
                        <Button size="sm" variant="outline" onClick={() => handleLifecycleAction('reopen', { reason: 'Follow-up required' })}>
                          <RotateCcw className="w-3 h-3 mr-1" /> Reopen
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setActionModal({ type: 'csat', input: '', score: selectedTicket.csat_score || 5 })}
                      >
                        <Star className="w-3 h-3 mr-1" /> CSAT
                      </Button>
                    </div>
                  )}
                </div>
              </div>

              {/* Message Stream */}
              <div className="flex-1 overflow-y-auto py-3 space-y-2.5">
                {(selectedTicket.messages || []).map((m: any) => (
                  <div
                    key={m.id}
                    className={`p-3 rounded-lg border text-xs ${
                      m.is_internal
                        ? 'bg-amber-500/10 border-amber-500/30 text-amber-100'
                        : m.sender_type === 'agent'
                        ? 'bg-emerald-500/10 border-emerald-500/30 text-slate-100 ml-8'
                        : m.sender_type === 'system'
                        ? 'bg-navy-950 border-navy-800 text-slate-400 italic'
                        : 'bg-navy-950 border-navy-800 text-slate-200 mr-8'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold">
                        {m.sender_name} {m.is_internal ? '(Internal Note)' : ''}
                      </span>
                      <span className="text-[10px] text-slate-400">
                        {m.created_at ? new Date(m.created_at).toLocaleString() : ''}
                      </span>
                    </div>
                    <p className="whitespace-pre-wrap">{m.message}</p>
                    {Array.isArray(m.attachments) && m.attachments.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {m.attachments.map((att: any, idx: number) => (
                          <span
                            key={idx}
                            className="px-2 py-0.5 rounded bg-navy-900 border border-navy-700 text-[11px] text-blue-300"
                          >
                            📎 {att.file_name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {typingLabel && <p className="text-[11px] text-emerald-400 italic px-1">{typingLabel}</p>}
              </div>

              {/* Composer */}
              {canManage && (
                <div className="pt-3 border-t border-navy-800 space-y-2">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setMessageMode('reply')}
                      className={`px-3 py-1 rounded text-xs font-semibold ${
                        messageMode === 'reply' ? 'bg-emerald-600 text-white' : 'bg-navy-950 text-slate-400'
                      }`}
                    >
                      Public Reply
                    </button>
                    <button
                      onClick={() => setMessageMode('internal-note')}
                      className={`px-3 py-1 rounded text-xs font-semibold ${
                        messageMode === 'internal-note' ? 'bg-amber-600 text-white' : 'bg-navy-950 text-slate-400'
                      }`}
                    >
                      Internal Note
                    </button>
                    {pendingAttachments.map((att, i) => (
                      <Badge key={i} variant="blue" size="sm">
                        {att.file_name}
                      </Badge>
                    ))}
                  </div>

                  <div className="flex items-end gap-2">
                    <input
                      ref={fileInputRef}
                      type="file"
                      className="hidden"
                      onChange={handleUploadAttachment}
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={uploadingFile}
                      onClick={() => fileInputRef.current?.click()}
                      title="Upload attachment to Cloudflare R2"
                    >
                      <Paperclip className="w-4 h-4" />
                    </Button>
                    <textarea
                      rows={2}
                      value={messageText}
                      onChange={(e) => {
                        setMessageText(e.target.value);
                        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
                          wsRef.current.send(
                            JSON.stringify({ type: 'typing', sender_name: user?.name || 'Admin', is_typing: true })
                          );
                        }
                      }}
                      placeholder={
                        messageMode === 'internal-note'
                          ? 'Write private internal note for support staff...'
                          : 'Write live reply to customer...'
                      }
                      className="flex-1 p-2.5 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                    />
                    <Button size="sm" variant="primary" onClick={handleSendMessage}>
                      <Send className="w-3.5 h-3.5 mr-1" /> Send
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}
        </Card>
      </div>

      {/* Create Ticket Modal */}
      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="Create Support Ticket">
        <div className="space-y-3 text-xs">
          <input
            value={createForm.user_name}
            onChange={(e) => setCreateForm((f) => ({ ...f, user_name: e.target.value }))}
            placeholder="Customer Name"
            className="w-full p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            value={createForm.user_email}
            onChange={(e) => setCreateForm((f) => ({ ...f, user_email: e.target.value }))}
            placeholder="Customer Email"
            className="w-full p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            value={createForm.subject}
            onChange={(e) => setCreateForm((f) => ({ ...f, subject: e.target.value }))}
            placeholder="Subject"
            className="w-full p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <div className="grid grid-cols-2 gap-2">
            <select
              value={createForm.category}
              onChange={(e) => setCreateForm((f) => ({ ...f, category: e.target.value }))}
              className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            >
              {ALL_12_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c.replace(/_/g, ' ').toUpperCase()}
                </option>
              ))}
            </select>
            <select
              value={createForm.priority}
              onChange={(e) => setCreateForm((f) => ({ ...f, priority: e.target.value }))}
              className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            >
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
          <textarea
            rows={3}
            value={createForm.description}
            onChange={(e) => setCreateForm((f) => ({ ...f, description: e.target.value }))}
            placeholder="Describe the issue..."
            className="w-full p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" size="sm" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleCreateTicket}>
              Create & Auto-Assign
            </Button>
          </div>
        </div>
      </Modal>

      {/* Action Modal */}
      <Modal
        isOpen={Boolean(actionModal.type)}
        onClose={() => setActionModal({ type: null, input: '', score: 5 })}
        title={`Ticket ${actionModal.type?.toUpperCase()}`}
      >
        <div className="space-y-3 text-xs">
          {actionModal.type === 'csat' && (
            <div className="flex items-center gap-2">
              <span className="text-slate-300">CSAT Rating (1-5):</span>
              {[1, 2, 3, 4, 5].map((s) => (
                <button
                  key={s}
                  onClick={() => setActionModal((m) => ({ ...m, score: s }))}
                  className={`px-2.5 py-1 rounded border ${
                    actionModal.score === s
                      ? 'bg-amber-500 text-navy-950 border-amber-400 font-bold'
                      : 'bg-navy-950 border-navy-800 text-slate-300'
                  }`}
                >
                  {s}★
                </button>
              ))}
            </div>
          )}
          <input
            value={actionModal.input}
            onChange={(e) => setActionModal((m) => ({ ...m, input: e.target.value }))}
            placeholder={
              actionModal.type === 'merge'
                ? 'Target Ticket UUID to merge into'
                : actionModal.type === 'forward'
                ? 'Target team or email (e.g. finance@shopnojatra.com)'
                : actionModal.type === 'escalate'
                ? 'Escalation reason'
                : 'Customer feedback comment (optional)'
            }
            className="w-full p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setActionModal({ type: null, input: '', score: 5 })}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleConfirmActionModal}>
              Confirm
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
