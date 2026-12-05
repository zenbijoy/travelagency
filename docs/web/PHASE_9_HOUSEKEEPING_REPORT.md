# Phase 9 Housekeeping Report

## Status

Housekeeping UI exists, but its task data and transitions currently come from local in-memory seed data. The app does not yet display server-confirmed task changes.

## Backend contracts verified

- `GET /api/v1/hotel-pms/{hotel_id}/housekeeping` lists tasks.
- `POST /api/v1/hotel-pms/{hotel_id}/housekeeping` creates a task.
- `POST /api/v1/hotel-pms/housekeeping/{task_id}/transition` advances a task through the backend state machine.
- The backend transition service updates the associated room unit; the UI must refresh both housekeeping and inventory after success.

## Blockers

- The app lacks verified hotel membership context.
- Existing local assignment/status controls are not persistent and must not claim success.
- Staff directory and assignment identity need a supported server contract and authorization mapping before staff assignment is enabled.

## Required integration

Use backend task IDs and statuses, display API errors and loading states, disable duplicate transitions while submitting, and refresh task and room queries after server confirmation. Never infer room availability from a client-side click.
