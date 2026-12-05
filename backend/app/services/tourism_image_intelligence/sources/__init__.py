"""Source adapters registry for the Bangladesh Tourism Image Intelligence System."""

from typing import Dict

from app.services.tourism_image_intelligence.sources.base import BaseImageSource
from app.services.tourism_image_intelligence.sources.flickr import FlickrSource
from app.services.tourism_image_intelligence.sources.official_tourism import OfficialTourismWebsiteSource
from app.services.tourism_image_intelligence.sources.openverse import OpenverseSource
from app.services.tourism_image_intelligence.sources.pexels import PexelsSource
from app.services.tourism_image_intelligence.sources.pixabay import PixabaySource
from app.services.tourism_image_intelligence.sources.unsplash import UnsplashSource
from app.services.tourism_image_intelligence.sources.wikimedia import WikimediaCommonsSource


SOURCE_REGISTRY: Dict[str, BaseImageSource] = {
    "wikimedia_commons": WikimediaCommonsSource(),
    "openverse": OpenverseSource(),
    "pexels": PexelsSource(),
    "pixabay": PixabaySource(),
    "unsplash": UnsplashSource(),
    "flickr": FlickrSource(),
    "official_tourism": OfficialTourismWebsiteSource(),
}

DEFAULT_SOURCE_ORDER = [
    "wikimedia_commons",
    "openverse",
    "pexels",
    "pixabay",
    "unsplash",
    "flickr",
    "official_tourism",
]
