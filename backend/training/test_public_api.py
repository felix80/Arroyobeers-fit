from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


class SessionSecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user=get_user_model().objects.create_user("test_cyclist",password="test-long-password-A!")
        self.client=APIClient()
    def tearDown(self):
        cache.clear()
    def test_expired_token_requires_login(self):
        token=Token.objects.create(user=self.user)
        Token.objects.filter(pk=token.pk).update(created=timezone.now()-timedelta(days=8))
        self.client.credentials(HTTP_AUTHORIZATION="Token "+token.key)
        self.assertEqual(self.client.get("/api/dashboard/").status_code,401)
        response=self.client.post("/api/login/",{"username":"test_cyclist","password":"test-long-password-A!"},format="json")
        self.assertEqual(response.status_code,200)
        new=response.json()["token"]
        self.assertNotEqual(token.key,new)
        self.assertFalse(Token.objects.filter(key=token.key).exists())
        self.client.credentials(HTTP_AUTHORIZATION="Token "+new)
        self.assertEqual(self.client.get("/api/dashboard/").status_code,200)
    def test_rate_limit(self):
        for i in range(8):
            self.assertEqual(self.client.post("/api/login/",{"username":"unknown","password":"bad"},format="json").status_code,400)
        self.assertEqual(self.client.post("/api/login/",{"username":"unknown","password":"bad"},format="json").status_code,429)
    def test_disabled_account(self):
        token=Token.objects.create(user=self.user)
        self.user.is_active=False
        self.user.save()
        self.client.credentials(HTTP_AUTHORIZATION="Token "+token.key)
        self.assertEqual(self.client.get("/api/dashboard/").status_code,401)

@override_settings(PUBLIC_API_ONLY=True, ALLOWED_HOSTS=["testserver"])
class PublicAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client=APIClient()
    def tearDown(self):
        cache.clear()
    def test_admin_and_web_hidden(self):
        for route in ("/","/admin/","/static/test.css"):
            self.assertEqual(self.client.get(route).status_code,404)
    def test_health_no_private_information(self):
        r=self.client.get("/api/health/")
        self.assertEqual(r.json(),{"status":"ok"})
        self.assertEqual(r["Cache-Control"],"no-store")
        self.assertEqual(self.client.get("/api/dashboard/").status_code,401)
    def test_host_validation(self):
        self.assertEqual(self.client.get("/api/health/",HTTP_HOST="evil.example").status_code,400)
    def test_body_limit(self):
        self.assertEqual(self.client.get("/api/health/",CONTENT_LENGTH=str(13*1024*1024)).status_code,413)
        self.assertEqual(self.client.get("/api/health/",HTTP_TRANSFER_ENCODING="chunked").status_code,411)
    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_https_required(self):
        # Raw forwarded headers are not trusted by Django.
        self.assertEqual(self.client.get("/api/health/",HTTP_X_FORWARDED_PROTO="https").status_code,301)
        self.assertEqual(self.client.get("/api/health/",secure=True).status_code,200)
