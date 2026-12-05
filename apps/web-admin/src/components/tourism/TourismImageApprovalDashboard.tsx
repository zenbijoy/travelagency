import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  CloudUpload,
  Download,
  ExternalLink,
  Filter,
  Image as ImageIcon,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { API_BASE_URL, getStoredAdminToken } from '@/lib/authClient';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { Input } from '@/components/ui/Input';
import { Modal } from '@/components/ui/Modal';
import { Select } from '@/components/ui/Select';

interface ResearchDestination {
  destination_id: string;
  name: string;
  bengali_name?: string | null;
  division: string;
  primary_scene: string;
  total_images: number;
  legal_images: number;
  approved_images: number;
  pending_images: number;
}

interface ResearchImage {
  image_id: string;
  destination_id: string;
  title: string;
  image_url: string;
  thumbnail_url?: string | null;
  source_platform: string;
  original_source_page: string;
  photographer: string;
  attribution: string;
  license: string;
  commercial_use_allowed: boolean;
  modification_allowed: boolean;
  image_width: number;
  image_height: number;
  image_format: string;
  retrieval_date: string;
  scene_category: string;
  scene_tags: string[];
  resolution_tier: string;
  resolution_passed: boolean;
  license_verified: boolean;
  legally_downloadable: boolean;
  license_url?: string | null;
  legal_notes?: string | null;
  is_duplicate: boolean;
  duplicate_of_image_id?: string | null;
  approval_status: string;
  reviewed_by?: string | null;
  rejection_reason?: string | null;
  r2_key?: string | null;
  r2_url?: string | null;
  r2_thumbnail_url?: string | null;
  r2_uploaded: boolean;
}

interface StatsSummary {
  total_destinations: number;
  total_images: number;
  legal_permitted: number;
  license_rejected: number;
  duplicates_detected: number;
  resolution_passed: number;
  downloaded_count: number;
  r2_uploaded_count: number;
  r2_configured: boolean;
  r2_bucket: string;
}

const SCENE_OPTIONS = [
  'landscape',
  'architecture',
  'beach',
  'mountain',
  'forest',
  'river',
  'heritage',
] as const;

export const TourismImageApprovalDashboard: React.FC = () => {
  const { addToast } = useToast();

  const [destinations, setDestinations] = useState<ResearchDestination[]>([]);
  const [stats, setStats] = useState<StatsSummary | null>(null);
  const [images, setImages] = useState<ResearchImage[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [activeImage, setActiveImage] = useState<ResearchImage | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);

  // Filters
  const [destinationFilter, setDestinationFilter] = useState('');
  const [sceneFilter, setSceneFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [commercialOnly, setCommercialOnly] = useState(false);
  const [hideDuplicates, setHideDuplicates] = useState(true);

  // Pipeline modal
  const [pipelineOpen, setPipelineOpen] = useState(false);
  const [pipelineDest, setPipelineDest] = useState('coxs-bazar,sajek-valley,sundarbans,ratargul,saint-martin');
  const [pipelineLimit, setPipelineLimit] = useState(6);

  const authHeaders = useCallback((): Record<string, string> => {
    const token = getStoredAdminToken();
    return token ? { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } : { 'Content-Type': 'application/json' };
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: '1', page_size: '48' });
      if (destinationFilter) params.set('destination_id', destinationFilter);
      if (sceneFilter) params.set('scene_category', sceneFilter);
      if (statusFilter) params.set('approval_status', statusFilter);
      if (sourceFilter) params.set('source_platform', sourceFilter);
      if (searchQuery.trim()) params.set('q', searchQuery.trim());
      if (commercialOnly) params.set('commercial_only', 'true');
      if (hideDuplicates) params.set('hide_duplicates', 'true');

      const [destRes, statsRes, imgRes] = await Promise.all([
        fetch(`${API_BASE_URL}/api/v1/tourism-images/destinations`),
        fetch(`${API_BASE_URL}/api/v1/tourism-images/stats`),
        fetch(`${API_BASE_URL}/api/v1/tourism-images/images?${params.toString()}`),
      ]);

      if (destRes.ok) {
        const dJson = await destRes.json();
        setDestinations(dJson.data || []);
      }
      if (statsRes.ok) {
        const sJson = await statsRes.json();
        setStats(sJson.data || null);
      }
      if (imgRes.ok) {
        const iJson = await imgRes.json();
        const items: ResearchImage[] = iJson.data?.items || [];
        setImages(items);
        setTotal(iJson.data?.total || 0);
        if (items.length > 0 && !activeImage) {
          setActiveImage(items[0]);
        }
      }
    } catch {
      addToast({ type: 'error', title: 'Failed to load Tourism Image Intelligence data' });
    } finally {
      setLoading(false);
    }
  }, [
    destinationFilter,
    sceneFilter,
    statusFilter,
    sourceFilter,
    searchQuery,
    commercialOnly,
    hideDuplicates,
    addToast,
  ]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleReview = async (imageId: string, decision: 'approved' | 'rejected', reason?: string) => {
    setBusyAction(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/api/v1/tourism-images/images/${encodeURIComponent(imageId)}/review`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({ decision, reason }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        throw new Error(json.detail || 'Review failed');
      }
      addToast({ type: 'success', title: `Image ${decision}`, message: imageId });
      if (activeImage?.image_id === imageId) {
        setActiveImage(json.data);
      }
      await loadData();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Review action blocked',
        message: err instanceof Error ? err.message : 'Unable to review image',
      });
    } finally {
      setBusyAction(false);
    }
  };

  const handleBulkApprove = async () => {
    if (selectedIds.size === 0) return;
    setBusyAction(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/api/v1/tourism-images/images/bulk-review`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({ image_ids: Array.from(selectedIds), decision: 'approved' }),
      });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.detail || 'Bulk review failed');
      addToast({
        type: 'success',
        title: 'Bulk review complete',
        message: `${json.data?.updated || 0} approved, ${json.data?.skipped || 0} skipped`,
      });
      setSelectedIds(new Set());
      await loadData();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Bulk review failed',
        message: err instanceof Error ? err.message : 'Unable to bulk approve',
      });
    } finally {
      setBusyAction(false);
    }
  };

  const handleRunPipeline = async () => {
    setBusyAction(true);
    try {
      const destList = pipelineDest
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const resp = await fetch(`${API_BASE_URL}/api/v1/tourism-images/pipeline/run`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({
          destination_ids: destList.length > 0 ? destList : null,
          per_source_limit: pipelineLimit,
          download_permitted_assets: true,
        }),
      });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.detail || 'Pipeline execution failed');
      addToast({
        type: 'success',
        title: 'Discovery pipeline completed',
        message: `${json.data?.totals?.discovered || 0} discovered, ${json.data?.totals?.legal_permitted || 0} legal`,
      });
      setPipelineOpen(false);
      await loadData();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Pipeline run failed',
        message: err instanceof Error ? err.message : 'Check backend status & admin auth',
      });
    } finally {
      setBusyAction(false);
    }
  };

  const handleSyncR2 = async () => {
    setBusyAction(true);
    try {
      const resp = await fetch(`${API_BASE_URL}/api/v1/tourism-images/r2/sync`, {
        method: 'POST',
        headers: authHeaders(),
      });
      const json = await resp.json();
      if (!resp.ok) throw new Error(json.detail || 'R2 sync failed');
      addToast({
        type: json.data?.r2_configured ? 'success' : 'info',
        title: json.data?.r2_configured ? 'Cloudflare R2 Synced' : 'R2 Credentials Not Configured',
        message: json.data?.message || `${json.data?.uploaded_assets || 0} assets synced to R2`,
      });
      await loadData();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'R2 sync failed',
        message: err instanceof Error ? err.message : 'Unable to sync R2',
      });
    } finally {
      setBusyAction(false);
    }
  };

  const previewUrlFor = (img: ResearchImage) => {
    if (img.r2_thumbnail_url) return img.r2_thumbnail_url;
    if (img.legally_downloadable && img.commercial_use_allowed) {
      return `${API_BASE_URL}/api/v1/tourism-images/images/${encodeURIComponent(img.image_id)}/preview`;
    }
    return img.thumbnail_url || img.image_url;
  };

  const exportUrl = (fmt: 'json' | 'csv') => {
    const params = new URLSearchParams();
    if (destinationFilter) params.set('destination_id', destinationFilter);
    if (sceneFilter) params.set('scene_category', sceneFilter);
    if (statusFilter) params.set('approval_status', statusFilter);
    return `${API_BASE_URL}/api/v1/tourism-images/export/${fmt}?${params.toString()}`;
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-emerald-400" />
            Bangladesh Tourism Image Intelligence &amp; Approval Dashboard
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Isolated research image database with automated license verification, perceptual deduplication, and Cloudflare R2 storage.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={exportUrl('json')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-navy-900 border border-navy-700 text-slate-200 hover:bg-navy-800"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON
          </a>
          <a
            href={exportUrl('csv')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-navy-900 border border-navy-700 text-slate-200 hover:bg-navy-800"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </a>
          <Button variant="secondary" size="sm" onClick={handleSyncR2} disabled={busyAction}>
            <CloudUpload className="w-3.5 h-3.5 mr-1.5" /> Sync to R2
          </Button>
          <Button size="sm" onClick={() => setPipelineOpen(true)} disabled={busyAction}>
            <Play className="w-3.5 h-3.5 mr-1.5" /> Run Discovery
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Card className="p-3.5">
            <p className="text-[11px] text-slate-400 uppercase font-semibold">Total Discovered</p>
            <p className="text-xl font-bold text-slate-100 mt-1">{stats.total_images}</p>
            <p className="text-[11px] text-slate-400">{stats.total_destinations} destinations</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-[11px] text-slate-400 uppercase font-semibold">Legally Permitted</p>
            <p className="text-xl font-bold text-emerald-400 mt-1">{stats.legal_permitted}</p>
            <p className="text-[11px] text-slate-400">{stats.license_rejected} blocked</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-[11px] text-slate-400 uppercase font-semibold">Duplicates Caught</p>
            <p className="text-xl font-bold text-amber-400 mt-1">{stats.duplicates_detected}</p>
            <p className="text-[11px] text-slate-400">URL + SHA-256 + dHash</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-[11px] text-slate-400 uppercase font-semibold">High/Med Resolution</p>
            <p className="text-xl font-bold text-sky-400 mt-1">{stats.resolution_passed}</p>
            <p className="text-[11px] text-slate-400">{stats.downloaded_count} downloaded</p>
          </Card>
          <Card className="p-3.5">
            <p className="text-[11px] text-slate-400 uppercase font-semibold">Cloudflare R2</p>
            <p className="text-xl font-bold text-purple-400 mt-1">{stats.r2_uploaded_count}</p>
            <p className="text-[11px] text-slate-400">
              {stats.r2_configured ? `Bucket: ${stats.r2_bucket}` : 'Staged locally (R2 keys unset)'}
            </p>
          </Card>
        </div>
      )}

      {/* Search & Filter Toolbar */}
      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-6 gap-3 items-center">
          <div className="md:col-span-2">
            <Input
              icon={<Search className="w-4 h-4" />}
              placeholder="Search title, photographer, license..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
          <Select value={destinationFilter} onChange={(e) => setDestinationFilter(e.target.value)}>
            <option value="">All Destinations ({destinations.length})</option>
            {destinations.map((d) => (
              <option key={d.destination_id} value={d.destination_id}>
                {d.name} ({d.legal_images})
              </option>
            ))}
          </Select>
          <Select value={sceneFilter} onChange={(e) => setSceneFilter(e.target.value)}>
            <option value="">All Scene Types</option>
            {SCENE_OPTIONS.map((sc) => (
              <option key={sc} value={sc}>
                {sc.charAt(0).toUpperCase() + sc.slice(1)}
              </option>
            ))}
          </Select>
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Approval States</option>
            <option value="pending">Pending Review</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="needs_attribution_check">Needs Attribution Check</option>
          </Select>
          <Select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
            <option value="">All Sources</option>
            <option value="wikimedia_commons">Wikimedia Commons</option>
            <option value="openverse">Openverse</option>
            <option value="pexels">Pexels</option>
            <option value="pixabay">Pixabay</option>
            <option value="unsplash">Unsplash</option>
            <option value="flickr">Flickr</option>
            <option value="official_tourism">Official Tourism</option>
          </Select>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 mt-3 pt-3 border-t border-navy-800">
          <div className="flex items-center gap-4 text-xs text-slate-300">
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={commercialOnly}
                onChange={(e) => setCommercialOnly(e.target.checked)}
                className="rounded border-navy-700 bg-navy-950 text-emerald-500"
              />
              Commercial-use permitted only
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={hideDuplicates}
                onChange={(e) => setHideDuplicates(e.target.checked)}
                className="rounded border-navy-700 bg-navy-950 text-emerald-500"
              />
              Hide duplicates
            </label>
            <span className="text-slate-400 flex items-center gap-1">
              <Filter className="w-3.5 h-3.5" /> {total} matching
            </span>
          </div>
          <div className="flex items-center gap-2">
            {selectedIds.size > 0 && (
              <Button size="sm" onClick={handleBulkApprove} disabled={busyAction}>
                <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Approve Selected ({selectedIds.size})
              </Button>
            )}
            <Button variant="ghost" size="sm" onClick={loadData} disabled={loading}>
              <RefreshCw className={`w-3.5 h-3.5 mr-1 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </Button>
          </div>
        </div>
      </Card>

      {/* Main Grid + Inspector */}
      {images.length === 0 && !loading ? (
        <EmptyState
          icon={ImageIcon}
          title="No tourism images match current filters"
          description="Run the discovery pipeline or relax your destination/scene filters."
          actionText="Run Discovery Pipeline"
          onAction={() => setPipelineOpen(true)}
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <div className="xl:col-span-2 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {images.map((img) => {
              const isSelected = selectedIds.has(img.image_id);
              const isActive = activeImage?.image_id === img.image_id;
              return (
                <Card
                  key={img.image_id}
                  className={`overflow-hidden cursor-pointer transition-all ${
                    isActive ? 'ring-2 ring-emerald-500 border-emerald-500/60' : 'hover:border-navy-600'
                  }`}
                  onClick={() => setActiveImage(img)}
                >
                  <div className="relative h-40 bg-navy-950 overflow-hidden">
                    <img
                      src={previewUrlFor(img)}
                      alt={img.title}
                      className="w-full h-full object-cover"
                      loading="lazy"
                    />
                    <div className="absolute top-2 left-2 flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => {
                          const next = new Set(selectedIds);
                          if (e.target.checked) next.add(img.image_id);
                          else next.delete(img.image_id);
                          setSelectedIds(next);
                        }}
                        className="rounded border-slate-500 bg-navy-900/90 text-emerald-500"
                      />
                      <Badge
                        variant={
                          img.approval_status === 'approved'
                            ? 'emerald'
                            : img.approval_status === 'rejected'
                              ? 'rose'
                              : 'amber'
                        }
                        size="sm"
                      >
                        {img.approval_status}
                      </Badge>
                    </div>
                    <div className="absolute bottom-2 right-2">
                      <Badge variant="slate" size="sm">
                        {img.image_width}x{img.image_height}
                      </Badge>
                    </div>
                  </div>
                  <div className="p-3 space-y-1.5">
                    <p className="text-xs font-semibold text-slate-100 truncate">{img.title}</p>
                    <div className="flex items-center justify-between text-[11px] text-slate-400">
                      <span>{img.destination_id}</span>
                      <span className="capitalize">{img.scene_category}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1 pt-1">
                      <Badge variant={img.commercial_use_allowed ? 'emerald' : 'rose'} size="sm">
                        {img.license}
                      </Badge>
                      {img.r2_uploaded && (
                        <Badge variant="purple" size="sm">
                          R2
                        </Badge>
                      )}
                      {img.is_duplicate && (
                        <Badge variant="amber" size="sm">
                          DUP
                        </Badge>
                      )}
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          {/* Compliance & Attribution Inspector */}
          <div>
            {activeImage ? (
              <Card className="p-4 space-y-4 sticky top-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-100">{activeImage.title}</h3>
                    <p className="text-xs text-slate-400 font-mono mt-0.5">{activeImage.image_id}</p>
                  </div>
                  <Badge
                    variant={
                      activeImage.approval_status === 'approved'
                        ? 'emerald'
                        : activeImage.approval_status === 'rejected'
                          ? 'rose'
                          : 'amber'
                    }
                  >
                    {activeImage.approval_status}
                  </Badge>
                </div>

                <div className="rounded-lg overflow-hidden bg-navy-950 border border-navy-800 h-48">
                  <img
                    src={previewUrlFor(activeImage)}
                    alt={activeImage.title}
                    className="w-full h-full object-contain"
                  />
                </div>

                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between py-1 border-b border-navy-800">
                    <span className="text-slate-400">License &amp; Commercial Use</span>
                    <span className="flex items-center gap-1 font-medium text-slate-200">
                      {activeImage.commercial_use_allowed ? (
                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                      ) : (
                        <ShieldAlert className="w-3.5 h-3.5 text-rose-400" />
                      )}
                      {activeImage.license}
                    </span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-navy-800">
                    <span className="text-slate-400">Modification Allowed</span>
                    <span className="text-slate-200">{activeImage.modification_allowed ? 'Yes' : 'No (Unmodified only)'}</span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-navy-800">
                    <span className="text-slate-400">Resolution &amp; Format</span>
                    <span className="text-slate-200">
                      {activeImage.image_width}×{activeImage.image_height} ({activeImage.image_format}, {activeImage.resolution_tier})
                    </span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-navy-800">
                    <span className="text-slate-400">Source Platform</span>
                    <span className="text-slate-200">{activeImage.source_platform}</span>
                  </div>
                  <div className="flex items-center justify-between py-1 border-b border-navy-800">
                    <span className="text-slate-400">Photographer</span>
                    <span className="text-slate-200 truncate max-w-[180px]">{activeImage.photographer}</span>
                  </div>
                  <div className="py-1 border-b border-navy-800">
                    <span className="text-slate-400 block mb-1">Attribution Credit</span>
                    <p className="text-[11px] text-slate-300 bg-navy-950 p-2 rounded border border-navy-800 break-words">
                      {activeImage.attribution}
                    </p>
                  </div>
                  <div className="py-1 border-b border-navy-800">
                    <span className="text-slate-400 block mb-1">R2 Storage Key</span>
                    <p className="text-[11px] font-mono text-slate-300 break-all">
                      {activeImage.r2_key || 'Not staged (license/quality blocked)'}
                    </p>
                  </div>
                  {activeImage.legal_notes && (
                    <p className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded p-2">
                      {activeImage.legal_notes}
                    </p>
                  )}
                </div>

                <div className="flex items-center justify-between gap-2 pt-2">
                  <a
                    href={activeImage.original_source_page}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-sky-400 hover:underline"
                  >
                    Original Source <ExternalLink className="w-3 h-3" />
                  </a>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={busyAction}
                      onClick={() => handleReview(activeImage.image_id, 'rejected', 'Rejected via approval dashboard')}
                    >
                      <XCircle className="w-3.5 h-3.5 mr-1" /> Reject
                    </Button>
                    <Button
                      size="sm"
                      disabled={busyAction || !activeImage.legally_downloadable || activeImage.is_duplicate}
                      onClick={() => handleReview(activeImage.image_id, 'approved')}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Approve
                    </Button>
                  </div>
                </div>
              </Card>
            ) : (
              <Card className="p-6 text-center text-xs text-slate-400">
                Select an image card to inspect license verification, hashes, attribution, and R2 status.
              </Card>
            )}
          </div>
        </div>
      )}

      {/* Pipeline Modal */}
      <Modal
        isOpen={pipelineOpen}
        onClose={() => setPipelineOpen(false)}
        title="Run Bangladesh Tourism Image Discovery Pipeline"
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Destination IDs (comma-separated, leave blank for all 24 verified destinations)
            </label>
            <Input
              value={pipelineDest}
              onChange={(e) => setPipelineDest(e.target.value)}
              placeholder="coxs-bazar,sajek-valley,sundarbans,ratargul,saint-martin"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Max Images Per Source Per Destination
            </label>
            <Input
              type="number"
              min={1}
              max={25}
              value={pipelineLimit}
              onChange={(e) => setPipelineLimit(Number(e.target.value) || 6)}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" onClick={() => setPipelineOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleRunPipeline} disabled={busyAction}>
              {busyAction ? 'Running...' : 'Start Discovery'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
