"""Local account management; never an Internet-facing administration endpoint."""
import getpass
import re
import sys
import warnings
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count
from rest_framework.authtoken.models import Token
from training.models import Profile


def new_password(user):
    if not sys.stdin.isatty():
        raise CommandError("Introduce la contraseña en una terminal interactiva.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Contraseña individual: ")
            repeat = getpass.getpass("Repítela: ")
    except getpass.GetPassWarning:
        raise CommandError("La terminal no puede ocultar la contraseña.") from None
    if password != repeat:
        raise CommandError("Las contraseñas no coinciden.")
    try:
        password_validation.validate_password(password, user=user)
    except ValidationError as exc:
        raise CommandError("; ".join(exc.messages)) from None
    return password


class Command(BaseCommand):
    help = "Gestión local de socios normales: listar, alta, baja lógica, reactivar y restablecer contraseña."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="operation", required=True)
        sub.add_parser("list")
        for op in ("create", "disable", "enable", "password"):
            child = sub.add_parser(op)
            child.add_argument("username")

    def handle(self, *args, **options):
        users = get_user_model()
        regular = users.objects.filter(is_staff=False, is_superuser=False).exclude(username__iexact="demo")
        op = options["operation"]
        if op == "list":
            self.stdout.write("SOCIO | ESTADO | ACTIVIDADES IMPORTADAS DESDE GARMIN")
            from django.db.models import Q
            for user in regular.annotate(garmin_count=Count("activity", filter=Q(activity__source="garmin"))).order_by("username"):
                self.stdout.write(f"{user.username} | {'activo' if user.is_active else 'inactivo'} | {user.garmin_count}")
            return
        username = options["username"].strip()
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{2,39}", username) or username.lower() == "demo":
            raise CommandError("Nombre de 3 a 40 caracteres (letras, cifras, punto, guion o guion bajo).")
        if op == "create":
            if users.objects.filter(username__iexact=username).exists():
                raise CommandError("El nombre ya existe.")
            user = users(username=username, is_staff=False, is_superuser=False)
            password = new_password(user)
            with transaction.atomic():
                user.set_password(password)
                user.save()
                Profile.objects.get_or_create(user=user)
            self.stdout.write(self.style.SUCCESS("Socio creado. Garmin no está autorizado automáticamente."))
            return
        try:
            user = regular.get(username=username)
        except users.DoesNotExist:
            raise CommandError("No existe un socio normal con ese nombre.") from None
        password = new_password(user) if op == "password" else None
        with transaction.atomic():
            if op == "password":
                user.set_password(password)
                user.save(update_fields=["password"])
                Token.objects.filter(user=user).delete()
            elif op == "disable":
                user.is_active = False
                user.save(update_fields=["is_active"])
                Token.objects.filter(user=user).delete()
            elif op == "enable":
                user.is_active = True
                user.save(update_fields=["is_active"])
        self.stdout.write(self.style.SUCCESS("Socio actualizado. No se han borrado sus datos."))
