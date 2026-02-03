# Community Feed Backend

A production-grade Django backend for a threaded community feed (Reddit-style) with a high-performance 24h karma leaderboard.

## Features

1.  **Threaded Comments**: Supports unlimited deep nesting with **O(1) database queries** per post fetch.
    *   No N+1 query problems.
    *   Optimized in-memory tree assembly.
2.  **Concurrency Safe Likes**: 
    *   Uses Database UniqueConstraints to strictly prevent double-voting.
    *   Race-condition proof.
3.  **Real-time Leaderboard**:
    *   Calculates top 5 users by Karma earned in the **last rolling 24 hours**.
    *   No cron jobs, no cached fields. Pure aggregation on the immutable event log.

## Tech Stack

*   **Django 5+**
*   **Django REST Framework**
*   **SQLite** (Development) / **PostgreSQL** (Production ready)

## Setup

1.  **Clone:**
    ```bash
    git clone <repo_url>
    cd community_feed_backend
    ```

2.  **Install:**
    ```bash
    python -m venv venv
    source venv/bin/activate
    pip install django djangorestframework
    ```

3.  **Migrate:**
    ```bash
    python manage.py migrate
    ```

4.  **Run:**
    ```bash
    python manage.py runserver
    ```

## API Endpoints

*   `GET /api/posts/{id}/`: Get post with full nested comment tree.
*   `POST /api/likes/`: Like a post or comment.
*   `GET /api/leaderboard/`: Get top 5 users (24h window).

## Testing

Run the comprehensive test suite to verify constraints:

```bash
python manage.py test feed
```
