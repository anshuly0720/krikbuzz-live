import type { MetadataRoute } from "next";

export const dynamic = "force-static"; // the site is a static export

/** Lets a phone install the site like an app: "Add to Home Screen". */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Krikbuzz Live",
    short_name: "Krikbuzz",
    description: "Every ball of a live cricket match, also without a connection.",
    id: "/",
    start_url: "/match/demo/",
    display: "standalone",
    background_color: "#0e3b2b",
    theme_color: "#0e3b2b",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
