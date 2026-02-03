# System Internals Explainer

This document explains the "Why" and "How" of the critical architectural decisions.

## 1. O(1) Comment Tree Retrieval

**Problem**: Fetching a post with 100 nested comments usually causes "N+1 query" issues (fetching the post, then fetching children for comment 1, then children for comment 2...).
**Naive Solution**: Recursive functions in Python or Django templates. This hits the DB hundreds of times.

**Our Solution**:
1.  **Single Query**: We run `Comment.objects.filter(post=post_id)`. This grabs *every* comment in the thread in one go.
2.  **In-Memory Assembly**:
    *   We store all comments in a Python Dictionary (`id -> comment`).
    *   We iterate the list once.
    *   If a comment has a `parent_id`, we look up the parent in the map and append the child `parent.replies.append(child)`.
    *   If no parent, it's a root comment.
3.  **Result**: 
    *   DB Complexity: O(1)
    *   Time Complexity: O(N) linear time (extremely fast for N < 10,000).

## 2. 24-Hour Rolling Leaderboard

**Problem**: Showing "Top Karma Users in Last 24h" is hard.
**Naive Solution**: 
*   Add a `daily_karma` field on User. Reset it with a Cron Job at midnight.
*   *Flaw*: This is not a rolling 24h window. It's a calendar day. A like at 11:50 PM disappears at midnight.

**Our Solution (Read-Time Aggregation)**:
*   We use the `Like` table as an immutable ledger.
*   When the leaderboard is requested, we run:
    ```sql
    SELECT recipient_id, SUM(points) 
    FROM feed_like 
    WHERE created_at >= NOW() - 24 hours 
    GROUP BY recipient_id 
    ORDER BY sum DESC 
    LIMIT 5
    ```
*   **Performance**: We added a compound index `[created_at, recipient]` to the `Like` model. This allows the database to instantly jump to the relevant time slice and counting.

## 3. Concurrency Safety

**Problem**: User clicks "Like" twice rapidly. Code like `if not Like.objects.exists(): create()` has a race condition. Both requests pass the check before the first one writes.
**Our Solution**: 
*   **Database Constraint**: `UniqueConstraint(fields=['user', 'content_type', 'object_id'])`.
*   The database *physically prevents* two rows from existing. The second request throws an `IntegrityError`, which we catch and return as 409 Conflict.
