import base64
import io
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from PIL import Image
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from .models import MemberIdentity


class MemberIdentityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.a = get_user_model().objects.create_user("rider_a")
        self.b = get_user_model().objects.create_user("rider_b")
        self.client = APIClient()
        self.route = "/api/member-profile/"
        self.login(self.a)

    def tearDown(self):
        cache.clear()

    def login(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION="Token "+token.key)

    def patch(self, body):
        return self.client.patch(self.route, body, format="json", secure=True)

    def test_isolation_and_nickname_not_login(self):
        self.assertEqual(self.patch({"nickname":"  El Rayo  "}).json()["nickname"], "El Rayo")
        self.assertEqual(self.client.get("/api/dashboard/", secure=True).json()["nickname"], "El Rayo")
        self.a.refresh_from_db()
        self.assertEqual(self.a.username, "rider_a")
        self.login(self.b)
        self.assertEqual(self.client.get(self.route, secure=True).json(),
                         {"username":"rider_b","nickname":"","avatar":None})
        self.assertEqual(self.patch({"user":self.a.pk, "nickname":"otro"}).status_code, 400)
        self.assertEqual(MemberIdentity.objects.get(user=self.a).nickname, "El Rayo")
        self.assertEqual(self.patch({"nickname":"control\n"}).status_code, 400)
        self.assertEqual(self.patch({"nickname":"x"*33}).status_code, 400)

    def test_photo_reencoded_and_removable(self):
        output=io.BytesIO()
        img=Image.new("RGB",(900,600),"green")
        exif=img.getexif()
        exif[0x010f]="Private camera"
        img.save(output,format="JPEG",exif=exif)
        encoded=base64.b64encode(output.getvalue()).decode()
        r=self.patch({"nickname":"Rayo","avatar":encoded})
        self.assertEqual(r.status_code,200)
        saved=base64.b64decode(r.json()["avatar"])
        with Image.open(io.BytesIO(saved)) as avatar:
            self.assertEqual(avatar.size,(384,256))
            self.assertEqual(avatar.format,"JPEG")
            self.assertFalse(avatar.getexif())
        self.login(self.b)
        self.assertIsNone(self.client.get(self.route,secure=True).json()["avatar"])
        self.login(self.a)
        self.assertEqual(self.patch({"avatar":"not-a-photo"}).status_code,400)
        self.assertEqual(self.client.get(self.route,secure=True).json()["avatar"],r.json()["avatar"])
        self.assertIsNone(self.patch({"avatar":None}).json()["avatar"])
        self.assertEqual(self.client.get(self.route,secure=True).json()["nickname"],"Rayo")

    def test_rejects_non_image_and_animated_photo(self):
        for raw in (b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"\x89PNG\r\n\x1a\n"):
            self.assertEqual(self.patch({"avatar":base64.b64encode(raw).decode()}).status_code,400)
        output=io.BytesIO()
        Image.new("RGB",(10,10),"red").save(output,format="PNG",save_all=True,
            append_images=[Image.new("RGB",(10,10),"blue")], duration=100,loop=0)
        self.assertEqual(self.patch({"avatar":base64.b64encode(output.getvalue()).decode()}).status_code,400)
        self.assertFalse(MemberIdentity.objects.filter(user=self.a).exists())

    def test_token_and_secure_transport_required(self):
        self.assertEqual(self.client.get(self.route).status_code,403)
        self.client.credentials()
        self.assertEqual(self.client.get(self.route,secure=True).status_code,401)
