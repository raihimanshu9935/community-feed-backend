from rest_framework import serializers
from .models import Post, Comment, Like
from django.contrib.contenttypes.models import ContentType

class CommentSerializer(serializers.ModelSerializer):
    # Recursive field for threaded comments
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['id', 'author', 'content', 'created_at', 'parent', 'replies']

    def get_replies(self, obj):
        # Uses the in-memory tree built in the view to avoid N+1 queries.
        # If 'prefetched_replies' is not present, it defaults to empty list
        # to prevent accidental database hits during iteration.
        if hasattr(obj, 'child_comments'):
            return CommentSerializer(obj.child_comments, many=True).data
        return []

class PostDetailSerializer(serializers.ModelSerializer):
    comments = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = ['id', 'author', 'content', 'created_at', 'comments']

    def get_comments(self, obj):
        # The view MUST attach 'root_comments' to the post object.
        if hasattr(obj, 'root_comments'):
            return CommentSerializer(obj.root_comments, many=True).data
        return []

class CreateLikeSerializer(serializers.Serializer):
    content_type_model = serializers.ChoiceField(choices=['post', 'comment'])
    object_id = serializers.IntegerField()

    def validate(self, attrs):
        model_name = attrs.get('content_type_model')
        if model_name == 'post':
            model = Post
        else:
            model = Comment
        
        try:
            attrs['content_object'] = model.objects.get(id=attrs['object_id'])
        except model.DoesNotExist:
            raise serializers.ValidationError("Object does not exist.")
            
        return attrs
