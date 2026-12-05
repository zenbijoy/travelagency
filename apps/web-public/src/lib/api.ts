import {
  ApiClientError,
  ShopnoJatraClient,
  type DestinationApiItem,
  type HotelResponse,
  type StandardResponse,
  type TourSummaryApiItem,
} from "@shopnojatra/api-client";
import type {
  BookingReceipt,
  BookingSubmission,
  Destination,
  Flight,
  Hotel,
  Tour,
} from "../types";

const API_BASE_URL =
  (typeof window === "undefined"
    ? process.env.INTERNAL_API_URL?.replace(/\/api\/v1\/?$/, "")
    : window.location.hostname !== "localhost" && window.location.hostname !== "127.0.0.1"
      ? window.location.origin
      : undefined) ||
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/api\/v1\/?$/, "") ||
  "http://localhost:8000";

export const customApiClient = new ShopnoJatraClient({
  baseUrl: API_BASE_URL,
  getToken: async () => {
    if (typeof window === "undefined") return null;
    const { createSupabaseBrowserClient } = await import("./supabase-browser");
    const supabase = createSupabaseBrowserClient();
    const { data } = await supabase.auth.getSession();
    return data.session?.access_token || null;
  },
});

function mapHotel(hotel: HotelResponse): Hotel {
  return {
    id: hotel.id,
    name: hotel.name,
    tagline: hotel.description || hotel.city,
    city: hotel.city,
    division: hotel.address ? hotel.address.split(",").pop()?.trim() || hotel.country : hotel.country,
    address: hotel.address || hotel.city,
    starRating: hotel.star_rating,
    reviewScore: hotel.review_score || 0,
    reviewCount: hotel.review_count || 0,
    startingPriceBDT: hotel.rooms?.find((room) => room.currency.toUpperCase() === "BDT")?.base_price_per_night || 0,
    startingPriceValue: hotel.rooms?.[0]?.base_price_per_night || 0,
    priceCurrency: hotel.rooms?.[0]?.currency.toUpperCase(),
    heroImage: hotel.hero_image || "/images/hotel-placeholder.svg",
    images: hotel.images?.length ? hotel.images : ["/images/hotel-placeholder.svg"],
    amenities: hotel.amenities || [],
    description: hotel.description || "",
    rooms: (hotel.rooms || []).map((room) => ({
      id: room.id,
      hotelId: room.hotel_id,
      name: room.name,
      category: (
        ["standard", "deluxe", "executive_suite", "presidential_suite", "villa"].includes(
          room.room_type,
        )
          ? room.room_type
          : "standard"
      ) as Hotel["rooms"][number]["category"],
      bedConfiguration: room.bed_type || "Standard bed",
      maxOccupancy: room.max_occupancy,
      sizeSqm: room.size_sqm,
      basePriceBDT: room.base_price_per_night,
      basePriceValue: room.base_price_per_night,
      priceCurrency: room.currency.toUpperCase(),
      amenities: room.amenities || [],
      images: room.images || [],
      availableUnits: room.is_available ? 1 : 0,
    })),
    reviews: [],
    featured: hotel.is_featured,
  };
}

export async function searchFlights(params?: {
  origin?: string;
  destination?: string;
  departure_date?: string;
  cabin_class?: string;
}): Promise<Flight[]> {
  if (!params?.origin || !params.destination || !params.departure_date) {
    return [];
  }
  try {
    const result = await customApiClient.flights.search({
      origin: params.origin,
      destination: params.destination,
      departure_date: params.departure_date,
      cabin_class: params.cabin_class as
        | "economy"
        | "premium_economy"
        | "business"
        | "first"
        | undefined,
      page: 1,
      page_size: 20,
    });
    return result.items.map((flight) => ({
      id: flight.id,
      flightNumber: flight.flight_number,
      airline: flight.airline,
      airlineCode: flight.airline.slice(0, 2).toUpperCase(),
      origin: flight.origin_airport,
      originCity: flight.origin_airport,
      destination: flight.destination_airport,
      destinationCity: flight.destination_airport,
      departureTime: flight.departure_time,
      arrivalTime: flight.arrival_time,
      duration: `${Math.round(flight.duration_minutes / 60)}h`,
      cabinClass: params.cabin_class,
      priceBDT: flight.currency.toUpperCase() === "BDT" ? flight.base_price : 0,
      priceValue: flight.base_price,
      priceCurrency: flight.currency.toUpperCase(),
      refundable: flight.is_refundable,
      baggageAllowance: flight.baggage_allowance || "",
      seatsAvailable: flight.available_seats,
    }));
  } catch (error) {
    console.error("Flight search unavailable:", error);
    throw error;
  }
}

export async function searchHotels(params?: {
  city?: string;
  check_in?: string;
  check_out?: string;
  guests?: number;
  rooms?: number;
  min_price?: number;
  max_price?: number;
  min_star_rating?: number;
}): Promise<Hotel[]> {
  if (!params?.city?.trim()) return [];

  try {
    const result = await customApiClient.hotels.search({
      city: params.city,
      check_in: params.check_in || defaultStayDates().checkIn,
      check_out: params.check_out || defaultStayDates().checkOut,
      guests: params.guests || 1,
      rooms: params.rooms || 1,
      min_star_rating: params.min_star_rating,
      min_price: params.min_price,
      max_price: params.max_price,
      sort_by: "popularity",
      page: 1,
      page_size: 20,
    });
    return result.items.map(mapHotel);
  } catch (error) {
    console.error("Hotel search unavailable:", error);
    throw error;
  }
}

function defaultStayDates() {
  const checkIn = new Date();
  checkIn.setUTCDate(checkIn.getUTCDate() + 1);
  const checkOut = new Date(checkIn);
  checkOut.setUTCDate(checkOut.getUTCDate() + 1);
  return {
    checkIn: checkIn.toISOString().slice(0, 10),
    checkOut: checkOut.toISOString().slice(0, 10),
  };
}

export async function getHotelById(id: string): Promise<Hotel | null> {
  try {
    const result = await customApiClient.hotels.getById(id);
    if (!result.data) return null;
    const rooms = await customApiClient.hotels.getRooms(id);
    return mapHotel({
      ...result.data,
      rooms: rooms.data || result.data.rooms || [],
    });
  } catch (error) {
    console.error("Hotel detail unavailable:", error);
    throw error;
  }
}

function mapDestination(item: DestinationApiItem): Destination {
  return {
    id: item.id,
    slug: item.slug,
    name: item.name,
    bengaliName: item.bengali_name || item.name,
    country: item.country,
    tagline: item.tagline,
    division: item.division,
    category: item.category,
    categories: item.categories || [item.category],
    heroImage: item.hero_image,
    gallery: item.gallery || [],
    overview: item.overview,
    bestTimeToVisit: item.best_time_to_visit,
    estimatedBudgetMin: Number(item.estimated_budget_min || 0),
    estimatedBudgetMax: Number(item.estimated_budget_max || 0),
    currency: item.currency || "BDT",
    highlights: item.highlights || [],
    topAttractions: (item.top_attractions || []).map((a) => ({
      name: a.name,
      description: a.description,
      image: a.image || item.hero_image,
    })),
    activities: item.activities || [],
    tourCount: 0,
    hotelCount: 0,
    startingPriceBDT: Number(item.estimated_budget_min || 0),
    featured: item.is_featured,
    isPopular: item.is_popular,
    isTrending: item.is_trending,
    trendingRank: item.trending_rank ?? undefined,
  };
}

export async function getDestinations(params?: {
  search?: string;
  category?: string;
  country?: string;
  division?: string;
  featured?: boolean;
  popular?: boolean;
  trending?: boolean;
  sort_by?: string;
  page?: number;
  page_size?: number;
}): Promise<Destination[]> {
  try {
    const response = await customApiClient.discovery.listDestinations({
      page_size: 50,
      ...params,
    });
    const items = response.data?.items || [];
    return items.map(mapDestination);
  } catch (error) {
    console.warn("Destinations API unavailable:", error);
    return [];
  }
}

export async function getDestinationBySlug(slug: string): Promise<
  (Destination & { relatedTours?: Tour[]; relatedDestinations?: Destination[] }) | null
> {
  try {
    const response = await customApiClient.discovery.getDestinationBySlug(slug);
    if (response.data) {
      return {
        ...mapDestination(response.data),
        relatedTours: (response.data.related_tours || []).map(mapSummaryTour),
        relatedDestinations: (response.data.related_destinations || []).map(mapDestination),
      };
    }
  } catch (error) {
    console.warn(`Destination '${slug}' lookup failed:`, error);
  }
  return null;
}

function mapSummaryTour(item: TourSummaryApiItem): Tour {
  return {
    id: item.id,
    slug: item.slug,
    title: item.title,
    subtitle: item.description || item.destination,
    destinationSlug: item.destination.toLowerCase().replace(/\s+/g, "-"),
    destinationName: item.destination,
    durationDays: item.duration_days,
    durationNights: Math.max(item.duration_days - 1, 0),
    difficulty: item.difficulty_level,
    startingPriceBDT: item.currency.toUpperCase() === "BDT" ? Number(item.estimated_budget) : 0,
    startingPriceValue: Number(item.estimated_budget),
    priceCurrency: item.currency.toUpperCase(),
    heroImage: item.cover_image,
    gallery: [],
    overview: item.description || "",
    itinerary: (item.days || []).map((day) => ({
      day: day.day_number,
      title: day.title,
      description: day.notes || day.subtitle || "",
      activities: (day.items || []).map((entry) => entry.title),
      mealsIncluded: [],
      overnightStay: undefined,
    })),
    inclusions: item.highlights || [],
    exclusions: item.excluded_services || [],
    rating: Number(item.rating || 0),
    reviewCount: item.review_count || 0,
    departureDates: [],
    featured: item.is_featured,
  };
}

export async function searchDiscoveryTours(params?: {
  q?: string;
  destination?: string;
  travel_date?: string;
  duration_min?: number;
  duration_max?: number;
  travelers?: number;
  min_budget?: number;
  max_budget?: number;
  category?: string;
  min_rating?: number;
  available_only?: boolean;
  agency?: string;
  sort_by?: string;
  page?: number;
  page_size?: number;
}) {
  const response = await customApiClient.discovery.searchTours(params);
  return {
    items: (response.data?.items || []).map(mapSummaryTour),
    total: response.data?.total || 0,
    page: response.data?.page || 1,
    pageSize: response.data?.page_size || 12,
    totalPages: response.data?.total_pages || 1,
    hasNext: Boolean(response.data?.has_next),
    hasPrev: Boolean(response.data?.has_prev),
  };
}

type ItineraryApiItem = {
  id: string;
  slug: string;
  title: string;
  description?: string;
  cover_image: string;
  destination: string;
  duration_days: number;
  estimated_budget: number;
  currency: string;
  travel_category: string;
  difficulty_level: string;
  highlights: string[];
  rating: number;
  review_count: number;
  days: {
    day_number: number;
    title: string;
    subtitle?: string;
    notes?: string;
    items: { title: string; subtitle?: string }[];
  }[];
};

function mapTour(item: ItineraryApiItem): Tour {
  return {
    id: item.id,
    slug: item.slug,
    title: item.title,
    subtitle: item.description || item.destination,
    destinationSlug: item.destination.toLowerCase().replace(/\s+/g, "-"),
    destinationName: item.destination,
    durationDays: item.duration_days,
    durationNights: Math.max(item.duration_days - 1, 0),
    difficulty: item.difficulty_level,
    startingPriceBDT: item.currency.toUpperCase() === "BDT" ? item.estimated_budget : 0,
    startingPriceValue: item.estimated_budget,
    priceCurrency: item.currency.toUpperCase(),
    heroImage: item.cover_image,
    gallery: [],
    overview: item.description || "",
    itinerary: item.days.map((day) => ({
      day: day.day_number,
      title: day.title,
      description: day.notes || day.subtitle || "",
      activities: day.items.map((entry) => entry.title),
      mealsIncluded: [],
      overnightStay: undefined,
    })),
    inclusions: item.highlights || [],
    exclusions: [],
    rating: item.rating || 0,
    reviewCount: item.review_count || 0,
    departureDates: [],
  };
}

export async function getTours(destinationSlug?: string): Promise<Tour[]> {
  try {
    const destination = destinationSlug
      ? destinationSlug.replace(/-/g, " ")
      : undefined;
    const response = await customApiClient.request<
      StandardResponse<ItineraryApiItem[]>
    >("/api/v1/itineraries", {
      params: destination ? { destination, limit: 50 } : { limit: 50 },
    });
    return (response.data || []).map(mapTour);
  } catch (error) {
    console.error("Tour marketplace unavailable:", error);
    throw error;
  }
}

export async function getTourBySlug(slug: string): Promise<Tour | null> {
  const tours = await getTours();
  return tours.find((tour) => tour.slug === slug || tour.id === slug) || null;
}

export async function downloadBookingTicketPdf(bookingId: string, bookingReference: string): Promise<void> {
  if (typeof window === "undefined") return;
  const { createSupabaseBrowserClient } = await import("./supabase-browser");
  const supabase = createSupabaseBrowserClient();
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) {
    throw new Error("Please sign in to download your e-ticket.");
  }
  const response = await fetch(`${API_BASE_URL}/api/v1/bookings/${bookingId}/ticket`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new Error("Unable to download travel voucher PDF.");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `ticket-${bookingReference}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function submitBooking(
  submission: BookingSubmission & { quoteId?: string; roomId?: string },
): Promise<BookingReceipt> {
  if (!submission.quoteId) {
    throw new ApiClientError(
      400,
      "A server-generated quoteId from POST /api/v1/bookings/quotes is required before checkout.",
      null,
    );
  }
  const idempotencyKey =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `bk-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;

  const allowedTypes = ["flight", "hotel", "tour", "activity", "transfer", "package"] as const;
  type AllowedProductType = (typeof allowedTypes)[number];
  const normalizedType: AllowedProductType = allowedTypes.includes(
    submission.productType as AllowedProductType,
  )
    ? (submission.productType as AllowedProductType)
    : "hotel";

  const leadPassenger = submission.passengers[0];
  const created = await customApiClient.bookings.create({
    quote_id: submission.quoteId,
    product_type: normalizedType,
    destination_city: submission.destinationCity,
    start_date: submission.startDate,
    end_date: submission.endDate,
    number_of_guests: submission.guestsCount,
    items: [
      {
        product_type: normalizedType,
        product_id: submission.roomId || submission.productId,
        product_name: submission.productTitle,
        quantity: submission.guestsCount,
      },
    ],
    passengers: submission.passengers.map((p) => ({
      first_name: p.firstName,
      last_name: p.lastName,
      email: p.email,
      phone: p.phone,
      passenger_type: p.passengerType,
      passport_number: p.passportNumber,
      seat_preference: p.seatPreference,
    })),
    idempotency_key: idempotencyKey,
  });

  if (!created?.success || !created.data) {
    throw new ApiClientError(502, "Booking creation failed.", created);
  }

  return {
    bookingId: created.data.id,
    pnr: created.data.booking_reference,
    confirmationCode: created.data.booking_reference,
    productType: submission.productType,
    productTitle: submission.productTitle,
    customerName: leadPassenger
      ? `${leadPassenger.firstName} ${leadPassenger.lastName}`.trim()
      : "Traveler",
    customerEmail: leadPassenger?.email || "",
    customerPhone: leadPassenger?.phone || "",
    travelDates: created.data.end_date
      ? `${created.data.start_date || submission.startDate} to ${created.data.end_date}`
      : created.data.start_date || submission.startDate,
    totalAmountBDT: Number(created.data.final_price),
    paymentMethod: submission.paymentMethod,
    paymentStatus: created.data.status.toUpperCase() === "CONFIRMED" ? "CONFIRMED" : "PENDING",
    bookedAt: created.data.created_at,
  };
}
