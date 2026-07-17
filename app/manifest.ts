import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Prost München",
    short_name: "Prost",
    description:
      "Check-in-App für Münchner Lokale: Biergärten, Bars, Freunde, Sonnenstand & das günstigste Helle.",
    start_url: "/feed",
    display: "standalone",
    background_color: "#f2f2f7",
    theme_color: "#d9930d",
    lang: "de",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
  };
}
