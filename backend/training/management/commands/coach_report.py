"""Generate a private report locally while HTTPS is not yet available."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from training.coach import build_context, build_prompt, TASKS

class Command(BaseCommand):
    help="Prepara un informe para ChatGPT sin contactar a servicios externos."
    def add_arguments(self,parser):
        parser.add_argument("username")
        parser.add_argument("--task",choices=list(TASKS),default="review")
        parser.add_argument("--question",default="")
        parser.add_argument("--summary",action="store_true",help="Solo muestra cobertura y tamaño, sin exportar el informe.")
    def handle(self,*args,**options):
        try:
            user=get_user_model().objects.get(username=options["username"],is_active=True)
        except get_user_model().DoesNotExist:
            raise CommandError("Cuenta activa no encontrada.") from None
        question=options["question"].strip() or TASKS[options["task"]]
        if len(question)>2000:
            raise CommandError("Pregunta demasiado larga.")
        context=build_context(user,question,options["task"],"")
        prompt=build_prompt(context)
        if options["summary"]:
            self.stdout.write(f"Informe preparado: {len(prompt)} caracteres; {context['recent_total']} actividades recientes; {len(context['evidence'])} fichas científicas. No se ha contactado con ChatGPT.")
        else:
            self.stdout.write(prompt)
