# The Greeter

A hospitality experience orchestration proof of concept. This repository currently contains the Modern Concierge frontend foundation.

## Run locally

```bash
npm install
npm run dev
```

## Build

```bash
npm run build
```

## Backend (Phase 1)

The FastAPI backend accepts simulated reservation events, validates stay dates and event types, prevents duplicate event processing, and handles reservation creation, modification and cancellation. Data is stored locally in SQLite.

See [backend setup and API documentation](backend/README.md). Example payloads are in `backend/sample_events/`.

## Current scope

The frontend includes an overview dashboard, guest journeys, fulfilment queue, communication hub, resort registry, insights and settings. The current screens use demo data and simulated interactions only. They do not send guest messages or create real partner bookings.

## Design direction

Modern Concierge: warm ivory, muted sage, forest green, soft terracotta and bronze accents, editorial headings, readable operational typography and responsive layouts.
