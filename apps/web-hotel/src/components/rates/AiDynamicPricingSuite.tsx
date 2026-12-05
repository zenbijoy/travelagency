import React, { useState } from 'react';
import { 
  AiPricingRule, 
  DynamicPricingRecommendation, 
  RoomUnit, 
  RoomCategoryType 
} from '../../types/pms';
import { 
  Sparkles, 
  TrendingUp, 
  Calendar, 
  DollarSign, 
  Zap, 
  CheckCircle2, 
  Sliders, 
  PlusCircle, 
  Calculator, 
  Flame, 
  Percent, 
  Info, 
  ArrowUpRight,
  Send,
  Layers,
  Clock,
  ShieldCheck
} from 'lucide-react';

interface AiDynamicPricingSuiteProps {
  rules: AiPricingRule[];
  recommendations: DynamicPricingRecommendation[];
  rooms: RoomUnit[];
  unavailableError?: string | null;
  onToggleRule: (ruleId: string) => Promise<void> | void;
  onAddRule: (rule: Omit<AiPricingRule, 'id' | 'projectedRevenueLiftPct'>) => Promise<void> | void;
  onApplyDynamicPricing: (dates: string[]) => Promise<void> | void;
  onToast: (type: 'success' | 'error' | 'info', message: string) => void;
}

export const AiDynamicPricingSuite: React.FC<AiDynamicPricingSuiteProps> = ({
  rules,
  recommendations,
  rooms,
  unavailableError,
  onToggleRule,
  onAddRule,
  onApplyDynamicPricing,
  onToast,
}) => {
  const [selectedDates, setSelectedDates] = useState<string[]>(
    recommendations.filter(r => !r.isApplied).map(r => r.stayDate)
  );
  const [isApplying, setIsApplying] = useState(false);
  const [showAddRuleModal, setShowAddRuleModal] = useState(false);

  // New Rule Form State
  const [newRuleName, setNewRuleName] = useState('');
  const [newRuleCategory, setNewRuleCategory] = useState<AiPricingRule['ruleCategory']>('eid_holiday');
  const [newMultiplier, setNewMultiplier] = useState(1.35);
  const [newOccTrigger, setNewOccTrigger] = useState(75);
  const [newReasonBn, setNewReasonBn] = useState('');

  // Simulator State
  const [simCategory, setSimCategory] = useState<RoomCategoryType>('deluxe');
  const [simBaseRate, setSimBaseRate] = useState<number>(8500);
  const [simHolidaySurge, setSimHolidaySurge] = useState<number>(1.35);

  const selectedTotalExtraRevenue = recommendations
    .filter(r => selectedDates.includes(r.stayDate))
    .reduce((sum, r) => sum + r.projectedExtraRevenueBdt, 0);

  const totalPossibleExtraRevenue = recommendations.reduce(
    (sum, r) => sum + r.projectedExtraRevenueBdt, 0
  );

  const handleToggleSelectDate = (date: string) => {
    setSelectedDates(prev =>
      prev.includes(date) ? prev.filter(d => d !== date) : [...prev, date]
    );
  };

  const handleSelectAllDates = () => {
    if (selectedDates.length === recommendations.length) {
      setSelectedDates([]);
    } else {
      setSelectedDates(recommendations.map(r => r.stayDate));
    }
  };

  const handleApplySelected = async () => {
    if (selectedDates.length === 0) {
      onToast('error', 'অনুগ্রহ করে অন্তত একটি তারিখ নির্বাচন করুন।');
      return;
    }
    setIsApplying(true);
    try {
      await onApplyDynamicPricing(selectedDates);
      onToast(
        'success',
        `সফল হয়েছে! ${selectedDates.length} দিনের ডায়নামিক রেট কার্যকর করা হয়েছে এবং Booking.com, Airbnb ও স্বপ্নযাত্রায় পাঠানো হয়েছে!`
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to apply dynamic pricing.';
      onToast('error', msg);
    } finally {
      setIsApplying(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRuleName.trim()) return;
    try {
      await onAddRule({
        ruleName: newRuleName.trim(),
        ruleCategory: newRuleCategory,
        multiplier: newMultiplier,
        occupancyTriggerPct: newOccTrigger,
        autoApply: true,
        autoSyncChannels: true,
        isActive: true,
        aiReasoningBn: newReasonBn.trim() || 'এআই স্বয়ংক্রিয় ডিমান্ড প্রাইসিং বৃদ্ধি সক্রিয়।',
        aiReasoningEn: 'AI automated demand surge optimization rule active.',
      });
      setNewRuleName('');
      setNewReasonBn('');
      setShowAddRuleModal(false);
      onToast('success', 'নতুন এআই প্রাইসিং রুল সফলভাবে যুক্ত হয়েছে!');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to save pricing rule.';
      onToast('error', msg);
    }
  };

  const calculatedSimPrice = Math.round(simBaseRate * simHolidaySurge);
  const simVat = Math.round(calculatedSimPrice * 0.05);
  const simService = Math.round(calculatedSimPrice * 0.10);
  const simGrossTotal = calculatedSimPrice + simVat + simService;

  return (
    <div className="space-y-6">
      {unavailableError && (
        <div
          role="alert"
          className="bg-amber-950/60 border border-amber-500/40 rounded-2xl p-4 flex items-start gap-3 text-amber-200 text-xs"
        >
          <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold text-amber-300">Live Dynamic Pricing Unavailable</p>
            <p className="mt-0.5 text-amber-200/80">{unavailableError}</p>
          </div>
        </div>
      )}
      {/* Top Hero Banner: AI Revenue Lift Engine */}
      <div className="bg-gradient-to-r from-indigo-950/80 via-slate-900 to-purple-950/70 border border-indigo-500/30 rounded-2xl p-6 shadow-2xl relative overflow-hidden backdrop-blur-md">
        <div className="absolute top-0 right-0 w-96 h-96 bg-purple-500/10 rounded-full blur-3xl -z-10" />
        
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-black uppercase tracking-widest text-indigo-400 bg-indigo-500/20 px-3 py-1 rounded-full border border-indigo-500/30 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
                এআই ডায়নামিক প্রাইসিং ও রাজস্ব অপটিমাইজেশন
              </span>
            </div>
            <h2 className="text-xl md:text-2xl font-black text-white tracking-tight flex items-center gap-2.5">
              <TrendingUp className="w-7 h-7 text-indigo-400" />
              ঈদের ছুটি ও উৎসবের স্বয়ংক্রিয় রমরমা আয় বৃদ্ধি
            </h2>
            <p className="text-xs text-slate-300 max-w-2xl leading-relaxed">
              ঈদের ছুটি, পূজোর লং-উইকেন্ড বা সপ্তাহান্তের উচ্চ চাহিদায় এআই নিজে থেকেই রুমের ভাড়া কিছুটা বাড়িয়ে দেয় যাতে রিসোর্টের আয় স্বয়ংক্রিয়ভাবে বাড়ে। অতিরিক্ত রাজস্ব গণনা করে এক ক্লিকে সব চ্যানেলে কার্যকর করুন।
            </p>
          </div>

          <div className="bg-slate-900/90 border border-indigo-500/40 rounded-2xl p-4 shadow-xl shrink-0 w-full md:w-auto text-right">
            <div className="text-[11px] font-semibold text-slate-400">প্রত্যাশিত মোট অতিরিক্ত আয় (১০ দিন)</div>
            <div className="text-2xl md:text-3xl font-black text-emerald-400 tracking-tight font-mono mt-0.5">
              +৳{totalPossibleExtraRevenue.toLocaleString()}
            </div>
            <div className="text-[10px] text-slate-400 mt-1 flex items-center justify-end gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              গড় রেট বৃদ্ধি: +২৫.৫%
            </div>
          </div>
        </div>

        {/* Festival Demand Radar Highlights */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-6 pt-5 border-t border-slate-800/80">
          <div className="bg-slate-900/80 rounded-xl p-3.5 border border-amber-500/20 flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-400 flex items-center justify-center shrink-0">
              <Flame className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-white">পবিত্র ঈদুল ফিতর ছুটির সপ্তাহ</div>
              <div className="text-[11px] text-amber-400 font-semibold mt-0.5">
                +৪৫% মেগা সার্জ | অনুমিত আয়: +৳১,৩৮,০০০
              </div>
            </div>
          </div>

          <div className="bg-slate-900/80 rounded-xl p-3.5 border border-rose-500/20 flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-rose-500/10 text-rose-400 flex items-center justify-center shrink-0">
              <Calendar className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-white">শারদীয় দুর্গাপূজা লং-উইকেন্ড</div>
              <div className="text-[11px] text-rose-400 font-semibold mt-0.5">
                +৩০% পিক ডিমান্ড | অনুমিত আয়: +৳৮২,৫০০
              </div>
            </div>
          </div>

          <div className="bg-slate-900/80 rounded-xl p-3.5 border border-indigo-500/20 flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-500/10 text-indigo-400 flex items-center justify-center shrink-0">
              <Zap className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs font-bold text-white">উইকেন্ড পিক (বৃহস্পতি ও শুক্র)</div>
              <div className="text-[11px] text-indigo-400 font-semibold mt-0.5">
                +১৫% - ২০% রেট বুস্ট | প্রতি সপ্তাহে সক্রিয়
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Section: 10-Day AI Recommendations Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-4">
          <div>
            <h3 className="text-sm font-bold text-white tracking-wide flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-400" />
              আসন্ন উৎসব ও ছুটির দিনের এআই মূল্য সুপারিশ (Dynamic Yield Horizon)
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              চাহিদার ভিত্তিতে এআই প্রস্তাবিত রুম ভাড়া। চেক করে এক ক্লিকে কার্যকর করুন।
            </p>
          </div>

          <div className="flex items-center gap-3 w-full sm:w-auto justify-between sm:justify-end">
            <button
              onClick={handleSelectAllDates}
              className="text-xs text-slate-400 hover:text-white transition-colors cursor-pointer"
            >
              {selectedDates.length === recommendations.length ? 'সব আনচেক করুন' : 'সব নির্বাচন করুন'}
            </button>
            <button
              onClick={handleApplySelected}
              disabled={isApplying || selectedDates.length === 0}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-500 hover:from-emerald-500 hover:to-teal-400 text-white font-bold text-xs shadow-lg shadow-emerald-500/20 transition-all active:scale-95 disabled:opacity-50 cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" />
              {isApplying ? 'কার্যকর হচ্ছে...' : `নির্বাচিত (${selectedDates.length}) কার্যকর করুন`}
            </button>
          </div>
        </div>

        {/* Selected Revenue Bar */}
        {selectedDates.length > 0 && (
          <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-3 mb-4 flex items-center justify-between text-xs font-mono">
            <span className="text-slate-300">
              নির্বাচিত <span className="text-white font-bold">{selectedDates.length}</span> টি তারিখ কার্যকর করলে রিসোর্টের বাড়তি রাজস্ব হবে:
            </span>
            <span className="text-emerald-400 font-bold text-sm">
              +৳{selectedTotalExtraRevenue.toLocaleString()}
            </span>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                <th className="py-2.5 px-3 w-10">নির্বাচন</th>
                <th className="py-2.5 px-3">তারিখ ও বার</th>
                <th className="py-2.5 px-3">উৎসব / ইভেন্ট</th>
                <th className="py-2.5 px-3">বর্তমান চাহিদা</th>
                <th className="py-2.5 px-3">মূল রেট</th>
                <th className="py-2.5 px-3">এআই প্রস্তাবিত রেট</th>
                <th className="py-2.5 px-3">সার্জ</th>
                <th className="py-2.5 px-3">অতিরিক্ত লাভ</th>
                <th className="py-2.5 px-3">এআই যুক্তির বিশ্লেষণ (Bengali AI Reasoning)</th>
                <th className="py-2.5 px-3">অবস্থা</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono">
              {recommendations.map((rec) => {
                const isSelected = selectedDates.includes(rec.stayDate);
                return (
                  <tr
                    key={rec.stayDate}
                    className={`hover:bg-slate-800/30 transition-colors ${
                      isSelected ? 'bg-indigo-950/20' : ''
                    }`}
                  >
                    <td className="py-3 px-3">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => handleToggleSelectDate(rec.stayDate)}
                        className="rounded border-slate-700 text-indigo-600 focus:ring-0 cursor-pointer"
                      />
                    </td>
                    <td className="py-3 px-3">
                      <div className="font-bold text-white text-xs">{rec.stayDate}</div>
                      <div className="text-[10px] text-slate-400 font-sans">{rec.dayName}</div>
                    </td>
                    <td className="py-3 px-3">
                      {rec.holidayNameBn ? (
                        <span className="font-sans text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30">
                          {rec.holidayNameBn}
                        </span>
                      ) : rec.isWeekend ? (
                        <span className="font-sans text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                          উইকেন্ড গেটওয়ে
                        </span>
                      ) : (
                        <span className="font-sans text-[10px] text-slate-400">
                          নিয়মিত দিন
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <div className="flex items-center gap-1.5">
                        <div className="w-12 bg-slate-800 rounded-full h-1.5 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              rec.currentOccupancyPct > 85
                                ? 'bg-rose-500'
                                : rec.currentOccupancyPct > 70
                                ? 'bg-amber-500'
                                : 'bg-emerald-500'
                            }`}
                            style={{ width: `${rec.currentOccupancyPct}%` }}
                          />
                        </div>
                        <span className="text-[11px] font-bold text-slate-200">
                          {rec.currentOccupancyPct}%
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-3 text-slate-400">
                      ৳{rec.baseRateBdt.toLocaleString()}
                    </td>
                    <td className="py-3 px-3 font-bold text-white text-xs">
                      ৳{rec.recommendedRateBdt.toLocaleString()}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`font-bold px-1.5 py-0.5 rounded text-[10px] ${
                          rec.surgeMultiplier > 1.3
                            ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                            : rec.surgeMultiplier > 1.1
                            ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                            : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        +{Math.round((rec.surgeMultiplier - 1) * 100)}%
                      </span>
                    </td>
                    <td className="py-3 px-3 font-bold text-emerald-400 text-xs">
                      {rec.projectedExtraRevenueBdt > 0 ? `+৳${rec.projectedExtraRevenueBdt.toLocaleString()}` : '—'}
                    </td>
                    <td className="py-3 px-3 max-w-xs font-sans text-[11px] text-slate-300 leading-snug">
                      {rec.aiRecommendationReasonBn}
                    </td>
                    <td className="py-3 px-3 font-sans">
                      {rec.isApplied ? (
                        <span className="inline-flex items-center gap-1 text-[10px] text-emerald-400 font-bold bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                          <CheckCircle2 className="w-3 h-3" />
                          কার্যকর
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[10px] text-amber-400 font-bold bg-amber-500/10 px-2 py-0.5 rounded-full border border-amber-500/20">
                          <Clock className="w-3 h-3" />
                          অপেক্ষমাণ
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bottom Grid: AI Rules Config + Live Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Rules Config List */}
        <div className="lg:col-span-7 bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-bold text-white tracking-wide flex items-center gap-2">
                <Sliders className="w-4 h-4 text-emerald-400" />
                স্বয়ংক্রিয় এআই প্রাইসিং রুলস
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                ঈদ, পূজা ও উচ্চ অকুপেন্সির স্বয়ংক্রিয় রেট বৃদ্ধির নিয়মাবলী।
              </p>
            </div>
            <button
              onClick={() => setShowAddRuleModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold transition-colors cursor-pointer"
            >
              <PlusCircle className="w-3.5 h-3.5 text-indigo-400" />
              নতুন রুল তৈরি
            </button>
          </div>

          <div className="space-y-3">
            {rules.map((rule) => (
              <div
                key={rule.id}
                className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 flex items-start justify-between gap-4"
              >
                <div className="space-y-1 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-white text-xs">{rule.ruleName}</span>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-400 border border-indigo-500/30">
                      +{Math.round((rule.multiplier - 1) * 100)}% বৃদ্ধি
                    </span>
                    {rule.occupancyTriggerPct && (
                      <span className="text-[10px] font-mono text-slate-400 bg-slate-800 px-1.5 py-0.5 rounded">
                        অকুপেন্সি &gt; {rule.occupancyTriggerPct}%
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-300 font-medium leading-relaxed">
                    {rule.aiReasoningBn}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => onToggleRule(rule.id)}
                    className={`px-3 py-1 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                      rule.isActive
                        ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                        : 'bg-slate-800 text-slate-500 border border-slate-700'
                    }`}
                  >
                    {rule.isActive ? 'সক্রিয়' : 'বন্ধ'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Live Simulator Widget */}
        <div className="lg:col-span-5 bg-gradient-to-br from-indigo-950/60 via-slate-900 to-[#111726] border border-indigo-500/30 rounded-2xl p-5 shadow-xl backdrop-blur-sm">
          <div className="flex items-center gap-2 mb-3">
            <Calculator className="w-5 h-5 text-indigo-400" />
            <h3 className="text-sm font-bold text-white tracking-wide">
              লাইভ রেট ও রাজস্ব ক্যালকুলেটর
            </h3>
          </div>
          <p className="text-xs text-slate-400 mb-4">
            রুম ক্যাটাগরি এবং উৎসবের সার্জ মাল্টিপ্লায়ার পরিবর্তন করে মোট ভাড়া ও অতিরিক্ত মুনাফা হিসাব করুন।
          </p>

          <div className="space-y-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                রুম ক্যাটাগরি
              </label>
              <select
                value={simCategory}
                onChange={(e) => {
                  const cat = e.target.value as RoomCategoryType;
                  setSimCategory(cat);
                  const sample = rooms.find(r => r.category === cat);
                  if (sample) setSimBaseRate(sample.basePriceBdt);
                }}
                className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-indigo-500 font-medium"
              >
                <option value="standard">Standard King & Twin (বেস: ৳৪,৫০০)</option>
                <option value="deluxe">Deluxe Sea View Balcony (বেস: ৳৮,৫০০)</option>
                <option value="suite">Executive Oceanfront Suite (বেস: ৳১৪,৫০০)</option>
                <option value="penthouse">Presidential Penthouse (বেস: ৳৩২,০০০)</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  বেস রেট (BDT)
                </label>
                <input
                  type="number"
                  value={simBaseRate}
                  onChange={(e) => setSimBaseRate(Math.max(1000, parseInt(e.target.value) || 0))}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded-xl text-xs text-white font-mono focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  সার্জ মাল্টিপ্লায়ার
                </label>
                <select
                  value={simHolidaySurge}
                  onChange={(e) => setSimHolidaySurge(parseFloat(e.target.value))}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded-xl text-xs text-white font-mono focus:outline-none focus:border-indigo-500"
                >
                  <option value={1.45}>ঈদ মেগা সার্জ (১.৪৫x)</option>
                  <option value={1.30}>পূজা লং-উইকেন্ড (১.৩০x)</option>
                  <option value={1.20}>উচ্চ অকুপেন্সি (১.২০x)</option>
                  <option value={1.15}>উইকেন্ড স্পাইক (১.১৫x)</option>
                  <option value={1.00}>সাধারণ দিন (১.০০x)</option>
                </select>
              </div>
            </div>

            {/* Calculations Breakdown */}
            <div className="bg-slate-950/80 rounded-xl p-3.5 border border-slate-800 space-y-2 mt-4 font-mono text-xs">
              <div className="flex justify-between text-slate-400">
                <span>ডায়নামিক রুম রেট:</span>
                <span className="text-white font-bold">৳{calculatedSimPrice.toLocaleString()}</span>
              </div>
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>ভ্যাট (৫%):</span>
                <span>৳{simVat.toLocaleString()}</span>
              </div>
              <div className="flex justify-between text-slate-400 text-[11px]">
                <span>সার্ভিস চার্জ (১০%):</span>
                <span>৳{simService.toLocaleString()}</span>
              </div>
              <div className="border-t border-slate-800 pt-2 flex justify-between text-sm font-bold text-emerald-400">
                <span>সর্বমোট রাত প্রতি ভাড়া:</span>
                <span>৳{simGrossTotal.toLocaleString()}</span>
              </div>
              <div className="text-[10px] text-indigo-400 pt-1 font-sans">
                💡 প্রতিটি রুমে প্রতি রাতে বাড়তি রাজস্ব: ৳{(calculatedSimPrice - simBaseRate).toLocaleString()}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Modal: Add Custom Rule */}
      {showAddRuleModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 max-w-md w-full shadow-2xl">
            <h3 className="text-base font-bold text-white mb-2 flex items-center gap-2">
              <PlusCircle className="w-5 h-5 text-indigo-400" />
              নতুন এআই প্রাইসিং রুল তৈরি করুন
            </h3>
            <p className="text-xs text-slate-400 mb-4">
              নির্দিষ্ট উৎসব বা অকুপেন্সি সীমায় স্বয়ংক্রিয় ভাড়া বৃদ্ধির নিয়ম নির্ধারণ করুন।
            </p>

            <form onSubmit={handleCreateRule} className="space-y-4">
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  রুল নাম
                </label>
                <input
                  type="text"
                  placeholder="যেমন: পহেলা বৈশাখ স্পেশাল সার্জ"
                  value={newRuleName}
                  onChange={(e) => setNewRuleName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                    ক্যাটাগরি
                  </label>
                  <select
                    value={newRuleCategory}
                    onChange={(e) => setNewRuleCategory(e.target.value as any)}
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-indigo-500"
                  >
                    <option value="eid_holiday">ঈদুল ফিতর / আজহা</option>
                    <option value="puja_holiday">শারদীয় দুর্গাপূজা</option>
                    <option value="pohela_boishakh">পহেলা বৈশাখ</option>
                    <option value="occupancy_demand">অকুপেন্সি ডিমান্ড</option>
                    <option value="long_weekend">লং-উইকেন্ড</option>
                    <option value="seasonal">মৌসুমি পিক</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                    সার্জ মাল্টিপ্লায়ার (যেমন: ১.৩৫ = +৩৫%)
                  </label>
                  <input
                    type="number"
                    step="0.05"
                    min="1.0"
                    max="2.5"
                    value={newMultiplier}
                    onChange={(e) => setNewMultiplier(parseFloat(e.target.value) || 1.0)}
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white font-mono focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  এআই যুক্তির বিবরণ (Bengali AI Reasoning)
                </label>
                <textarea
                  rows={2}
                  placeholder="যেমন: উৎসবের টানা ছুটিতে রিসোর্টে পর্যটকদের প্রচণ্ড আগমন..."
                  value={newReasonBn}
                  onChange={(e) => setNewReasonBn(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-3 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowAddRuleModal(false)}
                  className="px-4 py-2 rounded-xl text-xs text-slate-400 hover:text-white transition-colors cursor-pointer"
                >
                  বাতিল
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs shadow-lg shadow-indigo-500/20 transition-all cursor-pointer"
                >
                  সংরক্ষণ করুন
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
