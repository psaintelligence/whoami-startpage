# Configuration

## Prerequisites

- Docker and Docker Compose.
- A free [MaxMind account](https://www.maxmind.com/en/geolite2/signup) for GeoIP database downloads.
- An optional [IPinfo.io](https://ipinfo.io) token for the IP threat intelligence card.

## Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```ini
# MaxMind GeoLite2 credentials — https://www.maxmind.com/en/geolite2/signup
MAXMIND_ACCOUNT_ID=123456
MAXMIND_LICENSE_KEY=xxxxxxxxxxxxxxxxxxxx

# IPinfo.io token — optional, enables the IP Intel card
IPINFO_TOKEN=xxxxxxxxxxxxxxxxxxxx
```

## Running with Docker Compose

```bash
docker compose up -d
```

The `geoipupdate` service is commented out by default in `docker-compose.yml`. Uncomment it to enable automatic MaxMind database refreshes every 72 hours.

The app listens on `http://localhost:8000` and emits structured JSON logs to stdout:

```bash
docker compose logs -f app
```
