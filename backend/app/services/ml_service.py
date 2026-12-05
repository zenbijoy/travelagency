"""
Ultra-High Performance Multi-Stage Hybrid Tour Recommendation Engine (v4.0).
Engineered for Shopno Jatra Travel Ecosystem.

Architecture & Algorithmic Stack:
1. Natural Language & Banglish Intent Bridge: Integrates bilingual NLP entity extraction
   and semantic synonym expansion directly into the 40-parameter feature taxonomy.
2. Multi-Channel Stage-1 Retrieval + Reciprocal Rank Fusion (RRF):
   - Dense 40D Behavioral/Contextual BLAS GEMV + 64D Semantic Text Embeddings (or Qdrant HNSW)
   - Vectorized BM25+ Sparse Lexical Scorer (or Meilisearch Typo-Tolerant Search)
   - Batch Item-Item Collaborative Filtering via BLAS Level 3 GEMM
3. Dual Adaptive Exploration Bandits:
   - Decayed Beta-Binomial Thompson Sampling Bandit (regional cold-start priors)
   - Disjoint Contextual LinUCB Bandit (8D context-aware online ridge regression)
4. Free Microservice Context Enrichment (with Circuit Breakers & L1/Redis Cache):
   - Open-Meteo Forecast & Marine Swell Safety Guardrails
   - Komoot Photon (OSM) + Haversine Geodesic Distance & Proximity Scoring
   - Bangladesh Weekend (Fri-Sat) & Seasonal Calendar Intelligence
5. Maximal Marginal Relevance (MMR) Diversity + Anti-Clustering Slate Calibration
6. Strict Pydantic v2 Schema Compliance with confidence scores bounded in [0.0 - 1.0].
"""

from __future__ import annotations

import asyncio
from collections import Counter, OrderedDict, deque
import hashlib
import logging
import math
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

import numpy as np
import orjson
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.ml import (
    BanditArmState,
    BanditFeedbackRequest,
    CatalogItem,
    CatalogItemType,
    LinUCBArmState,
    MicroservicesHealthResponse,
    RecommendationFeatureTaxonomy,
    RecommendationRequest,
    RecommendationResponse,
    ScoreBreakdown,
    ScoredRecommendation,
)
from app.services.nlp_service import _SEMANTIC_BASIS, NLPService
from app.services.recommendation_microservices import (
    REGION_COORDINATES,
    RedisBanditAndCacheStore,
    calendar_client,
    geo_client,
    meilisearch_client,
    open_meteo_client,
    qdrant_client,
)

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. ADAPTIVE THOMPSON SAMPLING BANDIT (REGIONAL COLD-START)
# ==============================================================================

class ThompsonSamplingBandit:
    """
    Bayesian Multi-Armed Bandit using Conjugate Beta-Binomial Updating.
    Specialized for travel regional cold-start exploration across Bangladesh:
    - Cox's Bazar, Sylhet, Sajek Valley, Sundarbans (core priors)
    """

    DEFAULT_PRIORS: Dict[str, Dict[str, Any]] = {
        "coxs_bazar": {
            "name": "Cox's Bazar",
            "alpha": 85.0,
            "beta": 25.0,
            "description": "Longest sea beach, marine drive, and luxury coastal resorts",
        },
        "sylhet": {
            "name": "Sylhet",
            "alpha": 72.0,
            "beta": 26.0,
            "description": "Lush green tea gardens, Ratargul freshwater swamp, and Jaflong",
        },
        "sajek": {
            "name": "Sajek Valley",
            "alpha": 78.0,
            "beta": 28.0,
            "description": "Scenic cloud valley, cliffside eco-cottages, and mountain tranquility",
        },
        "sundarbans": {
            "name": "Sundarbans",
            "alpha": 58.0,
            "beta": 26.0,
            "description": "UNESCO mangrove biosphere, Royal Bengal Tiger safari, and river cruising",
        },
    }

    CITY_ARM_MAP: Dict[str, str] = {
        "coxs_bazar": "coxs_bazar",
        "coxsbazar": "coxs_bazar",
        "coxs_bazar_beach": "coxs_bazar",
        "saint_martins": "coxs_bazar",
        "st_martins": "coxs_bazar",
        "kuakata": "coxs_bazar",
        "sylhet": "sylhet",
        "sreemangal": "sylhet",
        "sajek": "sajek",
        "sajek_valley": "sajek",
        "bandarban": "sajek",
        "rangamati": "sajek",
        "sundarbans": "sundarbans",
        "khulna": "sundarbans",
        "paharpur": "sylhet",
        "rajshahi": "sylhet",
    }

    def __init__(self, random_seed: Optional[int] = 42) -> None:
        self._rng = np.random.default_rng(random_seed)
        self._arms: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._pull_counts: Dict[str, int] = {}
        self._reset_to_priors()

    def _reset_to_priors(self) -> None:
        """Initializes arms with calibrated regional travel priors."""
        for arm_id, meta in self.DEFAULT_PRIORS.items():
            self._arms[arm_id] = {
                "name": meta["name"],
                "alpha": float(meta["alpha"]),
                "beta": float(meta["beta"]),
                "description": meta["description"],
            }
            self._pull_counts[arm_id] = int(meta["alpha"] + meta["beta"])

    def resolve_arm(self, arm_id: str) -> str:
        normalized_arm = arm_id.lower().replace(" ", "_").replace("'", "")
        if normalized_arm in self._arms:
            return normalized_arm
        return self.CITY_ARM_MAP.get(normalized_arm, "coxs_bazar")

    def sample_arms(self) -> Dict[str, float]:
        """
        Draws a Monte Carlo sample from the Beta posterior theta_k ~ Beta(alpha_k, beta_k)
        for every regional arm.
        """
        samples: Dict[str, float] = {}
        for arm_id, arm in self._arms.items():
            draw = self._rng.beta(arm["alpha"], arm["beta"])
            samples[arm_id] = float(np.clip(draw, 0.0, 1.0))
        return samples

    def get_best_arm(self) -> Tuple[str, float]:
        """Draws samples and returns the winning arm (highest sampled value) and its score."""
        samples = self.sample_arms()
        best_arm = max(samples.items(), key=lambda kv: kv[1])
        return best_arm[0], best_arm[1]

    def update(self, arm_id: str, reward: float, decay: Optional[float] = 0.995) -> None:
        """
        Updates the Beta distribution posterior based on observed feedback with optional decay.
        """
        normalized_arm = self.resolve_arm(arm_id)
        arm = self._arms[normalized_arm]
        r = float(np.clip(reward, 0.0, 1.0))

        if decay is not None and 0.5 <= decay < 1.0 and self._pull_counts.get(normalized_arm, 0) > 150:
            arm["alpha"] = max(1.0, arm["alpha"] * decay + r)
            arm["beta"] = max(1.0, arm["beta"] * decay + (1.0 - r))
        else:
            arm["alpha"] += r
            arm["beta"] += (1.0 - r)

        self._pull_counts[normalized_arm] = self._pull_counts.get(normalized_arm, 0) + 1

    def get_arm_states(self) -> List[BanditArmState]:
        """Returns diagnostic snapshots of all bandit arms."""
        states: List[BanditArmState] = []
        for arm_id, arm in self._arms.items():
            a = arm["alpha"]
            b = arm["beta"]
            expected = a / (a + b) if (a + b) > 0 else 0.5
            states.append(
                BanditArmState(
                    arm_id=arm_id,
                    region_name=arm["name"],
                    alpha=round(a, 2),
                    beta=round(b, 2),
                    expected_value=round(float(expected), 4),
                    pulls_count=self._pull_counts.get(arm_id, 0),
                )
            )
        return sorted(states, key=lambda s: s.expected_value, reverse=True)


# ==============================================================================
# 2. DISJOINT CONTEXTUAL LINUCB BANDIT (8D FEATURE RIDGE REGRESSION)
# ==============================================================================

class ContextualLinUCBBandit:
    """
    Production Disjoint LinUCB Contextual Multi-Armed Bandit.
    Learns per-region linear reward weights theta_a = A_a^-1 b_a across an 8D context vector:
    [bias, budget_affinity, adventure_index, relaxation, family_factor, nature_affinity, weather, weekend]
    """

    CONTEXT_DIM = 8
    CONTEXT_LABELS = [
        "bias",
        "budget_affinity",
        "adventure_index",
        "relaxation",
        "family_factor",
        "nature_affinity",
        "weather",
        "weekend",
    ]

    REGION_META: Dict[str, Tuple[str, List[float]]] = {
        # Domain-calibrated warm priors (mu_prior) so day-1 behavior is sharp and continues learning online
        "coxs_bazar": ("Cox's Bazar", [0.45, 0.25, 0.05, 0.40, 0.30, -0.10, 0.25, 0.20]),
        "sylhet": ("Sylhet", [0.40, 0.15, 0.25, 0.35, 0.25, 0.35, 0.20, 0.15]),
        "sajek": ("Sajek Valley", [0.42, 0.10, 0.40, 0.30, 0.05, 0.45, 0.20, 0.25]),
        "sundarbans": ("Sundarbans", [0.35, 0.25, 0.45, 0.15, 0.10, 0.50, 0.25, 0.10]),
        "bandarban": ("Bandarban", [0.38, 0.05, 0.50, 0.20, -0.05, 0.50, 0.20, 0.20]),
        "saint_martins": ("Saint Martin's", [0.40, 0.20, 0.30, 0.40, 0.10, 0.30, 0.35, 0.20]),
        "kuakata": ("Kuakata", [0.32, 0.05, 0.15, 0.35, 0.25, 0.20, 0.25, 0.20]),
        "rajshahi": ("Rajshahi & Paharpur", [0.30, 0.05, 0.15, 0.20, 0.25, 0.15, 0.15, 0.15]),
    }

    def __init__(self, alpha: float = 0.25) -> None:
        self.alpha = alpha
        self._A: Dict[str, np.ndarray] = {}
        self._b: Dict[str, np.ndarray] = {}
        self._updates: Dict[str, int] = {}
        for region_id, (_, prior_theta) in self.REGION_META.items():
            # Regularized prior A = 2*I, b = 2*prior_theta so initial theta = prior_theta
            self._A[region_id] = np.eye(self.CONTEXT_DIM, dtype=np.float64) * 2.0
            self._b[region_id] = np.array(prior_theta, dtype=np.float64) * 2.0
            self._updates[region_id] = 0

    @staticmethod
    def extract_context(
        user_vec: np.ndarray,
        weather_score: float = 0.85,
        weekend_score: float = 0.5,
    ) -> np.ndarray:
        """Builds normalized 8D context vector from 40D taxonomy + real-time signals."""
        budget = float(user_vec[19])
        adventure = float(user_vec[30])
        relaxation = float(user_vec[31])
        family = float(max(user_vec[26], 1.0 - abs(user_vec[24] - 0.5) * 2.0))
        nature = float(1.0 - user_vec[29])  # 1.0 = pure nature
        return np.array(
            [1.0, budget, adventure, relaxation, family, nature, weather_score, weekend_score],
            dtype=np.float64,
        )

    def _normalize_region(self, region: str) -> str:
        norm = region.lower().replace(" ", "_").replace("'", "")
        if norm in self._A:
            return norm
        if norm in ("sreemangal",):
            return "sylhet"
        if norm in ("paharpur",):
            return "rajshahi"
        if norm in ("rangamati",):
            return "sajek"
        return "coxs_bazar"

    def score_region(self, region: str, context: np.ndarray) -> float:
        """Computes bounded UCB score in [0.0, 1.0] for (region, context)."""
        arm = self._normalize_region(region)
        A = self._A[arm]
        b = self._b[arm]
        A_inv = np.linalg.inv(A)
        theta = A_inv @ b
        mean_est = float(theta @ context)
        uncertainty = float(self.alpha * math.sqrt(max(0.0, float(context @ A_inv @ context))))
        raw_ucb = mean_est + uncertainty
        # Smooth logistic mapping centered around 0.5 -> bounded [0.0, 1.0]
        prob = 1.0 / (1.0 + math.exp(-2.2 * (raw_ucb - 0.5)))
        return float(np.clip(prob, 0.0, 1.0))

    def update(self, region: str, context: Sequence[float], reward: float) -> None:
        arm = self._normalize_region(region)
        x = np.asarray(context, dtype=np.float64).flatten()
        if len(x) != self.CONTEXT_DIM:
            return
        r = float(np.clip(reward, 0.0, 1.0))
        self._A[arm] += np.outer(x, x)
        self._b[arm] += r * x
        self._updates[arm] = self._updates.get(arm, 0) + 1

    def get_arm_states(self) -> List[LinUCBArmState]:
        states: List[LinUCBArmState] = []
        for arm_id, (region_name, _) in self.REGION_META.items():
            theta = np.linalg.solve(self._A[arm_id], self._b[arm_id])
            weights = {
                label: round(float(val), 4)
                for label, val in zip(self.CONTEXT_LABELS, theta)
            }
            states.append(
                LinUCBArmState(
                    arm_id=arm_id,
                    region_name=region_name,
                    updates_count=self._updates.get(arm_id, 0),
                    theta_norm=round(float(np.linalg.norm(theta)), 4),
                    top_context_weights=weights,
                )
            )
        return sorted(states, key=lambda s: s.updates_count, reverse=True)


# ==============================================================================
# 3. ULTRA-FAST VECTORIZATION, SEMANTIC ENCODER & BM25+ LEXICAL SCORER
# ==============================================================================

class FeatureVectorEngine:
    """
    Manages vector construction, validation, normalization, and projection
    for the 40-parameter real-time travel taxonomy with zero-allocation BLAS math.
    """

    DIMENSION: int = 40

    @classmethod
    def to_vector(
        cls,
        features: Optional[Union[RecommendationFeatureTaxonomy, Dict[str, float], Sequence[float]]] = None,
    ) -> np.ndarray:
        """
        Converts diverse input representations into a strictly validated
        (40,) float64 NumPy array with values bounded in [0.0, 1.0].
        """
        if features is None:
            taxonomy = RecommendationFeatureTaxonomy()
            return taxonomy.to_vector()

        if isinstance(features, RecommendationFeatureTaxonomy):
            return features.to_vector()

        if isinstance(features, (list, tuple, np.ndarray)):
            arr = np.asarray(features, dtype=np.float64).flatten()
            if len(arr) != cls.DIMENSION:
                padded = np.zeros(cls.DIMENSION, dtype=np.float64)
                copy_len = min(len(arr), cls.DIMENSION)
                padded[:copy_len] = arr[:copy_len]
                arr = padded
            return np.clip(arr, 0.0, 1.0)

        if isinstance(features, dict):
            sanitized = {}
            for k in RecommendationFeatureTaxonomy.get_parameter_keys():
                if k in features:
                    try:
                        sanitized[k] = float(np.clip(float(features[k]), 0.0, 1.0))
                    except (ValueError, TypeError):
                        pass
            taxonomy = RecommendationFeatureTaxonomy(**sanitized)
            return taxonomy.to_vector()

        raise TypeError(f"Unsupported features type: {type(features)}")

    @classmethod
    def normalize_vector(cls, v: np.ndarray) -> np.ndarray:
        norm = np.linalg.norm(v)
        if norm < 1e-9:
            return np.zeros_like(v)
        return v / norm

    @classmethod
    def normalize_matrix(cls, M: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(M, axis=1, keepdims=True)
        norms = np.where(norms < 1e-9, 1.0, norms)
        return M / norms

    @classmethod
    def compute_cosine_similarity(
        cls,
        user_vector: np.ndarray,
        catalog_matrix: np.ndarray,
    ) -> np.ndarray:
        u = np.asarray(user_vector, dtype=np.float64).flatten()
        C = np.asarray(catalog_matrix, dtype=np.float64)

        if C.ndim != 2 or C.shape[1] != cls.DIMENSION:
            raise ValueError(f"Catalog matrix must have shape (N, {cls.DIMENSION}), got {C.shape}")

        u_norm = np.linalg.norm(u)
        if u_norm < 1e-9:
            return np.zeros(C.shape[0], dtype=np.float64)

        u_unit = u / u_norm
        c_norms = np.linalg.norm(C, axis=1)
        c_norms = np.where(c_norms < 1e-9, 1.0, c_norms)

        similarities = (C @ u_unit) / c_norms
        return np.clip(similarities, 0.0, 1.0)


class SemanticTextEncoder:
    """
    Deterministic 64D Semantic Text Embedding Engine.
    Combines 16D Travel Vibe Latent Basis (from nlp_service._SEMANTIC_BASIS)
    with 48D signed feature-hashed word & character trigram projections.
    Total hybrid vector with 40D taxonomy = 104D (stored in Qdrant or NumPy).
    """

    SEMANTIC_DIM = 64
    HASH_DIM = 48
    BASIS_DIM = 16

    @staticmethod
    def tokenize(text: str) -> List[str]:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
        return [t for t in cleaned.split() if len(t) >= 2]

    @classmethod
    def encode(cls, text: str, extra_tokens: Optional[Sequence[str]] = None) -> np.ndarray:
        tokens = cls.tokenize(text)
        if extra_tokens:
            for et in extra_tokens:
                tokens.extend(cls.tokenize(et))

        if not tokens:
            return np.zeros(cls.SEMANTIC_DIM, dtype=np.float64)

        basis_vec = np.zeros(cls.BASIS_DIM, dtype=np.float64)
        hash_vec = np.zeros(cls.HASH_DIM, dtype=np.float64)

        for tok in tokens:
            if tok in _SEMANTIC_BASIS:
                basis_vec += np.asarray(_SEMANTIC_BASIS[tok], dtype=np.float64)

            # Signed murmur-style blake2b projection for word + char 3-grams
            grams = [tok]
            if len(tok) >= 4:
                grams.extend(tok[i : i + 3] for i in range(len(tok) - 2))
            for g in grams:
                digest = hashlib.blake2b(g.encode("utf-8"), digest_size=4).digest()
                bucket = int.from_bytes(digest[:2], "little") % cls.HASH_DIM
                sign = 1.0 if (digest[2] & 1) == 0 else -1.0
                weight = 1.0 if g == tok else 0.35
                hash_vec[bucket] += sign * weight

        # Weight semantic vibe basis slightly higher for travel intent alignment
        b_norm = np.linalg.norm(basis_vec)
        if b_norm > 1e-9:
            basis_vec = (basis_vec / b_norm) * 1.25

        h_norm = np.linalg.norm(hash_vec)
        if h_norm > 1e-9:
            hash_vec = hash_vec / h_norm

        combined = np.concatenate([basis_vec, hash_vec])
        return FeatureVectorEngine.normalize_vector(combined)


class BM25PlusScorer:
    """
    In-memory BM25+ Sparse Lexical Retrieval Engine (fallback & fusion partner for Meilisearch).
    Parameters: k1=1.5, b=0.75, delta=1.0
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75, delta: float = 1.0) -> None:
        self.k1 = k1
        self.b = b
        self.delta = delta
        self._doc_tfs: List[Counter[str]] = []
        self._doc_lens: List[int] = []
        self._avg_len: float = 1.0
        self._idf: Dict[str, float] = {}

    def fit(self, documents: Sequence[str]) -> None:
        self._doc_tfs = []
        self._doc_lens = []
        df: Counter[str] = Counter()

        for doc in documents:
            toks = SemanticTextEncoder.tokenize(doc)
            tf = Counter(toks)
            self._doc_tfs.append(tf)
            self._doc_lens.append(len(toks))
            for term in tf.keys():
                df[term] += 1

        n_docs = max(1, len(documents))
        self._avg_len = sum(self._doc_lens) / n_docs if self._doc_lens else 1.0
        self._avg_len = max(1.0, self._avg_len)
        self._idf = {
            term: math.log((n_docs + 1.0) / (freq + 0.5)) + 1.0
            for term, freq in df.items()
        }

    def score_batch(self, candidate_indices: Sequence[int], query_terms: Sequence[str]) -> np.ndarray:
        if not query_terms or not candidate_indices:
            return np.zeros(len(candidate_indices), dtype=np.float64)

        unique_terms = list(dict.fromkeys(t.lower() for t in query_terms if t))
        scores = np.zeros(len(candidate_indices), dtype=np.float64)

        for pos, doc_idx in enumerate(candidate_indices):
            tf_map = self._doc_tfs[doc_idx]
            dl = self._doc_lens[doc_idx]
            norm_len = 1.0 - self.b + self.b * (dl / self._avg_len)
            s = 0.0
            for term in unique_terms:
                tf = tf_map.get(term, 0)
                if tf > 0:
                    idf = self._idf.get(term, 0.8)
                    tf_norm = ((tf * (self.k1 + 1.0)) / (tf + self.k1 * norm_len)) + self.delta
                    s += idf * tf_norm
            scores[pos] = s

        max_s = float(np.max(scores)) if len(scores) > 0 else 0.0
        if max_s > 1e-9:
            scores = scores / max_s
        return np.clip(scores, 0.0, 1.0)


# ==============================================================================
# 4. ENRICHED BANGLADESH NATIONAL TOUR, HOTEL & DESTINATION CATALOG
# ==============================================================================

def build_seed_catalog() -> List[CatalogItem]:
    """
    Constructs a comprehensive national catalog of premier destinations, resorts,
    and guided tour packages across Bangladesh.
    """
    items: List[CatalogItem] = [
        # ─── Cox's Bazar ────────────────────────────────────────────────────────
        CatalogItem(
            id="dest-coxs-bazar",
            name="Cox's Bazar Long Beach & Marine Drive",
            item_type=CatalogItemType.DESTINATION,
            city="Cox's Bazar",
            region="coxs_bazar",
            description="The world's longest unbroken natural sea beach, sunset points, and scenic ocean drive.",
            price=0.0,
            rating=4.8,
            reviews_count=1240,
            duration_days=3,
            latitude=21.4272,
            longitude=92.0058,
            highlights=["120 km natural sand beach", "Marine Drive highway", "Inani coral stones"],
            image_url="https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=800",
            tags=["beach", "sunset", "marine_drive", "seafood", "nature", "family"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                month_of_year=0.0,
                day_of_week=0.8,
                time_of_day=0.7,
                is_holiday_or_weekend=0.9,
                temperature_celsius=0.48,
                precipitation_probability=0.05,
                humidity=0.45,
                uv_index=0.6,
                historical_dwell_time=0.85,
                search_velocity=0.9,
                click_through_rate=0.75,
                conversion_rate=0.4,
                review_sentiment_affinity=0.9,
                budget_affinity=0.6,
                discount_sensitivity=0.6,
                companion_type=0.5,
                party_size=0.4,
                has_children=0.7,
                nature_vs_urban_affinity=0.25,
                adventure_index=0.4,
                relaxation_wellness_affinity=0.85,
                culinary_food_affinity=0.85,
                nightlife_entertainment_affinity=0.7,
                distance_from_origin=0.65,
                transport_accessibility=0.95,
                amenity_density_score=0.9,
            ),
        ),
        CatalogItem(
            id="hotel-coxs-bazar-sea-pearl",
            name="Sea Pearl Beach Resort & Spa",
            item_type=CatalogItemType.HOTEL,
            city="Cox's Bazar",
            region="coxs_bazar",
            description="5-Star luxury beachfront resort with private beach, water park, and ocean-facing suites.",
            price=9500.0,
            rating=4.9,
            reviews_count=850,
            duration_days=2,
            latitude=21.2356,
            longitude=92.0494,
            highlights=["Private Inani beachfront", "Infinity pool & spa", "Family water park"],
            image_url="https://images.unsplash.com/photo-1566073771259-6a8506099945?w=800",
            tags=["5_star", "spa", "private_beach", "pool", "luxury", "family", "quiet"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                budget_affinity=0.9,
                discount_sensitivity=0.35,
                spending_velocity=0.85,
                companion_type=0.4,
                party_size=0.3,
                has_children=0.8,
                relaxation_wellness_affinity=0.95,
                culinary_food_affinity=0.9,
                amenity_density_score=0.98,
                transport_accessibility=0.9,
                cancellation_flexibility=0.85,
                inventory_scarcity_pressure=0.65,
            ),
        ),
        CatalogItem(
            id="tour-coxs-bazar-inani-himchari",
            name="Himchari Waterfalls & Inani Coral Beach Sunset Safari",
            item_type=CatalogItemType.TOUR,
            city="Cox's Bazar",
            region="coxs_bazar",
            description="Open-top 4x4 Chander Gari tour along Marine Drive, coral reefs, and Himchari hills.",
            price=2400.0,
            rating=4.7,
            reviews_count=420,
            duration_days=1,
            latitude=21.3516,
            longitude=92.0258,
            highlights=["Marine Drive 4x4 safari", "Himchari viewpoint", "Inani sunset photography"],
            image_url="https://images.unsplash.com/photo-1544644181-1484b3fdfc62?w=800",
            tags=["chander_gari", "adventure", "marine_drive", "coral_beach", "sunset", "budget"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                budget_affinity=0.35,
                companion_type=0.7,
                adventure_index=0.7,
                relaxation_wellness_affinity=0.6,
                nature_vs_urban_affinity=0.2,
                transport_accessibility=0.8,
                amenity_density_score=0.6,
            ),
        ),
        CatalogItem(
            id="tour-coxs-bazar-parasailing-luxury",
            name="Cox's Bazar Coastal Luxury Escape & Parasailing",
            item_type=CatalogItemType.TOUR,
            city="Cox's Bazar",
            region="coxs_bazar",
            description="3-day guided coastal tour with private AC transfers, beachfront resort stay, and tandem parasailing.",
            price=14500.0,
            rating=4.9,
            reviews_count=315,
            duration_days=3,
            latitude=21.4272,
            longitude=92.0058,
            highlights=["Tandem parasailing", "Sunset yacht cruise", "Seafood tasting platter"],
            image_url="https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=800",
            tags=["luxury", "beach", "parasailing", "couple", "honeymoon", "seafood"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                budget_affinity=0.82,
                companion_type=0.25,
                adventure_index=0.68,
                relaxation_wellness_affinity=0.88,
                culinary_food_affinity=0.9,
                nature_vs_urban_affinity=0.25,
                transport_accessibility=0.95,
                amenity_density_score=0.9,
            ),
        ),

        # ─── Sylhet & Sreemangal ────────────────────────────────────────────────
        CatalogItem(
            id="dest-sylhet-ratargul",
            name="Sylhet Tea Estates & Ratargul Swamp Forest",
            item_type=CatalogItemType.DESTINATION,
            city="Sylhet",
            region="sylhet",
            description="Lush carpeted tea gardens, freshwater swamp canoeing, and crystal turquoise waters.",
            price=0.0,
            rating=4.8,
            reviews_count=980,
            duration_days=3,
            latitude=25.0029,
            longitude=91.9261,
            highlights=["Ratargul swamp boat ride", "Jaflong zero point", "Malnicherra tea estate"],
            image_url="https://images.unsplash.com/photo-1596895111956-bf1cf0599ce5?w=800",
            tags=["tea_garden", "swamp_forest", "canoeing", "waterfall", "nature", "quiet"],
            features=RecommendationFeatureTaxonomy(
                season=0.3,
                month_of_year=0.5,
                precipitation_probability=0.4,
                humidity=0.7,
                historical_dwell_time=0.8,
                search_velocity=0.75,
                budget_affinity=0.55,
                nature_vs_urban_affinity=0.1,
                adventure_index=0.65,
                relaxation_wellness_affinity=0.9,
                cultural_heritage_affinity=0.75,
                culinary_food_affinity=0.7,
                distance_from_origin=0.4,
                transport_accessibility=0.85,
                amenity_density_score=0.75,
            ),
        ),
        CatalogItem(
            id="hotel-sylhet-grand-sultan",
            name="Grand Sylhet Hotel & Resort",
            item_type=CatalogItemType.HOTEL,
            city="Sylhet",
            region="sylhet",
            description="5-Star opulent resort with rooftop infinity pool, golf simulator, and 360-degree hill views.",
            price=8200.0,
            rating=4.8,
            reviews_count=510,
            duration_days=2,
            latitude=24.9096,
            longitude=91.8722,
            highlights=["Rooftop infinity pool", "Tea valley panorama", "Wellness spa"],
            image_url="https://images.unsplash.com/photo-1571896349842-33c89424de2d?w=800",
            tags=["5_star", "infinity_pool", "tea_hills", "spa", "fine_dining", "family"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.85,
                spending_velocity=0.8,
                companion_type=0.4,
                has_children=0.7,
                relaxation_wellness_affinity=0.92,
                amenity_density_score=0.95,
                nature_vs_urban_affinity=0.35,
                cancellation_flexibility=0.8,
            ),
        ),
        CatalogItem(
            id="tour-sylhet-lalakhal-jaflong",
            name="Lalakhal Emerald River Boat Safari & Jaflong Zero Point",
            item_type=CatalogItemType.TOUR,
            city="Sylhet",
            region="sylhet",
            description="Cruise down the emerald-blue waters of Lalakhal and explore Khasi tribal villages.",
            price=3100.0,
            rating=4.7,
            reviews_count=360,
            duration_days=1,
            latitude=25.1072,
            longitude=92.1763,
            highlights=["Emerald river boat", "Jaflong stone bed", "Khasi village walk"],
            image_url="https://images.unsplash.com/photo-1506744038136-46273834b3fb?w=800",
            tags=["boat_cruise", "emerald_river", "tribal_culture", "jaflong", "family"],
            features=RecommendationFeatureTaxonomy(
                nature_vs_urban_affinity=0.15,
                adventure_index=0.7,
                relaxation_wellness_affinity=0.75,
                cultural_heritage_affinity=0.8,
                budget_affinity=0.4,
                has_children=0.6,
                transport_accessibility=0.75,
            ),
        ),
        CatalogItem(
            id="tour-sreemangal-tea-rainforest",
            name="Sreemangal Lawachara Rainforest & Tea Cycling Retreat",
            item_type=CatalogItemType.TOUR,
            city="Sreemangal",
            region="sylhet",
            description="2-day tranquil eco-tour through Lawachara rainforest, Baikka Beel bird sanctuary, and tea trails.",
            price=5800.0,
            rating=4.9,
            reviews_count=410,
            duration_days=2,
            latitude=24.3065,
            longitude=91.7296,
            highlights=["Lawachara gibbon trail", "7-layer tea tasting", "Baikka Beel birdwatching"],
            image_url="https://images.unsplash.com/photo-1501785888041-af3ef285b470?w=800",
            tags=["quiet", "serene", "tea_garden", "rainforest", "cycling", "eco", "family"],
            features=RecommendationFeatureTaxonomy(
                nature_vs_urban_affinity=0.08,
                adventure_index=0.6,
                relaxation_wellness_affinity=0.92,
                cultural_heritage_affinity=0.78,
                culinary_food_affinity=0.82,
                budget_affinity=0.48,
                has_children=0.7,
                has_senior_citizens=0.6,
                transport_accessibility=0.88,
            ),
        ),

        # ─── Sajek Valley ──────────────────────────────────────────────────────
        CatalogItem(
            id="dest-sajek-valley",
            name="Sajek Valley - Kingdom of Clouds",
            item_type=CatalogItemType.DESTINATION,
            city="Sajek Valley",
            region="sajek",
            description="Floating clouds over verdant hill peaks, indigenous bamboo cottages, and starry night skies.",
            price=0.0,
            rating=4.9,
            reviews_count=1450,
            duration_days=3,
            latitude=23.3814,
            longitude=92.2938,
            highlights=["Cloud sea sunrise", "Konglak Hill peak", "Ruilui Para ridge"],
            image_url="https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?w=800",
            tags=["clouds", "hills", "eco_cottage", "adventure", "stargazing", "quiet"],
            features=RecommendationFeatureTaxonomy(
                season=0.1,
                month_of_year=0.1,
                day_of_week=0.9,
                historical_dwell_time=0.9,
                search_velocity=0.88,
                budget_affinity=0.45,
                discount_sensitivity=0.4,
                companion_type=0.55,
                nature_vs_urban_affinity=0.05,
                adventure_index=0.8,
                relaxation_wellness_affinity=0.88,
                nightlife_entertainment_affinity=0.5,
                culinary_food_affinity=0.75,
                distance_from_origin=0.55,
                transport_accessibility=0.6,
                amenity_density_score=0.6,
            ),
        ),
        CatalogItem(
            id="hotel-sajek-meghpunji",
            name="Meghpunji Eco Resort",
            item_type=CatalogItemType.HOTEL,
            city="Sajek Valley",
            region="sajek",
            description="Premier cliffside wooden cottage with private glass balconies directly over the sea of clouds.",
            price=5500.0,
            rating=4.9,
            reviews_count=480,
            duration_days=2,
            latitude=23.3820,
            longitude=92.2945,
            highlights=["Cloud-facing balcony", "Bamboo architecture", "Evening stargazing deck"],
            image_url="https://images.unsplash.com/photo-1520250497591-112f2f40a3f4?w=800",
            tags=["eco_resort", "cloud_view", "private_balcony", "cliffside", "romantic", "quiet"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.6,
                companion_type=0.25,
                nature_vs_urban_affinity=0.05,
                relaxation_wellness_affinity=0.95,
                adventure_index=0.6,
                amenity_density_score=0.7,
                inventory_scarcity_pressure=0.9,
            ),
        ),
        CatalogItem(
            id="tour-sajek-konglak-trek",
            name="Konglak Peak Sunrise Trek & Bamboo Cuisine Experience",
            item_type=CatalogItemType.TOUR,
            city="Sajek Valley",
            region="sajek",
            description="Early morning trek to highest peak of Sajek followed by authentic Lusai tribal bamboo dining.",
            price=4200.0,
            rating=4.8,
            reviews_count=320,
            duration_days=2,
            latitude=23.3845,
            longitude=92.2921,
            highlights=["Chander Gari hill ride", "Konglak sunrise trek", "Bamboo chicken dinner"],
            image_url="https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=800",
            tags=["trekking", "sunrise", "tribal_food", "bamboo_chicken", "budget", "clouds"],
            features=RecommendationFeatureTaxonomy(
                nature_vs_urban_affinity=0.05,
                adventure_index=0.85,
                cultural_heritage_affinity=0.85,
                culinary_food_affinity=0.85,
                budget_affinity=0.35,
            ),
        ),

        # ─── Sundarbans ────────────────────────────────────────────────────────
        CatalogItem(
            id="dest-sundarbans",
            name="Sundarbans UNESCO World Heritage Mangrove Forest",
            item_type=CatalogItemType.DESTINATION,
            city="Sundarbans",
            region="sundarbans",
            description="Largest tidal halophytic mangrove forest on earth, home of the Royal Bengal Tiger and spotted deer.",
            price=0.0,
            rating=4.9,
            reviews_count=790,
            duration_days=3,
            latitude=21.9497,
            longitude=89.1833,
            highlights=["Kotka wildlife watchtower", "Tidal creek rowing", "UNESCO biosphere"],
            image_url="https://images.unsplash.com/photo-1547471080-7cc2caa01a7e?w=800",
            tags=["unesco", "mangrove", "bengal_tiger", "boat_safari", "ecotourism", "wildlife"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                month_of_year=0.0,
                historical_dwell_time=0.85,
                search_velocity=0.65,
                budget_affinity=0.7,
                nature_vs_urban_affinity=0.02,
                adventure_index=0.9,
                relaxation_wellness_affinity=0.75,
                cultural_heritage_affinity=0.7,
                distance_from_origin=0.5,
                transport_accessibility=0.55,
                amenity_density_score=0.55,
            ),
        ),
        CatalogItem(
            id="hotel-sundarbans-tiger-camp",
            name="Sundarbans Eco Safari Cruise Ship & Lodge",
            item_type=CatalogItemType.HOTEL,
            city="Sundarbans",
            region="sundarbans",
            description="Luxury river cruise ship cabins with panoramic river decks, armed forest guards, and naturalists.",
            price=12500.0,
            rating=4.8,
            reviews_count=230,
            duration_days=3,
            latitude=22.4667,
            longitude=89.6000,
            highlights=["AC vessel cabins", "Full-board onboard chef", "Naturalist expedition"],
            image_url="https://images.unsplash.com/photo-1544644181-1484b3fdfc62?w=800",
            tags=["river_cruise", "cabin", "safari", "all_inclusive", "ecotourism", "luxury"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.9,
                spending_velocity=0.9,
                companion_type=0.5,
                nature_vs_urban_affinity=0.02,
                adventure_index=0.88,
                relaxation_wellness_affinity=0.8,
                amenity_density_score=0.7,
                inventory_scarcity_pressure=0.85,
            ),
        ),
        CatalogItem(
            id="tour-sundarbans-kotka-safari",
            name="3-Day Deep Forest Kotka Wildlife Safari & Dolphin Watching",
            item_type=CatalogItemType.TOUR,
            city="Sundarbans",
            region="sundarbans",
            description="Deep exploration of Kotka wildlife sanctuary, Jamtola sea beach walk, and canal silent rowing.",
            price=14500.0,
            rating=4.9,
            reviews_count=310,
            duration_days=3,
            latitude=21.8497,
            longitude=89.7833,
            highlights=["Kotka tiger trail", "Jamtola beach", "Irrawaddy dolphin spotting"],
            image_url="https://images.unsplash.com/photo-1516426122078-c23e76319801?w=800",
            tags=["wildlife", "safari", "dolphin", "kotka_beach", "birdwatching", "cruise"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.8,
                nature_vs_urban_affinity=0.01,
                adventure_index=0.95,
                relaxation_wellness_affinity=0.7,
                cultural_heritage_affinity=0.6,
                transport_accessibility=0.5,
            ),
        ),

        # ─── Bandarban ─────────────────────────────────────────────────────────
        CatalogItem(
            id="dest-bandarban-nilgiri",
            name="Bandarban Highland Peaks & Nilgiri Cloudscape",
            item_type=CatalogItemType.DESTINATION,
            city="Bandarban",
            region="bandarban",
            description="Highest motorable hilltop in Bangladesh with panoramic views of cloud blankets and tribal valleys.",
            price=0.0,
            rating=4.9,
            reviews_count=920,
            duration_days=3,
            latitude=22.1953,
            longitude=92.2184,
            highlights=["Nilgiri cloud viewpoint", "Boga Lake trek", "Golden Buddha Temple"],
            image_url="https://images.unsplash.com/photo-1506744038136-46273834b3fb?w=800",
            tags=["clouds", "mountain_peaks", "nilgiri", "boga_lake", "trekking", "quiet"],
            features=RecommendationFeatureTaxonomy(
                season=0.1,
                budget_affinity=0.55,
                nature_vs_urban_affinity=0.04,
                adventure_index=0.9,
                relaxation_wellness_affinity=0.85,
                cultural_heritage_affinity=0.8,
                distance_from_origin=0.6,
                transport_accessibility=0.65,
                amenity_density_score=0.65,
            ),
        ),
        CatalogItem(
            id="hotel-bandarban-nilgiri-resort",
            name="Nilgiri Hilltop Eco Resort",
            item_type=CatalogItemType.HOTEL,
            city="Bandarban",
            region="bandarban",
            description="Exclusive cliffside cottages 2,200 feet above sea level surrounded by clouds and sunrise vistas.",
            price=7500.0,
            rating=4.8,
            reviews_count=340,
            duration_days=2,
            latitude=21.9117,
            longitude=92.3238,
            highlights=["2200 ft elevation", "Sunrise cloud deck", "Private hill cottage"],
            image_url="https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?w=800",
            tags=["hill_resort", "cloud_vistas", "cliffside", "peaceful", "quiet", "romantic"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.75,
                relaxation_wellness_affinity=0.95,
                nature_vs_urban_affinity=0.05,
                adventure_index=0.7,
                amenity_density_score=0.75,
                inventory_scarcity_pressure=0.92,
            ),
        ),
        CatalogItem(
            id="tour-bandarban-boga-lake-trek",
            name="Boga Lake & Keokradong Peak Wilderness Trek",
            item_type=CatalogItemType.TOUR,
            city="Bandarban",
            region="bandarban",
            description="Challenging guided expedition to the volcanic caldera of Boga Lake and Keokradong summit.",
            price=5200.0,
            rating=4.9,
            reviews_count=270,
            duration_days=3,
            latitude=21.9810,
            longitude=92.4694,
            highlights=["Boga Lake camp", "Keokradong summit", "Bawm tribal hospitality"],
            image_url="https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=800",
            tags=["extreme_trekking", "boga_lake", "volcano", "keokradong", "adventure"],
            features=RecommendationFeatureTaxonomy(
                adventure_index=0.98,
                nature_vs_urban_affinity=0.01,
                relaxation_wellness_affinity=0.5,
                cultural_heritage_affinity=0.75,
                budget_affinity=0.45,
            ),
        ),
        CatalogItem(
            id="tour-bandarban-debotakhum-kayak",
            name="Debotakhum Gorge Bamboo Rafting & Scenic Hill Tour",
            item_type=CatalogItemType.TOUR,
            city="Bandarban",
            region="bandarban",
            description="Guided canyon rafting through crystal-clear emerald waters of Debotakhum in Roangchhari.",
            price=3900.0,
            rating=4.8,
            reviews_count=295,
            duration_days=2,
            latitude=22.1725,
            longitude=92.3412,
            highlights=["Debotakhum gorge", "Bamboo raft & kayak", "Shilbandha falls"],
            image_url="https://images.unsplash.com/photo-1501785888041-af3ef285b470?w=800",
            tags=["canyon", "rafting", "kayak", "waterfall", "adventure", "budget"],
            features=RecommendationFeatureTaxonomy(
                adventure_index=0.92,
                nature_vs_urban_affinity=0.03,
                relaxation_wellness_affinity=0.62,
                cultural_heritage_affinity=0.65,
                budget_affinity=0.32,
            ),
        ),

        # ─── Saint Martin's Island ─────────────────────────────────────────────
        CatalogItem(
            id="dest-saint-martins",
            name="Saint Martin's Coral Island & Chera Dwip",
            item_type=CatalogItemType.DESTINATION,
            city="Saint Martin",
            region="saint_martins",
            description="Bangladesh's only coral island with turquoise Caribbean-style waters and coconut groves.",
            price=0.0,
            rating=4.8,
            reviews_count=1100,
            duration_days=3,
            latitude=20.6272,
            longitude=92.3217,
            highlights=["Chera Dwip coral reefs", "Coconut grove cycling", "Starry beach nights"],
            image_url="https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=800",
            tags=["coral_island", "snorkeling", "chera_dwip", "seafood", "beach"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                budget_affinity=0.6,
                nature_vs_urban_affinity=0.08,
                adventure_index=0.8,
                relaxation_wellness_affinity=0.92,
                culinary_food_affinity=0.9,
                distance_from_origin=0.75,
                transport_accessibility=0.5,
                amenity_density_score=0.7,
            ),
        ),
        CatalogItem(
            id="hotel-saint-martins-blue-marine",
            name="Blue Marine Coral Resort",
            item_type=CatalogItemType.HOTEL,
            city="Saint Martin",
            region="saint_martins",
            description="Seaside eco-resort on the western beach with private sea-facing verandas and fresh seafood barbecue.",
            price=6800.0,
            rating=4.7,
            reviews_count=390,
            duration_days=2,
            latitude=20.6285,
            longitude=92.3204,
            highlights=["West beach sunset", "Fresh coral seafood BBQ", "Sea-facing veranda"],
            image_url="https://images.unsplash.com/photo-1566073771259-6a8506099945?w=800",
            tags=["beachfront", "coral_view", "bbq", "island_vibe", "romantic"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.7,
                relaxation_wellness_affinity=0.92,
                nature_vs_urban_affinity=0.05,
                amenity_density_score=0.8,
                inventory_scarcity_pressure=0.88,
            ),
        ),
        CatalogItem(
            id="tour-saint-martins-coral-snorkeling",
            name="Saint Martin's & Chera Dwip Coral Snorkeling Expedition",
            item_type=CatalogItemType.TOUR,
            city="Saint Martin",
            region="saint_martins",
            description="Guided Bay of Bengal cruise, Chera Dwip reef snorkeling, and sunset coral beach seafood feast.",
            price=8900.0,
            rating=4.8,
            reviews_count=460,
            duration_days=3,
            latitude=20.6272,
            longitude=92.3217,
            highlights=["Bay cruise", "Coral snorkeling", "Chera Dwip kayak"],
            image_url="https://images.unsplash.com/photo-1519046904884-53103b34b206?w=800",
            tags=["snorkeling", "island", "cruise", "seafood", "beach", "adventure"],
            features=RecommendationFeatureTaxonomy(
                season=0.0,
                budget_affinity=0.62,
                adventure_index=0.82,
                relaxation_wellness_affinity=0.88,
                culinary_food_affinity=0.92,
                nature_vs_urban_affinity=0.08,
                transport_accessibility=0.5,
            ),
        ),

        # ─── Kuakata & Rajshahi Heritage ──────────────────────────────────────
        CatalogItem(
            id="tour-kuakata-sunrise-sunset",
            name="Kuakata Dual Sunrise-Sunset & Fatrar Char Boat Tour",
            item_type=CatalogItemType.TOUR,
            city="Kuakata",
            region="kuakata",
            description="2-day coastal retreat to the Daughter of the Sea featuring sunrise, sunset, and mangrove island hopping.",
            price=4800.0,
            rating=4.6,
            reviews_count=210,
            duration_days=2,
            latitude=21.8167,
            longitude=90.1194,
            highlights=["Sunrise & sunset from same beach", "Fatrar Char mangrove", "Rakhine heritage"],
            image_url="https://images.unsplash.com/photo-1519046904884-53103b34b206?w=800",
            tags=["beach", "sunrise", "sunset", "quiet", "family", "budget"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.38,
                companion_type=0.5,
                has_children=0.75,
                has_senior_citizens=0.7,
                relaxation_wellness_affinity=0.85,
                cultural_heritage_affinity=0.65,
                nature_vs_urban_affinity=0.15,
            ),
        ),
        CatalogItem(
            id="tour-paharpur-heritage-trail",
            name="Paharpur Buddhist Vihara & Mahasthangarh Heritage Trail",
            item_type=CatalogItemType.TOUR,
            city="Rajshahi",
            region="rajshahi",
            description="2-day UNESCO archaeological tour exploring 8th-century Somapura Mahavihara, Puthia temples, and Padma river sunset.",
            price=4500.0,
            rating=4.7,
            reviews_count=185,
            duration_days=2,
            latitude=25.0312,
            longitude=88.9767,
            highlights=["UNESCO Somapura Vihara", "Mahasthangarh citadel", "Puthia terracotta temples"],
            image_url="https://images.unsplash.com/photo-1582650625119-3a31f8fa2699?w=800",
            tags=["unesco", "heritage", "history", "archaeology", "cultural", "budget", "family"],
            features=RecommendationFeatureTaxonomy(
                budget_affinity=0.35,
                companion_type=0.5,
                has_children=0.6,
                has_senior_citizens=0.8,
                cultural_heritage_affinity=0.98,
                relaxation_wellness_affinity=0.7,
                adventure_index=0.3,
                nature_vs_urban_affinity=0.45,
                transport_accessibility=0.85,
            ),
        ),
    ]
    return items


# ==============================================================================
# 5. IN-MEMORY LRU CACHE WITH TTL (SUB-MILLISECOND RETRIEVAL)
# ==============================================================================

class MemoryCacheEntry:
    __slots__ = ("key", "response", "expires_at", "accessed_at")

    def __init__(self, key: str, response: RecommendationResponse, ttl_seconds: float) -> None:
        self.key = key
        self.response = response
        self.expires_at = time.time() + ttl_seconds
        self.accessed_at = time.time()


class FastRecommendationCache:
    """Thread-safe LRU Cache with TTL for sub-millisecond response caching."""

    def __init__(self, capacity: int = 500, ttl_seconds: float = 600.0) -> None:
        self.capacity = capacity
        self.ttl_seconds = ttl_seconds
        self._cache: OrderedDict[str, MemoryCacheEntry] = OrderedDict()
        self._lock = asyncio.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[RecommendationResponse]:
        entry = self._cache.get(key)
        if entry is None:
            self.misses += 1
            return None

        now = time.time()
        if now > entry.expires_at:
            del self._cache[key]
            self.misses += 1
            return None

        self._cache.move_to_end(key)
        entry.accessed_at = now
        self.hits += 1
        return entry.response

    def set(self, key: str, response: RecommendationResponse) -> None:
        if key in self._cache:
            del self._cache[key]
        elif len(self._cache) >= self.capacity:
            self._cache.popitem(last=False)

        self._cache[key] = MemoryCacheEntry(key, response, self.ttl_seconds)

    def clear(self) -> None:
        self._cache.clear()


# ==============================================================================
# 6. PRODUCTION MULTI-STAGE HYBRID TOUR RECOMMENDATION SERVICE (v4.0)
# ==============================================================================

class MLRecommendationService:
    """
    Production-Grade Multi-Stage Hybrid Tour Recommendation Engine.
    Pipeline:
    Stage 0: Bilingual English/Banglish NLP Intent Projection -> 40D Taxonomy
    Stage 1: Multi-Channel Candidate Retrieval (40D GEMV + 64D Semantic / Qdrant + BM25+ / Meilisearch + Collaborative GEMM) + RRF Fusion
    Stage 2: Live Free Microservice Context Enrichment (Open-Meteo Weather & Marine + Photon Geo + Calendar)
    Stage 3: Dual Exploration-Exploitation Ranking (Thompson Sampling + Contextual LinUCB + Gaussian Budget + Constraints)
    Stage 4: Maximal Marginal Relevance (MMR) Diversity & Anti-Clustering Reranking
    """

    def __init__(self, random_seed: Optional[int] = 42) -> None:
        self.bandit = ThompsonSamplingBandit(random_seed=random_seed)
        self.linucb = ContextualLinUCBBandit(alpha=0.25)
        self.feature_engine = FeatureVectorEngine()
        self.semantic_encoder = SemanticTextEncoder()
        self.bm25 = BM25PlusScorer()
        self.cache = FastRecommendationCache(capacity=500, ttl_seconds=600.0)

        # Catalog storage
        self._catalog: List[CatalogItem] = build_seed_catalog()
        self._catalog_map: Dict[str, CatalogItem] = {item.id: item for item in self._catalog}
        self._item_id_to_idx: Dict[str, int] = {}

        # Pre-computed normalized matrices for zero-allocation BLAS math
        self._matrix_cache: Optional[np.ndarray] = None
        self._unit_matrix_cache: Optional[np.ndarray] = None
        self._semantic_matrix_cache: Optional[np.ndarray] = None
        self._hybrid_104d_cache: Optional[np.ndarray] = None
        self._budgets_cache: Optional[np.ndarray] = None
        self._regions_cache: List[str] = []
        self._types_cache: List[CatalogItemType] = []

        # Telemetry metrics
        self._total_requests = 0
        self._qdrant_hits = 0
        self._meilisearch_hits = 0
        self._weather_enrichments = 0
        self._latencies_ms: deque[float] = deque(maxlen=500)

        self._rebuild_catalog_matrix()

    def _item_document_text(self, item: CatalogItem) -> str:
        parts = [
            item.name,
            item.city,
            item.region.replace("_", " "),
            item.description or "",
            " ".join(item.tags),
            " ".join(item.highlights),
        ]
        return " ".join(parts)

    def _rebuild_catalog_matrix(self) -> None:
        """Constructs and pre-normalizes 40D + 64D semantic + BM25+ matrices."""
        self._item_id_to_idx = {item.id: idx for idx, item in enumerate(self._catalog)}
        vectors = [item.features.to_vector() for item in self._catalog]

        self._matrix_cache = np.vstack(vectors).astype(np.float64)
        self._unit_matrix_cache = FeatureVectorEngine.normalize_matrix(self._matrix_cache)

        docs = [self._item_document_text(item) for item in self._catalog]
        sem_vecs = [self.semantic_encoder.encode(doc, extra_tokens=item.tags) for doc, item in zip(docs, self._catalog)]
        self._semantic_matrix_cache = FeatureVectorEngine.normalize_matrix(np.vstack(sem_vecs).astype(np.float64))

        # 104D hybrid embedding for Qdrant vector microservice
        combined_104 = np.hstack([self._unit_matrix_cache * 0.65, self._semantic_matrix_cache * 0.75])
        self._hybrid_104d_cache = FeatureVectorEngine.normalize_matrix(combined_104)

        self.bm25.fit(docs)

        self._budgets_cache = np.array([float(item.features.budget_affinity) for item in self._catalog], dtype=np.float64)
        self._regions_cache = [item.region.lower().replace(" ", "_") for item in self._catalog]
        self._types_cache = [item.item_type for item in self._catalog]

    def add_catalog_items(self, items: List[CatalogItem]) -> None:
        """Dynamically ingests additional catalog items and updates pre-normalized matrices."""
        for item in items:
            self._catalog_map[item.id] = item
        self._catalog = list(self._catalog_map.values())
        self._rebuild_catalog_matrix()
        self.cache.clear()

    async def sync_external_search_indexes(self) -> Dict[str, bool]:
        """Pushes catalog embeddings to Qdrant & documents to Meilisearch if configured."""
        q_ok = False
        m_ok = False
        if qdrant_client.enabled and self._hybrid_104d_cache is not None:
            points = [
                (
                    item.id,
                    self._hybrid_104d_cache[i].tolist(),
                    {"item_type": item.item_type.value, "region": self._regions_cache[i], "city": item.city},
                )
                for i, item in enumerate(self._catalog)
            ]
            q_ok = await qdrant_client.upsert_catalog(points, vector_size=104)

        if meilisearch_client.enabled:
            docs = [
                {
                    "id": item.id,
                    "name": item.name,
                    "city": item.city,
                    "region": self._regions_cache[i],
                    "item_type": item.item_type.value,
                    "description": item.description or "",
                    "tags": item.tags,
                    "price": item.price,
                    "rating": item.rating,
                }
                for i, item in enumerate(self._catalog)
            ]
            m_ok = await meilisearch_client.sync_documents(docs)

        return {"qdrant_synced": q_ok, "meilisearch_synced": m_ok}

    async def hydrate_from_db(self, db: AsyncSession) -> int:
        """Hydrates live public tours/itineraries & destinations from database into ML catalog."""
        from app.models.discovery import Destination
        from app.models.itinerary import Itinerary

        new_items: List[CatalogItem] = []
        try:
            dest_rows = (
                await db.execute(
                    select(Destination).where(Destination.is_active.is_(True)).order_by(desc(Destination.popularity_score)).limit(40)
                )
            ).scalars().all()
            for d in dest_rows:
                item_id = f"db-dest-{d.slug}"
                if item_id in self._catalog_map:
                    continue
                reg = d.slug.split("-")[0].lower().replace(" ", "_")
                if reg == "coxs":
                    reg = "coxs_bazar"
                elif reg == "saint":
                    reg = "saint_martins"
                cats = [c.lower() for c in ([d.category] + (d.categories or []))]
                avg_budget = float(d.estimated_budget_min or 6000)
                budget_aff = min(1.0, max(0.1, avg_budget / 25000.0))
                coords = REGION_COORDINATES.get(reg, (23.8103, 90.4125))
                new_items.append(
                    CatalogItem(
                        id=item_id,
                        name=d.name,
                        item_type=CatalogItemType.DESTINATION,
                        city=d.name,
                        region=reg,
                        description=d.overview or d.tagline,
                        price=avg_budget,
                        rating=min(5.0, max(4.0, 4.2 + (d.popularity_score or 80) / 130.0)),
                        reviews_count=max(50, int((d.popularity_score or 80) * 8)),
                        image_url=d.hero_image,
                        latitude=coords[0],
                        longitude=coords[1],
                        highlights=list(d.highlights or [])[:4],
                        tags=cats + [reg],
                        features=RecommendationFeatureTaxonomy(
                            budget_affinity=budget_aff,
                            adventure_index=0.8 if "adventure" in cats or "mountain" in cats else 0.45,
                            relaxation_wellness_affinity=0.88 if "beach" in cats or "honeymoon" in cats else 0.7,
                            cultural_heritage_affinity=0.85 if "cultural" in cats or "historical" in cats else 0.4,
                            has_children=0.8 if "family" in cats else 0.2,
                            nature_vs_urban_affinity=0.15,
                        ),
                    )
                )

            itin_rows = (
                await db.execute(
                    select(Itinerary).where(Itinerary.visibility == "public").order_by(desc(Itinerary.rating)).limit(40)
                )
            ).scalars().all()
            for it in itin_rows:
                item_id = f"db-tour-{it.id}"
                if item_id in self._catalog_map:
                    continue
                dest_norm = (it.destination or "coxs_bazar").lower().replace("'", "").replace(" ", "_")
                reg = self.bandit.resolve_arm(dest_norm)
                budget_val = float(it.estimated_budget or 8000)
                coords = REGION_COORDINATES.get(reg, (23.8103, 90.4125))
                new_items.append(
                    CatalogItem(
                        id=item_id,
                        name=it.title,
                        item_type=CatalogItemType.TOUR,
                        city=it.destination or "Bangladesh",
                        region=reg,
                        description=it.description,
                        price=budget_val,
                        rating=float(it.rating or 4.7),
                        reviews_count=int(it.review_count or 10),
                        image_url=it.cover_image,
                        duration_days=int(it.duration_days or 2),
                        latitude=coords[0],
                        longitude=coords[1],
                        tags=[str(it.travel_category or "tour").lower(), reg, str(it.difficulty_level or "easy").lower()],
                        features=RecommendationFeatureTaxonomy(
                            budget_affinity=min(1.0, max(0.1, budget_val / 25000.0)),
                            adventure_index=0.85 if it.difficulty_level in ("moderate", "challenging") else 0.45,
                            relaxation_wellness_affinity=0.75,
                            nature_vs_urban_affinity=0.15,
                        ),
                    )
                )
        except Exception as exc:
            logger.debug(f"DB catalog hydration skipped: {exc}")

        if new_items:
            self.add_catalog_items(new_items)
        return len(new_items)

    def _project_nlp_intent(
        self,
        request: RecommendationRequest,
        base_features: RecommendationFeatureTaxonomy,
    ) -> Tuple[RecommendationFeatureTaxonomy, List[str], Optional[Dict[str, Any]], List[str]]:
        """
        Projects natural-language (English/Banglish) query into the 40D taxonomy,
        extracts expanded lexical tokens, and infers preferred regions/budget/duration.
        """
        if not request.natural_query or not request.natural_query.strip():
            return base_features, [], None, list(request.preferred_regions or [])

        parsed = NLPService.parse_query(request.natural_query)
        ents = parsed.entities
        updated = base_features.model_copy()

        # 1. Budget projection
        if ents.budget_max is not None:
            updated.budget_affinity = float(np.clip(ents.budget_max / 25000.0, 0.05, 1.0))
        elif any(v in ("budget", "cheap", "economical", "sosta") for v in ents.vibes):
            updated.budget_affinity = 0.25
        elif any(v in ("luxury", "premium", "5-star") for v in ents.vibes):
            updated.budget_affinity = 0.90

        # 2. Vibe projection
        vibe_set = {v.lower() for v in ents.vibes}
        if vibe_set & {"quiet", "peaceful", "serene", "tranquil", "romantic", "honeymoon"}:
            updated.relaxation_wellness_affinity = max(updated.relaxation_wellness_affinity, 0.92)
        if vibe_set & {"adventure", "trekking", "hiking", "safari"}:
            updated.adventure_index = max(updated.adventure_index, 0.90)
        if vibe_set & {"family", "kids"} or (ents.traveler_count and ents.traveler_count >= 3):
            updated.companion_type = 0.5
            updated.has_children = max(updated.has_children, 0.7)
        if vibe_set & {"nature", "hill", "eco", "beach"}:
            updated.nature_vs_urban_affinity = min(updated.nature_vs_urban_affinity, 0.15)

        # 3. Regions inference
        inferred_regions = list(request.preferred_regions or [])
        if ents.destination and not inferred_regions:
            norm_dest = ents.destination.lower().replace("'", "").replace(" ", "_")
            if "cox" in norm_dest:
                inferred_regions.append("coxs_bazar")
            elif "sylhet" in norm_dest or "sreemangal" in norm_dest:
                inferred_regions.append("sylhet")
            elif "sajek" in norm_dest:
                inferred_regions.append("sajek")
            elif "sundarban" in norm_dest:
                inferred_regions.append("sundarbans")
            elif "bandarban" in norm_dest:
                inferred_regions.append("bandarban")
            elif "saint" in norm_dest or "martin" in norm_dest:
                inferred_regions.append("saint_martins")
            elif "kuakata" in norm_dest:
                inferred_regions.append("kuakata")
            elif "paharpur" in norm_dest or "rajshahi" in norm_dest:
                inferred_regions.append("rajshahi")

        # 4. Query tokens + expanded NLP synonyms for BM25+
        query_tokens = SemanticTextEncoder.tokenize(parsed.normalized_query)
        for syns in parsed.expanded_synonyms.values():
            for syn in syns:
                query_tokens.extend(SemanticTextEncoder.tokenize(syn))
        if ents.destination:
            query_tokens.extend(SemanticTextEncoder.tokenize(ents.destination))
        query_tokens.extend(ents.vibes)
        query_tokens.extend(ents.amenities)

        intent_summary = {
            "language": parsed.language,
            "destination": ents.destination,
            "budget_max": ents.budget_max,
            "duration_days": ents.duration_days,
            "traveler_count": ents.traveler_count,
            "vibes": ents.vibes,
            "expanded_synonyms": parsed.expanded_synonyms,
        }
        return updated, query_tokens, intent_summary, inferred_regions

    def _generate_cache_key(self, request: RecommendationRequest) -> str:
        """Generates a deterministic hash key for request memoization."""
        user = request.user_id or "anon"
        itype = request.item_type.value if request.item_type else "all"
        limit = request.limit
        cold = "1" if request.is_cold_start else "0"
        hist = ",".join(sorted(request.collaborative_history or []))
        regions = ",".join(sorted(request.preferred_regions or []))
        nq = (request.natural_query or "").strip().lower()
        extras = f"{request.origin_city or ''}:{request.duration_days or ''}:{request.max_price or ''}:{request.travel_date or ''}"

        vec_sum = 0.0
        if request.session_features:
            for k in ("budget_affinity", "adventure_index", "relaxation_wellness_affinity", "companion_type"):
                vec_sum += float(getattr(request.session_features, k, 0.0))

        return hashlib.blake2b(
            f"{user}:{itype}:{limit}:{cold}:{hist}:{regions}:{nq}:{extras}:{round(vec_sum, 3)}".encode("utf-8"),
            digest_size=16,
        ).hexdigest()

    def _calculate_collaborative_scores_batch(
        self,
        candidate_indices: Sequence[int],
        user_history: Sequence[str],
        bandit_samples: Dict[str, float],
    ) -> np.ndarray:
        """
        Calculates collaborative filtering scores simultaneously across all candidates
        via vectorized BLAS GEMM: C_sub (K, 40) @ H_sub.T (40, H) -> Sim (K, H).
        """
        n_candidates = len(candidate_indices)
        if not user_history:
            cf_scores = np.zeros(n_candidates, dtype=np.float64)
            for i, idx in enumerate(candidate_indices):
                reg = self.bandit.resolve_arm(self._regions_cache[idx])
                sampled = bandit_samples.get(reg, 0.5)
                rating_factor = self._catalog[idx].rating / 5.0
                cf_scores[i] = 0.7 * sampled + 0.3 * rating_factor
            return np.clip(cf_scores, 0.0, 1.0)

        hist_indices = [self._item_id_to_idx[hid] for hid in user_history if hid in self._item_id_to_idx]
        if not hist_indices:
            cf_scores = np.zeros(n_candidates, dtype=np.float64)
            for i, idx in enumerate(candidate_indices):
                reg = self.bandit.resolve_arm(self._regions_cache[idx])
                cf_scores[i] = bandit_samples.get(reg, 0.5)
            return np.clip(cf_scores, 0.0, 1.0)

        C_sub = self._unit_matrix_cache[candidate_indices]
        H_sub = self._unit_matrix_cache[hist_indices]
        sim_matrix = np.clip(C_sub @ H_sub.T, 0.0, 1.0)

        max_sim = np.max(sim_matrix, axis=1)
        avg_sim = np.mean(sim_matrix, axis=1)
        cf_scores = 0.6 * max_sim + 0.4 * avg_sim
        return np.clip(cf_scores, 0.0, 1.0)

    def _calculate_collaborative_score(
        self,
        candidate_item: CatalogItem,
        user_history: Sequence[str],
        bandit_samples: Dict[str, float],
    ) -> float:
        idx = self._item_id_to_idx.get(candidate_item.id)
        if idx is None:
            region_key = self.bandit.resolve_arm(candidate_item.region)
            return float(np.clip(bandit_samples.get(region_key, 0.5), 0.0, 1.0))

        scores = self._calculate_collaborative_scores_batch(
            candidate_indices=[idx],
            user_history=user_history,
            bandit_samples=bandit_samples,
        )
        return float(scores[0])

    @staticmethod
    def _reciprocal_rank_fusion(rank_lists: Sequence[np.ndarray], k: int = 60) -> np.ndarray:
        """
        Computes Reciprocal Rank Fusion (RRF) across multiple retrieval channels
        and normalizes into [0.0, 1.0].
        """
        if not rank_lists:
            return np.array([], dtype=np.float64)
        n = len(rank_lists[0])
        if n == 0:
            return np.array([], dtype=np.float64)

        rrf = np.zeros(n, dtype=np.float64)
        active_channels = 0
        for channel_scores in rank_lists:
            if float(np.max(channel_scores)) <= 1e-9:
                continue
            active_channels += 1
            order = np.argsort(-channel_scores)
            ranks = np.empty(n, dtype=np.float64)
            ranks[order] = np.arange(1, n + 1, dtype=np.float64)
            rrf += 1.0 / (k + ranks)

        if active_channels == 0:
            return np.zeros(n, dtype=np.float64)
        max_possible = active_channels * (1.0 / (k + 1.0))
        return np.clip(rrf / max_possible, 0.0, 1.0)

    def _apply_mmr_diversity(
        self,
        candidate_unit_vectors: np.ndarray,
        scores: np.ndarray,
        limit: int,
        diversity_lambda: float = 0.82,
        candidate_regions: Optional[Sequence[str]] = None,
    ) -> List[int]:
        """
        Maximal Marginal Relevance (MMR) Diversity Re-Ranking with anti-regional clustering.
        """
        n_candidates = len(scores)
        if n_candidates <= limit or limit <= 1:
            return list(np.argsort(-scores)[:limit])

        ranked_local = list(np.argsort(-scores))
        selected: List[int] = [ranked_local[0]]
        candidates = set(ranked_local[1:])

        while len(selected) < limit and candidates:
            best_item = -1
            best_mmr_score = -float("inf")
            selected_matrix = candidate_unit_vectors[selected]
            selected_regions = [candidate_regions[s] for s in selected] if candidate_regions else []

            for cand_pos in candidates:
                relevance = float(scores[cand_pos])
                cand_vec = candidate_unit_vectors[cand_pos]
                inter_sim = float(np.max(selected_matrix @ cand_vec))

                # Soft anti-clustering penalty when multiple items share the same region
                region_penalty = 0.0
                if candidate_regions:
                    same_reg_count = selected_regions.count(candidate_regions[cand_pos])
                    if same_reg_count >= 1:
                        region_penalty = 0.08 * same_reg_count

                mmr = diversity_lambda * relevance - (1.0 - diversity_lambda) * inter_sim - region_penalty
                if mmr > best_mmr_score:
                    best_mmr_score = mmr
                    best_item = cand_pos

            if best_item == -1:
                break

            selected.append(best_item)
            candidates.remove(best_item)

        return selected

    def _generate_match_reasons(
        self,
        item: CatalogItem,
        content_sim: float,
        semantic_sim: float,
        bm25_score: float,
        linucb_score: float,
        weather_advisory: Optional[str],
        distance_km: Optional[float],
        is_cold_start: bool,
        top_arm: Optional[str],
    ) -> List[str]:
        """Synthesizes transparent human-interpretable match explanations."""
        reasons: List[str] = []
        if is_cold_start and top_arm and self.bandit.resolve_arm(item.region) == top_arm.lower():
            reasons.append(
                f"Trending choice in {item.city} selected by Thompson Sampling multi-armed bandit"
            )

        if bm25_score >= 0.55 or semantic_sim >= 0.55:
            reasons.append("Strong semantic & keyword match with your travel query")
        elif content_sim >= 0.75:
            reasons.append("High contextual alignment with your live travel style and budget preferences")
        elif content_sim >= 0.55:
            reasons.append("Matches your preferred travel rhythm and seasonal timing")

        if linucb_score >= 0.72:
            reasons.append("High contextual LinUCB predicted satisfaction for your traveler profile")

        if weather_advisory and "Optimal" not in weather_advisory and "Fair" not in weather_advisory:
            reasons.append(weather_advisory)

        if distance_km is not None and distance_km <= 250.0:
            reasons.append(f"Convenient getaway (~{round(distance_km)} km from your origin)")

        if item.rating >= 4.8:
            reasons.append(f"Guest favorite with {item.rating}★ rating ({item.reviews_count}+ verified reviews)")

        if item.tags and len(reasons) < 3:
            top_tags = ", ".join([t.replace("_", " ").title() for t in item.tags[:2]])
            reasons.append(f"Features {top_tags}")

        if not reasons:
            reasons.append("Popular recommendation based on regional travel patterns")

        return reasons[:4]

    async def get_recommendations(
        self,
        request: RecommendationRequest,
    ) -> RecommendationResponse:
        """
        Executes multi-stage hybrid recommendation pipeline with free microservices.
        """
        start_time = time.perf_counter()
        self._total_requests += 1

        # 1. L1 + Redis L2 Cache Check
        cache_key = self._generate_cache_key(request)
        cached = self.cache.get(cache_key)
        if cached is not None:
            cached_copy = cached.model_copy()
            cached_copy.latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            self._latencies_ms.append(cached_copy.latency_ms)
            return cached_copy

        redis_raw = await RedisBanditAndCacheStore.get_cached_response(cache_key)
        if redis_raw is not None:
            try:
                parsed_resp = RecommendationResponse.model_validate(orjson.loads(redis_raw))
                self.cache.set(cache_key, parsed_resp)
                parsed_resp.latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
                self._latencies_ms.append(parsed_resp.latency_ms)
                return parsed_resp
            except Exception:
                pass

        microservices_used: List[str] = ["in-memory-blas-gemm"]

        # 2. Temporal & NLP Intent Projection
        temporal_signals = calendar_client.get_temporal_signals(request.travel_date)
        base_features = (
            request.session_features.model_copy()
            if request.session_features is not None
            else RecommendationFeatureTaxonomy(
                season=temporal_signals["season"],
                month_of_year=temporal_signals["month_of_year"],
                day_of_week=temporal_signals["day_of_week"],
                is_holiday_or_weekend=temporal_signals["is_holiday_or_weekend"],
                days_until_travel=temporal_signals["days_until_travel"],
            )
        )
        projected_features, query_tokens, parsed_intent, inferred_regions = self._project_nlp_intent(
            request, base_features
        )
        if parsed_intent is not None:
            microservices_used.append("bilingual-nlp-intent")

        # Determine Cold-Start status
        has_session_features = request.session_features is not None or bool(request.natural_query)
        has_history = bool(request.collaborative_history)
        explicit_cold_start = request.is_cold_start is True
        is_cold_start = explicit_cold_start or (not has_history and not has_session_features)

        # 3. Thompson Sampling Bandit Monte Carlo samples
        bandit_samples = self.bandit.sample_arms()
        top_arm_id, _ = max(bandit_samples.items(), key=lambda kv: kv[1])

        # 4. Filter candidate indices
        candidate_indices: List[int] = list(range(len(self._catalog)))
        if request.item_type is not None:
            candidate_indices = [i for i in candidate_indices if self._types_cache[i] == request.item_type]

        if inferred_regions:
            pref_normalized = {r.lower().replace(" ", "_").replace("'", "") for r in inferred_regions}
            filtered = [i for i in candidate_indices if self._regions_cache[i] in pref_normalized]
            if filtered:
                candidate_indices = filtered

        if request.max_price is not None and request.max_price > 0:
            budget_filtered = [
                i for i in candidate_indices
                if self._catalog[i].price == 0.0 or self._catalog[i].price <= request.max_price * 1.15
            ]
            if budget_filtered:
                candidate_indices = budget_filtered

        if request.duration_days is not None:
            dur_filtered = [
                i for i in candidate_indices
                if self._catalog[i].duration_days is None
                or abs(self._catalog[i].duration_days - request.duration_days) <= 2
            ]
            if dur_filtered:
                candidate_indices = dur_filtered

        if not candidate_indices:
            candidate_indices = list(range(len(self._catalog)))

        cand_arr = np.array(candidate_indices, dtype=np.int64)

        # 5. Multi-Channel Stage-1 Retrieval (40D Dense + 64D Semantic + BM25+ + Qdrant/Meilisearch)
        user_vector = self.feature_engine.to_vector(projected_features)
        u_norm = np.linalg.norm(user_vector)
        candidate_unit_sub = self._unit_matrix_cache[cand_arr]
        if u_norm > 1e-9:
            user_unit = user_vector / u_norm
            content_similarities = np.clip(candidate_unit_sub @ user_unit, 0.0, 1.0)
        else:
            user_unit = np.zeros(FeatureVectorEngine.DIMENSION, dtype=np.float64)
            content_similarities = np.zeros(len(cand_arr), dtype=np.float64)

        # Semantic query encoding + BM25+ lexical scoring
        if request.natural_query and request.natural_query.strip():
            q_sem = self.semantic_encoder.encode(request.natural_query, extra_tokens=query_tokens)
            semantic_scores = np.clip(self._semantic_matrix_cache[cand_arr] @ q_sem, 0.0, 1.0)
            bm25_scores = self.bm25.score_batch(candidate_indices, query_tokens)
        else:
            semantic_scores = np.zeros(len(cand_arr), dtype=np.float64)
            bm25_scores = np.zeros(len(cand_arr), dtype=np.float64)

        # Optional Qdrant Vector Microservice + Meilisearch Instant Search (concurrent non-blocking)
        external_tasks: List[Any] = []
        run_qdrant = qdrant_client.enabled and self._hybrid_104d_cache is not None
        run_meili = meilisearch_client.enabled and bool(request.natural_query and request.natural_query.strip())

        if run_qdrant:
            q_sem_for_104 = (
                self.semantic_encoder.encode(request.natural_query, extra_tokens=query_tokens)
                if request.natural_query
                else np.zeros(SemanticTextEncoder.SEMANTIC_DIM, dtype=np.float64)
            )
            q_104 = FeatureVectorEngine.normalize_vector(
                np.concatenate([user_unit * 0.65, q_sem_for_104 * 0.75])
            )
            external_tasks.append(
                qdrant_client.search(
                    query_vector=q_104.tolist(),
                    limit=min(30, len(self._catalog)),
                    item_type=request.item_type.value if request.item_type else None,
                    regions=inferred_regions or None,
                )
            )
        if run_meili:
            external_tasks.append(
                meilisearch_client.search(
                    query=request.natural_query or "",
                    limit=min(30, len(self._catalog)),
                    item_type=request.item_type.value if request.item_type else None,
                )
            )

        if external_tasks:
            ext_results = await asyncio.gather(*external_tasks, return_exceptions=True)
            ext_idx = 0
            if run_qdrant:
                q_hits = ext_results[ext_idx]
                ext_idx += 1
                if isinstance(q_hits, list) and q_hits:
                    self._qdrant_hits += 1
                    microservices_used.append("qdrant-vector-db")
                    q_map = dict(q_hits)
                    for pos, g_idx in enumerate(cand_arr):
                        item_id = self._catalog[int(g_idx)].id
                        if item_id in q_map:
                            semantic_scores[pos] = max(semantic_scores[pos], q_map[item_id])
            if run_meili:
                m_hits = ext_results[ext_idx]
                if isinstance(m_hits, list) and m_hits:
                    self._meilisearch_hits += 1
                    microservices_used.append("meilisearch-lexical")
                    m_map = dict(m_hits)
                    for pos, g_idx in enumerate(cand_arr):
                        item_id = self._catalog[int(g_idx)].id
                        if item_id in m_map:
                            bm25_scores[pos] = max(bm25_scores[pos], m_map[item_id])

        # 6. Batch Collaborative Filtering (GEMM)
        cf_scores = self._calculate_collaborative_scores_batch(
            candidate_indices=cand_arr,
            user_history=request.collaborative_history or [],
            bandit_samples=bandit_samples,
        )

        # Reciprocal Rank Fusion across active retrieval channels
        rrf_scores = self._reciprocal_rank_fusion([content_similarities, semantic_scores, bm25_scores, cf_scores])

        # 7. Live Weather/Marine & Geo Microservice Enrichment per Unique Candidate Region
        unique_regions = list({self._regions_cache[idx] for idx in cand_arr})
        weather_by_region: Dict[str, Dict[str, Any]] = {}
        if request.enable_weather_enrichment:
            w_results = await asyncio.gather(
                *[open_meteo_client.get_region_weather(reg) for reg in unique_regions],
                return_exceptions=True,
            )
            for reg, w_res in zip(unique_regions, w_results):
                if isinstance(w_res, dict):
                    weather_by_region[reg] = w_res
                    if w_res.get("source") == "open-meteo-live":
                        self._weather_enrichments += 1
            if any(v.get("source") == "open-meteo-live" for v in weather_by_region.values()):
                microservices_used.append("open-meteo-weather-marine")
            else:
                microservices_used.append("seasonal-weather-intelligence")

        origin_coords: Optional[Tuple[float, float]] = None
        if request.origin_city or (request.origin_lat is not None and request.origin_lon is not None):
            origin_coords = await geo_client.resolve_coordinates(
                request.origin_city, request.origin_lat, request.origin_lon
            )
            if origin_coords:
                microservices_used.append("photon-geo-haversine")

        # 8. Contextual LinUCB + Thompson Bandit + Multi-Objective Scoring
        bandit_boosts = np.zeros(len(cand_arr), dtype=np.float64)
        linucb_scores = np.zeros(len(cand_arr), dtype=np.float64)
        weather_scores = np.ones(len(cand_arr), dtype=np.float64)
        geo_scores = np.ones(len(cand_arr), dtype=np.float64)
        distances_km: List[Optional[float]] = [None] * len(cand_arr)
        weather_advisories: List[Optional[str]] = [None] * len(cand_arr)

        for pos, g_idx in enumerate(cand_arr):
            reg = self._regions_cache[int(g_idx)]
            resolved_arm = self.bandit.resolve_arm(reg)
            bandit_boosts[pos] = bandit_samples.get(resolved_arm, 0.5)

            w_info = weather_by_region.get(reg, {"weather_score": 0.85, "advisory": None})
            w_score = float(w_info.get("weather_score", 0.85))
            weather_scores[pos] = w_score
            weather_advisories[pos] = w_info.get("advisory")

            ctx_vec = self.linucb.extract_context(
                user_vec=user_vector,
                weather_score=w_score,
                weekend_score=temporal_signals["is_holiday_or_weekend"],
            )
            linucb_scores[pos] = self.linucb.score_region(reg, ctx_vec)

            if origin_coords is not None:
                item = self._catalog[int(g_idx)]
                dest_coords = (
                    (item.latitude, item.longitude)
                    if (item.latitude is not None and item.longitude is not None)
                    else REGION_COORDINATES.get(reg)
                )
                if dest_coords is not None:
                    d_km = geo_client.haversine_km(origin_coords[0], origin_coords[1], dest_coords[0], dest_coords[1])
                    distances_km[pos] = d_km
                    # Smooth exponential proximity score (0.85 - 1.0)
                    geo_scores[pos] = 0.85 + 0.15 * math.exp(-d_km / 450.0)

        # Dynamic Hybrid Fusion
        if is_cold_start:
            alpha = 0.25
            base_hybrid = (alpha * content_similarities) + ((1.0 - alpha) * bandit_boosts)
            hybrid_scores = 0.82 * base_hybrid + 0.18 * linucb_scores
        else:
            hist_len = len(request.collaborative_history or [])
            alpha = max(0.4, min(0.75, 0.75 - 0.05 * hist_len))
            core_hybrid = (alpha * content_similarities) + ((1.0 - alpha) * cf_scores)
            if request.natural_query and request.natural_query.strip():
                hybrid_scores = 0.55 * core_hybrid + 0.25 * rrf_scores + 0.20 * linucb_scores
            else:
                hybrid_scores = 0.80 * core_hybrid + 0.20 * linucb_scores

        # Contextual Gaussian Budget Elasticity
        user_budget = float(user_vector[19])
        cand_budgets = self._budgets_cache[cand_arr]
        budget_deltas = np.abs(user_budget - cand_budgets)
        budget_multipliers = 0.85 + 0.15 * np.exp(-((budget_deltas ** 2) / (2 * (0.35 ** 2))))

        # Weather & Geo Guardrail Multipliers (keeps range smoothly bounded)
        weather_multipliers = 0.80 + 0.20 * weather_scores
        raw_final_scores = hybrid_scores * budget_multipliers * weather_multipliers * geo_scores
        confidence_scores = np.clip(raw_final_scores, 0.0, 1.0)

        # 9. Initial Ranking & MMR Diversity Selection
        ranked_local_indices = np.argsort(-confidence_scores)
        top_k_limit = min(request.limit, len(cand_arr))

        if request.enable_diversity and len(cand_arr) > top_k_limit:
            cand_regions = [self._regions_cache[int(idx)] for idx in cand_arr]
            selected_local_indices = self._apply_mmr_diversity(
                candidate_unit_vectors=candidate_unit_sub,
                scores=confidence_scores,
                limit=top_k_limit,
                diversity_lambda=request.diversity_lambda,
                candidate_regions=cand_regions,
            )
        else:
            selected_local_indices = list(ranked_local_indices[:top_k_limit])

        # 10. Build Scored Recommendations
        scored_items: List[ScoredRecommendation] = []
        for local_pos in selected_local_indices:
            g_idx = int(cand_arr[local_pos])
            item = self._catalog[g_idx]

            c_sim = float(content_similarities[local_pos])
            s_sim = float(semantic_scores[local_pos])
            b_lex = float(bm25_scores[local_pos])
            rrf_s = float(rrf_scores[local_pos]) if len(rrf_scores) > local_pos else 0.0
            c_score = float(cf_scores[local_pos])
            b_boost = float(bandit_boosts[local_pos])
            l_score = float(linucb_scores[local_pos])
            w_score = float(weather_scores[local_pos])
            rel_score = float(confidence_scores[local_pos])

            reasons = self._generate_match_reasons(
                item=item,
                content_sim=c_sim,
                semantic_sim=s_sim,
                bm25_score=b_lex,
                linucb_score=l_score,
                weather_advisory=weather_advisories[local_pos],
                distance_km=distances_km[local_pos],
                is_cold_start=is_cold_start,
                top_arm=top_arm_id,
            )

            breakdown = ScoreBreakdown(
                content_similarity=round(c_sim, 4),
                semantic_similarity=round(s_sim, 4),
                bm25_lexical_score=round(b_lex, 4),
                rrf_fusion_score=round(rrf_s, 4),
                collaborative_score=round(c_score, 4),
                thompson_bandit_score=round(b_boost, 4),
                linucb_contextual_score=round(l_score, 4),
                budget_elasticity=round(float(budget_multipliers[local_pos]), 4),
                weather_suitability=round(w_score, 4),
                geo_proximity_score=round(float(geo_scores[local_pos]), 4),
                vibe_authenticity=round(min(1.0, item.rating / 5.0), 4),
            )

            scored_items.append(
                ScoredRecommendation(
                    id=item.id,
                    name=item.name,
                    item_type=item.item_type,
                    city=item.city,
                    region=item.region,
                    relevance_score=round(rel_score, 4),
                    content_similarity=round(c_sim, 4),
                    collaborative_score=round(c_score, 4),
                    bandit_boost=round(b_boost, 4),
                    semantic_score=round(s_sim, 4),
                    bm25_score=round(b_lex, 4),
                    linucb_score=round(l_score, 4),
                    weather_score=round(w_score, 4),
                    weather_advisory=weather_advisories[local_pos],
                    distance_km=distances_km[local_pos],
                    duration_days=item.duration_days,
                    highlights=item.highlights,
                    score_breakdown=breakdown,
                    match_reasons=reasons,
                    price=item.price,
                    rating=item.rating,
                    reviews_count=item.reviews_count,
                    image_url=item.image_url,
                    tags=item.tags,
                    metadata={
                        "is_cold_start": is_cold_start,
                        "region_arm": self._regions_cache[g_idx],
                        "thompson_arm": self.bandit.resolve_arm(self._regions_cache[g_idx]),
                    },
                )
            )

        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        self._latencies_ms.append(latency_ms)

        response = RecommendationResponse(
            success=True,
            recommendations=scored_items,
            total=len(scored_items),
            is_cold_start=is_cold_start,
            top_bandit_arm=top_arm_id,
            latency_ms=latency_ms,
            engine_version="4.0.0-multi-stage-hybrid",
            parsed_intent=parsed_intent,
            microservices_used=microservices_used,
        )

        self.cache.set(cache_key, response)
        await RedisBanditAndCacheStore.set_cached_response(
            cache_key, orjson.dumps(response.model_dump()), ttl_seconds=300
        )
        return response

    async def record_feedback(self, feedback: BanditFeedbackRequest) -> Dict[str, Any]:
        """Records user engagement feedback to update both Thompson Sampling and LinUCB."""
        self.bandit.update(arm_id=feedback.arm_id, reward=feedback.reward)
        if feedback.context_features and len(feedback.context_features) == ContextualLinUCBBandit.CONTEXT_DIM:
            self.linucb.update(feedback.arm_id, feedback.context_features, feedback.reward)
        else:
            default_ctx = ContextualLinUCBBandit.extract_context(
                self.feature_engine.to_vector(None)
            )
            self.linucb.update(feedback.arm_id, default_ctx, feedback.reward)

        self.cache.clear()
        await RedisBanditAndCacheStore.save_thompson_arms(self.bandit._arms, self.bandit._pull_counts)

        arm_states = self.bandit.get_arm_states()
        linucb_states = self.linucb.get_arm_states()
        return {
            "success": True,
            "message": f"Feedback recorded for arm '{feedback.arm_id}' with reward {feedback.reward}",
            "arm_states": [s.model_dump() for s in arm_states],
            "linucb_states": [s.model_dump() for s in linucb_states],
        }

    def get_bandit_diagnostic_states(self) -> List[BanditArmState]:
        return self.bandit.get_arm_states()

    def get_linucb_diagnostic_states(self) -> List[LinUCBArmState]:
        return self.linucb.get_arm_states()

    async def get_microservices_health(self) -> MicroservicesHealthResponse:
        from app.schemas.ml import MicroserviceHealthItem

        items = await asyncio.gather(
            qdrant_client.health_check(),
            meilisearch_client.health_check(),
        )
        all_services = list(items)
        all_services.append(
            MicroserviceHealthItem(
                name="open-meteo-weather-marine",
                tier="context_enrichment",
                status="healthy" if not open_meteo_client.breaker.is_open() else "degraded_fallback",
                free_oss=True,
                endpoint="https://api.open-meteo.com/v1/forecast",
                details="Free zero-key weather & marine wave safety API",
            )
        )
        all_services.append(
            MicroserviceHealthItem(
                name="photon-osm-geocoder",
                tier="geo_enrichment",
                status="healthy" if not geo_client.breaker.is_open() else "degraded_fallback",
                free_oss=True,
                endpoint="https://photon.komoot.io/api/",
                details="Free OpenStreetMap geocoding + Haversine proximity engine",
            )
        )
        all_services.append(
            MicroserviceHealthItem(
                name="in-process-blas-linucb",
                tier="core_ranking",
                status="healthy",
                free_oss=True,
                details=f"40D GEMM + 64D Semantic + BM25+ + LinUCB ({len(self._catalog)} catalog items)",
            )
        )
        return MicroservicesHealthResponse(overall_status="healthy", services=all_services)

    def get_metrics_summary(self) -> Dict[str, Any]:
        lats = sorted(self._latencies_ms)
        p95 = lats[int(0.95 * len(lats))] if lats else 0.0
        avg = sum(lats) / len(lats) if lats else 0.0
        total_cache = self.cache.hits + self.cache.misses
        hit_rate = round(self.cache.hits / total_cache, 4) if total_cache > 0 else 0.0
        return {
            "engine_version": "4.0.0-multi-stage-hybrid",
            "catalog_size": len(self._catalog),
            "tour_count": sum(1 for c in self._catalog if c.item_type == CatalogItemType.TOUR),
            "destination_count": sum(1 for c in self._catalog if c.item_type == CatalogItemType.DESTINATION),
            "hotel_count": sum(1 for c in self._catalog if c.item_type == CatalogItemType.HOTEL),
            "total_requests": self._total_requests,
            "cache_hits": self.cache.hits,
            "cache_misses": self.cache.misses,
            "cache_hit_rate": hit_rate,
            "qdrant_hits": self._qdrant_hits,
            "meilisearch_hits": self._meilisearch_hits,
            "live_weather_enrichments": self._weather_enrichments,
            "avg_latency_ms": round(avg, 2),
            "p95_latency_ms": round(p95, 2),
        }


# Global Singleton instance for application lifecycle
ml_recommendation_service = MLRecommendationService()
