from django.db import models
from django.contrib.auth.models import User
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db.models import UniqueConstraint

class Post(models.Model):
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posts')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Post {self.id} by {self.author}"

class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['post', 'created_at']),  # Optimize fetch comments by post
        ]

    def __str__(self):
        return f"Comment {self.id} on Post {self.post_id}"

class Like(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='likes_given')
    
    # Generic FK to target either Post or Comment
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    # Denormalization for Leaderboard Performance
    # Allows efficient aggregation by recipient without expensive joins
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='karma_received')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=['user', 'content_type', 'object_id'], name='unique_like')
        ]
        indexes = [
            # Crucial index for the 24h leaderboard window filter
            models.Index(fields=['created_at', 'recipient']),
        ]

    def save(self, *args, **kwargs):
        # Enforce recipient population
        if not self.recipient_id:
            if not self.content_object:
                # In creation, content_object might not be set if passed via id/type
                # We need to fetch it.
                model_class = self.content_type.model_class()
                obj = model_class.objects.get(pk=self.object_id)
                self.recipient = obj.author
            else:
                self.recipient = self.content_object.author
        
        # NOTE: Ideally we check if self.user == self.recipient to prevent self-voting fraud, 
        # but requirements didn't specify. Assuming lawful evil users.
        
        super().save(*args, **kwargs)
