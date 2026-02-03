# System Design & Deliverables

## A. Data Models

### Models Overview
We use three primary models: `Post`, `Comment`, and `Like`.

1.  **Post**: a standard content container.
2.  **Comment**: A threaded content node.
    -   Uses `parent` self-referential FK.
    -   **Constraint Satisfaction**: We assume unlimited nesting.
3.  **Like**: An immutable event log.
    -   **Constraint Satisfaction**: `UniqueConstraint` on `(user, content_type, object_id)` ensures database-level integrity against double-voting.
    -   **Optimization**: Includes a `recipient` FK (denormalized). This field is populated on `save()` based on the content's author. This allows us to query the "Leaderboard" by summing points for the *recipient* without joining through the GenericForeignKey to multiple target tables (Post/Comment) which would be inefficient or require Union queries.

### Django Models (Summary)
*See `feed/models.py` for full code.*
- `Like` uses `GenericForeignKey` to allow liking Posts or Comments.
- `Like` has a compound index `['created_at', 'recipient']` to make the 24h leaderboard query efficient.

## B. Query Design

### Fetching Threaded Comments
**Requirement**: O(1) queries for full tree. No N+1.
**Solution**: We fetch ALL comments for a post in a single flat query, then reassemble them in memory.
-   **Database Complexity**: O(1) query.
-   **Memory Complexity**: O(N) where N is number of comments.
-   **Algorithm**: 
    1.  Fetch `Comment.objects.filter(post=id)`.
    2.  Dictionary map `id -> comment`.
    3.  Iterate and append children to parents using the map.

```python
# feed/views.py

all_comments = Comment.objects.filter(post=instance).select_related('author')
comment_map = {c.id: c for c in all_comments}
root_comments = []

for c in all_comments:
    if c.parent_id and c.parent_id in comment_map:
        parent = comment_map[c.parent_id]
        parent.child_comments.append(c)
    else:
        root_comments.append(c)
```

## C. Like API Logic

### Race Condition Prevention
To prevent a user liking safely under high concurrency:
1.  **Database Constraint**: The database has a unique index on `(user, content_type, object_id)`.
2.  **Atomic Transaction**: We attempt `Like.objects.create()`.
3.  **Error Handling**: If two requests hit simultaneously, the database rejects the second one with an `IntegrityError`. We catch this and return 409 Conflict. This is more robust than `if Like.exists(): return error`.

```python
# feed/views.py
try:
    Like.objects.create(user=user, content_type=ct, object_id=obj.id)
except IntegrityError:
    return Response({"error": "Already liked"}, status=409)
```

## D. Leaderboard Calculation

### Logic
-   **Window**: Filter `created_at >= now - 24 hours`.
-   **Points**: Post Like = 5, Comment Like = 1.
-   **Aggregation**: Group by `recipient`, sum points.

### Query
```python
Like.objects.filter(created_at__gte=cutoff)\
    .values('recipient', 'recipient__username')\ # Group By
    .annotate(
        karma=Sum(
            Case(
                When(content_type=post_ct, then=5),
                When(content_type=comment_ct, then=1),
                default=0,
                output_field=IntegerField()
            )
        )
    )\
    .order_by('-karma')[:5]
```
This is a single aggregation query. The inclusion of `recipient` on the `Like` model allows us to avoid complex joins across the GenericForeignKey boundaries.

## E. AI SELF-AUDIT

### Identified Naive Solution
A naive AI might implement a `karma` integer field on the `User` model and update it effectively using Signals (`post_save` on Like). Or, it might store `daily_karma` and reset it via a cron job.

### Why It Is Wrong
1.  **Signals**: Race conditions in signals (e.g., `user.karma += 1`) are notorious. `F()` expressions help, but keeping a running total is "cached" data. The requirement explicitly forbids "cached or aggregated field".
2.  **Cron Job**: A cron job resetting `daily_karma` is not a *rolling* 24-hour window. It's a calendar day bucket. A like at 11:59 PM would vanish at midnight, whereas a rolling window keeps it for 24 hours.
3.  **Correctness**: Derived data is always truth. Cached data drifts.

### My Fix
I used a **time-windowed aggregation query** on the immutable event log (`Like` table). This calculates the *exact* score for the *exact* requested 24h window at query time (Read-time aggregation). To make this performant (avoiding full table scans), I added a database index on `[created_at, recipient]`. This ensures the database only scans the relevant rows (last 24h) and aggregates them efficiently.
