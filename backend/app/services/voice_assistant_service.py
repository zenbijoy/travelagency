"""
Bangla voice assistant (Feature 11) — customer feature, NOT a Muse coding
agent and NOT branded as "Muse" anywhere customer-facing.

Architecture:
  * STTProvider / TTSProvider interfaces — the shipped provider is a mock
    (MockSttProvider / MockTtsProvider) that works offline for development and
    tests. A real provider (e.g. a Bangla ASR service) can be plugged in
    behind the same interface; no real provider is claimed to exist.
  * IntentParser — deterministic Bangla/English keyword intent parsing for
    travel commands (search flights/hotels/tours, check booking status,
    emergency help, talk to support). Returns a confidence score.
  * Approval gate — intents that book, pay or cancel are ALWAYS
    requires_approval=True and are stored as pending_approval; they are
    executed only after an explicit user confirmation (approve endpoint).

Supported intents: search_flights, search_hotels, search_tours,
booking_status, emergency_help, support, greeting, unknown.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Tuple

logger = logging.getLogger(__name__)

SENSITIVE_INTENTS = {"book_flight", "book_hotel", "book_tour", "pay", "cancel_booking"}


# ---------------------------------------------------------------------------
# Provider interfaces (STT / TTS)
# ---------------------------------------------------------------------------
class SttProvider(Protocol):
    """Speech-to-text: audio bytes -> transcript + detected language."""

    name: str

    async def transcribe(self, audio: bytes, language_hint: str = "bn") -> Tuple[str, str]:
        ...


class TtsProvider(Protocol):
    """Text-to-speech: text -> audio bytes (or a URL to generated audio)."""

    name: str

    async def synthesize(self, text: str, language: str = "bn") -> bytes:
        ...


@dataclass
class MockSttProvider:
    """Development mock STT: treats the uploaded bytes as UTF-8 text.

    This is NOT real speech recognition — it exists so the intent pipeline,
    approval gate and API can be tested without a Bangla ASR service.
    """

    name: str = "mock"

    async def transcribe(self, audio: bytes, language_hint: str = "bn") -> Tuple[str, str]:
        try:
            text = audio.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = ""
        language = language_hint
        if text and re.search(r"[\u0980-\u09FF]", text):
            language = "bn"
        elif text:
            language = "en"
        return text, language


@dataclass
class MockTtsProvider:
    """Development mock TTS: returns the text itself as bytes.

    No audio is actually synthesized; callers must not present this as a
    real voice reply.
    """

    name: str = "mock"

    async def synthesize(self, text: str, language: str = "bn") -> bytes:
        return f"[mock-tts:{language}] {text}".encode("utf-8")


# ---------------------------------------------------------------------------
# Intent parsing (Bangla + English keywords, deterministic)
# ---------------------------------------------------------------------------
_INTENT_KEYWORDS: List[Tuple[str, List[str], List[str]]] = [
    # (intent, bangla keywords, english keywords)
    ("emergency_help", ["জরুরি", "সাহায্য", "বিপদ", "এসওএস", "sos", "পুলিশ", "অ্যাম্বুলেন্স"], ["emergency", "help", "sos", "police", "ambulance", "danger"]),
    ("search_flights", ["ফ্লাইট", "বিমান", "টিকিট"], ["flight", "flights", "fly", "air ticket"]),
    ("search_hotels", ["হোটেল", "থাকার"], ["hotel", "hotels", "stay", "room"]),
    ("search_tours", ["ট্যুর", "ভ্রমণ", "প্যাকেজ"], ["tour", "tours", "trip", "package", "travel"]),
    ("booking_status", ["বুকিং", "আমার বুকিং", "স্ট্যাটাস"], ["booking status", "my booking", "booking"]),
    ("book_flight", ["ফ্লাইট বুক", "বিমান বুক"], ["book a flight", "book flight"]),
    ("book_hotel", ["হোটেল বুক"], ["book a hotel", "book hotel"]),
    ("cancel_booking", ["বুকিং বাতিল", "ক্যানসেল"], ["cancel booking", "cancel my booking"]),
    ("pay", ["পেমেন্ট", "টাকা দিন", "পরিশোধ"], ["pay", "payment", "pay now"]),
    ("support", ["সাপোর্ট", "কাস্টমার কেয়ার", "অভিযোগ"], ["support", "customer care", "complaint", "help desk"]),
    ("greeting", ["আসসালামু", "হ্যালো", "নমস্কার", "সালাম"], ["hello", "hi", "hey"]),
]

_RESPONSE_BN = {
    "emergency_help": "জরুরি সহায়তা: আপনার দেশের জরুরি নম্বরে এখনই কল করুন। বাংলাদেশে ৯৯৯। SOS অ্যালার্ট পাঠাতে চাইলে নিশ্চিত করুন।",
    "search_flights": "ফ্লাইট খুঁজছি। গন্তব্য ও তারিখ বলুন — যেমন ‘ঢাকা থেকে কক্সবাজার, ২০ ডিসেম্বর’।",
    "search_hotels": "হোটেল খুঁজছি। শহর ও তারিখ বলুন — যেমন ‘কক্সবাজারে হোটেল, ২০ ডিসেম্বর’।",
    "search_tours": "ট্যুর প্যাকেজ খুঁজছি। কোথায় যেতে চান বলুন।",
    "booking_status": "আপনার বুকিংয়ের অবস্থা দেখছি।",
    "book_flight": "ফ্লাইট বুক করতে আপনার অনুমোদন লাগবে। বিস্তারিত নিশ্চিত করবেন?",
    "book_hotel": "হোটেল বুক করতে আপনার অনুমোদন লাগবে। বিস্তারিত নিশ্চিত করবেন?",
    "cancel_booking": "বুকিং বাতিল একটি সংবেদনশীল কাজ — অনুমোদন ছাড়া করা হবে না। নিশ্চিত করবেন?",
    "pay": "পেমেন্ট করতে আপনার অনুমোদন লাগবে। নিশ্চিত করবেন?",
    "support": "সাপোর্ট টিকিট খুলছি। সমস্যাটি সংক্ষেপে বলুন।",
    "greeting": "আসসালামু আলাইকুম! আমি ShopnoJatra ভয়েস সহকারী। ফ্লাইট, হোটেল বা ট্যুর খুঁজতে বলুন।",
    "unknown": "দুঃখিত, বুঝতে পারিনি। ফ্লাইট, হোটেল, ট্যুর বা বুকিংয়ের অবস্থা সম্পর্কে বলুন।",
}
_RESPONSE_EN = {
    "emergency_help": "Emergency help: please call your country's emergency number now. In Bangladesh dial 999. Confirm if you want me to send an SOS alert.",
    "search_flights": "Searching flights. Please tell me the destination and date — for example 'Dhaka to Cox's Bazar, 20 December'.",
    "search_hotels": "Searching hotels. Please tell me the city and dates.",
    "search_tours": "Searching tour packages. Where would you like to go?",
    "booking_status": "Checking your booking status.",
    "book_flight": "Booking a flight needs your approval. Shall I proceed with the details?",
    "book_hotel": "Booking a hotel needs your approval. Shall I proceed with the details?",
    "cancel_booking": "Cancelling a booking is sensitive and needs your approval. Shall I proceed?",
    "pay": "A payment needs your approval. Shall I proceed?",
    "support": "Opening a support ticket. Please describe the problem briefly.",
    "greeting": "Hello! I am the ShopnoJatra voice assistant. Ask me to search flights, hotels or tours.",
    "unknown": "Sorry, I did not understand. Ask about flights, hotels, tours or your booking status.",
}


def parse_intent(transcript: str) -> Tuple[str, float, Dict[str, Any]]:
    """Deterministic keyword intent parsing. Returns (intent, confidence, slots).

    Confidence is the share of matched keywords for the winning intent,
    capped at 0.95 — keyword matching is not understanding, so we never
    claim 1.0.
    """
    text = (transcript or "").strip().lower()
    if not text:
        return "unknown", 0.0, {}
    best_intent = "unknown"
    best_hits = 0
    best_total = 1
    best_longest = 0
    for intent, bn_words, en_words in _INTENT_KEYWORDS:
        words = bn_words + en_words
        matched = [w for w in words if w.lower() in text]
        hits = len(matched)
        longest = max((len(w) for w in matched), default=0)
        # More hits win; ties go to the longest (most specific) matched phrase,
        # so "ফ্লাইট বুক" beats a bare "ফ্লাইট".
        if (hits, longest) > (best_hits, best_longest):
            best_intent, best_hits, best_total, best_longest = intent, hits, len(words), longest
    if best_hits == 0:
        return "unknown", 0.0, {}
    confidence = round(min(0.95, best_hits / max(1, best_total) + 0.4), 2)
    slots = _extract_slots(text)
    return best_intent, confidence, slots


_CITY_WORDS = ["ঢাকা", "কক্সবাজার", "চট্টগ্রাম", "সিলেট", "খুলনা", "রাজশাহী",
               "dhaka", "cox's bazar", "coxsbazar", "chattogram", "chittagong",
               "sylhet", "khulna", "rajshahi", "bandarban", "sajek"]


def _extract_slots(text: str) -> Dict[str, Any]:
    slots: Dict[str, Any] = {}
    for city in _CITY_WORDS:
        if city in text:
            slots.setdefault("cities", []).append(city)
    date_match = re.search(r"(\d{1,2})\s*(ডিসেম্বর|জানুয়ারি|ফেব্রুয়ারি|december|january|february)", text)
    if date_match:
        slots["date_hint"] = date_match.group(0)
    return slots


def build_response(intent: str, language: str) -> Tuple[str, str]:
    """Bangla-first response text plus English. Both are always produced so
    the client can render either locale."""
    return _RESPONSE_BN.get(intent, _RESPONSE_BN["unknown"]), _RESPONSE_EN.get(intent, _RESPONSE_EN["unknown"])


def requires_approval(intent: str) -> bool:
    return intent in SENSITIVE_INTENTS
