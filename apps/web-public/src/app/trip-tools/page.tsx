import type { Metadata } from "next";
import { TripToolsClient } from "./TripToolsClient";

export const metadata: Metadata = {
  title: "ভ্রমণ সরঞ্জাম | ShopnoJatra",
  description:
    "দামের পূর্বাভাস (অনুমান মাত্র) ও আবহাওয়া অনুযায়ী প্যাকিং তালিকা — এক জায়গায়।",
  alternates: { canonical: "/trip-tools" },
};

export default function TripToolsPage() {
  return (
    <div className="min-h-screen bg-slate-50 py-12 dark:bg-slate-950 sm:py-16">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-3xl text-center">
          <h1 className="font-heading text-4xl font-extrabold text-navy-900 dark:text-white sm:text-5xl">
            ভ্রমণ সরঞ্জাম
          </h1>
          <p className="mt-3 text-base text-slate-600 dark:text-slate-400">
            দামের পূর্বাভাস (অনুমান মাত্র, নিশ্চয়তা নয়) ও আবহাওয়া অনুযায়ী
            প্যাকিং তালিকা। লাইভ ট্রিপ ট্র্যাকিং ও খরচের হিসাব মোবাইল অ্যাপের
            ভ্রমণ সরঞ্জামে আছে।
          </p>
        </div>
        <div className="mt-10">
          <TripToolsClient />
        </div>
      </div>
    </div>
  );
}
