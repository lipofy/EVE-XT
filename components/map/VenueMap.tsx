"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Map, {
  Layer,
  Marker,
  Source,
  type MapRef,
  GeolocateControl,
} from "react-map-gl/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { VenueSheet } from "@/components/map/VenueSheet";

const MUNICH = { latitude: 48.1374, longitude: 11.5755, zoom: 12.5 };
const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

// venues stay visible even if the tile CDN is unreachable
const FALLBACK_STYLE = {
  version: 8 as const,
  sources: {},
  layers: [
    { id: "bg", type: "background" as const, paint: { "background-color": "#e9e5dc" } },
  ],
};

export type MapVenue = {
  id: string;
  slug: string;
  name: string;
  category: string;
  lat: number;
  lng: number;
  has_terrace: boolean;
  terrace_azimuth: number | null;
  terrace_horizon_elevation: number | null;
};

const CAT_COLOR: Record<string, string> = {
  biergarten: "#34c759",
  bar: "#5856d6",
  pub: "#ff9500",
  restaurant: "#ff3b30",
  cafe: "#30b0c7",
};

export function VenueMap() {
  const supabase = supabaseBrowser();
  const router = useRouter();
  const mapRef = useRef<MapRef>(null);
  const [selected, setSelected] = useState<MapVenue | null>(null);
  const [styleFailed, setStyleFailed] = useState(false);
  const [styleLoaded, setStyleLoaded] = useState(false);

  // if the tile CDN doesn't answer quickly, switch to the offline style so
  // venue pins are never hostage to an external host
  useEffect(() => {
    if (styleLoaded || styleFailed) return;
    const t = setTimeout(() => setStyleFailed(true), 6000);
    return () => clearTimeout(t);
  }, [styleLoaded, styleFailed]);

  const { data: venues } = useQuery({
    queryKey: ["map-venues"],
    staleTime: 5 * 60_000,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("venues")
        .select(
          "id,slug,name,category,lat,lng,has_terrace,terrace_azimuth,terrace_horizon_elevation"
        )
        .eq("is_active", true);
      if (error) throw error;
      return data as MapVenue[];
    },
  });

  const { data: busy } = useQuery({
    queryKey: ["busy"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const { data } = await supabase.rpc("get_busy_venues");
      return Object.fromEntries(
        (data ?? []).map((b) => [b.venue_id, Number(b.people_2h)])
      ) as Record<string, number>;
    },
  });

  const { data: friends } = useQuery({
    queryKey: ["friends-now"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const { data } = await supabase.rpc("get_friends_now");
      return data ?? [];
    },
  });

  const { data: promoVenueIds } = useQuery({
    queryKey: ["promo-venues"],
    refetchInterval: 5 * 60_000,
    queryFn: async () => {
      const { data } = await supabase.from("promos_live_now").select("venue_id");
      return new Set((data ?? []).map((p) => p.venue_id as string));
    },
  });

  const geojson = useMemo(
    () => ({
      type: "FeatureCollection" as const,
      features: (venues ?? []).map((v) => ({
        type: "Feature" as const,
        properties: {
          id: v.id,
          color: CAT_COLOR[v.category] ?? "#8e8e93",
          busy: busy?.[v.id] ?? 0,
          promo: promoVenueIds?.has(v.id) ? 1 : 0,
        },
        geometry: { type: "Point" as const, coordinates: [v.lng, v.lat] },
      })),
    }),
    [venues, busy, promoVenueIds]
  );

  return (
    <div className="absolute inset-0">
      <Map
        ref={mapRef}
        initialViewState={MUNICH}
        mapStyle={styleFailed ? FALLBACK_STYLE : STYLE_URL}
        attributionControl={{ compact: true }}
        onLoad={() => setStyleLoaded(true)}
        onError={(e) => {
          if (!styleFailed && /style|Failed to fetch|AJAXError|405|403/i.test(String(e.error))) {
            setStyleFailed(true);
          }
        }}
        onClick={(e) => {
          const f = mapRef.current?.queryRenderedFeatures(e.point, {
            layers: ["venue-dots", "venue-busy"],
          })?.[0];
          if (f?.properties?.id && venues) {
            const v = venues.find((x) => x.id === f.properties.id);
            if (v) setSelected(v);
          }
        }}
      >
        <GeolocateControl position="top-right" />
        <Source id="venues" type="geojson" data={geojson}>
          {/* busy pulse under the dot */}
          <Layer
            id="venue-busy"
            type="circle"
            filter={[">", ["get", "busy"], 0]}
            paint={{
              "circle-radius": [
                "interpolate",
                ["linear"],
                ["get", "busy"],
                1, 14,
                10, 34,
              ],
              "circle-color": "#ff9500",
              "circle-opacity": 0.35,
            }}
          />
          <Layer
            id="venue-dots"
            type="circle"
            paint={{
              "circle-radius": ["case", ["==", ["get", "promo"], 1], 9, 6],
              "circle-color": ["get", "color"],
              "circle-stroke-width": ["case", ["==", ["get", "promo"], 1], 3, 1.5],
              "circle-stroke-color": [
                "case",
                ["==", ["get", "promo"], 1],
                "#ffcc00",
                "#ffffff",
              ],
            }}
          />
        </Source>

        {(friends ?? []).map((f) => (
          <Marker
            key={f.user_id}
            latitude={f.lat}
            longitude={f.lng}
            anchor="bottom"
            onClick={() => router.push(`/profile/${f.handle}`)}
          >
            <div className="flex flex-col items-center">
              <div className="rounded-full border-2 border-white shadow-lg">
                <Avatar
                  config={f.avatar_config as AvatarConfig}
                  seed={f.handle as string}
                  size={36}
                />
              </div>
              <span className="mt-0.5 rounded-full bg-black/70 px-1.5 py-0.5 text-[10px] font-medium text-white">
                {f.handle}
              </span>
            </div>
          </Marker>
        ))}
      </Map>

      <VenueSheet
        venue={selected}
        busyCount={selected ? (busy?.[selected.id] ?? 0) : 0}
        onClose={() => setSelected(null)}
      />
    </div>
  );
}
