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

## Restaurant onboarding

The operator creates the restaurant after receiving its full address and owner email. Set `GEOAPIFY_API_KEY` in the root `.env` and run from the backend directory:

```powershell
.\.venv\Scripts\python.exe -m onboard_restaurant --name "Example Restaurant" --email "owner@example.com" --address "Street and number, postal code, city, country"
```

Select the matching address from the lookup results, then send the printed one-time invitation link privately to the verified owner email. The owner chooses a password in the app. The link expires after 24 hours and is consumed only after a password is set. If no result matches, cancel and confirm the address with the owner. The profile shows the saved address. Address corrections go through the operator so existing reservations can be reviewed before a time-zone change. Existing restaurants retain their current time zone and can continue with an address pending confirmation.

For a pending invitation, run the same command with `--email owner@example.com --reissue` in place of the restaurant details. Reissuing invalidates the previous link. The default application URL is for local development. Use `--app-url` with the deployed HTTPS origin once the frontend and API are configured for that origin.
