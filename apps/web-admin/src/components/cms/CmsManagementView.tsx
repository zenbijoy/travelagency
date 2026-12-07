import React, { useCallback, useEffect, useState } from 'react';
import {
  FileText,
  Globe,
  Layers,
  BookOpen,
  Languages,
  Plus,
  RefreshCw,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { StatCard } from '@/components/ui/StatCard';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Modal } from '@/components/ui/Modal';

export const CmsManagementView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('destinations.manage');

  const [tab, setTab] = useState<'sections' | 'pages' | 'blogs' | 'destinations' | 'translations'>('sections');
  const [loading, setLoading] = useState(true);
  const [sections, setSections] = useState<any[]>([]);
  const [pages, setPages] = useState<any[]>([]);
  const [blogs, setBlogs] = useState<any[]>([]);
  const [destinations, setDestinations] = useState<any[]>([]);
  const [translations, setTranslations] = useState<any[]>([]);

  const [sectionOpen, setSectionOpen] = useState(false);
  const [sectionForm, setSectionForm] = useState({ section_key: '', title: '', title_bn: '', sort_order: '0', is_visible: true });

  const [pageOpen, setPageOpen] = useState(false);
  const [pageForm, setPageForm] = useState({ slug: '', title: '', seo_title: '', seo_description: '', body_markdown: '', status: 'published' });

  const [blogOpen, setBlogOpen] = useState(false);
  const [blogForm, setBlogForm] = useState({ slug: '', title: '', category: 'travel_guide', excerpt: '', content: '' });

  const [transOpen, setTransOpen] = useState(false);
  const [transForm, setTransForm] = useState({ locale: 'bn', namespace: 'common', key: '', value: '' });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [sec, pg, bl, ds, tr] = await Promise.all([
        adminService.listCmsSections(),
        adminService.listCmsPages(),
        adminService.listCmsBlogs(),
        adminService.listCmsDestinations(),
        adminService.listCmsTranslations(),
      ]);
      setSections(sec);
      setPages(pg);
      setBlogs(bl);
      setDestinations(ds);
      setTranslations(tr);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load CMS content' });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Website CMS, SEO, Blogs & EN/BN Localization</h2>
          <p className="text-sm text-slate-400">
            Configure homepage layout blocks, SEO-indexed static pages, travel stories, destinations, and bilingual copy.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canManage && (
            <>
              <Button size="sm" variant="outline" onClick={() => setSectionOpen(true)}><Plus className="w-4 h-4 mr-1" /> Section</Button>
              <Button size="sm" variant="outline" onClick={() => setPageOpen(true)}><Plus className="w-4 h-4 mr-1" /> Page</Button>
              <Button size="sm" variant="outline" onClick={() => setBlogOpen(true)}><Plus className="w-4 h-4 mr-1" /> Blog</Button>
              <Button size="sm" onClick={() => setTransOpen(true)}><Plus className="w-4 h-4 mr-1" /> Translation</Button>
            </>
          )}
          <Button size="sm" variant="outline" onClick={loadAll}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard title="Homepage Sections" value={sections.length} icon={<Layers className="w-5 h-5" />} highlightColor="blue" />
        <StatCard title="Static Pages & SEO" value={pages.length} icon={<FileText className="w-5 h-5" />} highlightColor="emerald" />
        <StatCard title="Blog Articles" value={blogs.length} icon={<BookOpen className="w-5 h-5" />} highlightColor="purple" />
        <StatCard title="Destinations / Strings" value={`${destinations.length} / ${translations.length}`} icon={<Globe className="w-5 h-5" />} highlightColor="amber" />
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: 'sections', label: 'Homepage Sections' },
          { id: 'pages', label: 'Pages & SEO' },
          { id: 'blogs', label: 'Blog Articles' },
          { id: 'destinations', label: 'Destinations Catalog' },
          { id: 'translations', label: 'EN/BN Translations' },
        ].map((item) => (
          <Button key={item.id} size="sm" variant={tab === item.id ? 'primary' : 'outline'} onClick={() => setTab(item.id as any)}>
            {item.label}
          </Button>
        ))}
      </div>

      {tab === 'sections' && (
        <Card className="space-y-2">
          {sections.length === 0 ? (
            <p className="text-sm text-slate-400">No homepage sections configured yet.</p>
          ) : (
            sections.map((s) => (
              <div key={s.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <span className="font-mono text-xs text-blue-400 mr-2">#{s.sort_order} [{s.section_key}]</span>
                  <span className="font-semibold text-slate-100">{s.title}</span>
                  {s.title_bn && <span className="text-xs text-slate-400 ml-2">({s.title_bn})</span>}
                </div>
                <Badge variant={s.is_visible ? 'emerald' : 'slate'} size="sm">
                  {s.is_visible ? 'Visible' : 'Hidden'}
                </Badge>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'pages' && (
        <Card className="space-y-2">
          {pages.length === 0 ? (
            <p className="text-sm text-slate-400">No CMS static pages created yet.</p>
          ) : (
            pages.map((p) => (
              <div key={p.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-slate-100">{p.title} <span className="font-mono text-xs text-emerald-400">/{p.slug}</span></div>
                  <div className="text-xs text-slate-400">SEO: {p.seo_title || '—'} • v{p.version}</div>
                </div>
                <Badge variant={p.status === 'published' ? 'emerald' : 'amber'} size="sm">{p.status}</Badge>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'blogs' && (
        <Card className="space-y-2">
          {blogs.length === 0 ? (
            <p className="text-sm text-slate-400">No blog stories published yet.</p>
          ) : (
            blogs.map((b) => (
              <div key={b.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-slate-100">{b.title}</div>
                  <div className="text-xs text-slate-400">/{b.slug} • {b.category} • {b.author_name}</div>
                </div>
                <Badge variant={b.status === 'published' ? 'emerald' : 'slate'} size="sm">{b.status}</Badge>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'destinations' && (
        <Card className="space-y-2">
          {destinations.length === 0 ? (
            <p className="text-sm text-slate-400">No public destinations seeded yet.</p>
          ) : (
            destinations.map((d) => (
              <div key={d.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-slate-100">{d.name} {d.bengali_name ? `(${d.bengali_name})` : ''}</div>
                  <div className="text-xs text-slate-400">{d.division}, {d.country} • {d.category}</div>
                </div>
                <div className="flex gap-1.5">
                  {d.is_featured && <Badge variant="purple" size="sm">Featured</Badge>}
                  <Badge variant={d.is_active ? 'emerald' : 'rose'} size="sm">{d.is_active ? 'Active' : 'Inactive'}</Badge>
                </div>
              </div>
            ))
          )}
        </Card>
      )}

      {tab === 'translations' && (
        <Card className="space-y-2">
          {translations.length === 0 ? (
            <p className="text-sm text-slate-400">No localization overrides configured yet.</p>
          ) : (
            translations.map((t) => (
              <div key={t.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <span className="font-mono text-xs text-amber-400 mr-2">[{t.locale}:{t.namespace}] {t.key}</span>
                  <span className="text-slate-100">{t.value}</span>
                </div>
                <Languages className="w-4 h-4 text-slate-400" />
              </div>
            ))
          )}
        </Card>
      )}

      <Modal isOpen={sectionOpen} onClose={() => setSectionOpen(false)} title="Save Homepage Section">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await adminService.upsertCmsSection({ ...sectionForm, sort_order: Number(sectionForm.sort_order) });
            addToast({ type: 'success', title: 'Homepage section saved' });
            setSectionOpen(false);
            await loadAll();
          }}
          className="space-y-3 text-sm"
        >
          <Input required value={sectionForm.section_key} onChange={(e) => setSectionForm({ ...sectionForm, section_key: e.target.value })} placeholder="Key (e.g. hero_destinations)" />
          <Input required value={sectionForm.title} onChange={(e) => setSectionForm({ ...sectionForm, title: e.target.value })} placeholder="Section Title (EN)" />
          <Input value={sectionForm.title_bn} onChange={(e) => setSectionForm({ ...sectionForm, title_bn: e.target.value })} placeholder="Title (BN)" />
          <Input type="number" value={sectionForm.sort_order} onChange={(e) => setSectionForm({ ...sectionForm, sort_order: e.target.value })} placeholder="Order" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setSectionOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Save Section</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={pageOpen} onClose={() => setPageOpen(false)} title="Create CMS Page & SEO">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await adminService.createCmsPage(pageForm);
            addToast({ type: 'success', title: 'CMS page created' });
            setPageOpen(false);
            await loadAll();
          }}
          className="space-y-3 text-sm"
        >
          <Input required value={pageForm.slug} onChange={(e) => setPageForm({ ...pageForm, slug: e.target.value })} placeholder="Slug (e.g. privacy-policy)" />
          <Input required value={pageForm.title} onChange={(e) => setPageForm({ ...pageForm, title: e.target.value })} placeholder="Page Title" />
          <Input value={pageForm.seo_title} onChange={(e) => setPageForm({ ...pageForm, seo_title: e.target.value })} placeholder="SEO Meta Title" />
          <textarea rows={3} value={pageForm.body_markdown} onChange={(e) => setPageForm({ ...pageForm, body_markdown: e.target.value })} placeholder="Markdown content..." className="w-full bg-navy-950 border border-navy-800 rounded-lg p-2.5 text-slate-200" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setPageOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Create Page</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={blogOpen} onClose={() => setBlogOpen(false)} title="Publish Blog Article">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await adminService.createCmsBlog(blogForm);
            addToast({ type: 'success', title: 'Blog article created' });
            setBlogOpen(false);
            await loadAll();
          }}
          className="space-y-3 text-sm"
        >
          <Input required value={blogForm.slug} onChange={(e) => setBlogForm({ ...blogForm, slug: e.target.value })} placeholder="Slug (e.g. sajek-winter-guide)" />
          <Input required value={blogForm.title} onChange={(e) => setBlogForm({ ...blogForm, title: e.target.value })} placeholder="Article Title" />
          <Input value={blogForm.excerpt} onChange={(e) => setBlogForm({ ...blogForm, excerpt: e.target.value })} placeholder="Short excerpt" />
          <textarea rows={3} value={blogForm.content} onChange={(e) => setBlogForm({ ...blogForm, content: e.target.value })} placeholder="Full article content..." className="w-full bg-navy-950 border border-navy-800 rounded-lg p-2.5 text-slate-200" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setBlogOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Publish Blog</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={transOpen} onClose={() => setTransOpen(false)} title="Upsert EN/BN Translation Key">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await adminService.upsertCmsTranslation(transForm);
            addToast({ type: 'success', title: 'Translation saved' });
            setTransOpen(false);
            await loadAll();
          }}
          className="space-y-3 text-sm"
        >
          <div className="grid grid-cols-2 gap-2">
            <select value={transForm.locale} onChange={(e) => setTransForm({ ...transForm, locale: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
              <option value="bn">Bangla (bn)</option>
              <option value="en">English (en)</option>
            </select>
            <Input value={transForm.namespace} onChange={(e) => setTransForm({ ...transForm, namespace: e.target.value })} placeholder="Namespace (common)" />
          </div>
          <Input required value={transForm.key} onChange={(e) => setTransForm({ ...transForm, key: e.target.value })} placeholder="Translation Key (e.g. hero.cta)" />
          <Input required value={transForm.value} onChange={(e) => setTransForm({ ...transForm, value: e.target.value })} placeholder="Localized String" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setTransOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Save Key</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
