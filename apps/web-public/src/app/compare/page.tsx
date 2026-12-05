import type { Metadata } from "next";
import { SavedItemsPage } from "../../components/SavedItemsPage";

export const metadata: Metadata = {
  title: "Compare Destinations and Tours | ShopnoJatra",
  description: "Compare genuinely available destination and itinerary fields.",
  robots: { index: false, follow: false },
};

export default function ComparePage() {
  return <SavedItemsPage mode="compare" />;
}
