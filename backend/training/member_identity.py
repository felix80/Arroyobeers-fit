"""Private, bounded profile photos. Only the authenticated owner can read/write."""
import base64
import binascii
import io
import unicodedata
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from django.db import transaction
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework.decorators import api_view, authentication_classes, parser_classes
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from .authentication import ExpiringTokenAuthentication
from .models import MemberIdentity

MAX_UPLOAD = 4 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_AVATAR = 128 * 1024


def normalize_avatar(encoded):
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= (MAX_UPLOAD + 2) // 3 * 4:
        raise ValueError()
    raw = base64.b64decode(encoded, validate=True)
    if not 1 <= len(raw) <= MAX_UPLOAD:
        raise ValueError()
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > MAX_PIXELS or getattr(img, "is_animated", False):
                raise ValueError()
            img = ImageOps.exif_transpose(img)
            img.thumbnail((384, 384))
            # Flatten transparency and create a fresh image: no EXIF, GPS or other metadata.
            rgba = img.convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            output = io.BytesIO()
            clean.save(output, format="JPEG", quality=83, optimize=True)
            data = output.getvalue()
            if len(data) > MAX_AVATAR:
                raise ValueError()
            return data


def present(user, row):
    return {"username": user.username,
            "nickname": row.nickname if row else "",
            "avatar": base64.b64encode(row.avatar).decode("ascii") if row and row.avatar else None}


@sensitive_post_parameters()
@api_view(["GET", "PATCH"])
@authentication_classes([ExpiringTokenAuthentication])
@parser_classes([JSONParser])
def member_profile(request):
    if not request.is_secure() or not isinstance(request.auth, Token) or request.user.username.lower() == "demo":
        return Response({"detail": "Perfil personal no disponible."}, status=403)
    if request.query_params:
        return Response({"detail": "Solicitud inválida."}, status=400)
    if request.method == "GET":
        return Response(present(request.user, MemberIdentity.objects.filter(user=request.user).first()))
    body = request.data
    if not isinstance(body, dict) or not body or set(body) - {"nickname", "avatar"}:
        return Response({"detail": "Solicitud inválida."}, status=400)
    values = {}
    if "nickname" in body:
        value = body["nickname"]
        if not isinstance(value, str) or len(value) > 32 or any(unicodedata.category(c).startswith("C") for c in value):
            return Response({"detail": "Apodo inválido (máximo 32 caracteres)."}, status=400)
        values["nickname"] = value.strip()
    if "avatar" in body:
        try:
            values["avatar"] = None if body["avatar"] is None else normalize_avatar(body["avatar"])
        except (ValueError, TypeError, binascii.Error, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError):
            return Response({"detail": "Foto inválida. Usa JPEG, PNG o WebP de hasta 4 MB y 20 megapíxeles."}, status=400)
    with transaction.atomic():
        row, _ = MemberIdentity.objects.select_for_update().get_or_create(user=request.user)
        for key, value in values.items():
            setattr(row, key, value)
        row.save(update_fields=list(values))
    return Response(present(request.user, row))
