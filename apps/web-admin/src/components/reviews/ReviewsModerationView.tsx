import React, { useCallback, useEffect, useState } from 'react';
import {
  Star,
  CheckCircle2,
  XCircle,
  EyeOff,
  Flag,
  AlertOctagon,
  MessageSquareReply,
  Trash2,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const ENTITY_TYPES = [
  { id: 'all', label: 'All Entities' },
  { id: 'flight', label: 'Flight' },
  { id: 'hotel', label: 'Hotel' },
  { id: 'tour', label: 'Tour' },
  { id: 'guide', label: 'Guide' },
  { id: 'vehicle', label: 'Vehicle' },
  { id: 'agency', label: 'Agency' },
  { id: 'destination', label: 'Destination' },
];

const STATUS_OPTIONS = ['all', 'pending', 'approved', 'rejected', 'hidden', 'flagged', 'spam'];

function statusVariant(status: string): 'emerald' | 'rose' | 'amber' | 'slate' | 'purple' {
  switch (status) {
    case 'approved':
      return 'emerald';
    case 'rejected':
    case 'spam':
      return 'rose';
    case 'flagged':
      return 'amber';
    case 'hidden':
      return 'purple';
    default:
      return 'slate';
  }
}

export const ReviewsModerationView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canModerate = hasPermission('reviews.moderate');

  const [entityType, setEntityType] = useState('all');
  const [verified, setVerified] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [ratingFilter, setRatingFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const [reviewsData, setReviewsData] = useState<{ items: any[]; total: number; total_pages: number }>({
    items: [],
    total: 0,
    total_pages: 1,
  });
  const [analytics, setAnalytics] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const [replyModal, setReplyModal] = useState<{ open: boolean; review: any | null }>({ open: false, review: null });
  const [replyText, setReplyText] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [listRes, analyticsRes] = await Promise.all([
        adminService.listReviews({
          entity_type: entityType,
          verified,
          status: statusFilter,
          rating: ratingFilter,
          search,
          page,
          page_size: 20,
        }),
        adminService.getReviewsAnalytics(entityType, verified),
      ]);
      setReviewsData(listRes || { items: [], total: 0, total_pages: 1 });
      setAnalytics(analyticsRes || null);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load reviews' });
    } finally {
      setLoading(false);
    }
  }, [entityType, verified, statusFilter, ratingFilter, search, page, addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAction = async (reviewId: string, action: 'approve' | 'reject' | 'hide' | 'flag' | 'spam') => {
    try {
      await adminService.moderateReview(reviewId, action);
      addToast({ type: 'success', title: `Review marked as ${action}` });
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Moderation failed' });
    }
  };

  const handleDelete = async (reviewId: string) => {
    try {
      await adminService.deleteReview(reviewId);
      addToast({ type: 'success', title: 'Review deleted permanently' });
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Delete failed' });
    }
  };

  const handleSendReply = async () => {
    if (!replyModal.review || !replyText.trim()) return;
    setSubmitting(true);
    try {
      await adminService.replyToReview(replyModal.review.id, replyText.trim());
      addToast({ type: 'success', title: 'Reply posted to review' });
      setReplyModal({ open: false, review: null });
      setReplyText('');
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Reply failed' });
    } finally {
      setSubmitting(false);
    }
  };

  const vibe = analytics?.vibe_analyzer;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Reviews & Vibe Moderation</h2>
          <p className="text-xs text-slate-400">
            Multi-entity review moderation (Flight, Hotel, Tour, Guide, Vehicle, Agency, Destination) with VibeAnalyzerService
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={loadData}>
          <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Refresh
        </Button>
      </div>

      {/* Analytics Overview */}
      {analytics && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">1-5 Star Distribution</span>
              <span className="text-sm font-bold text-amber-400 flex items-center gap-1">
                <Star className="w-4 h-4 fill-amber-400" /> {analytics.average_rating} / 5 ({analytics.total_reviews})
              </span>
            </div>
            <div className="space-y-1.5">
              {(analytics.star_distribution || []).map((row: any) => (
                <div key={row.stars} className="flex items-center gap-2 text-xs">
                  <span className="w-10 text-slate-300 font-mono">{row.stars} ★</span>
                  <div className="flex-1 h-2 bg-navy-950 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-amber-400 rounded-full"
                      style={{ width: `${Math.min(100, row.percentage || 0)}%` }}
                    />
                  </div>
                  <span className="w-14 text-right text-slate-400 font-mono">
                    {row.count} ({row.percentage}%)
                  </span>
                </div>
              ))}
            </div>
            <div className="pt-2 border-t border-navy-800 flex items-center justify-between text-xs text-slate-400">
              <span>Verified Bookings</span>
              <span className="text-emerald-400 font-semibold">
                {analytics.verified_reviews} ({analytics.verified_percentage}%)
              </span>
            </div>
          </Card>

          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-emerald-400" /> VibeAnalyzerService Sentiment & Spam
              </span>
              <Badge variant={vibe?.bot_percentage > 15 ? 'rose' : 'emerald'} size="sm">
                {vibe?.overall_sentiment || 'Balanced'}
              </Badge>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                <p className="text-slate-400">Avg Sentiment Score</p>
                <p className="text-lg font-bold text-emerald-400">{vibe?.average_sentiment_score ?? 50} / 100</p>
              </div>
              <div className="p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                <p className="text-slate-400">Avg Spam Score</p>
                <p className="text-lg font-bold text-rose-400">
                  {((vibe?.average_spam_score ?? 0) * 100).toFixed(1)}%
                </p>
              </div>
              <div className="p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                <p className="text-slate-400">Authentic Reviews</p>
                <p className="text-base font-bold text-slate-100">{vibe?.authentic_reviews_count ?? 0}</p>
              </div>
              <div className="p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                <p className="text-slate-400">Flagged Spam / Bot</p>
                <p className="text-base font-bold text-amber-400">
                  {vibe?.flagged_spam_count ?? 0} ({vibe?.bot_percentage ?? 0}%)
                </p>
              </div>
            </div>
          </Card>

          <Card className="p-4 space-y-2.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              5-Dimension Vibe & Top Tags
            </span>
            <div className="space-y-1.5">
              {Object.entries(vibe?.dimensions || {}).map(([dimName, dimVal]: [string, any]) => (
                <div key={dimName} className="flex items-center justify-between text-xs">
                  <span className="text-slate-300 truncate max-w-[160px]">{dimName}</span>
                  <div className="flex items-center gap-2">
                    <div className="w-24 h-1.5 bg-navy-950 rounded-full overflow-hidden">
                      <div className="h-full bg-emerald-400" style={{ width: `${Math.min(100, dimVal.score || 0)}%` }} />
                    </div>
                    <span className="font-mono text-slate-400 w-9 text-right">{dimVal.score}</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-1.5 pt-2 border-t border-navy-800">
              {(vibe?.top_vibe_tags || []).slice(0, 6).map((t: any) => (
                <Badge key={t.id} variant={t.sentiment === 'negative' ? 'rose' : 'blue'} size="sm">
                  {t.tag}
                </Badge>
              ))}
            </div>
          </Card>
        </div>
      )}

      {/* Filters */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap gap-1.5">
          {ENTITY_TYPES.map((et) => (
            <button
              key={et.id}
              onClick={() => {
                setEntityType(et.id);
                setPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                entityType === et.id
                  ? 'bg-emerald-600 text-white'
                  : 'bg-navy-950 text-slate-400 hover:text-slate-200 border border-navy-800'
              }`}
            >
              {et.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search review text, entity, author..."
              className="w-full pl-9 pr-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
            />
          </div>

          <select
            value={verified}
            onChange={(e) => {
              setVerified(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          >
            <option value="all">Verified: All</option>
            <option value="true">Verified Bookings Only</option>
            <option value="false">Unverified Only</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          >
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                Status: {s.toUpperCase()}
              </option>
            ))}
          </select>

          <select
            value={ratingFilter}
            onChange={(e) => {
              setRatingFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          >
            <option value="all">Rating: All Stars</option>
            {[5, 4, 3, 2, 1].map((r) => (
              <option key={r} value={String(r)}>
                {r} Stars Only
              </option>
            ))}
          </select>
        </div>
      </Card>

      {/* Review List */}
      <div className="space-y-3">
        {loading ? (
          <Card className="p-8 text-center text-xs text-slate-400">Loading reviews...</Card>
        ) : reviewsData.items.length === 0 ? (
          <Card className="p-8 text-center text-xs text-slate-400">No reviews matched your filters.</Card>
        ) : (
          reviewsData.items.map((r) => (
            <Card key={r.id} className="p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="blue" size="sm">
                      {String(r.entity_type).toUpperCase()}
                    </Badge>
                    <span className="text-sm font-bold text-slate-100">{r.entity_name}</span>
                    {r.is_verified_booking && (
                      <Badge variant="emerald" size="sm">
                        <ShieldCheck className="w-3 h-3 mr-1 inline" /> Verified Booking
                      </Badge>
                    )}
                    <Badge variant={statusVariant(r.status)} size="sm">
                      {String(r.status).toUpperCase()}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-400">
                    By <span className="text-slate-200 font-medium">{r.user_name}</span> •{' '}
                    {r.created_at ? new Date(r.created_at).toLocaleString() : 'N/A'}
                  </p>
                </div>

                <div className="flex items-center gap-3 text-xs">
                  <div className="flex items-center gap-0.5 text-amber-400 font-bold">
                    <Star className="w-3.5 h-3.5 fill-amber-400" /> {r.rating}/5
                  </div>
                  <span className="px-2 py-0.5 rounded bg-navy-950 border border-navy-800 text-slate-300 font-mono">
                    Sentiment: {r.sentiment_score} ({r.sentiment_label})
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded border font-mono ${
                      r.is_spam
                        ? 'bg-rose-500/10 border-rose-500/40 text-rose-300'
                        : 'bg-navy-950 border-navy-800 text-slate-400'
                    }`}
                  >
                    Spam: {(Number(r.spam_score || 0) * 100).toFixed(0)}%
                  </span>
                </div>
              </div>

              {r.title && <p className="text-xs font-semibold text-slate-200">{r.title}</p>}
              <p className="text-xs text-slate-300 leading-relaxed">{r.content}</p>

              {r.admin_reply && (
                <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200">
                  <span className="font-bold">Admin Reply:</span> {r.admin_reply}
                </div>
              )}

              {canModerate && (
                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-navy-800">
                  <Button size="sm" variant="primary" onClick={() => handleAction(r.id, 'approve')}>
                    <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Approve
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => handleAction(r.id, 'reject')}>
                    <XCircle className="w-3.5 h-3.5 mr-1" /> Reject
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => handleAction(r.id, 'hide')}>
                    <EyeOff className="w-3.5 h-3.5 mr-1" /> Hide
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => handleAction(r.id, 'flag')}>
                    <Flag className="w-3.5 h-3.5 mr-1" /> Flag
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => handleAction(r.id, 'spam')}>
                    <AlertOctagon className="w-3.5 h-3.5 mr-1" /> Spam
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setReplyText(r.admin_reply || '');
                      setReplyModal({ open: true, review: r });
                    }}
                  >
                    <MessageSquareReply className="w-3.5 h-3.5 mr-1" /> Reply
                  </Button>
                  <Button size="sm" variant="danger" onClick={() => handleDelete(r.id)}>
                    <Trash2 className="w-3.5 h-3.5 mr-1" /> Delete
                  </Button>
                </div>
              )}
            </Card>
          ))
        )}
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          Page {page} of {reviewsData.total_pages} ({reviewsData.total} total)
        </span>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={page >= reviewsData.total_pages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      </div>

      <Modal
        isOpen={replyModal.open}
        onClose={() => setReplyModal({ open: false, review: null })}
        title="Reply to Customer Review"
      >
        <div className="space-y-4">
          <textarea
            value={replyText}
            onChange={(e) => setReplyText(e.target.value)}
            rows={4}
            placeholder="Write an official response on behalf of Shopno Jatra..."
            className="w-full p-3 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setReplyModal({ open: false, review: null })}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" disabled={submitting} onClick={handleSendReply}>
              {submitting ? 'Sending...' : 'Post Reply'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
