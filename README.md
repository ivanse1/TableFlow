# TableFlow

Restaurant table reservation and floor management system.

## Tech Stack

- Frontend: React + TypeScript
- Backend: Python + FastAPI
- Database: PostgreSQL
- API: REST
- Infrastructure: Docker Compose

## Project Status

Initial setup.

## Shared tablet

1. From **Profile → Create staff account**, an owner or manager creates a dedicated account for the tablet with the **Staff** role and a temporary password.
2. On the tablet, sign in with that account, replace its temporary password, and sign in again. Staff can work with reservations. Table and account management require an authorized personal account.
3. Use **Sign out** at the end of the shift to revoke the tablet's session. Personal sessions on other devices continue independently. Actions taken on the shared tablet use the tablet account; use a personal account when individual attribution is needed.

This setup assumes the tablet can reach the deployed application over HTTPS. Network deployment and validation on a physical iPad are tracked under step 7.
