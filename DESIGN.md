# Instagram-like Social Media System Design

## 1. Requirements

### Functional Requirements
1. **Post Creation** -- Users upload photos/videos with a caption
2. **Follow System** -- Users follow/unfollow other users
3. **News Feed** -- Chronological feed of posts from followed users

### Non-Functional Requirements (assumed for production scale)
- **Scale**: 500M monthly active users, 100M daily active users
- **Availability**: 99.99% uptime (feed reads are critical)
- **Latency**: Feed generation < 200ms p99; uploads < 2s perceived
- **Durability**: Zero data loss on uploaded media
- **Read-heavy**: Read:Write ratio ~100:1

---

## 2. Capacity Estimation

### Traffic
| Metric | Value |
|--------|-------|
| DAU | 100M |
| Posts per day | 10M (10% of DAU post daily) |
| Feed reads per day | 2B (each user checks feed ~20 times/day) |
| Feed reads QPS | ~23K avg, ~70K peak |
| Post writes QPS | ~115 avg, ~350 peak |

### Storage
| Data | Estimate |
|------|----------|
| Average photo size | 500 KB (after resize, multiple resolutions) |
| Average video size | 5 MB (compressed, 15s clip) |
| Photos:Videos ratio | 80:20 |
| Daily media storage | 10M × (0.8 × 500KB + 0.2 × 5MB) = **14 TB/day** |
| Metadata per post | ~1 KB (caption, timestamps, user_id, media URLs) |
| Daily metadata | 10M × 1KB = 10 GB/day |
| 5-year media | ~25 PB |

### Bandwidth
| Direction | Estimate |
|-----------|----------|
| Ingress (uploads) | 10M × 0.8MB avg / 86400 ≈ **90 GB/s peak** (CDN absorbs most) |
| Egress (feed reads) | Dominated by CDN; origin serves metadata only |

---

## 3. High-Level Architecture

```
┌─────────────┐
│   Clients   │  (iOS, Android, Web)
│  (Mobile /  │
│   Browser)  │
└──────┬──────┘
       │ HTTPS
       ▼
┌──────────────┐     ┌──────────────┐
│  CDN / Edge  │◄────│ Object Store │
│  (CloudFront │     │   (S3)       │
│   / Akamai)  │     │  Photos &    │
└──────┬───────┘     │  Videos      │
       │             └──────────────┘
       ▼                    ▲
┌──────────────┐            │ upload
│    API       │            │
│   Gateway    │────────────┘
│  (rate limit,│
│   auth, TLS) │
└──────┬───────┘
       │
       ▼
┌──────────────────────────────────────────────────────┐
│                   Service Layer                       │
│                                                       │
│  ┌────────────┐  ┌────────────┐  ┌────────────────┐  │
│  │   Post     │  │  Follow    │  │   Feed         │  │
│  │  Service   │  │  Service   │  │  Service       │  │
│  └─────┬──────┘  └─────┬──────┘  └───────┬────────┘  │
│        │               │                 │            │
│  ┌─────┴──────┐  ┌─────┴──────┐  ┌───────┴────────┐  │
│  │   Media    │  │   User     │  │  Feed          │  │
│  │  Service   │  │   Service  │  │  Generation    │  │
│  │  (upload,  │  │  (profile, │  │  (fan-out)     │  │
│  │   resize)  │  │   search)  │  │                │  │
│  └────────────┘  └────────────┘  └────────────────┘  │
└──────────────────────────────────────────────────────┘
       │               │                 │
       ▼               ▼                 ▼
┌──────────────────────────────────────────────────────┐
│                   Data Layer                          │
│                                                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│  │ Post DB  │  │ Graph DB │  │ Feed     │            │
│  │(Postgres │  │(follower │  │ Cache    │            │
│  │ sharded) │  │ edges)   │  │ (Redis)  │            │
│  └──────────┘  └──────────┘  └──────────┘            │
│                                                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│  │ Object   │  │ Message  │  │ User DB  │            │
│  │ Store    │  │ Queue    │  │(Postgres │            │
│  │ (S3)     │  │ (Kafka)  │  │ sharded) │            │
│  └──────────┘  └──────────┘  └──────────┘            │
└──────────────────────────────────────────────────────┘
```

---

## 4. API Design

### Post Service
```
POST   /v1/posts                     # Create post (multipart: media + caption)
GET    /v1/posts/{post_id}           # Get a single post
DELETE /v1/posts/{post_id}           # Delete a post
```

### Follow Service
```
POST   /v1/users/{user_id}/follow    # Follow a user
DELETE /v1/users/{user_id}/follow    # Unfollow a user
GET    /v1/users/{user_id}/followers # List followers (paginated)
GET    /v1/users/{user_id}/following # List following (paginated)
```

### Feed Service
```
GET    /v1/feed?cursor={cursor}&limit={limit}  # Get user's feed (paginated)
```

### User Service
```
POST   /v1/users                     # Register
GET    /v1/users/{user_id}           # Get profile
PUT    /v1/users/{user_id}           # Update profile
```

All endpoints require `Authorization: Bearer <JWT>` header. Pagination uses cursor-based approach (post ID or timestamp) for stable results.

---

## 5. Data Model

### Users Table (PostgreSQL, sharded by user_id)
```sql
CREATE TABLE users (
    user_id       BIGINT PRIMARY KEY,    -- Snowflake ID
    username      VARCHAR(30) UNIQUE NOT NULL,
    display_name  VARCHAR(100),
    bio           TEXT,
    profile_pic   VARCHAR(500),          -- S3 URL
    created_at    TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_users_username ON users(username);
```

### Posts Table (PostgreSQL, sharded by user_id)
```sql
CREATE TABLE posts (
    post_id       BIGINT PRIMARY KEY,    -- Snowflake ID (time-sortable)
    user_id       BIGINT NOT NULL,
    caption       TEXT,
    media_type    SMALLINT NOT NULL,      -- 1=photo, 2=video
    media_url     VARCHAR(500) NOT NULL,  -- S3 key
    thumbnail_url VARCHAR(500),           -- for videos
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_posts_user_created ON posts(user_id, created_at DESC);
```

### Follow Graph (PostgreSQL or dedicated graph store, sharded by follower_id)
```sql
CREATE TABLE follows (
    follower_id   BIGINT NOT NULL,
    followee_id   BIGINT NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (follower_id, followee_id)
);
CREATE INDEX idx_follows_followee ON follows(followee_id, follower_id);
```

### Feed Cache (Redis Sorted Set)
```
Key:    feed:{user_id}
Score:  post creation timestamp (or Snowflake ID)
Member: post_id

ZREVRANGEBYSCORE feed:{user_id} +inf -inf LIMIT 0 50
```

---

## 6. Detailed Component Design

### 6.1 Post Creation Flow

```
Client                API Gateway          Post Service         Media Service         S3              Kafka
  │                       │                     │                    │                 │                │
  │── POST /v1/posts ────►│                     │                    │                 │                │
  │   (photo + caption)   │                     │                    │                 │                │
  │                       │── forward ──────────►│                    │                 │                │
  │                       │                     │── upload media ────►│                 │                │
  │                       │                     │                    │── PUT object ───►│                │
  │                       │                     │                    │◄── S3 URL ───────│                │
  │                       │                     │                    │                 │                │
  │                       │                     │                    │── resize/thumb ──►│ (async)       │
  │                       │                     │                    │                 │                │
  │                       │                     │◄── media URLs ─────│                 │                │
  │                       │                     │                    │                 │                │
  │                       │                     │── INSERT post DB ──►                 │                │
  │                       │                     │                    │                 │                │
  │                       │                     │── publish event ───────────────────────────────────────►│
  │                       │                     │   "post.created"   │                 │                │
  │                       │◄── 201 Created ─────│                    │                 │                │
  │◄── 201 ───────────────│                     │                    │                 │                │
```

**Media Processing Pipeline** (async, triggered by S3 upload event):
1. Generate multiple resolutions: 150×150 (thumbnail), 640×640 (medium), 1080×1080 (full)
2. For videos: generate thumbnail frame, transcode to H.264/HEVC, create adaptive bitrate variants
3. Store all variants in S3; update `media_url` / `thumbnail_url` in Post DB
4. Invalidate CDN cache for the post

### 6.2 Follow System

```
Client              Follow Service        Follow DB          Kafka            Feed Service
  │                      │                    │                │                   │
  │── POST follow ──────►│                    │                │                   │
  │                      │── INSERT edge ────►│                │                   │
  │                      │                    │                │                   │
  │                      │── publish ─────────────────────────►│                   │
  │                      │   "user.followed"  │                │                   │
  │◄── 200 OK ───────────│                    │                │                   │
  │                      │                    │                │── backfill feed ──►│
  │                      │                    │                │   (last N posts)   │
```

On follow: backfill the follower's feed cache with the followee's recent posts.
On unfollow: remove the followee's posts from the follower's feed cache (lazy or background).

### 6.3 Feed Generation (the core problem)

This is the most complex component. Two fundamental approaches:

#### Approach A: Fan-out on Write (Push Model)
When a user creates a post, push the post_id into every follower's feed cache.

```
post.created event
       │
       ▼
┌──────────────┐    ┌────────────┐
│ Fan-out      │───►│ Follow DB  │  "who follows this user?"
│ Workers      │    └────────────┘
│ (Kafka       │
│  consumers)  │    ┌────────────┐
│              │───►│ Redis      │  ZADD feed:{follower_id} <ts> <post_id>
│              │    │ (per-user  │  ... for each follower
└──────────────┘    │  feed)     │
                    └────────────┘
```

**Pros**: Feed reads are O(1) -- just read from Redis sorted set. Very fast.
**Cons**: Celebrity problem -- a user with 100M followers means 100M Redis writes per post.

#### Approach B: Fan-out on Read (Pull Model)
When a user opens their feed, fetch the list of followed users, then merge their recent posts.

```
GET /v1/feed
       │
       ▼
┌──────────────┐    ┌────────────┐
│ Feed Service │───►│ Follow DB  │  "who does this user follow?"
│              │    └────────────┘
│              │         │
│              │    list of followee_ids
│              │         │
│              │    ┌────────────┐
│              │───►│ Post DB    │  fetch recent posts for each followee
│              │    │ (parallel) │  merge-sort by timestamp
│              │    └────────────┘
└──────────────┘
```

**Pros**: No write amplification. Celebrities are free.
**Cons**: Slow reads -- must query N followees' post lists and merge.

#### Chosen: Hybrid Approach

| User type | Followers | Strategy |
|-----------|-----------|----------|
| **Normal user** (99.9%) | < 10K followers | **Fan-out on write** -- push to all followers' caches |
| **Celebrity** (0.1%) | > 10K followers | **Fan-out on read** -- don't push; merge at read time |

```
GET /v1/feed
       │
       ▼
┌──────────────────────────────────────────┐
│              Feed Service                 │
│                                           │
│  1. Read pre-computed feed from Redis     │
│     (posts from normal users I follow)    │
│                                           │
│  2. Fetch recent posts from celebrities   │
│     I follow (fan-out on read, cached)    │
│                                           │
│  3. Merge-sort both lists by timestamp    │
│                                           │
│  4. Return top N posts with cursor        │
└──────────────────────────────────────────┘
```

**Feed read flow (detailed)**:

```
Client           Feed Service          Redis                Post Cache          Post DB
  │                   │                  │                      │                 │
  │── GET /feed ─────►│                  │                      │                 │
  │                   │── ZREVRANGE ────►│                      │                 │
  │                   │◄── post_ids ─────│                      │                 │
  │                   │                  │                      │                 │
  │                   │── get celebrity followees ──►           │                 │
  │                   │◄── celebrity_ids ───────────            │                 │
  │                   │                  │                      │                 │
  │                   │── MGET posts ───────────────────────────►│                 │
  │                   │   (cache hit for most)                  │                 │
  │                   │◄── post objects ────────────────────────│                 │
  │                   │                  │                      │                 │
  │                   │── merge + sort ──│                      │                 │
  │                   │                  │                      │                 │
  │◄── feed page ─────│                  │                      │                 │
```

### 6.4 Media Serving

All media is served through CDN, never directly from origin:

```
Client ──► CDN Edge ──► S3 Origin
              │
              └── Cache HIT (99%+ for popular content)
```

- **Photo URLs**: `https://cdn.example.com/photos/{post_id}/{resolution}.jpg`
- **Video URLs**: `https://cdn.example.com/videos/{post_id}/{quality}.mp4`
- **Cache TTL**: 1 year (content is immutable; delete = invalidate)
- **Pre-signed upload URLs**: Client gets a signed S3 URL from Post Service, uploads directly to S3 (bypasses app server for large files)

---

## 7. Database Sharding Strategy

### Shard by user_id
- **Users table**: shard key = `user_id`
- **Posts table**: shard key = `user_id` (all posts by one user on same shard)
- **Follows table**: shard key = `follower_id` (all outgoing edges on same shard)

### Why user_id?
- Feed generation queries "posts by user X" -- single-shard query
- Follow lookups query "who does user X follow" -- single-shard query
- Even distribution with Snowflake IDs (hash-based shard assignment)

### Shard count
- Start with 64 logical shards, mapped to 8 physical DB instances
- Each physical instance handles ~8 logical shards
- Scale by splitting: move logical shards to new physical instances

```
user_id % 64 = logical_shard_id

logical_shard_id  →  physical_instance
0-7               →  db-01
8-15              →  db-02
...
56-63             →  db-08
```

---

## 8. Caching Strategy

### Multi-layer Cache

```
┌─────────────────────────────────────────────┐
│ Layer 1: Client Cache                        │
│ - App caches feed, post objects locally       │
│ - ETag / If-Modified-Since for validation    │
├─────────────────────────────────────────────┤
│ Layer 2: CDN Cache                           │
│ - All media (photos, videos, thumbnails)     │
│ - Static assets                              │
│ - TTL: 1 year (immutable content)            │
├─────────────────────────────────────────────┤
│ Layer 3: Application Cache (Redis)           │
│ - Feed cache (sorted sets per user)          │
│ - Post object cache (post_id → post JSON)    │
│ - User profile cache                         │
│ - Follow count cache                         │
│ - Celebrity post lists                       │
├─────────────────────────────────────────────┤
│ Layer 4: Database                            │
│ - Source of truth for all structured data     │
│ - Read replicas for read-heavy queries       │
└─────────────────────────────────────────────┘
```

### Cache Sizing
| Cache | Key pattern | Size estimate |
|-------|-------------|---------------|
| Feed cache | `feed:{user_id}` → 500 post_ids | 100M users × 500 × 8B = **400 GB** |
| Post cache | `post:{post_id}` → JSON (~1KB) | 50M active posts × 1KB = **50 GB** |
| User cache | `user:{user_id}` → JSON (~500B) | 100M × 500B = **50 GB** |
| **Total Redis** | | **~500 GB** (fits in a Redis Cluster) |

### Cache Invalidation
- **Feed cache**: Append-only (ZADD); trim to 500 entries (ZREMRANGEBYRANK)
- **Post cache**: Write-through on create; invalidate on delete
- **User cache**: Invalidate on profile update
- **Follow counts**: Increment/decrement atomically (INCR/DECR)

---

## 9. Key Design Decisions

### 9.1 Snowflake IDs
- 64-bit, time-sortable, globally unique
- Encodes: timestamp (41 bits) + datacenter (5) + worker (5) + sequence (12)
- Eliminates need for `ORDER BY created_at` -- just `ORDER BY post_id DESC`
- No coordination between ID generators

### 9.2 Pre-signed Upload URLs
- Client uploads media directly to S3, not through app servers
- Eliminates app server as a bottleneck for large file transfers
- Flow: `POST /v1/posts/upload-url` → returns signed S3 URL → client PUTs media → client creates post with S3 key

### 9.3 Feed Cache TTL and Size
- Each user's feed cache holds 500 most recent post_ids (not full post objects)
- No TTL -- entries are trimmed by count, not time
- Feed cache is a **best-effort optimization**, not source of truth
- On cache miss: regenerate from Follow DB + Post DB (fan-out on read fallback)

### 9.4 Consistency Model
- **Feed**: Eventually consistent (seconds of delay acceptable)
- **Posts**: Read-after-write consistent for the author (read from primary)
- **Follows**: Strongly consistent (follow/unfollow must be immediate)
- **Counts** (followers, following): Eventually consistent (cached, async update)

---

## 10. Scalability Considerations

### Hot Partitions (Celebrity Posts)
- A celebrity posting triggers millions of feed writes
- **Mitigation**: Hybrid fan-out; celebrity posts are pulled at read time
- Threshold: > 10K followers = celebrity (configurable)

### Thundering Herd (Viral Content)
- Many users request the same post simultaneously
- **Mitigation**: CDN caching for media; Redis caching for post metadata; request coalescing at app layer

### Feed Consistency vs. Latency
- Fan-out workers may lag behind during traffic spikes
- **Mitigation**: Users see their own posts immediately (injected client-side); fan-out lag is acceptable for followers

### Storage Growth
- 14 TB/day of media is substantial
- **Mitigation**: Tiered storage (hot → warm → cold); old media moved to cheaper storage classes (S3 Glacier); CDN shields origin from reads

---

## 11. Technology Choices

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| API Gateway | Nginx + custom auth | Rate limiting, TLS termination, JWT validation |
| App servers | Go or Python (FastAPI) | Go for high-throughput services; Python for rapid iteration |
| Post/User DB | PostgreSQL (Citus) | ACID, mature sharding with Citus extension |
| Follow Graph | PostgreSQL or Neo4j | Simple 2-hop queries; PostgreSQL sufficient at this scale |
| Feed Cache | Redis Cluster | Sorted sets are perfect for ranked feeds; sub-ms reads |
| Object Store | AWS S3 | Durability (11 9s), infinite scale, lifecycle policies |
| CDN | CloudFront / Akamai | Global edge caching for media |
| Message Queue | Apache Kafka | Fan-out events, media processing pipeline, decoupled writes |
| ID Generation | Snowflake | Time-sortable, distributed, no coordination |
| Search | Elasticsearch | User search, hashtag search (future) |
| Monitoring | Prometheus + Grafana | Metrics, alerting, dashboards |

---

## 12. Summary

| Aspect | Decision |
|--------|----------|
| Feed strategy | Hybrid: fan-out on write for normal users, fan-out on read for celebrities |
| Media handling | Pre-signed S3 upload → async resize → CDN delivery |
| Sharding | By `user_id` for posts, users, follows |
| Caching | Redis sorted sets for feeds, object cache for posts/users, CDN for media |
| Consistency | Eventually consistent feeds; read-after-write for own posts |
| ID scheme | Snowflake (time-sortable, no coordination) |
| Scale path | Horizontal: add shards, Redis nodes, Kafka partitions, CDN PoPs |
