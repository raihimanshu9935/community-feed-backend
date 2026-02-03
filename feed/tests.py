from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, connection
from django.utils import timezone
from datetime import timedelta
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from .models import Post, Comment, Like

class FeedSystemTest(TransactionTestCase):
    # Use TransactionTestCase for all to handle unique constraints safely across DBs
    
    def setUp(self):
        self.user = User.objects.create(username='tester')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_full_system_flow(self):
        # 1. Setup Post
        post = Post.objects.create(author=self.user, content="Root")
        
        # 2. O(1) Comment Fetch check
        # Create tree
        parent = None
        for i in range(50):
            parent = Comment.objects.create(post=post, author=self.user, content=f"C{i}", parent=parent)
            
        url = reverse('post-detail', kwargs={'pk': post.id})
        
        # Reset queries logic for accurate count
        from django.db import reset_queries
        reset_queries()
        
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(url)
            
        self.assertEqual(response.status_code, 200)
        self.assertLess(len(ctx.captured_queries), 10, "Fetching failed O(1) constraint")
        
        # 3. Integrity Check
        like_endpoint = reverse('like-create')
        data = {
            'content_type_model': 'post',
            'object_id': post.id
        }
        
        # First like
        resp = self.client.post(like_endpoint, data)
        self.assertEqual(resp.status_code, 201)
        
        # Second like (should fail)
        resp = self.client.post(like_endpoint, data)
        self.assertEqual(resp.status_code, 409)
        # 4. Leaderboard Check
        # User has 1 post like (5 points)
        # Create another user to like a comment (1 point)
        u2 = User.objects.create(username='voter')
        c1 = Comment.objects.filter(post=post).first()
        Like.objects.create(user=u2, content_object=c1)
        
        # 5 points to 'tester' (from post like earlier)
        # 1 point to 'tester' (from comment like just now)
        # Total 6
        
        lb_url = reverse('leaderboard')
        resp = self.client.get(lb_url)
        lb_data = resp.data
        
        self.assertTrue(len(lb_data) > 0)
        self.assertEqual(lb_data[0]['recipient__username'], 'tester')
        self.assertEqual(lb_data[0]['karma'], 6)
