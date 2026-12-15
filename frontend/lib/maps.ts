export interface VenueMapParams {
  venue?: string | null;
  venueAddress?: string | null;
  mapQuery?: string | null;
  latitude?: string | null;
  longitude?: string | null;
  googleMapsUrl?: string | null;
}

export function buildVenueMapEmbedUrl({
  venue,
  venueAddress,
  mapQuery,
  latitude,
  longitude,
}: VenueMapParams): string {
  const lat = latitude?.trim() || "";
  const lng = longitude?.trim() || "";
  const query =
    mapQuery?.trim() ||
    [venue?.trim(), venueAddress?.trim()].filter(Boolean).join(", ") ||
    (lat && lng ? `${lat},${lng}` : "Hyderabad, Telangana");

  // Direct /maps/embed endpoint avoids maps.google.com 301 redirect X-Frame-Options: SAMEORIGIN blocks on mobile browsers.
  const encodedQuery = encodeURIComponent(query).replace(/%20/g, "+");
  return `https://www.google.com/maps/embed?origin=mfe&pb=!1m3!2m1!1s${encodedQuery}!6i15`;
}

export function buildVenueDirectionsUrl({
  venue,
  venueAddress,
  mapQuery,
  latitude,
  longitude,
  googleMapsUrl,
}: VenueMapParams): string {
  if (googleMapsUrl?.trim()) return googleMapsUrl.trim();
  const lat = latitude?.trim() || "";
  const lng = longitude?.trim() || "";
  const target =
    lat && lng
      ? `${lat},${lng}`
      : mapQuery?.trim() || [venue?.trim(), venueAddress?.trim()].filter(Boolean).join(", ") || "Hyderabad, Telangana";
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(target)}`;
}
