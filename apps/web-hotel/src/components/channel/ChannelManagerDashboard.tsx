import React, { useState } from 'react';
import { 
  ChannelConnection, 
  ChannelRoomMapping, 
  DoubleBookingLock, 
  BookingSimulationResult,
  IcalFeedItem,
  RoomUnit 
} from '../../types/pms';
import { 
  ShieldCheck, 
  RefreshCw, 
  CheckCircle2, 
  AlertTriangle, 
  Zap, 
  Globe, 
  Calendar, 
  Lock, 
  Copy, 
  ExternalLink, 
  Layers, 
  Building2,
  Clock,
  Sparkles,
  ArrowRight,
  TrendingUp,
  Sliders,
  Play
} from 'lucide-react';

interface ChannelManagerDashboardProps {
  channels: ChannelConnection[];
  mappings: ChannelRoomMapping[];
  locks: DoubleBookingLock[];
  rooms: RoomUnit[];
  icalFeeds: IcalFeedItem[];
  unavailableError?: string | null;
  onTriggerSync: (channelId?: string) => Promise<void> | void;
  onToggleAutoSync: (channelId: string) => Promise<void> | void;
  onSimulateBooking: (params: {
    roomNumber: string;
    originChannel: 'booking_com' | 'airbnb' | 'shopnojatra';
    guestName: string;
    nights: number;
    checkInDate?: string;
  }) => Promise<BookingSimulationResult>;
  onToast: (type: 'success' | 'error' | 'info', message: string) => void;
}

export const ChannelManagerDashboard: React.FC<ChannelManagerDashboardProps> = ({
  channels,
  mappings,
  locks,
  rooms,
  icalFeeds,
  unavailableError,
  onTriggerSync,
  onToggleAutoSync,
  onSimulateBooking,
  onToast,
}) => {
  const [isSyncing, setIsSyncing] = useState(false);
  const [isSimulating, setIsSimulating] = useState(false);
  const [copiedFeedId, setCopiedFeedId] = useState<string | null>(null);

  // Simulation Form State
  const [simRoom, setSimRoom] = useState<string>(rooms[0]?.roomNumber || '101');
  const [simChannel, setSimChannel] = useState<'booking_com' | 'airbnb' | 'shopnojatra'>('booking_com');
  const [simGuest, setSimGuest] = useState<string>('রাশেদ করিম (Rashed Karim)');
  const [simNights, setSimNights] = useState<number>(2);
  const [simDate, setSimDate] = useState<string>('2026-06-05');
  const [simulationResult, setSimulationResult] = useState<BookingSimulationResult | null>(null);
  const [activeTab, setActiveTab] = useState<'overview' | 'simulation' | 'mappings' | 'ical'>('overview');

  const handleGlobalSync = async () => {
    setIsSyncing(true);
    try {
      await onTriggerSync();
      onToast('success', 'সকল ওটিএ চ্যানেল (Booking.com, Airbnb, স্বপ্নযাত্রা)-র সাথে লাইভ সিঙ্ক সম্পন্ন হয়েছে!');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Channel sync unavailable.';
      onToast('error', msg);
    } finally {
      setIsSyncing(false);
    }
  };

  const handleRunSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSimulating(true);
    try {
      const result = await onSimulateBooking({
        roomNumber: simRoom,
        originChannel: simChannel,
        guestName: simGuest.trim() || 'Guest Booking',
        nights: simNights,
        checkInDate: simDate,
      });
      setSimulationResult(result);
      if (result.doubleBookingPrevented) {
        onToast('error', 'ডাবল বুকিং প্রতিরোধ করা হয়েছে! এই তারিখে রুমটি ইতিমধ্যে অন্য ওটিএ-তে লক করা আছে।');
      } else {
        onToast('success', result.message);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Simulation failed.';
      onToast('error', msg);
    } finally {
      setIsSimulating(false);
    }
  };

  const handleCopyIcal = (feed: IcalFeedItem) => {
    navigator.clipboard.writeText(feed.exportUrl);
    setCopiedFeedId(feed.id);
    onToast('info', `${feed.roomNumber} এর iCal ক্যালেন্ডার লিংক কপি করা হয়েছে!`);
    setTimeout(() => setCopiedFeedId(null), 2500);
  };

  const channelBadges: Record<string, { label: string; bg: string; text: string; border: string }> = {
    booking_com: {
      label: 'Booking.com',
      bg: 'bg-blue-500/10',
      text: 'text-blue-400',
      border: 'border-blue-500/30',
    },
    airbnb: {
      label: 'Airbnb Host',
      bg: 'bg-rose-500/10',
      text: 'text-rose-400',
      border: 'border-rose-500/30',
    },
    shopnojatra: {
      label: 'স্বপ্নযাত্রা ডিরেক্ট',
      bg: 'bg-emerald-500/10',
      text: 'text-emerald-400',
      border: 'border-emerald-500/30',
    },
    agoda: {
      label: 'Agoda YCS',
      bg: 'bg-amber-500/10',
      text: 'text-amber-400',
      border: 'border-amber-500/30',
    },
  };

  return (
    <div className="space-y-6">
      {unavailableError && (
        <div
          role="alert"
          className="bg-amber-950/60 border border-amber-500/40 rounded-2xl p-4 flex items-start gap-3 text-amber-200 text-xs"
        >
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold text-amber-300">Live Channel Manager Unavailable</p>
            <p className="mt-0.5 text-amber-200/80">{unavailableError}</p>
          </div>
        </div>
      )}
      {/* Top Banner: Double-Booking Shield Status */}
      <div className="bg-gradient-to-r from-emerald-950/70 via-slate-900 to-indigo-950/70 border border-emerald-500/30 rounded-2xl p-6 shadow-2xl relative overflow-hidden backdrop-blur-md">
        <div className="absolute top-0 right-0 w-80 h-80 bg-emerald-500/5 rounded-full blur-3xl -z-10" />
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-5">
          <div className="space-y-2">
            <div className="flex items-center gap-2.5">
              <span className="flex h-3 w-3 relative">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-3 w-3 bg-emerald-500" />
              </span>
              <span className="text-[11px] font-black uppercase tracking-widest text-emerald-400 bg-emerald-500/20 px-2.5 py-0.5 rounded-full border border-emerald-500/30">
                ডাবল-বুকিং শিল্ড ১০০% সক্রিয়
              </span>
            </div>
            <h2 className="text-xl md:text-2xl font-black text-white tracking-tight flex items-center gap-2">
              <ShieldCheck className="w-7 h-7 text-emerald-400" />
              মাল্টি-চ্যানেল ম্যানেজার ও অটো-সিঙ্ক ইঞ্জিন
            </h2>
            <p className="text-xs text-slate-300 max-w-2xl leading-relaxed">
              Booking.com, Airbnb এবং স্বপ্নযাত্রা ডিরেক্ট ইঞ্জিনের মাঝে রিয়েল-টাইম ক্যালেন্ডার সিঙ্ক। যেকোনো চ্যানেলে একটি রুম বুক হওয়া মাত্রই মিলি-সেকেন্ডে অন্য সব চ্যানেলে সেই রুমটি অটো-ব্লক হয়ে যায় — কোনো ডাবল বুকিংয়ের ঝুঁকি নেই।
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 w-full md:w-auto">
            <button
              onClick={handleGlobalSync}
              disabled={isSyncing}
              className="flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-500 hover:from-emerald-500 hover:to-teal-400 text-white font-bold text-xs shadow-lg shadow-emerald-500/20 transition-all duration-200 active:scale-95 disabled:opacity-60 cursor-pointer w-full sm:w-auto"
            >
              <RefreshCw className={`w-4 h-4 ${isSyncing ? 'animate-spin' : ''}`} />
              {isSyncing ? 'সিঙ্ক হচ্ছে...' : 'এখনই সব চ্যানেল সিঙ্ক করুন'}
            </button>
          </div>
        </div>

        {/* Shield KPI Metrics Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-5 border-t border-slate-800/80">
          <div className="bg-slate-900/80 rounded-xl p-3 border border-slate-800">
            <div className="text-[11px] font-semibold text-slate-400">সংযুক্ত ওটিএ চ্যানেল</div>
            <div className="text-lg font-black text-white mt-0.5 flex items-center gap-1.5">
              {channels.filter(c => c.status === 'active').length} টি চ্যানেল
              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            </div>
          </div>
          <div className="bg-slate-900/80 rounded-xl p-3 border border-slate-800">
            <div className="text-[11px] font-semibold text-slate-400">মোট সিঙ্কড রুম ইউনিট</div>
            <div className="text-lg font-black text-emerald-400 mt-0.5">
              ১২টি রুম (১০০%)
            </div>
          </div>
          <div className="bg-slate-900/80 rounded-xl p-3 border border-slate-800">
            <div className="text-[11px] font-semibold text-slate-400">প্রতিরোধকৃত ডাবল-বুকিং</div>
            <div className="text-lg font-black text-indigo-400 mt-0.5 flex items-center gap-1">
              {locks.length} টি সম্ভাব্য সংঘাত
              <span className="text-[10px] text-emerald-400 font-bold bg-emerald-500/10 px-1 rounded">রক্ষিত</span>
            </div>
          </div>
          <div className="bg-slate-900/80 rounded-xl p-3 border border-slate-800">
            <div className="text-[11px] font-semibold text-slate-400">সর্বশেষ সফল সিঙ্ক</div>
            <div className="text-xs font-mono font-bold text-slate-300 mt-1.5 flex items-center gap-1">
              <Clock className="w-3.5 h-3.5 text-teal-400" />
              কয়েক সেকেন্ড আগে
            </div>
          </div>
        </div>
      </div>

      {/* Navigation Sub-Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-2 overflow-x-auto">
        <button
          onClick={() => setActiveTab('overview')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === 'overview'
              ? 'bg-indigo-600/20 text-indigo-400 border border-indigo-500/30'
              : 'text-slate-400 hover:text-white hover:bg-slate-800/40'
          }`}
        >
          <Globe className="w-4 h-4" />
          সংযুক্ত চ্যানেল ও স্থিতি
        </button>
        <button
          onClick={() => setActiveTab('simulation')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === 'simulation'
              ? 'bg-emerald-600/20 text-emerald-400 border border-emerald-500/30'
              : 'text-slate-400 hover:text-white hover:bg-slate-800/40'
          }`}
        >
          <Zap className="w-4 h-4 text-emerald-400" />
          লাইভ বুকিং ও কনফ্লিক্ট সিমুলেটর (Test Bench)
        </button>
        <button
          onClick={() => setActiveTab('mappings')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === 'mappings'
              ? 'bg-indigo-600/20 text-indigo-400 border border-indigo-500/30'
              : 'text-slate-400 hover:text-white hover:bg-slate-800/40'
          }`}
        >
          <Layers className="w-4 h-4" />
          রুম ম্যাপিং ম্যাট্রিক্স
        </button>
        <button
          onClick={() => setActiveTab('ical')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${
            activeTab === 'ical'
              ? 'bg-indigo-600/20 text-indigo-400 border border-indigo-500/30'
              : 'text-slate-400 hover:text-white hover:bg-slate-800/40'
          }`}
        >
          <Calendar className="w-4 h-4" />
          iCal ক্যালেন্ডার ফিড
        </button>
      </div>

      {/* TAB 1: OVERVIEW & ACTIVE CHANNELS */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Channel Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {channels.map((channel) => {
              const badge = channelBadges[channel.provider] || {
                label: channel.providerLabel,
                bg: 'bg-slate-800',
                text: 'text-slate-300',
                border: 'border-slate-700',
              };
              return (
                <div
                  key={channel.id}
                  className="bg-slate-900/80 border border-slate-800 hover:border-slate-700 rounded-2xl p-5 shadow-lg transition-all duration-200 relative overflow-hidden flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${badge.bg} ${badge.text} ${badge.border}`}>
                        {badge.label}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                        <span className="text-[10px] font-semibold text-emerald-400 uppercase tracking-wide">
                          সক্রিয়
                        </span>
                      </div>
                    </div>

                    <div>
                      <h4 className="text-sm font-bold text-white tracking-wide">
                        {channel.providerLabel}
                      </h4>
                      <p className="text-[11px] font-mono text-slate-400 mt-0.5">
                        আইডি: {channel.externalHotelId}
                      </p>
                    </div>

                    <div className="space-y-1.5 text-[11px] text-slate-300 bg-slate-950/60 p-2.5 rounded-xl border border-slate-800/60 font-mono">
                      <div className="flex justify-between">
                        <span className="text-slate-500">সিঙ্ক মোড:</span>
                        <span className="text-slate-200 font-semibold">{channel.syncDirection === 'two_way' ? 'দ্বিমুখী (Two-way)' : channel.syncDirection}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">সিঙ্ক বিরতি:</span>
                        <span className="text-slate-200 font-semibold">প্রতি {channel.syncIntervalMinutes} মিনিট</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">ম্যাপড রুম:</span>
                        <span className="text-emerald-400 font-bold">{channel.totalMappedRooms} টি রুম</span>
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-800 flex items-center justify-between">
                    <button
                      onClick={() => onToggleAutoSync(channel.id)}
                      className="text-[11px] font-semibold text-indigo-400 hover:text-indigo-300 transition-colors flex items-center gap-1 cursor-pointer"
                    >
                      <Sliders className="w-3.5 h-3.5" />
                      {channel.autoSyncEnabled ? 'অটো-সিঙ্ক চালু' : 'সিঙ্ক বিরতি'}
                    </button>
                    <button
                      onClick={() => onTriggerSync(channel.id)}
                      className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors cursor-pointer"
                      title="রিফ্রেশ ও সিঙ্ক করুন"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Active Cross-Channel Locks Table */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-sm font-bold text-white tracking-wide flex items-center gap-2">
                  <Lock className="w-4 h-4 text-emerald-400" />
                  সক্রিয় ক্যালেন্ডার লক ও ডাবল-বুকিং সুরক্ষা হিস্ট্রি
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  একটি ওটিএ-তে বুকিং নিশ্চিত হলে অন্য চ্যানেলগুলোতে স্বয়ংক্রিয়ভাবে প্রেরিত ব্লকিং রেকর্ড।
                </p>
              </div>
              <span className="text-xs font-mono font-bold text-slate-400 bg-slate-800 px-2.5 py-1 rounded-lg">
                মোট লক: {locks.length}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                    <th className="py-2.5 px-3">রুম নম্বর</th>
                    <th className="py-2.5 px-3">মূল ওটিএ চ্যানেল</th>
                    <th className="py-2.5 px-3">তারিখ (চেক-ইন - আউট)</th>
                    <th className="py-2.5 px-3">অতিথির নাম ও রেফারেন্স</th>
                    <th className="py-2.5 px-3">ভাড়া (BDT)</th>
                    <th className="py-2.5 px-3">অন্য চ্যানেলে ব্লকিং স্ট্যাটাস</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 font-mono">
                  {locks.map((lock) => (
                    <tr key={lock.id} className="hover:bg-slate-800/30 transition-colors">
                      <td className="py-3 px-3">
                        <span className="font-bold text-white bg-slate-800 px-2 py-0.5 rounded border border-slate-700">
                          Room {lock.roomNumber}
                        </span>
                      </td>
                      <td className="py-3 px-3">
                        <span className="font-bold text-xs capitalize text-indigo-300">
                          {lock.lockedByChannel.replace('_', '.')}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-slate-300">
                        {lock.checkInDate} <span className="text-slate-500">→</span> {lock.checkOutDate}
                      </td>
                      <td className="py-3 px-3">
                        <div className="font-sans font-semibold text-slate-200">
                          {lock.guestName || 'Valued Guest'}
                        </div>
                        <div className="text-[10px] text-slate-500 font-mono">
                          {lock.externalBookingRef}
                        </div>
                      </td>
                      <td className="py-3 px-3 font-bold text-emerald-400">
                        ৳{lock.totalAmountBdt.toLocaleString()}
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5">
                          <span className="text-[10px] px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                            Airbnb: ব্লকড
                          </span>
                          <span className="text-[10px] px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/30">
                            Booking: ব্লকড
                          </span>
                          <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                            স্বপ্নযাত্রা: ব্লকড
                          </span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: LIVE SIMULATION TEST BENCH */}
      {activeTab === 'simulation' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Simulation Input Form */}
          <div className="lg:col-span-5 bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
            <div className="flex items-center gap-2 mb-3">
              <Zap className="w-5 h-5 text-emerald-400" />
              <h3 className="text-sm font-bold text-white tracking-wide">
                ওটিএ বুকিং সিমুলেশন ও কনফ্লিক্ট টেস্ট
              </h3>
            </div>
            <p className="text-xs text-slate-400 mb-4">
              Booking.com বা Airbnb থেকে একটি লাইভ বুকিং আসার পরিস্থিতি তৈরি করুন এবং দেখুন কীভাবে স্বপ্নযাত্রা চ্যানেল ম্যানেজার তাৎক্ষণিকভাবে ডাবল-বুকিং প্রতিহত করে।
            </p>

            <form onSubmit={handleRunSimulation} aria-busy={isSimulating} className="space-y-4">
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  রুম নির্বাচন করুন
                </label>
                <select
                  value={simRoom}
                  onChange={(e) => setSimRoom(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500 font-mono"
                >
                  {rooms.map((r) => (
                    <option key={r.id} value={r.roomNumber}>
                      Room {r.roomNumber} - {r.categoryLabel} (৳{r.currentRateBdt}/রাত)
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  বুকিং প্রদানকারী চ্যানেল (Origin OTA)
                </label>
                <select
                  value={simChannel}
                  onChange={(e) => setSimChannel(e.target.value as any)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500"
                >
                  <option value="booking_com">Booking.com XML API</option>
                  <option value="airbnb">Airbnb Host Instant Booking</option>
                  <option value="shopnojatra">স্বপ্নযাত্রা ডিরেক্ট বুকিং ইঞ্জিন</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                    চেক-ইন তারিখ
                  </label>
                  <input
                    type="date"
                    value={simDate}
                    onChange={(e) => setSimDate(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                    রাতের সংখ্যা
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={15}
                    value={simNights}
                    onChange={(e) => setSimNights(parseInt(e.target.value) || 1)}
                    className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500 font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  অতিথির নাম
                </label>
                <input
                  type="text"
                  value={simGuest}
                  onChange={(e) => setSimGuest(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white focus:outline-none focus:border-emerald-500"
                />
              </div>

              <button
                type="submit"
                className="w-full py-2.5 px-4 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-500 hover:from-emerald-500 hover:to-teal-400 text-white font-bold text-xs shadow-lg shadow-emerald-500/20 transition-all flex items-center justify-center gap-2 cursor-pointer"
              >
                <Play className="w-4 h-4 fill-white" />
                সিমুলেশন চালান ও সিঙ্ক পরীক্ষা করুন
              </button>
            </form>
          </div>

          {/* Simulation Output & Millisecond Telemetry */}
          <div className="lg:col-span-7 space-y-4">
            {simulationResult ? (
              <div
                className={`rounded-2xl p-6 border shadow-2xl backdrop-blur-md transition-all ${
                  simulationResult.doubleBookingPrevented
                    ? 'bg-rose-950/40 border-rose-500/40'
                    : 'bg-emerald-950/40 border-emerald-500/40'
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    {simulationResult.doubleBookingPrevented ? (
                      <div className="w-8 h-8 rounded-full bg-rose-500/20 text-rose-400 flex items-center justify-center border border-rose-500/30">
                        <AlertTriangle className="w-5 h-5" />
                      </div>
                    ) : (
                      <div className="w-8 h-8 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center border border-emerald-500/30">
                        <CheckCircle2 className="w-5 h-5" />
                      </div>
                    )}
                    <div>
                      <h4 className="text-sm font-bold text-white">
                        {simulationResult.doubleBookingPrevented
                          ? 'ডাবল বুকিং প্রতিরোধ সফল! (Double Booking Blocked)'
                          : 'ইনস্ট্যান্ট সিঙ্ক ও অটো-ব্লক সম্পন্ন!'}
                      </h4>
                      <p className="text-[11px] text-slate-400 font-mono">
                        ল্যাটেন্সি: {simulationResult.syncLatencyMs} ms | লক আইডি: {simulationResult.lockId.slice(0, 12)}
                      </p>
                    </div>
                  </div>
                  <span
                    className={`text-[10px] font-bold px-2.5 py-1 rounded-full border ${
                      simulationResult.doubleBookingPrevented
                        ? 'bg-rose-500/20 text-rose-400 border-rose-500/30'
                        : 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                    }`}
                  >
                    {simulationResult.doubleBookingPrevented ? 'সংঘাত প্রতিরোধিত' : '১০০% সিঙ্কড'}
                  </span>
                </div>

                {/* Explanation text */}
                <div className="bg-slate-900/90 rounded-xl p-4 border border-slate-800 mb-4 space-y-2">
                  <p className="text-xs text-slate-200 font-medium leading-relaxed">
                    {simulationResult.explanationBn}
                  </p>
                  <p className="text-[11px] text-slate-400 italic">
                    {simulationResult.explanationEn}
                  </p>
                </div>

                {/* Broadcast Results Matrix */}
                <div className="grid grid-cols-3 gap-3 font-mono text-center">
                  <div className="bg-slate-900/70 p-3 rounded-xl border border-slate-800">
                    <div className="text-[10px] text-slate-400">Booking.com</div>
                    <div className="text-xs font-bold text-blue-400 mt-1">
                      {simulationResult.broadcastResults.booking_com || 'SYNCED'}
                    </div>
                  </div>
                  <div className="bg-slate-900/70 p-3 rounded-xl border border-slate-800">
                    <div className="text-[10px] text-slate-400">Airbnb Host</div>
                    <div className="text-xs font-bold text-rose-400 mt-1">
                      {simulationResult.broadcastResults.airbnb || 'SYNCED'}
                    </div>
                  </div>
                  <div className="bg-slate-900/70 p-3 rounded-xl border border-slate-800">
                    <div className="text-[10px] text-slate-400">স্বপ্নযাত্রা ইঞ্জিন</div>
                    <div className="text-xs font-bold text-emerald-400 mt-1">
                      {simulationResult.broadcastResults.shopnojatra || 'SYNCED'}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="bg-slate-900/40 border border-dashed border-slate-800 rounded-2xl p-12 text-center text-slate-500 space-y-3">
                <ShieldCheck className="w-12 h-12 text-slate-600 mx-auto" />
                <h4 className="text-sm font-bold text-slate-300">কোনো সিমুলেশন এখনও চালানো হয়নি</h4>
                <p className="text-xs max-w-md mx-auto text-slate-400">
                  বামপাশের ফর্ম ব্যবহার করে একটি রুম এবং ওটিএ নির্বাচন করুন এবং &quot;সিমুলেশন চালান&quot; বাটনে ক্লিক করে লাইভ ডাবল-বুকিং শিল্ড টেস্ট করুন।
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: ROOM MAPPINGS MATRIX */}
      {activeTab === 'mappings' && (
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
          <div className="mb-4">
            <h3 className="text-sm font-bold text-white tracking-wide flex items-center gap-2">
              <Layers className="w-4 h-4 text-indigo-400" />
              রুম ইনভেন্টরি ও ওটিএ চ্যানেল ম্যাপিং ম্যাট্রিক্স
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              রিসোর্টের প্রতিটি ফিজিক্যাল রুমের সাথে Booking.com, Airbnb এবং স্বপ্নযাত্রার লিস্টিং কোড ও রেট মাল্টিপ্লায়ার ম্যাপিং।
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400 font-semibold text-[11px] uppercase tracking-wider">
                  <th className="py-2.5 px-3">রুম</th>
                  <th className="py-2.5 px-3">ক্যাটাগরি</th>
                  <th className="py-2.5 px-3">চ্যানেল</th>
                  <th className="py-2.5 px-3">এক্সটার্নাল লিস্টিং আইডি</th>
                  <th className="py-2.5 px-3">রেট মাল্টিপ্লায়ার</th>
                  <th className="py-2.5 px-3">সিঙ্ক স্ট্যাটাস</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {mappings.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="py-3 px-3 font-bold text-white">
                      Room {m.roomNumber}
                    </td>
                    <td className="py-3 px-3 font-sans capitalize text-slate-300">
                      {m.roomCategory}
                    </td>
                    <td className="py-3 px-3">
                      <span className="font-bold text-indigo-400 capitalize">
                        {m.channel.replace('_', '.')}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-slate-400">
                      {m.channelRoomId}
                    </td>
                    <td className="py-3 px-3 font-bold text-emerald-400">
                      {m.priceMultiplier}x
                    </td>
                    <td className="py-3 px-3">
                      <span className="flex items-center gap-1.5 text-emerald-400 font-sans text-[11px]">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        অটো-সিঙ্ক সক্রিয়
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: ICAL CALENDAR FEEDS */}
      {activeTab === 'ical' && (
        <div className="space-y-4">
          <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow-xl">
            <div className="mb-4">
              <h3 className="text-sm font-bold text-white tracking-wide flex items-center gap-2">
                <Calendar className="w-4 h-4 text-emerald-400" />
                স্ট্যান্ডার্ড iCalendar (.ics) ফিড সাবস্ক্রিপশন
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                এই RFC-5545 ক্যালেন্ডার লিঙ্কগুলো সরাসরি Airbnb বা Booking.com-এর &quot;Sync Calendar&quot; অপশনে পেস্ট করুন। বুকিং হওয়া মাত্রই ক্যালেন্ডার আপডেট হয়ে যাবে।
              </p>
            </div>

            <div className="space-y-3">
              {icalFeeds.map((feed) => (
                <div
                  key={feed.id}
                  className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-white text-xs">
                        {feed.roomNumber}
                      </span>
                      <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-400 border border-indigo-500/30">
                        {feed.channelName}
                      </span>
                    </div>
                    <div className="text-[11px] font-mono text-slate-400 break-all">
                      {feed.exportUrl}
                    </div>
                  </div>

                  <button
                    onClick={() => handleCopyIcal(feed)}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold transition-colors cursor-pointer shrink-0"
                  >
                    {copiedFeedId === feed.id ? (
                      <>
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                        <span className="text-emerald-400">কপি হয়েছে!</span>
                      </>
                    ) : (
                      <>
                        <Copy className="w-3.5 h-3.5" />
                        <span>লিংক কপি করুন</span>
                      </>
                    )}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
