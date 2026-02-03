from django.urls import path
from .views import PostDetailView, LikeView, LeaderboardView

urlpatterns = [
    path('posts/<int:pk>/', PostDetailView.as_view(), name='post-detail'),
    path('likes/', LikeView.as_view(), name='like-create'),
    path('leaderboard/', LeaderboardView.as_view(), name='leaderboard'),
]
