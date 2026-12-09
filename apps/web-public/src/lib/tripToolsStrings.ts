/**
 * Trip-tools web strings (Phase 1a/1b) — single source for the Bengali UI
 * text used by TripToolsClient and Phase1bWidgets.
 *
 * These values duplicate a few keys already seeded in the backend
 * `locale_strings` table (common.sos, common.verified, common.unverified,
 * common.wheelchair_accessible, common.child_friendly, common.sample_media,
 * voice.listening, voice.confirm_action). They are kept here because
 * web-public has no locale-bundle client yet: nothing fetches
 * GET /localization/bn. When that client lands, this file should become a
 * fallback only and the bundle should be the source of truth.
 */
export const TRIP_TOOLS_STRINGS = {
  common: {
    fillAllFields: "সব তথ্য দিন।",
    sampleMedia: "নমুনা — আসল ছবি/ভিডিও নয়",
    sampleSuffix: " (নমুনা)",
    verified: "যাচাইকৃত",
    unverified: "অযাচাইকৃত তথ্য",
  },
  forecast: {
    title: "দামের পূর্বাভাস",
    originLabel: "যাত্রা শুরু",
    destinationLabel: "গন্তব্য",
    dateLabel: "তারিখ",
    priceLabel: "বর্তমান ভাড়া (টাকা)",
    cta: "পূর্বাভাস দেখুন",
    loadError: "পূর্বাভাস আনা যায়নি। সাইন ইন করে আবার চেষ্টা করুন।",
    currentPrice: "বর্তমান ভাড়া:",
    estimatedPrice: "আনুমানিক ভাড়া:",
    range: "সম্ভাব্য সীমা:",
    movingAverage: "৭ দিনের গড়:",
  },
  packing: {
    title: "প্যাকিং তালিকা ও লাইভ স্ট্যাটাস",
    create: "প্যাকিং তালিকা তৈরি করুন",
    providerStatus: "প্রোভাইডার স্ট্যাটাস",
    providerLive: "লাইভ প্রোভাইডার যুক্ত আছে।",
    providerBlockedPrefix: "লাইভ প্রোভাইডার: BLOCKED — ",
    packingError: "প্যাকিং তালিকা তৈরি হয়নি। সাইন ইন করে আবার চেষ্টা করুন।",
    sourceLabel: "উৎস:",
    sourceForecast: "লাইভ পূর্বাভাস",
    sourceClimate: "জলবায়ু baseline (মাসিক গড়)",
    blockedNote: " — পূর্বাভাস BLOCKED।",
  },
  virtualTour: {
    title: (entityName: string) => `ভার্চুয়াল ট্যুর — ${entityName}`,
    panoBadge: "৩৬০° ছবি — প্যানো ভিউয়ার নেই",
  },
  sos: {
    label: "জরুরি SOS",
    dialogTitle: "জরুরি সহায়তা",
    noVerified:
      "এই দেশের জন্য আমাদের কাছে যাচাইকৃত জরুরি নম্বর নেই। অনুগ্রহ করে স্থানীয় কর্তৃপক্ষের সঙ্গে সরাসরি যোগাযোগ করুন।",
    verifiedPrefix: "যাচাই:",
    close: "বন্ধ করুন",
  },
  voice: {
    title: "বাংলা ভয়েস সহকারী",
    hint: "ফ্লাইট, হোটেল বা ট্যুর খুঁজতে বাংলায় লিখুন — যেমন “ঢাকা থেকে কক্সবাজার ফ্লাইট”।",
    placeholder: "এখানে লিখুন…",
    inputLabel: "ভয়েস কমান্ড লিখুন",
    send: "পাঠান",
    listening: "শুনছি…",
    error: "দুঃখিত, ভয়েস সহকারী এখন কাজ করছে না। পরে আবার চেষ্টা করুন।",
    approvalNote:
      "এই কাজটি করতে আপনার অনুমোদন লাগবে — অনুমোদন ছাড়া বুকিং/পেমেন্ট করা হবে না।",
  },
  accessibility: {
    wheelchair: "হুইলচেয়ার উপযোগী",
    stepFree: "ধাপমুক্ত প্রবেশ",
    bathroom: "উপযোগী বাথরুম",
    child: "শিশুবান্ধব",
    elderly: "বয়স্কবান্ধব",
  },
  bundle: {
    book: "বান্ডেল বুক করুন",
    unavailable: "উপলভ্য নয়",
  },
  flashSale: {
    title: "ফ্ল্যাশ সেল",
    heading: (name: string, discountPct: number) => `⚡ ফ্ল্যাশ সেল: ${name} — ${discountPct}% ছাড়`,
    remaining: (count: number) => ` · বাকি ${count}টি`,
  },
  waitlist: {
    title: "সোল্ড আউট? ওয়েটলিস্টে যোগ দিন",
    emailPlaceholder: "ইমেইল",
    emailLabel: "ইমেইল",
    join: "যোগ দিন",
    done: "আপনি ওয়েটলিস্টে আছেন — আসন খালি হলে জানানো হবে।",
    invalidEmail: "সঠিক ইমেইল ঠিকানা লিখুন।",
    error: "ওয়েটলিস্টে যোগ করা যায়নি — পরে আবার চেষ্টা করুন।",
  },
} as const;
