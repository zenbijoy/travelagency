# Phase 9 API Dependencies

Reviewed sources: `packages/api-client/src/client.ts`, `packages/api-client/src/types.ts`, `backend/app/api/v1/endpoints/hotel_pms.py`, and `backend/app/schemas/hotel_pms.py`.

| Capability | Backend contract | Status for hotel UI |
| --- | --- | --- |
| Room matrix | `GET /api/v1/hotel-pms/{hotel_id}/matrix` | Exists; UI still uses mock service |
| Room units | `GET/POST /api/v1/hotel-pms/{hotel_id}/units` | Backend exists; app integration required |
| Room update | `PATCH /api/v1/hotel-pms/units/{unit_id}` | Backend exists; app integration required |
| Express check-in | `POST /api/v1/hotel-pms/check-in` | Requires verified hotel ID and real booking reference |
| Folios | `GET /api/v1/hotel-pms/{hotel_id}/folios`, `GET /api/v1/hotel-pms/folios/{folio_id}` | Exists; client/app mapping required |
| Checkout | `POST /api/v1/hotel-pms/folios/{folio_id}/charges` | Exists; requires real folio and authoritative settlement |
| Housekeeping | `GET/POST /api/v1/hotel-pms/{hotel_id}/housekeeping`, `POST /api/v1/hotel-pms/housekeeping/{task_id}/transition` | Exists; UI currently local-only |
| Maintenance | list/create/update routes under `/api/v1/hotel-pms/{hotel_id}/maintenance` and `/maintenance/{ticket_id}` | Backend exists; client/UI integration absent |
| Rate rules | routes under `/api/v1/hotel-pms/{hotel_id}/rate-rules` and dynamic rates | Backend exists; UI currently local-only |
| Analytics | `GET /api/v1/hotel-pms/{hotel_id}/analytics` | Exists; UI currently uses seeded metrics |
| Reservations / booking lookup | No hotel PMS list/detail/search contract found in reviewed routes | Required for reservation list, calendar and arrival/departure workflows |
| Guest directory/profile | No hotel scoped guest directory contract found in reviewed routes | Required before guest management UI can use real data |
| Staff directory/assignment | No staff list/assignment contract found in reviewed hotel PMS client surface | Required before assignment/role UI can be enabled |
| Inventory blocks | No block create/release contract found in reviewed hotel PMS routes | Required before availability holds can be persisted |
| Payout withdrawal | No hotel PMS payout withdrawal contract found | Must remain unavailable |

## Cross-cutting dependency

The hotel auth context must provide a verified server session and server-resolved hotel membership. Do not accept a caller-selected hotel ID as proof of authorization. Until this exists, scoped PMS requests cannot safely be enabled from the hotel app.
