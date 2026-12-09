# ADR 0028 · CCTV camera registry

CCTV inventory is off by default and enabled per school with the `school-cctv` feature flag. Owner and Admin can register cameras. Principal and Gate Operator can view the inventory. Existing tenants refresh system grants with `python backend/manage.py seed_roles <tenant-slug>`.

The registry accepts a camera code, name, location and a private RTSP or RTSPS URL. It encrypts the entire connection URL using a tenant-specific key derived from Django's server secret. Store the server secret securely across restarts. Inventory responses contain the camera ID, code, name and location. Audit records capture registrations and inventory reads and exclude the credential envelope.

The inventory is in **School → Cameras**. Registration and listing are served under `/api/v1/school/cctv/cameras/`. The stream gateway, playback authorization, health checks and retention controls are separate work.
