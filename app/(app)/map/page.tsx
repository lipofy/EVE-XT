import { VenueMap } from "@/components/map/VenueMap";

export default function MapPage() {
  return (
    <main className="fixed inset-0 bottom-[calc(var(--tabbar-h)+env(safe-area-inset-bottom))] mx-auto max-w-lg overflow-hidden">
      <VenueMap />
    </main>
  );
}
