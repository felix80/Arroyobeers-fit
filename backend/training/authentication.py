from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


def expired(token):
    return token.created <= timezone.now() - timedelta(days=7)


class ExpiringTokenAuthentication(TokenAuthentication):
    """DRF tokens expire after seven days; login renews an expired token."""
    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if expired(token):
            raise AuthenticationFailed("Sesión caducada. Vuelve a iniciar sesión.")
        return user, token
