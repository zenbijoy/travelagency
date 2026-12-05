import type { Metadata } from "next";
import { SavedItemsPage } from "../../components/SavedItemsPage";

export const metadata: Metadata = {
  title: "Guest Wishlist | ShopnoJatra",
  description: "Review destinations and tours saved in this browser.",
  robots: { index: false, follow: false },
};

export default function WishlistPage() {
  return <SavedItemsPage mode="wishlist" />;
}
