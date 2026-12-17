# Instagram-like Social Media System

A runnable implementation of an Instagram-like social media platform with posts, follows, and hybrid fan-out news feed.

## High-Level Architecture

```
┌─────────────┐
│   Clients   │
│ (Mobile/Web)│
└──────┬──────┘
       │ HTTPS
       ▼
┌──────────────┐     ┌──────────────┐
│ API Gateway  │     │ Object Store │
│ (FastAPI)    │────▶│ (Local/S3)   │
│              │     │ Photos &     │
└──────┬───────┘     │ Videos       │
       │             └──────────────┘
       ▼
┌──────────────────────────────────────────┐
│            Service Layer                  │
│                                           │
│  ┌──────────┐  ┌──────────┐  ┌────────┐  │
│  │ Post     │  │ Follow   │  │ Feed   │  │
│  │ Service  │  │ Service  │  │ Service│  │
│  └──────────┘  └──────────┘  └────────┘  │
│  ┌──────────┐  ┌──────────┐  ┌────────┐  │
│  │ Media    │  │ User     │  │ Auth   │  │
│  │ Service  │  │ Service  │  │ Service│  │
│  └──────────┘  └──────────┘  └────────┘  │
└──────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│            Data Layer                     │
│  ┌──────────┐  ┌──────────┐              │
│  │ Post DB  │  │ Feed     │              │
│  │ (SQLite/ │  │ Cache    │              │
│  │  Postgres)│  │ (Memory/ │              │
│  └──────────┘  │  Redis)  │              │
│  ┌──────────┐  └──────────┘              │
│  │ User DB  │  ┌──────────┐              │
│  │          │  │ Follow   │              │
│  └──────────┘  │ Graph    │              │
│                └──────────┘              │
└──────────────────────────────────────────┘
```

## 1:1 Post Creation + Fan-Out Flow

```
Client              Post Service        Media Service        Feed Service
  │                      │                   │                    │
  │── POST /v1/posts ───▶│                   │                    │
  │   (photo + caption)  │                   │                    │
  │                      │── save_upload ───▶│                    │
  │                      │◀── media URLs ────│                    │
  │                      │                   │                    │
  │                      │── INSERT post ────▶                    │
  │                      │                   │                    │
  │                      │── fan_out_post ───────────────────────▶│
  │                      │                   │   for each follower│
  │                      │                   │   ZADD feed:{uid}  │
  │                      │                   │   (skip celebrities)
  │◀── 201 Created ──────│                   │                    │
```

## Hybrid Feed Generation

```
GET /v1/feed
       │
       ▼
┌──────────────────────────────────────────┐
│              Feed Service                 │
│                                           │
│  1. Read pre-computed feed from cache     │
│     (posts from normal users I follow)    │
│                                           │
│  2. Fetch recent posts from celebrities   │
│     I follow (fan-out on read)            │
│                                           │
│  3. Merge-sort by post_id (newest first)  │
│                                           │
│  4. Apply cursor pagination, return page  │
└──────────────────────────────────────────┘
```

## Follow + Feed Backfill Flow

```
Client          Follow Service       Feed Service
  │                   │                   │
  │── POST follow ───▶│                   │
  │                   │── INSERT edge ───▶│
  │                   │                   │
  │                   │── backfill_feed ──▶│
  │                   │   (last N posts    │
  │                   │    from followee)  │
  │◀── 200 OK ───────│                   │
```

## Quick Start

```bash
cd ~/nemo/instagram
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run server
uvicorn main:app --reload --port 8000

# Run tests
python -m pytest tests/ -v
```

API docs: http://localhost:8000/docs

## API Endpoints

### Auth
- `POST /v1/auth/register` -- Register a new user
- `POST /v1/auth/login` -- Login and get JWT token

### Users
- `GET /v1/users/{user_id}` -- Get user profile
- `PUT /v1/users/me` -- Update own profile
- `GET /v1/users/search/?q=...` -- Search users by username

### Posts
- `POST /v1/posts/` -- Create post (multipart: file + caption)
- `GET /v1/posts/{post_id}` -- Get a single post
- `DELETE /v1/posts/{post_id}` -- Delete own post
- `GET /v1/posts/user/{user_id}` -- Get user's posts (paginated)

### Follows
- `POST /v1/users/{user_id}/follow` -- Follow a user
- `DELETE /v1/users/{user_id}/follow` -- Unfollow a user
- `GET /v1/users/{user_id}/followers` -- List followers
- `GET /v1/users/{user_id}/following` -- List following

### Feed
- `GET /v1/feed/?cursor=...&limit=20` -- Get news feed (paginated)

## Project Structure

```
instagram/
├── main.py                 # FastAPI entry point
├── config.py               # Configuration
├── DESIGN.md               # System design document
├── README.md               # This file
├── requirements.txt        # Python dependencies
├── models/
│   ├── database.py         # SQLAlchemy async engine
│   ├── user.py             # User table
│   ├── post.py             # Post table
│   └── follow.py           # Follow relationship table
├── services/
│   ├── id_generator.py     # Snowflake ID generator
│   ├── auth_service.py     # JWT + bcrypt auth
│   ├── user_service.py     # Profile CRUD + search
│   ├── post_service.py     # Post CRUD
│   ├── follow_service.py   # Follow/unfollow + queries
│   ├── media_service.py    # File upload + thumbnail generation
│   └── feed_service.py     # Hybrid fan-out feed
├── routers/
│   ├── deps.py             # Shared JWT auth dependency
│   ├── auth.py             # Register/login endpoints
│   ├── users.py            # Profile endpoints
│   ├── posts.py            # Post CRUD endpoints
│   ├── follows.py          # Follow endpoints
│   └── feed.py             # Feed endpoint
└── tests/                  # 48 tests across 7 test files
    ├── conftest.py
    ├── test_id_generator.py
    ├── test_auth_service.py
    ├── test_post_service.py
    ├── test_follow_service.py
    ├── test_feed_service.py
    ├── test_user_service.py
    └── test_media_service.py
```

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| Hybrid fan-out | Normal users: fan-out on write (fast reads). Celebrities: fan-out on read (no write amplification) |
| Snowflake IDs | Time-sortable, no coordination -- eliminates ORDER BY timestamp |
| Cursor pagination | Stable pagination unlike offset-based; uses post_id as cursor |
| Local media storage | Swappable to S3 pre-signed URLs in production |
| In-memory feed cache | Simulates Redis sorted sets; production uses Redis ZREVRANGEBYSCORE |
