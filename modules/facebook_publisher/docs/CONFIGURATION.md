# Server configuration

This file will be expanded with provider-specific setup after the backend implementation is complete.

All credentials must be configured as server environment secrets, never committed.

Planned settings:
- `DASHBOARD_PASSWORD_HASH`: password hash (not plaintext).
- `SESSION_SECRET`: random secret used to sign secure sessions.
- `GITHUB_TOKEN`: fine-grained token limited to the Creator repository, Actions: read and Contents: read as required by the artifact endpoints.
- `CREATOR_REPOSITORY`: `lettermanagementorthosgpgi-coder/jyotirling-youtube-shorts`.
- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`: a dedicated OAuth client/token authorized for the intended channel and YouTube upload scope.
- Persistent database/storage configuration.

Never paste these values into ChatGPT or place them in a frontend file.
