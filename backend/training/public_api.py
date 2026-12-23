"""Defense in depth for the Raspberry's dedicated public API process."""
from django.conf import settings
from django.http import JsonResponse, HttpResponseNotFound


class PublicAPIMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.PUBLIC_API_ONLY:
            request.get_host()  # Validate even endpoints that do not otherwise use Host.
            if not request.path_info.startswith("/api/"):
                return HttpResponseNotFound(headers={"Cache-Control":"no-store"})
            # DRF DefaultRouter also exposes format-suffixed routes (e.g.
            # coach-notes.json). Block the endpoint segment, not just a slash
            # prefix, so every representation of the retired API is private.
            endpoint=request.path_info[len("/api/"):].split("/",1)[0].split(".",1)[0]
            if endpoint in ("coach-context","coach-plan","coach-notes"):
                return HttpResponseNotFound(headers={"Cache-Control":"no-store"})
            # Caddy + Gunicorn are configured to preserve Content-Length.
            # Do not accept unbounded streaming or malformed lengths.
            length = request.META.get("CONTENT_LENGTH", "")
            if request.META.get("HTTP_TRANSFER_ENCODING"):
                return JsonResponse({"detail": "Se requiere una longitud de contenido conocida."}, status=411,headers={"Cache-Control":"no-store"})
            if length:
                if not str(length).isascii() or not str(length).isdigit() or len(str(length)) > 12:
                    return JsonResponse({"detail": "Longitud de contenido inválida."}, status=400,headers={"Cache-Control":"no-store"})
                if int(length) > 12 * 1024 * 1024:
                    return JsonResponse({"detail": "Petición demasiado grande."}, status=413,headers={"Cache-Control":"no-store"})
        response = self.get_response(request)
        if request.path_info.startswith("/api/"):
            response["Cache-Control"] = "no-store"
        return response
