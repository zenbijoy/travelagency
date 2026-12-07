BEGIN;

ALTER TABLE public.hotel_room_availability
  ADD COLUMN IF NOT EXISTS date DATE,
  ADD COLUMN IF NOT EXISTS check_in_date DATE,
  ADD COLUMN IF NOT EXISTS check_out_date DATE,
  ADD COLUMN IF NOT EXISTS available_count INTEGER NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS price NUMERIC(10, 2),
  ADD COLUMN IF NOT EXISTS currency TEXT NOT NULL DEFAULT 'BDT',
  ADD COLUMN IF NOT EXISTS price_modifier NUMERIC(5, 2) NOT NULL DEFAULT 1.0,
  ADD COLUMN IF NOT EXISTS is_blocked BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS block_type TEXT NOT NULL DEFAULT 'blocked';

UPDATE public.hotel_room_availability
SET date = COALESCE(date, check_in_date, CURRENT_DATE),
    check_in_date = COALESCE(check_in_date, date, CURRENT_DATE),
    check_out_date = COALESCE(check_out_date, date + 1, CURRENT_DATE + 1),
    available_count = COALESCE(available_count, 1),
    price_modifier = COALESCE(price_modifier, 1.0),
    is_blocked = COALESCE(is_blocked, false),
    block_type = COALESCE(block_type, 'blocked');

WITH ranked AS (
  SELECT id, row_number() OVER (PARTITION BY room_id, date ORDER BY id) AS row_number
  FROM public.hotel_room_availability
)
DELETE FROM public.hotel_room_availability availability
USING ranked
WHERE availability.id = ranked.id
  AND ranked.row_number > 1;

CREATE UNIQUE INDEX IF NOT EXISTS uq_hotel_room_availability_room_date
  ON public.hotel_room_availability (room_id, date);

INSERT INTO public.hotel_room_availability (
  id, room_id, date, check_in_date, check_out_date, available_count,
  price, price_modifier, is_blocked, block_type, currency
)
SELECT
  gen_random_uuid(), room_id, stay_date::date, stay_date::date,
  (stay_date::date + 1), available_count, price, price_modifier,
  is_blocked, block_type, currency
FROM (
  SELECT DISTINCT ON (availability.room_id, stay_date::date)
    availability.room_id,
    stay_date,
    availability.available_count,
    availability.price,
    availability.price_modifier,
    availability.is_blocked,
    availability.block_type,
    availability.currency
  FROM public.hotel_room_availability availability
  CROSS JOIN LATERAL generate_series(
    availability.check_in_date + 1,
    availability.check_out_date - 1,
    interval '1 day'
  ) AS stay_date
  WHERE availability.check_out_date > availability.check_in_date + 1
  ORDER BY availability.room_id, stay_date::date, availability.available_count, availability.id
) expanded
ON CONFLICT (room_id, date) DO NOTHING;

UPDATE public.hotel_room_availability
SET check_in_date = date,
    check_out_date = date + 1,
    price = COALESCE(price, 0);

ALTER TABLE public.hotel_room_availability
  ALTER COLUMN date SET NOT NULL;

ALTER TABLE public.hotel_room_availability
  DROP CONSTRAINT IF EXISTS hotel_room_availability_block_type_check;

ALTER TABLE public.hotel_room_availability
  ADD CONSTRAINT hotel_room_availability_block_type_check
  CHECK (block_type IN ('blocked', 'maintenance'));

ALTER TABLE public.hotel_ota_connections
  DROP CONSTRAINT IF EXISTS hotel_ota_connections_provider_check;

ALTER TABLE public.hotel_ota_connections
  ADD CONSTRAINT hotel_ota_connections_provider_check
  CHECK (provider IN ('booking_com', 'airbnb', 'shopnojatra', 'agoda', 'expedia', 'hotelbeds', 'ical', 'other'));

COMMIT;