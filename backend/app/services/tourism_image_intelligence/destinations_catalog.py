"""
Verified Bangladesh Tourist Destinations Catalog for the Image Intelligence System.

Covers all 19 explicitly requested destinations plus verified Bangladesh cultural/natural landmarks,
with canonical Wikimedia Commons categories and high-precision search queries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


SCENE_CATEGORIES = (
    "landscape",
    "architecture",
    "beach",
    "mountain",
    "forest",
    "river",
    "heritage",
)


@dataclass(frozen=True)
class DestinationSpec:
    destination_id: str
    name: str
    bengali_name: str
    division: str
    district: str
    primary_scene: str
    scene_tags: List[str]
    search_queries: List[str]
    wikimedia_categories: List[str]
    official_urls: List[str] = field(default_factory=list)
    relevance_keywords: List[str] = field(default_factory=list)


VERIFIED_DESTINATIONS: List[DestinationSpec] = [
    DestinationSpec(
        destination_id="coxs-bazar",
        name="Cox's Bazar",
        bengali_name="কক্সবাজার",
        division="Chittagong",
        district="Cox's Bazar",
        primary_scene="beach",
        scene_tags=["beach", "landscape"],
        search_queries=["Cox's Bazar beach Bangladesh", "Cox Bazar sea beach", "Inani Beach Cox's Bazar"],
        wikimedia_categories=["Category:Cox's_Bazar", "Category:Beaches_of_Cox's_Bazar_District"],
        official_urls=["https://tourismboard.gov.bd/", "https://beautifulbangladesh.gov.bd/"],
        relevance_keywords=["cox", "bazar", "bazaar", "inani", "himchari", "marine drive", "laboni", "kolatoli", "teknaf"],
    ),
    DestinationSpec(
        destination_id="sajek-valley",
        name="Sajek Valley",
        bengali_name="সাজেক ভ্যালি",
        division="Chittagong",
        district="Rangamati",
        primary_scene="mountain",
        scene_tags=["mountain", "landscape"],
        search_queries=["Sajek Valley Bangladesh", "Sajek clouds Rangamati", "Konglak Hill Sajek"],
        wikimedia_categories=["Category:Sajek_Valley"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["sajek", "ruilui", "konglak", "helipad", "rangamati", "hill"],
    ),
    DestinationSpec(
        destination_id="saint-martin",
        name="Saint Martin's Island",
        bengali_name="সেন্ট মার্টিন দ্বীপ",
        division="Chittagong",
        district="Cox's Bazar",
        primary_scene="beach",
        scene_tags=["beach", "landscape"],
        search_queries=["Saint Martin's Island Bangladesh", "St Martin coral island Bangladesh", "Chera Dwip"],
        wikimedia_categories=["Category:Saint_Martin's_Island"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["saint martin", "st. martin", "st martin", "narikel jinjira", "chera dwip", "coral island"],
    ),
    DestinationSpec(
        destination_id="sundarbans",
        name="Sundarbans",
        bengali_name="সুন্দরবন",
        division="Khulna",
        district="Bagerhat / Khulna",
        primary_scene="forest",
        scene_tags=["forest", "river", "landscape"],
        search_queries=["Sundarbans Bangladesh mangrove", "Sundarbans river forest Bangladesh", "Sundarbans National Park"],
        wikimedia_categories=["Category:Sundarbans", "Category:Sundarbans_in_Bangladesh"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["sundarban", "mangrove", "kotka", "karamjal", "khulna", "shatkhira", "tiger"],
    ),
    DestinationSpec(
        destination_id="bandarban",
        name="Bandarban",
        bengali_name="বান্দরবান",
        division="Chittagong",
        district="Bandarban",
        primary_scene="mountain",
        scene_tags=["mountain", "landscape", "river", "architecture"],
        search_queries=["Bandarban Bangladesh hills", "Nilgiri Bandarban", "Boga Lake Bandarban"],
        wikimedia_categories=["Category:Bandarban", "Category:Bandarban_District"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["bandarban", "nilgiri", "nilachal", "boga lake", "nafakhum", "debotakhum", "sangu", "chimbuk", "golden temple", "buddha dhatu"],
    ),
    DestinationSpec(
        destination_id="rangamati",
        name="Rangamati",
        bengali_name="রাঙ্গামাটি",
        division="Chittagong",
        district="Rangamati",
        primary_scene="river",
        scene_tags=["river", "mountain", "landscape"],
        search_queries=["Rangamati Kaptai Lake Bangladesh", "Rangamati hanging bridge"],
        wikimedia_categories=["Category:Rangamati", "Category:Kaptai_Lake"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["rangamati", "kaptai", "shuvolong", "hanging bridge", "jhulonto"],
    ),
    DestinationSpec(
        destination_id="khagrachari",
        name="Khagrachari",
        bengali_name="খাগড়াছড়ি",
        division="Chittagong",
        district="Khagrachari",
        primary_scene="mountain",
        scene_tags=["mountain", "landscape", "forest"],
        search_queries=["Khagrachari Bangladesh", "Alutila Cave Khagrachari", "Risang Waterfall"],
        wikimedia_categories=["Category:Khagrachhari_District"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["khagrachari", "khagrachhari", "alutila", "risang", "matiranga"],
    ),
    DestinationSpec(
        destination_id="sylhet",
        name="Sylhet",
        bengali_name="সিলেট",
        division="Sylhet",
        district="Sylhet",
        primary_scene="landscape",
        scene_tags=["landscape", "forest", "river", "architecture"],
        search_queries=["Sylhet Bangladesh tea garden", "Malnicherra tea estate Sylhet", "Keane Bridge Sylhet"],
        wikimedia_categories=["Category:Sylhet", "Category:Tea_gardens_in_Sylhet"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["sylhet", "malnicherra", "lakkatura", "keane bridge", "surma", "tea"],
    ),
    DestinationSpec(
        destination_id="jaflong",
        name="Jaflong",
        bengali_name="জাফলং",
        division="Sylhet",
        district="Sylhet",
        primary_scene="river",
        scene_tags=["river", "mountain", "landscape"],
        search_queries=["Jaflong Sylhet Bangladesh", "Jaflong Piyain river Bangladesh"],
        wikimedia_categories=["Category:Jaflong"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["jaflong", "piyain", "dauki", "stone", "zero point"],
    ),
    DestinationSpec(
        destination_id="ratargul",
        name="Ratargul Swamp Forest",
        bengali_name="রাতারগুল জলারবন",
        division="Sylhet",
        district="Sylhet",
        primary_scene="forest",
        scene_tags=["forest", "river", "landscape"],
        search_queries=["Ratargul Swamp Forest Bangladesh", "Ratargul Sylhet"],
        wikimedia_categories=["Category:Ratargul_Swamp_Forest"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["ratargul", "swamp", "mangrove", "goainghat", "sylhet"],
    ),
    DestinationSpec(
        destination_id="bisnakandi",
        name="Bisnakandi",
        bengali_name="বিছনাকান্দি",
        division="Sylhet",
        district="Sylhet",
        primary_scene="river",
        scene_tags=["river", "mountain", "landscape"],
        search_queries=["Bisnakandi Sylhet Bangladesh", "Bichnakandi Bangladesh"],
        wikimedia_categories=["Category:Bisnakandi"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["bisnakandi", "bichnakandi", "bichanakandi", "goainghat"],
    ),
    DestinationSpec(
        destination_id="lalakhal",
        name="Lalakhal",
        bengali_name="লালাখাল",
        division="Sylhet",
        district="Sylhet",
        primary_scene="river",
        scene_tags=["river", "landscape"],
        search_queries=["Lalakhal Sylhet Bangladesh", "Lalakhal Sari River Bangladesh"],
        wikimedia_categories=["Category:Lalakhal"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["lalakhal", "sari river", "jaintiapur", "sylhet"],
    ),
    DestinationSpec(
        destination_id="kuakata",
        name="Kuakata",
        bengali_name="কুয়াকাটা",
        division="Barisal",
        district="Patuakhali",
        primary_scene="beach",
        scene_tags=["beach", "landscape"],
        search_queries=["Kuakata sea beach Bangladesh", "Kuakata sunrise sunset Bangladesh"],
        wikimedia_categories=["Category:Kuakata", "Category:Kuakata_Sea_Beach"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["kuakata", "patuakhali", "gangamati", "fatrar chor", "sunrise", "sunset"],
    ),
    DestinationSpec(
        destination_id="sreemangal",
        name="Sreemangal",
        bengali_name="শ্রীমঙ্গল",
        division="Sylhet",
        district="Moulvibazar",
        primary_scene="landscape",
        scene_tags=["landscape", "forest"],
        search_queries=["Sreemangal tea garden Bangladesh", "Lawachara National Park Sreemangal"],
        wikimedia_categories=["Category:Sreemangal_Upazila", "Category:Lawachara_National_Park"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["sreemangal", "srimangal", "lawachara", "baikkabeel", "tea", "moulvibazar"],
    ),
    DestinationSpec(
        destination_id="madhabkunda",
        name="Madhabkunda Waterfall",
        bengali_name="মাধবকুণ্ড জলপ্রপাত",
        division="Sylhet",
        district="Moulvibazar",
        primary_scene="river",
        scene_tags=["river", "forest", "landscape"],
        search_queries=["Madhabkunda waterfall Bangladesh", "Madhabkunda Moulvibazar"],
        wikimedia_categories=["Category:Madhabkunda_waterfall"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["madhabkunda", "waterfall", "barlekha", "moulvibazar"],
    ),
    DestinationSpec(
        destination_id="tanguar-haor",
        name="Tanguar Haor",
        bengali_name="টাঙ্গুয়ার হাওর",
        division="Sylhet",
        district="Sunamganj",
        primary_scene="river",
        scene_tags=["river", "landscape"],
        search_queries=["Tanguar Haor Sunamganj Bangladesh", "Tanguar Haor wetland Bangladesh"],
        wikimedia_categories=["Category:Tanguar_Haor"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["tanguar", "haor", "sunamganj", "tahirpur", "niladri", "shimul"],
    ),
    DestinationSpec(
        destination_id="sonargaon",
        name="Sonargaon",
        bengali_name="সোনারগাঁও",
        division="Dhaka",
        district="Narayanganj",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Sonargaon Panam Nagar Bangladesh", "Goaldi Mosque Sonargaon"],
        wikimedia_categories=["Category:Panam_Nagar", "Category:Sonargaon"],
        official_urls=["https://archaeology.gov.bd/", "https://tourismboard.gov.bd/"],
        relevance_keywords=["sonargaon", "panam", "goaldi", "folk art", "narayanganj"],
    ),
    DestinationSpec(
        destination_id="paharpur",
        name="Paharpur",
        bengali_name="পাহাড়পুর",
        division="Rajshahi",
        district="Naogaon",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Somapura Mahavihara Paharpur Bangladesh", "Paharpur Buddhist Vihara"],
        wikimedia_categories=["Category:Somapura_Mahavihara"],
        official_urls=["https://archaeology.gov.bd/", "https://tourismboard.gov.bd/"],
        relevance_keywords=["paharpur", "somapura", "mahavihara", "vihara", "naogaon"],
    ),
    DestinationSpec(
        destination_id="mahasthangarh",
        name="Mahasthangarh",
        bengali_name="মহাস্থানগড়",
        division="Rajshahi",
        district="Bogura",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Mahasthangarh Bogura Bangladesh", "Mahasthangarh citadel Bangladesh"],
        wikimedia_categories=["Category:Mahasthangarh"],
        official_urls=["https://archaeology.gov.bd/", "https://tourismboard.gov.bd/"],
        relevance_keywords=["mahasthangarh", "mahasthan", "bogra", "bogura", "govinda bhita", "behula"],
    ),
    # Additional verified destinations across Bangladesh
    DestinationSpec(
        destination_id="bagerhat-sixty-dome",
        name="Sixty Dome Mosque (Bagerhat)",
        bengali_name="ষাট গম্বুজ মসজিদ",
        division="Khulna",
        district="Bagerhat",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Sixty Dome Mosque Bagerhat Bangladesh", "Shat Gombuj Mosque"],
        wikimedia_categories=["Category:Sixty_Dome_Mosque"],
        official_urls=["https://archaeology.gov.bd/"],
        relevance_keywords=["sixty dome", "shat gombuj", "shait gumbad", "bagerhat"],
    ),
    DestinationSpec(
        destination_id="sada-pathor",
        name="Bholaganj Sada Pathor",
        bengali_name="ভোলাগঞ্জ সাদা পাথর",
        division="Sylhet",
        district="Sylhet",
        primary_scene="river",
        scene_tags=["river", "mountain", "landscape"],
        search_queries=["Sada Pathor Bholaganj Sylhet Bangladesh", "Bholaganj stone river"],
        wikimedia_categories=["Category:Sada_Pathor,_Bholaganj"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["sada pathor", "shada pathor", "bholaganj", "companiganj", "dhalai"],
    ),
    DestinationSpec(
        destination_id="nikli-haor",
        name="Nikli Haor",
        bengali_name="নিকলী হাওর",
        division="Dhaka",
        district="Kishoreganj",
        primary_scene="river",
        scene_tags=["river", "landscape"],
        search_queries=["Nikli Haor Kishoreganj Bangladesh"],
        wikimedia_categories=["Category:Nikli_Upazila"],
        official_urls=["https://tourismboard.gov.bd/"],
        relevance_keywords=["nikli", "haor", "kishoreganj", "mithamain", "austagram"],
    ),
    DestinationSpec(
        destination_id="kantajew-temple",
        name="Kantajew Temple",
        bengali_name="কান্তজিউ মন্দির",
        division="Rangpur",
        district="Dinajpur",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Kantajew Temple Dinajpur Bangladesh", "Kantanagar Temple"],
        wikimedia_categories=["Category:Kantajew_Temple"],
        official_urls=["https://archaeology.gov.bd/"],
        relevance_keywords=["kantajew", "kantanagar", "kantaji", "dinajpur", "terracotta"],
    ),
    DestinationSpec(
        destination_id="lalbagh-fort",
        name="Lalbagh Fort",
        bengali_name="লালবাগ কেল্লা",
        division="Dhaka",
        district="Dhaka",
        primary_scene="heritage",
        scene_tags=["heritage", "architecture"],
        search_queries=["Lalbagh Fort Dhaka Bangladesh"],
        wikimedia_categories=["Category:Lalbagh_Fort"],
        official_urls=["https://archaeology.gov.bd/"],
        relevance_keywords=["lalbagh", "fort", "pari bibi", "dhaka", "mughal"],
    ),
]


DESTINATION_BY_ID: Dict[str, DestinationSpec] = {
    spec.destination_id: spec for spec in VERIFIED_DESTINATIONS
}


def resolve_destination_ids(requested: List[str] | None = None) -> List[DestinationSpec]:
    """Resolve user-supplied destination IDs or names into verified DestinationSpec entries."""
    if not requested:
        return list(VERIFIED_DESTINATIONS)
    resolved: List[DestinationSpec] = []
    seen = set()
    for raw in requested:
        key = raw.strip().lower().replace("_", "-").replace("'", "")
        match = DESTINATION_BY_ID.get(key)
        if not match:
            for spec in VERIFIED_DESTINATIONS:
                if (
                    key == spec.name.lower().replace("'", "")
                    or key in spec.destination_id
                    or key in spec.name.lower()
                ):
                    match = spec
                    break
        if match and match.destination_id not in seen:
            seen.add(match.destination_id)
            resolved.append(match)
    return resolved
