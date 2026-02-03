from rest_framework import generics, status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from django.db.models import Sum, Case, When, IntegerField
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from datetime import timedelta
from django.db import IntegrityError
from .models import Post, Comment, Like
from .serializers import PostDetailSerializer, CreateLikeSerializer

class PostDetailView(generics.RetrieveAPIView):
    """
    Fetches a post and its ENTIRE comment tree in O(1) queries.
    """
    queryset = Post.objects.all()
    serializer_class = PostDetailSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        
        # O(1) Query: Fetch ALL comments for this post in a single database hit.
        # We assume the number of comments is reasonable (< 10k).
        # For massive threads, pagination works differently (not tree-based).
        all_comments = Comment.objects.filter(post=instance).select_related('author')
        
        # Build the tree in memory using a Dictionary (Hash Map)
        comment_map = {c.id: c for c in all_comments}
        root_comments = []
        
        # Initialize child buckets
        for c in all_comments:
            c.child_comments = []
            
        # Assemble logic
        for c in all_comments:
            if c.parent_id and c.parent_id in comment_map:
                parent = comment_map[c.parent_id]
                parent.child_comments.append(c)
            else:
                root_comments.append(c)
                
        # Attach the assembled tree to the instance for the serializer
        instance.root_comments = root_comments
        
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

class LikeView(views.APIView):
    """
    Handles Likes with strict concurrency safety via database constraints.
    """
    permission_classes = [IsAuthenticatedOrReadOnly]

    def post(self, request):
        if not request.user.is_authenticated:
            return Response({"detail": "Auth required"}, status=status.HTTP_403_FORBIDDEN)

        serializer = CreateLikeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        content_object = serializer.validated_data['content_object']
        ct = ContentType.objects.get_for_model(content_object)
        
        try:
            # We rely on the Database UniqueConstraint to enforce "Once Only".
            # This is race-condition proof unlike checking .exists() before creating.
            Like.objects.create(
                user=request.user,
                content_type=ct,
                object_id=content_object.id,
                # recipient is populated automatically in Like.save()
            )
        except IntegrityError:
            # Race condition or duplicate request caught here
            return Response(
                {"error": "You have already liked this item."}, 
                status=status.HTTP_409_CONFLICT
            )
            
        return Response({"status": "liked"}, status=status.HTTP_201_CREATED)

class LeaderboardView(views.APIView):
    """
    Calculates 24h Karma Leaderboard using aggregation.
    """
    def get(self, request):
        cutoff = timezone.now() - timedelta(hours=24)
        
        post_ct = ContentType.objects.get_for_model(Post)
        comment_ct = ContentType.objects.get_for_model(Comment)
        
        # Explain Query:
        # 1. Filter Likes created in last 24h.
        # 2. Group by 'recipient' (User who received the like).
        # 3. Annotate 'karma' using conditional logic matching the rules.
        # 4. Sort and Slice.
        try:
            top_users = Like.objects.filter(created_at__gte=cutoff)\
                .values('recipient', 'recipient__username')\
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
        except Exception as e:
            # Fallback for empty DB or migration issues
            return Response({"error": str(e)}, status=500)
            
        return Response(list(top_users))
